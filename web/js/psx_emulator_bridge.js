(function () {
  "use strict";

  const DB_NAME = "crash3_psx_rom_vault";
  const DB_STORE = "files";

  let activeBlobUrls = [];
  let pendingLaunch = null;
  let lastLaunchArgs = null;
  let els = {};
  let localInfo = null;

  function openVaultDb() {
    return new Promise((resolve, reject) => {
      if (!window.indexedDB) {
        reject(new Error("IndexedDB indisponível"));
        return;
      }
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(DB_STORE)) {
          db.createObjectStore(DB_STORE);
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error("Erro ao abrir IndexedDB"));
    });
  }

  async function vaultPut(key, file) {
    const db = await openVaultDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(DB_STORE, "readwrite");
      tx.objectStore(DB_STORE).put({ name: file.name, size: file.size, blob: file }, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error("Falha ao salvar no IndexedDB"));
    });
  }

  async function vaultGet(key) {
    const db = await openVaultDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(DB_STORE, "readonly");
      const req = tx.objectStore(DB_STORE).get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error || new Error("Falha ao ler do IndexedDB"));
    });
  }

  async function vaultClear() {
    const db = await openVaultDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(DB_STORE, "readwrite");
      tx.objectStore(DB_STORE).clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error("Falha ao limpar IndexedDB"));
    });
  }

  function revokeBlobs() {
    for (const u of activeBlobUrls) {
      try { URL.revokeObjectURL(u); } catch (_) {}
    }
    activeBlobUrls = [];
  }

  function fmtSize(bytes) {
    if (!bytes) return "0 B";
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2).replace(".", ",")} MiB`;
    if (bytes >= 1024) return `${(bytes / 1024).toFixed(1).replace(".", ",")} KiB`;
    return `${bytes} B`;
  }

  function pickBestRomFile(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return null;
    const priority = [".chd", ".zip", ".pbp", ".bin", ".iso", ".cue"];
    for (const ext of priority) {
      const hit = files.find((f) => f.name.toLowerCase().endsWith(ext));
      if (hit) return hit;
    }
    return files[0];
  }

  function launchUrl(romUrl, gameName, biosUrl = "", label = "") {
    if (!els.iframe) return;
    if (window.Crash3WebGLGame && typeof window.Crash3WebGLGame.pause === "function") {
      window.Crash3WebGLGame.pause();
    }
    if (window.PSXMediaEngine && typeof window.PSXMediaEngine.stopBackgroundMidi === "function") {
      window.PSXMediaEngine.stopBackgroundMidi();
    }
    lastLaunchArgs = { romUrl, gameName, biosUrl, label };
    pendingLaunch = { type: "LAUNCH_PSX", romUrl, gameName, biosUrl };
    if (els.setupBox) els.setupBox.style.display = "none";
    if (els.stageWrap) els.stageWrap.style.display = "block";
    if (els.status) els.status.textContent = label || `Executando ${gameName} via pcsx_rearmed WASM`;
    if (els.resetBtn) els.resetBtn.disabled = false;
    if (els.stopBtn) els.stopBtn.disabled = false;
    if (els.fsBtn) els.fsBtn.disabled = false;

    els.iframe.src = `web/emulator.html?v=${Date.now()}`;
  }

  function shutdown() {
    revokeBlobs();
    pendingLaunch = null;
    if (els.iframe) els.iframe.src = "about:blank";
    if (els.stageWrap) els.stageWrap.style.display = "none";
    if (els.setupBox) els.setupBox.style.display = "grid";
    if (els.resetBtn) els.resetBtn.disabled = true;
    if (els.stopBtn) els.stopBtn.disabled = true;
    if (els.fsBtn) els.fsBtn.disabled = true;
    if (els.status) els.status.textContent = "Emulador PS1 encerrado. Selecione uma ROM local ou use a detecção localhost.";
  }

  async function refreshVaultBanner() {
    if (!els.vaultBanner) return;
    try {
      const savedRom = await vaultGet("rom");
      const savedBios = await vaultGet("bios");
      if (savedRom && savedRom.blob) {
        els.vaultBanner.style.display = "flex";
        if (els.vaultText) {
          els.vaultText.textContent = `${savedRom.name} (${fmtSize(savedRom.size)})${savedBios ? ` + BIOS ${savedBios.name}` : ""}`;
        }
      } else {
        els.vaultBanner.style.display = "none";
      }
    } catch (_) {
      els.vaultBanner.style.display = "none";
    }
  }

  async function probeLocalhostRom() {
    if (!els.localBanner) return;
    const isLocal = location.hostname === "127.0.0.1" || location.hostname === "localhost";
    if (!isLocal) {
      els.localBanner.style.display = "none";
      return;
    }
    try {
      const resp = await fetch("/local-rom/status", { cache: "no-store" });
      if (!resp.ok) return;
      const info = await resp.json();
      if (info && info.available && info.primary_rom) {
        localInfo = info;
        els.localBanner.style.display = "flex";
        if (els.localText) {
          const r = info.primary_rom;
          const b = info.bios ? ` + BIOS ${info.bios.name}` : " (HLE BIOS integrada)";
          els.localText.textContent = `${r.name} · ${fmtSize(r.size)}${b}`;
        }
      }
    } catch (_) {
      els.localBanner.style.display = "none";
    }
  }

  async function launchFromLocalFiles(romFile, biosFile) {
    revokeBlobs();
    const romUrl = URL.createObjectURL(romFile);
    activeBlobUrls.push(romUrl);
    let biosUrl = "";
    if (biosFile) {
      biosUrl = URL.createObjectURL(biosFile);
      activeBlobUrls.push(biosUrl);
    } else {
      try {
        const cachedBios = await vaultGet("bios");
        if (cachedBios && cachedBios.blob) {
          biosUrl = URL.createObjectURL(cachedBios.blob);
          activeBlobUrls.push(biosUrl);
        }
      } catch (_) {}
    }

    if (els.saveVaultCheck && els.saveVaultCheck.checked) {
      try {
        if (els.status) els.status.textContent = "Salvando ROM no cofre local do navegador (IndexedDB)...";
        await vaultPut("rom", romFile);
        if (biosFile) await vaultPut("bios", biosFile);
        refreshVaultBanner();
      } catch (_) {}
    }
    launchUrl(romUrl, romFile.name, biosUrl, `Rodando ROM local: ${romFile.name} (${fmtSize(romFile.size)})`);
  }

  function mount(elements) {
    els = elements || {};
    window.addEventListener("message", (ev) => {
      if (ev.origin !== window.location.origin) return;
      if (ev.data && ev.data.type === "EMU_FRAME_READY" && pendingLaunch && els.iframe && els.iframe.contentWindow) {
        els.iframe.contentWindow.postMessage(pendingLaunch, window.location.origin);
      }
    });

    if (els.iframe) {
      els.iframe.addEventListener("load", () => {
        if (pendingLaunch && els.iframe.contentWindow && !els.iframe.src.startsWith("about:blank")) {
          setTimeout(() => {
            if (pendingLaunch && els.iframe.contentWindow) {
              els.iframe.contentWindow.postMessage(pendingLaunch, window.location.origin);
            }
          }, 120);
        }
      });
    }

    if (els.localBtn) {
      els.localBtn.addEventListener("click", () => {
        if (!localInfo || !localInfo.primary_rom) return;
        const r = localInfo.primary_rom;
        const bUrl = localInfo.bios ? localInfo.bios.url : "";
        launchUrl(r.url, r.name, bUrl, `Servidor Local: ${r.name} (${fmtSize(r.size)})`);
      });
    }

    let selectedBiosFile = null;
    if (els.biosInput) {
      els.biosInput.addEventListener("change", async (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f) return;
        selectedBiosFile = f;
        if (els.biosLabel) els.biosLabel.textContent = `BIOS pronta: ${f.name}`;
        try { await vaultPut("bios", f); refreshVaultBanner(); } catch (_) {}
      });
    }

    if (els.romInput) {
      els.romInput.addEventListener("change", (e) => {
        const rom = pickBestRomFile(e.target.files);
        if (rom) launchFromLocalFiles(rom, selectedBiosFile);
      });
    }

    if (els.dropzone) {
      els.dropzone.addEventListener("dragover", (e) => {
        e.preventDefault();
        els.dropzone.classList.add("drag-over");
      });
      els.dropzone.addEventListener("dragleave", () => {
        els.dropzone.classList.remove("drag-over");
      });
      els.dropzone.addEventListener("drop", (e) => {
        e.preventDefault();
        els.dropzone.classList.remove("drag-over");
        const rom = pickBestRomFile(e.dataTransfer?.files);
        if (rom) launchFromLocalFiles(rom, selectedBiosFile);
      });
    }

    if (els.vaultPlayBtn) {
      els.vaultPlayBtn.addEventListener("click", async () => {
        const savedRom = await vaultGet("rom");
        const savedBios = await vaultGet("bios");
        if (!savedRom || !savedRom.blob) return;
        revokeBlobs();
        const rUrl = URL.createObjectURL(savedRom.blob);
        activeBlobUrls.push(rUrl);
        let bUrl = "";
        if (savedBios && savedBios.blob) {
          bUrl = URL.createObjectURL(savedBios.blob);
          activeBlobUrls.push(bUrl);
        }
        launchUrl(rUrl, savedRom.name, bUrl, `Cofre IndexedDB: ${savedRom.name} (${fmtSize(savedRom.size)})`);
      });
    }

    if (els.vaultClearBtn) {
      els.vaultClearBtn.addEventListener("click", async () => {
        await vaultClear();
        refreshVaultBanner();
      });
    }

    if (els.resetBtn) {
      els.resetBtn.addEventListener("click", () => {
        if (lastLaunchArgs) {
          launchUrl(lastLaunchArgs.romUrl, lastLaunchArgs.gameName, lastLaunchArgs.biosUrl, lastLaunchArgs.label);
        }
      });
    }
    if (els.stopBtn) els.stopBtn.addEventListener("click", shutdown);
    if (els.fsBtn) {
      els.fsBtn.addEventListener("click", () => {
        const target = els.stageWrap || els.iframe;
        if (target && target.requestFullscreen) target.requestFullscreen().catch(() => {});
      });
    }

    probeLocalhostRom();
    refreshVaultBanner();
  }

  window.PSXEmulatorBridge = {
    mount,
    shutdown,
    launchUrl,
    getStatus: () => ({
      localAvailable: Boolean(localInfo && localInfo.available),
      primaryRom: localInfo?.primary_rom?.name || null,
      active: Boolean(pendingLaunch),
    }),
  };
})();
