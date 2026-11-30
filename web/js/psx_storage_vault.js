/*
 * PlayStation 1 Browser Storage Vault (OPFS + File System Access API + Chunked IndexedDB)
 *
 * Stores large PS1 disc images (99-285 MiB) without duplicating RAM, plus:
 *   - Optional user-supplied 512 KiB PS1 BIOS
 *   - Persistent PlayStation 1 Memory Card Slot 1 (131,072 B / 128 KiB .mcr/.srm)
 *   - 4 Persistent Save State slots with canvas thumbnails
 *   - User-configured private remote backup URL (localStorage only)
 */
(function (root) {
  "use strict";

  const DB_NAME = "crash3_psx_vault_v3";
  const DB_VERSION = 1;
  const CHUNK_SIZE = 4 * 1024 * 1024; // 4 MiB chunks
  const OPFS_DIR = "crash3_psx_disc_vault";
  const REMOTE_CFG_KEY = "crash3_psx_private_remote_cfg_v1";
  const MEMCARD_SIZE = 131072; // 128 KiB standard PS1 Memory Card

  let dbPromise = null;

  function openDb() {
    if (dbPromise) return dbPromise;
    dbPromise = new Promise((resolve, reject) => {
      if (!root.indexedDB) {
        reject(new Error("IndexedDB indisponível neste navegador."));
        return;
      }
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains("meta")) db.createObjectStore("meta");
        if (!db.objectStoreNames.contains("chunks")) db.createObjectStore("chunks");
        if (!db.objectStoreNames.contains("bios")) db.createObjectStore("bios");
        if (!db.objectStoreNames.contains("memcard")) db.createObjectStore("memcard");
        if (!db.objectStoreNames.contains("states")) db.createObjectStore("states");
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error("Erro ao abrir cofre IndexedDB."));
    });
    return dbPromise;
  }

  async function idbGet(store, key) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readonly");
      const req = tx.objectStore(store).get(key);
      req.onsuccess = () => resolve(req.result ?? null);
      req.onerror = () => reject(req.error);
    });
  }

  async function idbPut(store, key, val) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readwrite");
      tx.objectStore(store).put(val, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  async function idbDelete(store, key) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readwrite");
      tx.objectStore(store).delete(key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  async function idbClear(store) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(store, "readwrite");
      tx.objectStore(store).clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  async function getStorageEstimate() {
    if (navigator.storage && typeof navigator.storage.estimate === "function") {
      try {
        const est = await navigator.storage.estimate();
        const quota = Number(est.quota || 0);
        const usage = Number(est.usage || 0);
        return { quota, usage, available: Math.max(0, quota - usage) };
      } catch (_) {}
    }
    return { quota: 0, usage: 0, available: Infinity };
  }

  async function hasOpfsWritable() {
    try {
      if (!navigator.storage || typeof navigator.storage.getDirectory !== "function") return false;
      const rootDir = await navigator.storage.getDirectory();
      const probe = await rootDir.getFileHandle(".probe_rw", { create: true });
      const supported = typeof probe.createWritable === "function";
      await rootDir.removeEntry(".probe_rw").catch(() => {});
      return supported;
    } catch (_) {
      return false;
    }
  }

  async function getOpfsVaultDir() {
    const rootDir = await navigator.storage.getDirectory();
    return rootDir.getDirectoryHandle(OPFS_DIR, { create: true });
  }

  async function clearOpfsVaultDir() {
    try {
      if (!navigator.storage || typeof navigator.storage.getDirectory !== "function") return;
      const rootDir = await navigator.storage.getDirectory();
      await rootDir.removeEntry(OPFS_DIR, { recursive: true }).catch(() => {});
    } catch (_) {}
  }

  // Save a list of disc files ({ fileName, blob }) via OPFS (chunked 4 MiB) or Chunked IDB fallback
  async function saveDiscFiles(entries, meta = {}, onProgress = null) {
    const list = (entries || []).filter((e) => e && e.fileName && e.blob);
    if (!list.length) throw new Error("Nenhum arquivo de disco para salvar no cofre.");

    const totalBytes = list.reduce((s, e) => s + Number(e.blob.size || 0), 0);
    const est = await getStorageEstimate();
    if (est.quota > 0 && est.available < totalBytes + 16 * 1024 * 1024) {
      throw new Error(
        `Espaço insuficiente no navegador: necessário ${(totalBytes / 1048576).toFixed(1)} MiB, disponível ${(est.available / 1048576).toFixed(1)} MiB.`
      );
    }

    await clearDisc();

    const useOpfs = await hasOpfsWritable();
    const t0 = performance.now();
    let writtenTotal = 0;

    if (useOpfs) {
      const dir = await getOpfsVaultDir();
      const savedList = [];
      for (let i = 0; i < list.length; i++) {
        const entry = list[i];
        const safeKey = `disc_${i}_${entry.fileName.replace(/[^a-zA-Z0-9._\- ()]/g, "_")}`;
        const fh = await dir.getFileHandle(safeKey, { create: true });
        const writable = await fh.createWritable();
        let offset = 0;
        while (offset < entry.blob.size) {
          const end = Math.min(entry.blob.size, offset + CHUNK_SIZE);
          const sliceBuf = await entry.blob.slice(offset, end).arrayBuffer();
          await writable.write(sliceBuf);
          writtenTotal += sliceBuf.byteLength;
          offset = end;
          if (onProgress) {
            const secs = Math.max(0.05, (performance.now() - t0) / 1000);
            onProgress(Math.min(100, (writtenTotal / totalBytes) * 100), writtenTotal / 1048576 / secs, "OPFS");
          }
        }
        await writable.close();
        savedList.push({ fileName: entry.fileName, opfsName: safeKey, size: entry.blob.size });
      }
      await idbPut("meta", "disc", {
        backend: "opfs",
        savedAt: Date.now(),
        totalBytes,
        files: savedList,
        summary: meta.summary || list[0].fileName,
        mode: meta.mode || "disc",
      });
      return { backend: "opfs", totalBytes };
    }

    // Fallback: Chunked IndexedDB (4 MiB per record)
    const savedList = [];
    for (let i = 0; i < list.length; i++) {
      const entry = list[i];
      let offset = 0;
      let chunkIdx = 0;
      while (offset < entry.blob.size) {
        const end = Math.min(entry.blob.size, offset + CHUNK_SIZE);
        const ab = await entry.blob.slice(offset, end).arrayBuffer();
        await idbPut("chunks", `f${i}_c${chunkIdx}`, ab);
        writtenTotal += ab.byteLength;
        offset = end;
        chunkIdx++;
        if (onProgress) {
          const secs = Math.max(0.05, (performance.now() - t0) / 1000);
          onProgress(Math.min(100, (writtenTotal / totalBytes) * 100), writtenTotal / 1048576 / secs, "IndexedDB");
        }
      }
      savedList.push({ fileName: entry.fileName, fileIdx: i, chunkCount: chunkIdx, size: entry.blob.size });
    }
    await idbPut("meta", "disc", {
      backend: "idb-chunks",
      savedAt: Date.now(),
      totalBytes,
      files: savedList,
      summary: meta.summary || list[0].fileName,
      mode: meta.mode || "disc",
    });
    return { backend: "idb-chunks", totalBytes };
  }

  // Zero-copy File System Access API Handle persistence (no 285 MB copy needed!)
  async function saveDiscFileHandles(handles, meta = {}) {
    if (!handles || !handles.length) return null;
    await clearDisc();
    const filesMeta = [];
    let totalBytes = 0;
    for (const h of handles) {
      const f = await h.getFile();
      totalBytes += f.size;
      filesMeta.push({ fileName: f.name, size: f.size, handle: h });
    }
    await idbPut("meta", "disc", {
      backend: "fs-handle",
      savedAt: Date.now(),
      totalBytes,
      files: filesMeta,
      summary: meta.summary || filesMeta[0].fileName,
      mode: meta.mode || "fs-handle",
    });
    return { backend: "fs-handle", totalBytes };
  }

  async function getDiscMeta() {
    try {
      return await idbGet("meta", "disc");
    } catch (_) {
      return null;
    }
  }

  async function loadDiscFiles() {
    const info = await getDiscMeta();
    if (!info || !info.files || !info.files.length) return null;

    if (info.backend === "fs-handle") {
      const out = [];
      for (const item of info.files) {
        const h = item.handle;
        if (!h || typeof h.getFile !== "function") return null;
        let perm = await h.queryPermission({ mode: "read" });
        if (perm !== "granted") {
          perm = await h.requestPermission({ mode: "read" });
        }
        if (perm !== "granted") {
          throw new Error("Permissão de leitura negada para o arquivo salvo no disco.");
        }
        const f = await h.getFile();
        out.push({ fileName: f.name, blob: f });
      }
      return { info, entries: out };
    }

    if (info.backend === "opfs") {
      const dir = await getOpfsVaultDir();
      const out = [];
      for (const item of info.files) {
        const fh = await dir.getFileHandle(item.opfsName);
        const f = await fh.getFile();
        out.push({ fileName: item.fileName, blob: f });
      }
      return { info, entries: out };
    }

    if (info.backend === "idb-chunks") {
      const out = [];
      for (const item of info.files) {
        const parts = [];
        for (let c = 0; c < item.chunkCount; c++) {
          const ab = await idbGet("chunks", `f${item.fileIdx}_c${c}`);
          if (!ab) throw new Error("Bloco ausente no cofre IndexedDB; recarregue o disco.");
          parts.push(ab);
        }
        out.push({
          fileName: item.fileName,
          blob: new Blob(parts, { type: "application/octet-stream" }),
        });
      }
      return { info, entries: out };
    }

    return null;
  }

  async function clearDisc() {
    await clearOpfsVaultDir();
    await idbClear("chunks").catch(() => {});
    await idbDelete("meta", "disc").catch(() => {});
  }

  // BIOS storage (512 KiB)
  async function saveBios(file, meta = {}) {
    const ab = await file.arrayBuffer();
    await idbPut("bios", "user_bios", {
      fileName: file.name,
      size: ab.byteLength,
      kind: meta.kind || "retail",
      label: meta.label || file.name,
      sha256: meta.sha256 || null,
      bytes: ab,
      savedAt: Date.now(),
    });
  }

  async function loadBios() {
    const rec = await idbGet("bios", "user_bios");
    if (!rec || !rec.bytes) return null;
    return {
      fileName: rec.fileName,
      size: rec.size,
      kind: rec.kind,
      label: rec.label,
      sha256: rec.sha256,
      blob: new Blob([rec.bytes], { type: "application/octet-stream" }),
    };
  }

  async function clearBios() {
    await idbDelete("bios", "user_bios").catch(() => {});
  }

  // PlayStation 1 Memory Card Slot 1 (131,072 bytes = 128 KiB)
  function normalizeMemcardBytes(arrayBuffer) {
    const raw = new Uint8Array(arrayBuffer);
    if (raw.byteLength === MEMCARD_SIZE) return raw;
    if (raw.byteLength > MEMCARD_SIZE) return raw.slice(0, MEMCARD_SIZE);
    const padded = new Uint8Array(MEMCARD_SIZE);
    padded.set(raw, 0);
    return padded;
  }

  async function saveMemcard(blobOrBuffer, gameName = "SCUS-94244") {
    const ab = blobOrBuffer instanceof Blob ? await blobOrBuffer.arrayBuffer() : blobOrBuffer;
    const norm = normalizeMemcardBytes(ab);
    await idbPut("memcard", "slot1", {
      gameName,
      size: norm.byteLength,
      bytes: norm.buffer.slice(norm.byteOffset, norm.byteOffset + norm.byteLength),
      updatedAt: Date.now(),
    });
    return norm.byteLength;
  }

  async function loadMemcard() {
    const rec = await idbGet("memcard", "slot1");
    if (!rec || !rec.bytes) return null;
    const norm = normalizeMemcardBytes(rec.bytes);
    return {
      gameName: rec.gameName || "SCUS-94244",
      size: norm.byteLength,
      updatedAt: rec.updatedAt || 0,
      blob: new Blob([norm], { type: "application/octet-stream" }),
      bytes: norm,
    };
  }

  async function clearMemcard() {
    await idbDelete("memcard", "slot1").catch(() => {});
  }

  // Save State Slots 1..4
  async function saveStateSlot(slotNum, stateBlob, thumbnailDataUrl = "", gameName = "Crash 3") {
    const ab = stateBlob instanceof Blob ? await stateBlob.arrayBuffer() : stateBlob;
    const key = `slot_${slotNum}`;
    const record = {
      slot: slotNum,
      gameName,
      size: ab.byteLength,
      bytes: ab,
      thumbnail: thumbnailDataUrl,
      savedAt: Date.now(),
    };
    await idbPut("states", key, record);
    return { slot: slotNum, size: ab.byteLength, savedAt: record.savedAt, thumbnail: thumbnailDataUrl };
  }

  async function loadStateSlot(slotNum) {
    const rec = await idbGet("states", `slot_${slotNum}`);
    if (!rec || !rec.bytes) return null;
    return {
      slot: rec.slot,
      gameName: rec.gameName,
      size: rec.size,
      savedAt: rec.savedAt,
      thumbnail: rec.thumbnail || "",
      blob: new Blob([rec.bytes], { type: "application/octet-stream" }),
    };
  }

  async function listStateSlots() {
    const out = [];
    for (let s = 1; s <= 4; s++) {
      const rec = await idbGet("states", `slot_${s}`);
      out.push(
        rec
          ? { slot: s, exists: true, size: rec.size, savedAt: rec.savedAt, thumbnail: rec.thumbnail || "", gameName: rec.gameName || "" }
          : { slot: s, exists: false, size: 0, savedAt: 0, thumbnail: "", gameName: "" }
      );
    }
    return out;
  }

  async function deleteStateSlot(slotNum) {
    await idbDelete("states", `slot_${slotNum}`).catch(() => {});
  }

  // Private Remote Backup URL (user's own personal server / R2 / S3)
  function getRemoteConfig() {
    try {
      const raw = localStorage.getItem(REMOTE_CFG_KEY);
      if (!raw) return { romUrl: "", biosUrl: "" };
      const parsed = JSON.parse(raw);
      return { romUrl: String(parsed.romUrl || ""), biosUrl: String(parsed.biosUrl || "") };
    } catch (_) {
      return { romUrl: "", biosUrl: "" };
    }
  }

  function setRemoteConfig(romUrl, biosUrl = "") {
    try {
      localStorage.setItem(REMOTE_CFG_KEY, JSON.stringify({ romUrl: String(romUrl || "").trim(), biosUrl: String(biosUrl || "").trim() }));
    } catch (_) {}
  }

  root.PSXStorageVault = {
    MEMCARD_SIZE,
    getStorageEstimate,
    hasOpfsWritable,
    saveDiscFiles,
    saveDiscFileHandles,
    getDiscMeta,
    loadDiscFiles,
    clearDisc,
    saveBios,
    loadBios,
    clearBios,
    saveMemcard,
    loadMemcard,
    clearMemcard,
    saveStateSlot,
    loadStateSlot,
    listStateSlots,
    deleteStateSlot,
    getRemoteConfig,
    setRemoteConfig,
  };
})(typeof window !== "undefined" ? window : globalThis);
