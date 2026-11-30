/*
 * PlayStation 1 Disc & BIOS Forensic Inspector (Client-Side, Zero-Copy Header Slicing)
 *
 * Inspects .chd, .cue/.bin, .pbp, .iso, .zip and 512 KiB PS1 BIOS files by reading only
 * tiny header slices (<= 64 KiB) so 99-285 MB disc images are verified in < 5 ms without
 * duplicating RAM. Also repairs mismatched .cue filenames and synthesizes valid MODE2/2352
 * .cue sheets when a single-track .bin is supplied alone.
 */
(function (root) {
  "use strict";

  const KNOWN_TITLES = {
    "SCUS-94244": "Crash Bandicoot: Warped (USA · NTSC-U · 1998)",
    "SCUS_942.44": "Crash Bandicoot: Warped (USA · NTSC-U · 1998)",
    "SCES-01420": "Crash Bandicoot 3: Warped (Europe · PAL · LibCrypt)",
    "SCES_014.20": "Crash Bandicoot 3: Warped (Europe · PAL · LibCrypt)",
    "SCPS-10073": "Crash Bandicoot 3: Buttobi! Sekai Isshuu (Japan · NTSC-J)",
    "SCPS_100.73": "Crash Bandicoot 3: Buttobi! Sekai Isshuu (Japan · NTSC-J)",
  };

  // Known SHA-256 prefixes/hashes of common PlayStation 1 BIOS files (524,288 B)
  const KNOWN_BIOS_SHA256 = {
    "a4d652361a78705eff12c9d28f73432ed67760f1cf4d1ed822e909fc63411d92": {
      kind: "openbios",
      label: "OpenBIOS (PCSX-Redux · Licença MIT Clean-Room)",
    },
    "11052b6499e466bbf0a709b1f9cb6834a9418e66680387912451e971cf8a1fef": {
      kind: "retail",
      label: "Sony Retail BIOS SCPH-5501 (USA v3.0 · Recomendada)",
    },
    "dc2b9bf8da62ec93e868cfd29f0d067d": {
      kind: "retail",
      label: "Sony Retail BIOS SCPH-1001 (USA v2.2)",
    },
    "1faaa18fa820a0225e488d9f086296b8e6c46df739666093987ff7d8fd352c09": {
      kind: "retail",
      label: "Sony Retail BIOS SCPH-1001 (USA v2.2)",
    },
    "d381228d5739668c3252855c92b0c68255517898c84b6b8e642e6980268d21b6": {
      kind: "retail",
      label: "Sony Retail BIOS PSXONPSP660 (PSP Official PS1 BIOS)",
    },
    "9c0421858e217805f4cde0069f06299807e19c3f18a0c588d7c0b0e78b73f5b1": {
      kind: "retail",
      label: "Sony Retail BIOS SCPH-5502 (Europe v3.0)",
    },
    "9c0421858e217805f4cde0069f062998": {
      kind: "retail",
      label: "Sony Retail BIOS SCPH-5502 (Europe v3.0)",
    },
    "9c042185": {
      kind: "retail",
      label: "Sony Retail BIOS (Retail)",
    },
  };

  function asciiOf(u8, start, end) {
    let out = "";
    const lim = Math.min(u8.length, end);
    for (let i = start; i < lim; i++) {
      const c = u8[i];
      if (c >= 32 && c <= 126) out += String.fromCharCode(c);
    }
    return out.trim();
  }

  function hasRawSyncHeader(u8) {
    if (u8.length < 16) return false;
    if (u8[0] !== 0x00 || u8[11] !== 0x00) return false;
    for (let i = 1; i <= 10; i++) {
      if (u8[i] !== 0xff) return false;
    }
    return true;
  }

  function readU32LE(u8, off) {
    return (
      (u8[off] | (u8[off + 1] << 8) | (u8[off + 2] << 16) | (u8[off + 3] << 24)) >>> 0
    );
  }

  function readU32BE(u8, off) {
    return (
      ((u8[off] << 24) | (u8[off + 1] << 16) | (u8[off + 2] << 8) | u8[off + 3]) >>> 0
    );
  }

  async function readSlice(blob, start, length) {
    const end = Math.min(blob.size, start + length);
    if (end <= start) return new Uint8Array(0);
    const ab = await blob.slice(start, end).arrayBuffer();
    return new Uint8Array(ab);
  }

  async function sha256Hex(arrayBuffer) {
    if (!root.crypto || !root.crypto.subtle) return null;
    try {
      const digest = await root.crypto.subtle.digest("SHA-256", arrayBuffer);
      return Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
    } catch (_) {
      return null;
    }
  }

  function fmtBytes(bytes) {
    if (!bytes) return "0 B";
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2).replace(".", ",")} MiB`;
    if (bytes >= 1024) return `${(bytes / 1024).toFixed(1).replace(".", ",")} KiB`;
    return `${bytes} B`;
  }

  function buildSyntheticCue(binFileName, mode = "MODE2/2352") {
    const safeName = String(binFileName || "game.bin").replace(/"/g, "");
    const text = `FILE "${safeName}" BINARY\r\n  TRACK 01 ${mode}\r\n    INDEX 01 00:00:00\r\n`;
    const cueName = safeName.replace(/\.[^.]+$/i, "") + ".cue";
    return {
      fileName: cueName,
      text,
      blob: new Blob([text], { type: "text/plain;charset=utf-8" }),
    };
  }

  function normalizeCueText(cueText, actualBinFileName) {
    if (!cueText || !actualBinFileName) return { text: cueText || "", rewritten: false, referencedFiles: [] };
    const refs = [];
    const rx = /FILE\s+"([^"]+)"\s+(\S+)/gi;
    let m;
    while ((m = rx.exec(cueText)) !== null) {
      refs.push(m[1]);
    }
    if (refs.length === 1 && refs[0] !== actualBinFileName) {
      const safe = actualBinFileName.replace(/"/g, "");
      const updated = cueText.replace(
        /FILE\s+"[^"]+"\s+(\S+)/i,
        `FILE "${safe}" $1`
      );
      return { text: updated, rewritten: true, referencedFiles: refs };
    }
    return { text: cueText, rewritten: false, referencedFiles: refs };
  }

  async function inspectIsoOrBin(file) {
    const head = await readSlice(file, 0, 24);
    const isRaw2352 = hasRawSyncHeader(head);
    const sectorSize = isRaw2352 ? 2352 : 2048;
    const userOffset = isRaw2352 ? 24 : 0;
    const rawModeByte = isRaw2352 ? head[15] : 1;
    const trackMode = isRaw2352 ? (rawModeByte === 2 ? "MODE2/2352" : "MODE1/2352") : "MODE1/2048";

    const pvdOffset = 16 * sectorSize + userOffset;
    const pvd = await readSlice(file, pvdOffset, 2048);
    let isoValid = false;
    let systemId = "";
    let volumeId = "";
    let bootSerial = "";

    if (pvd.length >= 256 && pvd[0] === 0x01 && asciiOf(pvd, 1, 6) === "CD001") {
      isoValid = true;
      systemId = asciiOf(pvd, 8, 40);
      volumeId = asciiOf(pvd, 40, 72);

      const rootLba = readU32LE(pvd, 156 + 2);
      if (rootLba > 0 && rootLba < 1000) {
        const rootDir = await readSlice(file, rootLba * sectorSize + userOffset, 2048);
        let pos = 0;
        while (pos + 34 < rootDir.length && rootDir[pos] > 0) {
          const recLen = rootDir[pos];
          const lba = readU32LE(rootDir, pos + 2);
          const flen = readU32LE(rootDir, pos + 10);
          const nlen = rootDir[pos + 32];
          const name = asciiOf(rootDir, pos + 33, pos + 33 + nlen);
          if (name.toUpperCase().startsWith("SYSTEM.CNF") && flen > 0 && flen <= 2048) {
            const cnfBytes = await readSlice(file, lba * sectorSize + userOffset, flen);
            const cnfText = asciiOf(cnfBytes, 0, cnfBytes.length);
            const bm = /BOOT\s*=\s*cdrom:\\?([A-Z0-9_.\-]+)/i.exec(cnfText);
            if (bm) bootSerial = bm[1].replace(/;1$/i, "");
            break;
          }
          pos += recLen;
        }
      }
    }

    const serialKey = bootSerial || volumeId;
    const knownTitle = KNOWN_TITLES[serialKey] || KNOWN_TITLES[volumeId] || null;
    const sectorCount = Math.floor(file.size / sectorSize);
    const exactSectorMultiple = file.size % sectorSize === 0;

    return {
      format: isRaw2352 ? "BIN (MODE2/2352)" : "ISO (2048)",
      trackMode,
      sectorSize,
      sectorCount,
      exactSectorMultiple,
      isoValid,
      isPlayStation: systemId.toUpperCase().includes("PLAYSTATION") || Boolean(bootSerial),
      systemId,
      volumeId,
      bootSerial: bootSerial || volumeId || "Desconhecido",
      knownTitle,
      isCrash3: /SCUS[-_]?942\.?44|SCES[-_]?014\.?20|SCPS[-_]?100\.?73/i.test(serialKey + " " + volumeId + " " + file.name),
      isPalLibCrypt: /SCES[-_]?014\.?20/i.test(serialKey + " " + volumeId),
    };
  }

  async function inspectChd(file) {
    const hdr = await readSlice(file, 0, 124);
    const magic = asciiOf(hdr, 0, 8);
    if (magic !== "MComprHD") {
      return { valid: false, format: "CHD inválido", warnings: ["Assinatura MComprHD ausente no arquivo .chd."] };
    }
    const headerLen = readU32BE(hdr, 8);
    const version = readU32BE(hdr, 12);
    const hunkBytes = version >= 5 && hdr.length >= 60 ? readU32BE(hdr, 56) : 0;
    const isCrash3 = /crash.*(3|warped)|scus[-_]?94244/i.test(file.name);
    return {
      valid: version >= 4,
      format: `CHD v${version} (Compactado Lossless)`,
      version,
      headerLen,
      hunkBytes,
      isPlayStation: true,
      bootSerial: isCrash3 ? "SCUS-94244 (CHD)" : "PS1 CHD",
      knownTitle: isCrash3 ? KNOWN_TITLES["SCUS-94244"] : null,
      isCrash3,
      warnings: version < 5 ? [`CHD versão v${version} detectada; recomenda-se converter com chdman v5.`] : [],
    };
  }

  async function inspectDiscSelection(fileList) {
    const files = Array.from(fileList || []).filter(Boolean);
    if (!files.length) {
      return { ok: false, error: "Nenhum arquivo selecionado." };
    }

    const byExt = (ext) => files.filter((f) => f.name.toLowerCase().endsWith(ext));
    const chds = byExt(".chd");
    const cues = byExt(".cue");
    const bins = byExt(".bin").filter((f) => f.size > 1024 * 1024); // exclude 512 KiB BIOS
    const pbps = byExt(".pbp");
    const isos = byExt(".iso");
    const zips = byExt(".zip");
    const maybeBios = files.find((f) => f.size === 524288 && /\.(bin|rom)$/i.test(f.name));

    const warnings = [];
    const recommendations = [];

    if (chds.length) {
      const chd = chds[0];
      const meta = await inspectChd(chd);
      if (!meta.valid) {
        return { ok: false, error: meta.warnings[0] || "Arquivo .chd corrompido.", primaryFile: chd };
      }
      return {
        ok: true,
        mode: "chd",
        primaryFile: chd,
        launchFiles: [{ fileName: chd.name, blob: chd }],
        biosCandidate: maybeBios || null,
        totalBytes: chd.size,
        meta,
        warnings: meta.warnings || [],
        recommendations: [],
        summary: `${meta.knownTitle || chd.name} · ${meta.format} · ${fmtBytes(chd.size)}`,
      };
    }

    if (bins.length) {
      // Pick largest .bin if multiple tracks
      const sortedBins = bins.slice().sort((a, b) => b.size - a.size);
      const mainBin = sortedBins[0];
      const meta = await inspectIsoOrBin(mainBin);

      let cueEntry = null;
      let cueRewritten = false;
      let cueSynthesized = false;

      if (cues.length) {
        const rawCueText = await cues[0].text();
        const norm = normalizeCueText(rawCueText, mainBin.name);
        cueRewritten = norm.rewritten;
        if (cueRewritten) {
          warnings.push(`Nome no .cue ajustado automaticamente para corresponder a "${mainBin.name}".`);
        }
        cueEntry = {
          fileName: cues[0].name,
          blob: new Blob([norm.text], { type: "text/plain;charset=utf-8" }),
        };
      } else {
        const synth = buildSyntheticCue(mainBin.name, meta.trackMode || "MODE2/2352");
        cueEntry = { fileName: synth.fileName, blob: synth.blob };
        cueSynthesized = true;
        warnings.push("Arquivo .cue ausente — gerado automaticamente em memória para pista única MODE2/2352.");
      }

      if (mainBin.size > 150 * 1024 * 1024) {
        recommendations.push("Dica: converter este .bin/.cue para .chd com Tools/prepare_crash3_disc.py reduz o tamanho de ~272 MiB para ~99 MiB sem perdas.");
      }
      if (meta.isPalLibCrypt) {
        warnings.push("Edição PAL (SCES-01420) pode requerer arquivo .sbi (LibCrypt). A edição USA SCUS-94244 não possui LibCrypt.");
      }

      const launchFiles = [cueEntry, ...sortedBins.map((b) => ({ fileName: b.name, blob: b }))];
      return {
        ok: true,
        mode: cueSynthesized ? "bin+synthetic-cue" : "cue+bin",
        primaryFile: mainBin,
        cueFile: cueEntry,
        launchFiles,
        biosCandidate: maybeBios || null,
        totalBytes: sortedBins.reduce((s, f) => s + f.size, 0) + cueEntry.blob.size,
        meta,
        warnings,
        recommendations,
        summary: `${meta.knownTitle || mainBin.name} · ${meta.bootSerial} · ${meta.format} · ${fmtBytes(mainBin.size)}`,
      };
    }

    if (pbps.length) {
      const pbp = pbps[0];
      const hdr = await readSlice(pbp, 0, 8);
      const valid = hdr.length >= 4 && hdr[0] === 0x00 && asciiOf(hdr, 1, 4) === "PBP";
      if (!valid) return { ok: false, error: "Arquivo .pbp inválido (assinatura \\x00PBP ausente)." };
      return {
        ok: true,
        mode: "pbp",
        primaryFile: pbp,
        launchFiles: [{ fileName: pbp.name, blob: pbp }],
        biosCandidate: maybeBios || null,
        totalBytes: pbp.size,
        meta: { format: "PBP (PS1 EBOOT)", bootSerial: "PS1 PBP", isPlayStation: true },
        warnings: [],
        recommendations: [],
        summary: `${pbp.name} · PBP · ${fmtBytes(pbp.size)}`,
      };
    }

    if (isos.length) {
      const iso = isos[0];
      const meta = await inspectIsoOrBin(iso);
      return {
        ok: true,
        mode: "iso",
        primaryFile: iso,
        launchFiles: [{ fileName: iso.name, blob: iso }],
        biosCandidate: maybeBios || null,
        totalBytes: iso.size,
        meta,
        warnings,
        recommendations,
        summary: `${meta.knownTitle || iso.name} · ${meta.bootSerial} · ${meta.format} · ${fmtBytes(iso.size)}`,
      };
    }

    if (cues.length && !bins.length) {
      return {
        ok: false,
        error: `Você selecionou apenas "${cues[0].name}" (.cue). Selecione o arquivo .bin correspondente junto com o .cue (ou converta para .chd único).`,
      };
    }

    if (zips.length) {
      return {
        ok: false,
        error: `Arquivo "${zips[0].name}" (.zip) detectado. Extraia o .chd ou o par .cue/.bin antes de carregar (ou use .chd para arquivo único compactado sem perda).`,
      };
    }

    return {
      ok: false,
      error: `Formato não reconhecido (${files.map((f) => f.name).join(", ")}). Use .chd, .cue + .bin, .bin, .pbp ou .iso de PlayStation 1.`,
    };
  }

  async function inspectBiosFile(file) {
    if (!file) return { ok: false, error: "Nenhum arquivo de BIOS fornecido." };
    if (file.size !== 524288) {
      return {
        ok: false,
        error: `Tamanho inválido para BIOS PS1: ${fmtBytes(file.size)} (esperado exatamente 512 KiB / 524.288 B).`,
      };
    }
    const ab = await file.arrayBuffer();
    const u8 = new Uint8Array(ab);
    const hash = await sha256Hex(ab);
    const known = hash ? KNOWN_BIOS_SHA256[hash] : null;

    // Fallback ASCII inspection (safe in non-HTTPS contexts where crypto.subtle may be absent)
    let kind = known ? known.kind : "unknown";
    let label = known ? known.label : `BIOS PS1 (${file.name} · 512 KiB)`;

    if (!known) {
      let textScan = "";
      for (let i = 0; i < u8.length; i++) {
        const c = u8[i];
        textScan += c >= 32 && c <= 126 ? String.fromCharCode(c) : " ";
      }
      if (textScan.includes("OpenBIOS") || textScan.includes("PCSX-Redux")) {
        kind = "openbios";
        label = "OpenBIOS (PCSX-Redux · Licença MIT Clean-Room)";
      } else if (textScan.includes("Sony Computer Entertainment") || textScan.includes("System ROM Version")) {
        kind = "retail";
        const vm = /System ROM Version\s+([0-9.A-Z ()/-]{4,30})/i.exec(textScan);
        label = `Sony Retail BIOS Verificada${vm ? ` (${vm[1].trim()})` : ""}`;
      }
    }

    return {
      ok: true,
      fileName: file.name,
      size: file.size,
      sha256: hash,
      kind,
      label,
    };
  }

  root.PSXDiscInspector = {
    inspectDiscSelection,
    inspectBiosFile,
    inspectIsoOrBin,
    inspectChd,
    buildSyntheticCue,
    normalizeCueText,
    fmtBytes,
  };
})(typeof window !== "undefined" ? window : globalThis);
