/*
 * Real PlayStation 1 WebAssembly Console Engine for Crash Bandicoot 3: Warped (SCUS-94244)
 *
 * Powered by Nostalgist.js + Libretro PCSX-ReARMed (Emscripten WebAssembly):
 *   - Runs the REAL 1998 MIPS R3000A executable (SCUS_942.44) & 42 .NSF containers
 *   - Offline-first runtime (web/assets/psx_runtime/) with automatic jsDelivr CDN fallback
 *   - Legal 3-tier BIOS resolution:
 *       1) User Retail BIOS (512 KiB scph5501/1001/psxonpsp660 — local or vaulted)
 *       2) Bundled MIT clean-room OpenBIOS (PCSX-Redux, web/assets/bios/openbios.bin)
 *       3) Explicit HLE BIOS fallback if selected by user
 *   - Full multi-format support: .chd (recommended ~99 MiB), .cue+.bin pair,
 *     single .bin (auto-synthesized MODE2/2352 .cue), .pbp, .iso
 *   - Persistent PlayStation 1 Memory Card Slot 1 (131,072 B / .mcr & .srm export/import)
 *   - 4 Persistent Save State slots with thumbnails + .state export/import
 *   - Keyboard (Arrow + WASD/Z/X/C/A/Q/E/Enter/Shift/Space), Gamepad API (DualShock),
 *     and custom responsive Multi-Touch DualShock overlay (zero broken EmulatorJS schemas)
 */
(function (root) {
  "use strict";

  const CDN_NOSTALGIST = "https://cdn.jsdelivr.net/npm/nostalgist@0.17.1/dist/nostalgist.umd.js";
  const CDN_CORE_BASE = "https://cdn.jsdelivr.net/gh/arianrhodsandlot/retroarch-emscripten-build@v1.22.0/retroarch";
  const LOCAL_RUNTIME_BASE = "web/assets/psx_runtime";
  const BUNDLED_OPENBIOS_URL = "web/assets/bios/openbios.bin";

  const KEY_PRESETS = {
    arrows: {
      label: "Setas + Z/X/C/A (Clássico)",
      cfg: {
        input_player1_up: "up",
        input_player1_down: "down",
        input_player1_left: "left",
        input_player1_right: "right",
        input_player1_b: "z",      // PS1 Cross (Pular / Confirmar)
        input_player1_y: "x",      // PS1 Square (Giro Tornado)
        input_player1_a: "c",      // PS1 Circle (Agachar / Deslizar)
        input_player1_x: "a",      // PS1 Triangle (HUD)
        input_player1_l: "q",
        input_player1_r: "e",
        input_player1_l2: "num1",
        input_player1_r2: "num3",
        input_player1_start: "enter",
        input_player1_select: "rshift",
      },
    },
    wasd: {
      label: "WASD + J/K/L/I (Ergonômico)",
      cfg: {
        input_player1_up: "w",
        input_player1_down: "s",
        input_player1_left: "a",
        input_player1_right: "d",
        input_player1_b: "j",      // PS1 Cross
        input_player1_y: "k",      // PS1 Square
        input_player1_a: "l",      // PS1 Circle
        input_player1_x: "i",      // PS1 Triangle
        input_player1_l: "u",
        input_player1_r: "o",
        input_player1_l2: "num7",
        input_player1_r2: "num9",
        input_player1_start: "enter",
        input_player1_select: "rshift",
      },
    },
  };

  let els = {};
  let localInfo = null;
  let nostalInstance = null;
  let activeCanvas = null;
  let activeRomEntries = null;
  let activeGameName = "Crash Bandicoot - Warped (USA)";
  let activeDiscSummary = "";
  let activeBiosLabel = "OpenBIOS (MIT)";
  let runtimeMode = "cdn"; // "local-offline" | "cdn"
  let isPaused = false;
  let isMuted = false;
  let isBooting = false;
  let sramTimer = null;
  let fpsRaf = null;
  let fpsCounter = { frames: 0, lastTs: 0, value: 0 };
  let keyPreset = "arrows";
  let padType = "standard"; // "standard" | "dualshock"
  let videoFilter = "sharp"; // "sharp" | "smooth" | "crt"
  let aspectMode = "4:3"; // "4:3" | "16:9"
  let biosPreference = "auto"; // "auto" | "openbios" | "hle"
  let touchMode = "auto"; // "auto" | "on" | "off"
  let isTouchDevice = false;
  let isFullscreenActive = false;
  let isPseudoFullscreen = false;
  let isCssLandscape = false;
  let isScreenLocked = false;
  let lockHistoryPushed = false;
  let wakeLockSentinel = null;
  let uiIdleTimer = null;
  let lockToastTimer = null;
  let cachedScriptPromise = null;
  let lastMemcardBytes = null;
  let pendingUserBios = null; // { fileName, blob, kind, label }

  const Vault = () => root.PSXStorageVault;
  const Inspector = () => root.PSXDiscInspector;

  function fmtSize(bytes) {
    if (Inspector()) return Inspector().fmtBytes(bytes);
    return `${(bytes / 1048576).toFixed(2)} MiB`;
  }

  function setStatus(msg, level = "info") {
    if (!els.status) return;
    els.status.textContent = msg;
    els.status.dataset.level = level;
  }

  function setProgress(pct, detail = "") {
    if (!els.progressWrap || !els.progressFill || !els.progressText) return;
    if (pct === null || pct < 0) {
      els.progressWrap.style.display = "none";
      return;
    }
    els.progressWrap.style.display = "block";
    els.progressFill.style.width = `${Math.max(0, Math.min(100, pct)).toFixed(1)}%`;
    els.progressText.textContent = detail || `${Math.round(pct)}%`;
  }

  function setDiag(htmlOrLines) {
    if (!els.diagBox) return;
    if (!htmlOrLines) {
      els.diagBox.style.display = "none";
      return;
    }
    els.diagBox.style.display = "block";
    els.diagBox.innerHTML = htmlOrLines;
  }

  function escapeHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function updateToolbarState(running) {
    const toggle = (el, disabled) => { if (el) el.disabled = disabled; };
    const locked = isScreenLocked;
    toggle(els.pauseBtn, !running || locked);
    toggle(els.resetBtn, !running || locked);
    toggle(els.stopBtn, !running || locked);
    toggle(els.fsBtn, !running || locked);
    toggle(els.muteBtn, !running || locked);
    toggle(els.mcExportBtn, false); // always available if memcard exists or running
    if (els.pauseBtn) els.pauseBtn.textContent = isPaused ? "Retomar" : "Pausar";
    if (els.muteBtn) els.muteBtn.textContent = isMuted ? "Som: Mudo" : "Som: Ativo";
    if (els.stateSlotsWrap) {
      els.stateSlotsWrap.querySelectorAll("[data-state-save]").forEach((b) => { b.disabled = !running; });
      els.stateSlotsWrap.querySelectorAll("[data-state-load]").forEach((b) => {
        b.disabled = !running || b.dataset.hasState !== "1";
      });
    }
  }

  function updateTelemetryHud() {
    if (!els.telemetryBar) return;
    const running = Boolean(nostalInstance);
    const items = [
      `Core: <b>pcsx_rearmed WASM</b>`,
      `Runtime: <b>${runtimeMode === "local-offline" ? "Local 100% Offline" : "CDN jsDelivr"}</b>`,
      `BIOS: <b>${escapeHtml(activeBiosLabel)}</b>`,
      `Controle: <b>${padType === "dualshock" ? "DualShock Analógico" : "PS1 Digital"}</b>`,
      running ? `FPS: <b>${fpsCounter.value || "--"}</b>` : `Estado: <b>Aguardando Disco</b>`,
    ];
    els.telemetryBar.innerHTML = items.map((x) => `<span class="hud-pill">${x}</span>`).join("");
  }

  function startFpsLoop() {
    stopFpsLoop();
    fpsCounter = { frames: 0, lastTs: performance.now(), value: 0 };
    const tick = (now) => {
      fpsCounter.frames++;
      if (now - fpsCounter.lastTs >= 1000) {
        fpsCounter.value = Math.round((fpsCounter.frames * 1000) / (now - fpsCounter.lastTs));
        fpsCounter.frames = 0;
        fpsCounter.lastTs = now;
        updateTelemetryHud();
      }
      if (nostalInstance) fpsRaf = requestAnimationFrame(tick);
    };
    fpsRaf = requestAnimationFrame(tick);
  }

  function stopFpsLoop() {
    if (fpsRaf) cancelAnimationFrame(fpsRaf);
    fpsRaf = null;
  }

  function detectTouchDevice() {
    const coarse = typeof root.matchMedia === "function" && root.matchMedia("(pointer: coarse)").matches;
    const noHover = typeof root.matchMedia === "function" && root.matchMedia("(hover: none)").matches;
    const mobileUa = /Android|iPhone|iPad|iPod|Mobile|Tablet|Silk|Kindle/i.test((root.navigator && root.navigator.userAgent) || "");
    const touchPoints = (root.navigator && root.navigator.maxTouchPoints) || 0;
    return Boolean((coarse && noHover) || (coarse && touchPoints > 0) || (mobileUa && touchPoints > 0));
  }

  function isNativeFullscreenElement(el) {
    const fsEl = document.fullscreenElement || document.webkitFullscreenElement || null;
    return Boolean(fsEl && (!el || fsEl === el));
  }

  function showLockToast(message, durationMs = 2300) {
    if (!els.lockToast) return;
    els.lockToast.textContent = message;
    els.lockToast.classList.add("visible");
    if (lockToastTimer) clearTimeout(lockToastTimer);
    lockToastTimer = setTimeout(() => {
      if (els.lockToast) els.lockToast.classList.remove("visible");
    }, durationMs);
  }

  function bumpUiActivity() {
    if (!els.stageWrap) return;
    els.stageWrap.classList.remove("is-ui-idle");
    if (uiIdleTimer) clearTimeout(uiIdleTimer);
    if (isFullscreenActive || isScreenLocked) {
      uiIdleTimer = setTimeout(() => {
        if (els.stageWrap && (isFullscreenActive || isScreenLocked)) {
          els.stageWrap.classList.add("is-ui-idle");
        }
      }, 2800);
    }
  }

  function syncMobileLandscapeOrientation() {
    const wantsMobileLandscape = isFullscreenActive && (isTouchDevice || touchMode === "on");
    if (!wantsMobileLandscape) {
      isCssLandscape = false;
      return;
    }
    const isPortraitViewport = root.innerHeight > root.innerWidth;
    isCssLandscape = isPortraitViewport;
  }

  function syncViewportControls() {
    isTouchDevice = detectTouchDevice();
    syncMobileLandscapeOrientation();
    const isMobileLandscape = isTouchDevice && root.innerWidth > root.innerHeight;
    const isLandscapeOverlay = isTouchDevice && (isMobileLandscape || isFullscreenActive);

    if (els.stageWrap) {
      els.stageWrap.classList.toggle("is-touch-device", isTouchDevice);
      els.stageWrap.classList.toggle("is-touch-forced", touchMode === "on");
      els.stageWrap.classList.toggle("is-mobile-landscape", isMobileLandscape);
      els.stageWrap.classList.toggle("is-landscape-overlay", isLandscapeOverlay);
      els.stageWrap.classList.toggle("is-fullscreen", isFullscreenActive);
      els.stageWrap.classList.toggle("is-pseudo-fullscreen", isPseudoFullscreen);
      els.stageWrap.classList.toggle("is-css-landscape", isCssLandscape);
      els.stageWrap.classList.toggle("is-screen-locked", isScreenLocked);
      if (!isFullscreenActive && !isScreenLocked) {
        els.stageWrap.classList.remove("is-ui-idle");
      }
    }
    if (document.body) {
      document.body.classList.toggle("psx-immersive", isFullscreenActive);
      document.body.classList.toggle("psx-screen-locked", isScreenLocked);
    }
    if (els.stageFsBtn) {
      els.stageFsBtn.setAttribute("aria-pressed", isFullscreenActive ? "true" : "false");
      els.stageFsBtn.setAttribute("aria-label", isFullscreenActive ? "Sair da Tela Cheia" : "Tela Cheia");
      els.stageFsBtn.title = isFullscreenActive ? "Sair da Tela Cheia (Esc / F)" : "Tela Cheia (F)";
    }
    if (els.fsBtnLabel) {
      els.fsBtnLabel.textContent = isFullscreenActive ? "Sair Tela Cheia" : "Tela Cheia";
    }
    if (els.screenLockBtn) {
      els.screenLockBtn.setAttribute("aria-pressed", isScreenLocked ? "true" : "false");
      els.screenLockBtn.setAttribute(
        "aria-label",
        isScreenLocked
          ? "Destravar tela (permitir sair da tela cheia)"
          : "Travar tela (impede sair por toque acidental)"
      );
      els.screenLockBtn.title = isScreenLocked
        ? "Toque para destravar a tela"
        : "Travar tela (impede saída acidental no mobile)";
    }
    if (els.screenLockLabel) {
      els.screenLockLabel.textContent = isScreenLocked ? "Destravar" : "Travar";
    }
    updateToolbarState(Boolean(nostalInstance));
  }

  async function requestWakeLockSafe() {
    try {
      if (root.navigator && root.navigator.wakeLock && typeof root.navigator.wakeLock.request === "function") {
        wakeLockSentinel = await root.navigator.wakeLock.request("screen");
        wakeLockSentinel.addEventListener("release", () => { wakeLockSentinel = null; });
      }
    } catch (_) {}
  }

  function releaseWakeLockSafe() {
    try {
      if (wakeLockSentinel) {
        wakeLockSentinel.release().catch(() => {});
        wakeLockSentinel = null;
      }
    } catch (_) {}
  }

  async function enterFullscreen() {
    const target = els.stageWrap || activeCanvas;
    if (!target) return;
    isTouchDevice = detectTouchDevice();
    let nativeOk = false;

    const reqFn = target.requestFullscreen || target.webkitRequestFullscreen;
    if (typeof reqFn === "function") {
      try {
        const res = reqFn.call(target, { navigationUI: "hide" });
        if (res && typeof res.then === "function") await res;
        nativeOk = isNativeFullscreenElement(target);
      } catch (_) {
        try {
          const res2 = reqFn.call(target);
          if (res2 && typeof res2.then === "function") await res2;
          nativeOk = isNativeFullscreenElement(target);
        } catch (_) {
          nativeOk = false;
        }
      }
    }

    isFullscreenActive = true;
    isPseudoFullscreen = !nativeOk;

    // Mobile / Touch: automatically request horizontal landscape orientation!
    if (isTouchDevice || touchMode === "on") {
      try {
        if (root.screen && root.screen.orientation && typeof root.screen.orientation.lock === "function") {
          await root.screen.orientation.lock("landscape");
        }
      } catch (_) {
        // Handled cleanly by CSS 90deg horizontal rotation fallback (.is-css-landscape)
      }
      await requestWakeLockSafe();
    }

    syncViewportControls();
    bumpUiActivity();
    if (typeof root.requestAnimationFrame === "function") {
      root.requestAnimationFrame(() => {
        try { root.dispatchEvent(new Event("resize")); } catch (_) {}
      });
    }

    if (!isTouchDevice && activeCanvas) {
      try { activeCanvas.focus({ preventScroll: true }); } catch (_) {}
    }
  }

  async function exitFullscreen(force = false) {
    if (isScreenLocked && !force) {
      bumpUiActivity();
      showLockToast("Tela travada — toque no cadeado para destravar");
      return false;
    }

    if (isNativeFullscreenElement()) {
      try {
        const exitFn = document.exitFullscreen || document.webkitExitFullscreen;
        if (typeof exitFn === "function") {
          const res = exitFn.call(document);
          if (res && typeof res.then === "function") await res;
        }
      } catch (_) {}
    }

    isFullscreenActive = false;
    isPseudoFullscreen = false;
    isCssLandscape = false;

    try {
      if (root.screen && root.screen.orientation && typeof root.screen.orientation.unlock === "function") {
        root.screen.orientation.unlock();
      }
    } catch (_) {}

    try {
      if (root.navigator && root.navigator.keyboard && typeof root.navigator.keyboard.unlock === "function") {
        root.navigator.keyboard.unlock();
      }
    } catch (_) {}

    releaseWakeLockSafe();
    syncViewportControls();
    if (typeof root.requestAnimationFrame === "function") {
      root.requestAnimationFrame(() => {
        try { root.dispatchEvent(new Event("resize")); } catch (_) {}
      });
    }
    return true;
  }

  async function toggleFullscreen() {
    if (isFullscreenActive) {
      return exitFullscreen(false);
    }
    await enterFullscreen();
    return true;
  }

  function setScreenLock(locked, silent = false) {
    const next = Boolean(locked);
    if (next === isScreenLocked) return isScreenLocked;
    isScreenLocked = next;

    if (isScreenLocked) {
      if (!lockHistoryPushed) {
        try {
          root.history.pushState({ psxScreenLock: true }, "", root.location.href);
          lockHistoryPushed = true;
        } catch (_) {}
      }
      try {
        if (isFullscreenActive && root.navigator && root.navigator.keyboard && typeof root.navigator.keyboard.lock === "function") {
          root.navigator.keyboard.lock(["Escape"]).catch(() => {});
        }
      } catch (_) {}
      requestWakeLockSafe();
      syncViewportControls();
      bumpUiActivity();
      if (!silent) {
        showLockToast("Tela travada · Toque no cadeado para destravar", 2600);
      }
    } else {
      try {
        if (root.navigator && root.navigator.keyboard && typeof root.navigator.keyboard.unlock === "function") {
          root.navigator.keyboard.unlock();
        }
      } catch (_) {}
      if (lockHistoryPushed) {
        lockHistoryPushed = false;
        try {
          if (root.history.state && root.history.state.psxScreenLock) {
            root.history.back();
          }
        } catch (_) {}
      }
      if (!isFullscreenActive) {
        releaseWakeLockSafe();
      }
      syncViewportControls();
      bumpUiActivity();
      if (!silent) {
        showLockToast("Tela destravada · Agora você pode sair da tela cheia", 2200);
      }
    }
    return isScreenLocked;
  }

  function applyStageVisualSettings() {
    if (!els.stageWrap) return;
    els.stageWrap.classList.toggle("aspect-wide", aspectMode === "16:9");
    els.stageWrap.classList.toggle("filter-smooth", videoFilter === "smooth");
    els.stageWrap.classList.toggle("filter-crt", videoFilter === "crt");
    if (els.touchLayer) {
      els.touchLayer.classList.toggle("force-on", touchMode === "on");
      els.touchLayer.classList.toggle("force-off", touchMode === "off");
    }
    syncViewportControls();
  }

  function loadScriptTag(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.async = true;
      s.onload = () => resolve(src);
      s.onerror = () => reject(new Error(`Falha ao carregar script: ${src}`));
      document.head.appendChild(s);
    });
  }

  function isLocalHostOrLan() {
    const h = (root.location && root.location.hostname) || "";
    return (
      h === "127.0.0.1" ||
      h === "localhost" ||
      /^192\.168\./.test(h) ||
      /^10\./.test(h) ||
      /^172\.(1[6-9]|2\d|3[01])\./.test(h)
    );
  }

  async function ensureNostalgistLoaded() {
    if (root.Nostalgist) return runtimeMode;
    if (cachedScriptPromise) return cachedScriptPromise;

    cachedScriptPromise = (async () => {
      // Probe local offline runtime only when served from localhost / LAN (avoids 404 noise on GitHub Pages)
      if (isLocalHostOrLan()) {
        try {
          const probe = await fetch(`${LOCAL_RUNTIME_BASE}/pcsx_rearmed_libretro.wasm`, { method: "HEAD", cache: "no-store" });
          if (probe.ok) {
            await loadScriptTag(`${LOCAL_RUNTIME_BASE}/nostalgist.umd.js`);
            if (root.Nostalgist) {
              runtimeMode = "local-offline";
              return runtimeMode;
            }
          }
        } catch (_) {}
      }

      // Fallback to pinned jsDelivr CDN (GitHub Pages / remote)
      await loadScriptTag(CDN_NOSTALGIST);
      if (!root.Nostalgist) {
        throw new Error("Nostalgist.js não inicializou corretamente.");
      }
      runtimeMode = "cdn";
      return runtimeMode;
    })();

    try {
      return await cachedScriptPromise;
    } catch (err) {
      cachedScriptPromise = null;
      throw err;
    }
  }

  async function fetchBlobWithProgress(url, label) {
    const resp = await fetch(url);
    if (!resp.ok) {
      throw new Error(`Erro HTTP ${resp.status} ao carregar ${label || url}`);
    }
    const total = Number(resp.headers.get("Content-Length") || 0);
    if (!resp.body || !total) {
      const blob = await resp.blob();
      setProgress(100, `${label}: ${fmtSize(blob.size)}`);
      return blob;
    }
    const reader = resp.body.getReader();
    const chunks = [];
    let received = 0;
    const t0 = performance.now();
    let lastPaint = 0;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      received += value.byteLength;
      const now = performance.now();
      if (now - lastPaint >= 120 || received >= total) {
        lastPaint = now;
        const pct = (received / total) * 100;
        const secs = Math.max(0.05, (now - t0) / 1000);
        const mbps = (received / 1048576) / secs;
        setProgress(pct, `Carregando ${label}: ${fmtSize(received)} / ${fmtSize(total)} (${mbps.toFixed(1)} MiB/s)`);
      }
    }
    return new Blob(chunks, { type: "application/octet-stream" });
  }

  async function resolveBiosForLaunch(explicitBios = null) {
    // User explicitly forced HLE fallback
    if (biosPreference === "hle") {
      activeBiosLabel = "HLE BIOS Embutida (Fallback)";
      return { biosArray: null, coreBiosMode: "hle", label: activeBiosLabel };
    }

    // Tier 1A: Explicit BIOS passed or uploaded in session
    if (explicitBios && explicitBios.blob && biosPreference === "auto") {
      activeBiosLabel = explicitBios.label || `BIOS ${explicitBios.fileName}`;
      return {
        biosArray: [{ fileName: "scph5501.bin", fileContent: explicitBios.blob }],
        coreBiosMode: "auto",
        label: activeBiosLabel,
      };
    }

    // Tier 1B: Vaulted user retail BIOS
    if (biosPreference === "auto" && Vault()) {
      const vaulted = await Vault().loadBios().catch(() => null);
      if (vaulted && vaulted.blob) {
        activeBiosLabel = vaulted.label || `BIOS Cofre (${vaulted.fileName})`;
        return {
          biosArray: [{ fileName: "scph5501.bin", fileContent: vaulted.blob }],
          coreBiosMode: "auto",
          label: activeBiosLabel,
        };
      }
    }

    // Tier 1C: Local server retail BIOS (if user placed scph5501.bin alongside ROM)
    if (biosPreference === "auto" && localInfo && localInfo.bios && localInfo.bios.url) {
      try {
        const bBlob = await fetchBlobWithProgress(localInfo.bios.url, localInfo.bios.name);
        activeBiosLabel = localInfo.bios.kind === "openbios"
          ? "OpenBIOS (Local · MIT)"
          : `BIOS Retail Local (${localInfo.bios.name})`;
        return {
          biosArray: [{ fileName: "scph5501.bin", fileContent: bBlob }],
          coreBiosMode: "auto",
          label: activeBiosLabel,
        };
      } catch (_) {}
    }

    // Tier 2: Bundled clean-room MIT OpenBIOS (empirically verified on SCUS-94244!)
    try {
      const obResp = await fetch(BUNDLED_OPENBIOS_URL);
      if (obResp.ok) {
        const obBlob = await obResp.blob();
        if (obBlob.size === 524288) {
          activeBiosLabel = "OpenBIOS (PCSX-Redux · MIT)";
          return {
            biosArray: [{ fileName: "scph5501.bin", fileContent: obBlob }],
            coreBiosMode: "auto",
            label: activeBiosLabel,
          };
        }
      }
    } catch (_) {}

    // Tier 3: Explicit HLE fallback
    activeBiosLabel = "HLE BIOS Embutida (Fallback)";
    return { biosArray: null, coreBiosMode: "hle", label: activeBiosLabel };
  }

  function unlockWebAudioGesture() {
    try {
      const AC = root.AudioContext || root.webkitAudioContext;
      if (AC) {
        const ctx = new AC();
        if (ctx.state === "suspended") ctx.resume().catch(() => {});
        setTimeout(() => { try { ctx.close(); } catch (_) {} }, 150);
      }
    } catch (_) {}
  }

  function downloadBlobFile(blob, filename) {
    const u = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = u;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(u), 2000);
  }

  async function syncMemcardToVault(silent = true) {
    if (!nostalInstance || !Vault()) return null;
    try {
      const sramBlob = await nostalInstance.saveSRAM();
      if (sramBlob && sramBlob.size >= 1024) {
        const ab = await sramBlob.arrayBuffer();
        const u8 = new Uint8Array(ab);
        let changed = !lastMemcardBytes || lastMemcardBytes.length !== u8.length;
        if (!changed) {
          for (let i = 0; i < u8.length; i++) {
            if (u8[i] !== lastMemcardBytes[i]) { changed = true; break; }
          }
        }
        if (changed) {
          await Vault().saveMemcard(ab, activeGameName);
          lastMemcardBytes = u8;
          refreshMemcardBadge();
          if (!silent) setStatus(`Memory Card PS1 sincronizado (${fmtSize(u8.length)}).`, "ok");
        }
        return sramBlob;
      }
    } catch (err) {
      if (!silent) setStatus(`Aviso ao sincronizar Memory Card: ${err.message}`, "warn");
    }
    return null;
  }

  async function refreshMemcardBadge() {
    if (!els.mcStatus || !Vault()) return;
    const mc = await Vault().loadMemcard().catch(() => null);
    if (mc) {
      const dt = mc.updatedAt ? new Date(mc.updatedAt).toLocaleTimeString("pt-BR") : "--";
      els.mcStatus.textContent = `Memory Card 1: ${fmtSize(mc.size)} salvo (${dt})`;
    } else {
      els.mcStatus.textContent = "Memory Card 1: 128 KiB virgem (auto-salva ao gravar no jogo)";
    }
  }

  async function refreshStateSlotsUI() {
    if (!els.stateSlotsWrap || !Vault()) return;
    const slots = await Vault().listStateSlots().catch(() => []);
    const running = Boolean(nostalInstance);
    els.stateSlotsWrap.innerHTML = slots
      .map((s) => {
        const timeStr = s.exists && s.savedAt ? new Date(s.savedAt).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "Vazio";
        const thumb = s.thumbnail
          ? `<img src="${s.thumbnail}" alt="Slot ${s.slot}" class="state-thumb" />`
          : `<div class="state-thumb state-thumb-empty">Slot ${s.slot}</div>`;
        return `
          <div class="state-slot-card">
            ${thumb}
            <div class="state-slot-meta">
              <strong>Slot ${s.slot}</strong>
              <span class="mono">${timeStr}${s.exists ? ` · ${fmtSize(s.size)}` : ""}</span>
            </div>
            <div class="state-slot-actions">
              <button class="btn btn-sm btn-primary" data-state-save="${s.slot}" ${running ? "" : "disabled"}>Salvar</button>
              <button class="btn btn-sm btn-cyan" data-state-load="${s.slot}" data-has-state="${s.exists ? "1" : "0"}" ${running && s.exists ? "" : "disabled"}>Carregar</button>
              ${s.exists ? `<button class="btn btn-sm" data-state-export="${s.slot}" title="Baixar .state">&darr;</button>` : ""}
            </div>
          </div>`;
      })
      .join("");
  }

  async function captureLiveThumbnail() {
    try {
      if (nostalInstance && typeof nostalInstance.screenshot === "function") {
        const pngBlob = await nostalInstance.screenshot();
        if (pngBlob && pngBlob.size > 200) {
          return await new Promise((resolve) => {
            const fr = new FileReader();
            fr.onload = () => resolve(String(fr.result || ""));
            fr.onerror = () => resolve("");
            fr.readAsDataURL(pngBlob);
          });
        }
      }
    } catch (_) {}
    return "";
  }

  async function shutdown(keepSetupVisible = true) {
    stopFpsLoop();
    if (sramTimer) {
      clearInterval(sramTimer);
      sramTimer = null;
    }
    if (nostalInstance) {
      await syncMemcardToVault(true);
      try {
        nostalInstance.exit({ removeCanvas: false });
      } catch (_) {}
      nostalInstance = null;
    }
    if (els.canvasMount) {
      els.canvasMount.innerHTML = "";
    }
    activeCanvas = null;
    isPaused = false;
    isMuted = false;
    isBooting = false;
    if (isScreenLocked) setScreenLock(false, true);
    if (isFullscreenActive) await exitFullscreen(true);
    root.__PSX_EMULATOR_ACTIVE = false;
    if (document.body) document.body.classList.remove("psx-running");
    setProgress(-1);
    updateToolbarState(false);
    updateTelemetryHud();
    if (els.stageWrap) els.stageWrap.style.display = "none";
    if (keepSetupVisible && els.setupBox) els.setupBox.style.display = "grid";
    if (keepSetupVisible) {
      if (els.localBanner && localInfo && localInfo.available) els.localBanner.style.display = "flex";
      refreshVaultBanner();
      refreshRemoteBanner();
      setStatus("PlayStation 1 encerrado com segurança. Memória e áudio liberados.", "info");
    }
  }

  async function launchDiscEntries(entries, meta = {}) {
    if (isBooting) return;
    if (!entries || !entries.length) {
      setStatus("Nenhum arquivo de disco válido para iniciar.", "error");
      return;
    }
    isBooting = true;
    unlockWebAudioGesture();

    // Stop any music/SFX playing in the 974-track Audio Hub
    if (root.PSXMediaEngine && typeof root.PSXMediaEngine.stopAll === "function") {
      try { root.PSXMediaEngine.stopAll(); } catch (_) {}
    } else if (root.PSXMediaEngine && typeof root.PSXMediaEngine.stopBackgroundMidi === "function") {
      try { root.PSXMediaEngine.stopBackgroundMidi(); } catch (_) {}
    }

    await shutdown(false);
    isBooting = true;

    activeRomEntries = entries;
    activeGameName = meta.gameName || entries[0].fileName.replace(/\.[^.]+$/i, "");
    activeDiscSummary = meta.summary || entries[0].fileName;

    if (els.setupBox) els.setupBox.style.display = "none";
    if (els.localBanner) els.localBanner.style.display = "none";
    if (els.vaultBanner) els.vaultBanner.style.display = "none";
    if (els.remoteBanner) els.remoteBanner.style.display = "none";
    if (els.stageWrap) els.stageWrap.style.display = "block";
    root.__PSX_EMULATOR_ACTIVE = true;
    if (document.body) document.body.classList.add("psx-running");
    applyStageVisualSettings();

    try {
      setProgress(12, "Inicializando núcleo PlayStation 1 (Libretro PCSX-ReARMed WASM)...");
      setStatus("Carregando núcleo PlayStation 1 (WebAssembly)...", "info");
      await ensureNostalgistLoaded();

      setProgress(35, "Resolvendo BIOS PlayStation 1...");
      const biosInfo = await resolveBiosForLaunch(meta.explicitBios || pendingUserBios);

      setProgress(55, "Carregando Memory Card Slot 1 (128 KiB)...");
      let savedSramBlob = null;
      if (Vault()) {
        const mc = await Vault().loadMemcard().catch(() => null);
        if (mc && mc.blob) {
          savedSramBlob = mc.blob;
          lastMemcardBytes = mc.bytes;
        }
      }

      // Mount a brand-new WebGL canvas inside #psxCanvasMount
      if (!els.canvasMount) throw new Error("Elemento #psxCanvasMount não encontrado no DOM.");
      els.canvasMount.innerHTML = "";
      const canvas = document.createElement("canvas");
      canvas.id = "psxGameCanvas";
      canvas.width = 640;
      canvas.height = 480;
      canvas.setAttribute("tabindex", "0");
      canvas.setAttribute("aria-label", "Tela do PlayStation 1 — Crash Bandicoot 3: Warped");
      els.canvasMount.appendChild(canvas);
      activeCanvas = canvas;

      const coreBase = runtimeMode === "local-offline" ? LOCAL_RUNTIME_BASE : CDN_CORE_BASE;
      const presetCfg = (KEY_PRESETS[keyPreset] || KEY_PRESETS.arrows).cfg;

      const romPayload = entries.map((e) => ({
        fileName: e.fileName,
        fileContent: e.blob,
      }));

      setProgress(78, `Montando disco ${activeGameName} no sistema de arquivos PS1...`);

      const launchOpts = {
        element: canvas,
        size: {
          width: 640,
          height: 480,
        },
        style: {
          width: "100%",
          height: "100%",
          display: "block",
        },
        core: "pcsx_rearmed",
        rom: romPayload.length === 1 ? romPayload[0] : romPayload,
        retroarchConfig: Object.assign(
          {
            video_smooth: videoFilter === "smooth",
            audio_enable: true,
            audio_mute_enable: false,
            input_autodetect_enable: true,
          },
          presetCfg
        ),
        retroarchCoreConfig: {
          pcsx_rearmed_pad1type: padType,
          pcsx_rearmed_bios: biosInfo.coreBiosMode,
          pcsx_rearmed_dithering: "enabled",
        },
        resolveCoreJs: (core) => `${coreBase}/${core}_libretro.js`,
        resolveCoreWasm: (core) => `${coreBase}/${core}_libretro.wasm`,
      };

      if (biosInfo.biosArray) {
        launchOpts.bios = biosInfo.biosArray;
      }
      if (savedSramBlob) {
        launchOpts.sram = savedSramBlob;
      }

      const inst = await root.Nostalgist.launch(launchOpts);
      nostalInstance = inst;
      isPaused = false;
      isMuted = false;
      isBooting = false;

      setProgress(-1);
      updateToolbarState(true);
      updateTelemetryHud();
      refreshStateSlotsUI();
      refreshMemcardBadge();
      startFpsLoop();

      setStatus(
        `Rodando REAL: ${activeDiscSummary} · ${biosInfo.label} · Clique na tela e pressione Enter (Start) ou Z (Cruz).`,
        "ok"
      );

      // Focus canvas so keyboard inputs work immediately
      try { canvas.focus({ preventScroll: true }); } catch (_) {}

      // Periodic Memory Card persistence (every 8s)
      sramTimer = setInterval(() => {
        if (nostalInstance && !isPaused) syncMemcardToVault(true);
      }, 8000);
    } catch (err) {
      isBooting = false;
      root.__PSX_EMULATOR_ACTIVE = false;
      if (document.body) document.body.classList.remove("psx-running");
      setProgress(-1);
      setStatus(`Erro ao iniciar PlayStation 1: ${err.message || err}`, "error");
      if (els.stageWrap) els.stageWrap.style.display = "none";
      if (els.setupBox) els.setupBox.style.display = "grid";
      updateToolbarState(false);
    }
  }

  async function bootFromLocalServer() {
    if (!localInfo || !localInfo.available || !localInfo.paired_files || !localInfo.paired_files.length) return;
    if (els.setupBox) els.setupBox.style.display = "none";
    if (els.localBanner) els.localBanner.style.display = "none";
    if (els.vaultBanner) els.vaultBanner.style.display = "none";
    if (els.remoteBanner) els.remoteBanner.style.display = "none";
    if (els.stageWrap) els.stageWrap.style.display = "block";
    setStatus("Carregando disco real do servidor local...", "info");

    try {
      const fetched = [];
      for (const f of localInfo.paired_files) {
        const blob = await fetchBlobWithProgress(f.url, f.name);
        fetched.push({ fileName: f.name, blob });
      }
      // If server only has a standalone .bin (no .chd and no .cue), synthesize valid MODE2/2352 .cue
      if (fetched.length === 1 && fetched[0].fileName.toLowerCase().endsWith(".bin") && Inspector()) {
        const synth = Inspector().buildSyntheticCue(fetched[0].fileName, "MODE2/2352");
        fetched.unshift({ fileName: synth.fileName, blob: synth.blob });
      }
      const pr = localInfo.primary_rom;
      await launchDiscEntries(fetched, {
        gameName: pr.name.replace(/\.[^.]+$/i, ""),
        summary: `${pr.name} (${localInfo.launch_mode} · ${fmtSize(pr.size)})`,
      });
    } catch (err) {
      setProgress(-1);
      setStatus(`Erro ao baixar disco do servidor local: ${err.message}`, "error");
      if (els.stageWrap) els.stageWrap.style.display = "none";
      if (els.setupBox) els.setupBox.style.display = "grid";
    }
  }

  async function handleSelectedFiles(fileList, fileHandles = null) {
    if (!Inspector()) return;
    setStatus("Inspecionando cabeçalhos do disco PlayStation 1...", "info");
    const result = await Inspector().inspectDiscSelection(fileList);
    if (!result.ok) {
      setDiag(`<strong style="color:#fda4af;">Disco incompatível:</strong> ${escapeHtml(result.error)}`);
      setStatus(result.error, "error");
      return;
    }

    // Optional BIOS bundled in same multi-select drop
    if (result.biosCandidate) {
      const bRes = await Inspector().inspectBiosFile(result.biosCandidate);
      if (bRes.ok) {
        pendingUserBios = { fileName: bRes.fileName, blob: result.biosCandidate, kind: bRes.kind, label: bRes.label };
        if (els.biosLabel) els.biosLabel.textContent = `BIOS pronta: ${bRes.label}`;
        if (Vault()) await Vault().saveBios(result.biosCandidate, bRes).catch(() => {});
      }
    }

    const lines = [
      `<div><strong style="color:#86efac;">Disco PS1 Verificado:</strong> ${escapeHtml(result.summary)}</div>`,
    ];
    if (result.meta && result.meta.bootSerial) {
      lines.push(`<div class="mono" style="margin-top:0.2rem;">Serial: ${escapeHtml(result.meta.bootSerial)} · Modo: ${escapeHtml(result.mode)}</div>`);
    }
    for (const w of result.warnings || []) {
      lines.push(`<div style="color:#fcd34d; margin-top:0.25rem;">&bull; ${escapeHtml(w)}</div>`);
    }
    for (const r of result.recommendations || []) {
      lines.push(`<div style="color:#7dd3fc; margin-top:0.25rem;">&bull; ${escapeHtml(r)}</div>`);
    }
    setDiag(lines.join(""));

    // Save to OPFS / FileSystemHandle / Chunked IDB if checked
    if (els.saveVaultCheck && els.saveVaultCheck.checked && Vault()) {
      try {
        if (fileHandles && fileHandles.length) {
          await Vault().saveDiscFileHandles(fileHandles, { summary: result.summary, mode: result.mode });
        } else {
          setStatus("Salvando disco no Cofre Persistente (OPFS em blocos de 4 MiB)...", "info");
          await Vault().saveDiscFiles(
            result.launchFiles,
            { summary: result.summary, mode: result.mode },
            (pct, mbps, backend) => {
              setProgress(pct, `Salvando no cofre (${backend}): ${Math.round(pct)}% (${mbps.toFixed(1)} MiB/s)`);
            }
          );
          setProgress(-1);
        }
        await refreshVaultBanner();
      } catch (err) {
        setProgress(-1);
        setStatus(`Aviso ao salvar no cofre (${err.message}). Iniciando direto da RAM...`, "warn");
      }
    }

    await launchDiscEntries(result.launchFiles, {
      gameName: result.primaryFile.name.replace(/\.[^.]+$/i, ""),
      summary: result.summary,
    });
  }

  async function bootFromVault() {
    if (!Vault()) return;
    try {
      setStatus("Abrindo disco salvo no Cofre Local (OPFS / File Handle)...", "info");
      const loaded = await Vault().loadDiscFiles();
      if (!loaded || !loaded.entries || !loaded.entries.length) {
        setStatus("Cofre vazio. Selecione seu disco .chd ou .cue/.bin.", "warn");
        refreshVaultBanner();
        return;
      }
      // Re-run inspector if raw file handles (e.g., user saved single .bin handle -> synthesize .cue)
      const files = loaded.entries.map((e) => new File([e.blob], e.fileName));
      if (loaded.info && loaded.info.backend === "fs-handle" && Inspector()) {
        const res = await Inspector().inspectDiscSelection(files);
        if (res.ok) {
          await launchDiscEntries(res.launchFiles, { gameName: res.primaryFile.name.replace(/\.[^.]+$/i, ""), summary: res.summary });
          return;
        }
      }
      await launchDiscEntries(loaded.entries, {
        gameName: loaded.entries[0].fileName.replace(/\.[^.]+$/i, ""),
        summary: loaded.info?.summary || loaded.entries[0].fileName,
      });
    } catch (err) {
      setStatus(`Erro ao abrir do cofre: ${err.message}`, "error");
    }
  }

  function buildShareableRemoteLink(romUrl, biosUrl = "") {
    const cleanRom = String(romUrl || "").trim();
    if (!cleanRom) return "";
    const base = `${root.location.origin}${root.location.pathname}`;
    const q = new URLSearchParams();
    q.set("romUrl", cleanRom);
    if (biosUrl && String(biosUrl).trim()) q.set("biosUrl", String(biosUrl).trim());
    return `${base}?${q.toString()}#jogar-crash3`;
  }

  function refreshRemoteBanner() {
    if (!els.remoteBanner) return;
    if (nostalInstance || isBooting) {
      els.remoteBanner.style.display = "none";
      return;
    }
    const romUrl = String(els.remoteRomInput?.value || "").trim();
    if (!romUrl) {
      els.remoteBanner.style.display = "none";
      return;
    }
    try {
      const u = new URL(romUrl, root.location.href);
      const fname = decodeURIComponent(u.pathname.split("/").pop() || "Crash3_Warped_USA.chd");
      els.remoteBanner.style.display = "flex";
      if (els.remoteBannerText) {
        const cacheHint = els.saveVaultCheck?.checked ? " · Salva no Cofre OPFS na 1ª vez" : "";
        els.remoteBannerText.textContent = `${fname} · Origem: ${u.host}${cacheHint}`;
      }
    } catch (_) {
      els.remoteBanner.style.display = "none";
    }
  }

  async function bootFromRemoteUrl(romUrl, biosUrl = "") {
    const cleanRom = String(romUrl || "").trim();
    if (!cleanRom) {
      setStatus("Informe a URL HTTPS do seu backup pessoal (.chd / .bin / .pbp).", "warn");
      return;
    }
    if (Vault()) Vault().setRemoteConfig(cleanRom, biosUrl);

    if (els.setupBox) els.setupBox.style.display = "none";
    if (els.localBanner) els.localBanner.style.display = "none";
    if (els.vaultBanner) els.vaultBanner.style.display = "none";
    if (els.remoteBanner) els.remoteBanner.style.display = "none";
    if (els.stageWrap) els.stageWrap.style.display = "block";
    try {
      const urlObj = new URL(cleanRom, root.location.href);
      const rawName = decodeURIComponent(urlObj.pathname.split("/").pop() || "Crash3_Warped_USA.chd");
      const romBlob = await fetchBlobWithProgress(cleanRom, rawName);

      // Forensic check: reject HTML error/virus pages immediately
      const romFile = new File([romBlob], rawName, { type: "application/octet-stream" });
      let launchEntries = [{ fileName: rawName, blob: romBlob }];
      let summary = `Backup Remoto (${urlObj.host}): ${rawName} (${fmtSize(romBlob.size)})`;
      let modeTag = "remote";

      if (Inspector()) {
        const inspectRes = await Inspector().inspectDiscSelection([romFile]);
        if (!inspectRes.ok) {
          throw new Error(
            `${inspectRes.error} (Verifique se a URL retorna o arquivo binário .chd/.bin e não uma página HTML de login/antivírus.)`
          );
        }
        launchEntries = inspectRes.launchFiles;
        summary = `${inspectRes.summary} · Origem: ${urlObj.host}`;
        modeTag = inspectRes.mode;
        setDiag(`<div><strong style="color:#86efac;">Backup Remoto Verificado:</strong> ${escapeHtml(summary)}</div>`);
      }

      let explicitBios = null;
      if (biosUrl && String(biosUrl).trim()) {
        const bBlob = await fetchBlobWithProgress(String(biosUrl).trim(), "BIOS Remota");
        const bFile = new File([bBlob], "scph5501.bin");
        const bInfo = Inspector() ? await Inspector().inspectBiosFile(bFile) : { ok: bBlob.size === 524288, label: "BIOS Remota" };
        if (bInfo.ok) {
          explicitBios = { fileName: "scph5501.bin", blob: bBlob, label: bInfo.label || "BIOS Remota (Backup Pessoal)" };
          if (Vault()) await Vault().saveBios(bFile, bInfo).catch(() => {});
        }
      }

      // Auto-cache into OPFS Vault on 1st load so next visits open instantaneously offline
      if (els.saveVaultCheck && els.saveVaultCheck.checked && Vault()) {
        try {
          setStatus("Salvando backup remoto no Cofre OPFS para abrir offline em 1 clique depois...", "info");
          await Vault().saveDiscFiles(
            launchEntries,
            { summary, mode: modeTag },
            (pct, mbps, backend) => {
              setProgress(pct, `Salvando no cofre (${backend}): ${Math.round(pct)}% (${mbps.toFixed(1)} MiB/s)`);
            }
          );
          setProgress(-1);
          await refreshVaultBanner();
        } catch (_) {
          setProgress(-1);
        }
      }

      await launchDiscEntries(launchEntries, {
        gameName: rawName.replace(/\.[^.]+$/i, ""),
        summary,
        explicitBios,
      });
    } catch (err) {
      setProgress(-1);
      setStatus(`Falha ao carregar URL privada (verifique CORS e HTTPS): ${err.message}`, "error");
      if (els.stageWrap) els.stageWrap.style.display = "none";
      if (els.setupBox) els.setupBox.style.display = "grid";
      refreshRemoteBanner();
    }
  }

  async function probeLocalServer() {
    if (!els.localBanner) return;
    if (!isLocalHostOrLan()) {
      els.localBanner.style.display = "none";
      return;
    }
    try {
      const resp = await fetch("/local-rom/status", { cache: "no-store" });
      if (!resp.ok) {
        els.localBanner.style.display = "none";
        return;
      }
      const info = await resp.json();
      if (info && info.available && info.primary_rom) {
        localInfo = info;
        els.localBanner.style.display = "flex";
        if (els.localText) {
          const pr = info.primary_rom;
          const biosStr = info.bios
            ? `BIOS Retail Local (${info.bios.name})`
            : "OpenBIOS MIT Clean-Room (512 KiB)";
          const rtStr = info.runtime_offline_ready ? "Runtime WASM Offline Pronto" : "Runtime via CDN";
          els.localText.textContent = `${pr.name} · ${info.launch_mode.toUpperCase()} · ${fmtSize(pr.size)} · ${biosStr} · ${rtStr}`;
        }
        if (info.runtime_offline_ready) runtimeMode = "local-offline";
        updateTelemetryHud();
      } else {
        els.localBanner.style.display = "none";
      }
    } catch (_) {
      els.localBanner.style.display = "none";
    }
  }

  async function refreshVaultBanner() {
    if (!els.vaultBanner || !Vault()) return;
    const disc = await Vault().getDiscMeta().catch(() => null);
    const bios = await Vault().loadBios().catch(() => null);
    if (bios && els.biosLabel) {
      els.biosLabel.textContent = `BIOS Ativa: ${bios.label} (salva no cofre)`;
    }
    if (disc && disc.files && disc.files.length) {
      els.vaultBanner.style.display = "flex";
      if (els.vaultText) {
        const tag = disc.backend === "fs-handle" ? "Acesso Direto Zero-Copy" : (disc.backend === "opfs" ? "Cofre OPFS" : "Cofre IndexedDB");
        els.vaultText.textContent = `${disc.summary || disc.files[0].fileName} · ${fmtSize(disc.totalBytes)} (${tag})`;
      }
    } else {
      els.vaultBanner.style.display = "none";
    }
  }

  function wireTouchOverlay() {
    if (!els.touchLayer) return;
    const pressedButtons = new Map(); // pointerId -> btnName (for non-dpad buttons)
    const dpadDirections = ["up", "down", "left", "right"];
    let dpadPointerId = null;
    let activeDpadDirs = new Set();

    const hapticTap = () => {
      try {
        if (root.navigator && typeof root.navigator.vibrate === "function") {
          root.navigator.vibrate(8);
        }
      } catch (_) {}
    };

    const setVirtualBtn = (btnName, down) => {
      const node = els.touchLayer.querySelector(`[data-psx-btn="${btnName}"]`);
      if (node) node.classList.toggle("active", down);
      if (nostalInstance) {
        try {
          if (down) nostalInstance.pressDown(btnName);
          else nostalInstance.pressUp(btnName);
        } catch (_) {}
      }
    };

    const applyDpadSet = (nextSet) => {
      let changed = false;
      for (const d of dpadDirections) {
        const was = activeDpadDirs.has(d);
        const now = nextSet.has(d);
        if (was && !now) {
          setVirtualBtn(d, false);
          changed = true;
        } else if (!was && now) {
          setVirtualBtn(d, true);
          changed = true;
        }
      }
      if (changed && nextSet.size > 0) hapticTap();
      activeDpadDirs = nextSet;
    };

    const computeDpadDirsFromPoint = (clientX, clientY) => {
      const dpad = els.touchDpad;
      if (!dpad) return new Set();
      const rect = dpad.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const sdx = clientX - cx;
      const sdy = clientY - cy;

      // Exact coordinate inverse when CSS rotate(90deg) landscape fallback is active
      const localX = isCssLandscape ? sdy : sdx;
      const localY = isCssLandscape ? -sdx : sdy;
      const radius = Math.max(12, Math.min(rect.width, rect.height) * 0.5);
      const deadzone = radius * 0.2;
      const next = new Set();

      if (Math.hypot(localX, localY) >= deadzone) {
        const axisThresh = radius * 0.24;
        if (localX <= -axisThresh) next.add("left");
        else if (localX >= axisThresh) next.add("right");
        if (localY <= -axisThresh) next.add("up");
        else if (localY >= axisThresh) next.add("down");
        // Guarantee a direction if outside deadzone along shallow angle
        if (next.size === 0) {
          if (Math.abs(localX) >= Math.abs(localY)) next.add(localX > 0 ? "right" : "left");
          else next.add(localY > 0 ? "down" : "up");
        }
      }
      return next;
    };

    // 8-way continuous thumb-sliding D-Pad
    if (els.touchDpad) {
      els.touchDpad.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        dpadPointerId = e.pointerId;
        if (els.touchDpad.setPointerCapture) {
          try { els.touchDpad.setPointerCapture(e.pointerId); } catch (_) {}
        }
        const directBtn = e.target && e.target.closest ? e.target.closest("[data-psx-btn]") : null;
        const dirs = computeDpadDirsFromPoint(e.clientX, e.clientY);
        if (dirs.size === 0 && directBtn && dpadDirections.includes(directBtn.dataset.psxBtn)) {
          dirs.add(directBtn.dataset.psxBtn);
        }
        applyDpadSet(dirs);
      });

      els.touchDpad.addEventListener("pointermove", (e) => {
        if (dpadPointerId !== e.pointerId) return;
        e.preventDefault();
        applyDpadSet(computeDpadDirsFromPoint(e.clientX, e.clientY));
      });

      const endDpad = (e) => {
        if (dpadPointerId !== e.pointerId) return;
        e.preventDefault();
        dpadPointerId = null;
        applyDpadSet(new Set());
      };
      els.touchDpad.addEventListener("pointerup", endDpad);
      els.touchDpad.addEventListener("pointercancel", endDpad);
      els.touchDpad.addEventListener("lostpointercapture", endDpad);
    }

    const releasePointer = (pid) => {
      const btn = pressedButtons.get(pid);
      if (!btn) return;
      pressedButtons.delete(pid);
      setVirtualBtn(btn, false);
    };

    els.touchLayer.querySelectorAll("[data-psx-btn]").forEach((btnEl) => {
      const btnName = btnEl.dataset.psxBtn;
      if (dpadDirections.includes(btnName) && els.touchDpad) return; // Handled by 8-way slide D-Pad
      btnEl.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (btnEl.setPointerCapture) {
          try { btnEl.setPointerCapture(e.pointerId); } catch (_) {}
        }
        pressedButtons.set(e.pointerId, btnName);
        setVirtualBtn(btnName, true);
        hapticTap();
      });
      const up = (e) => {
        e.preventDefault();
        releasePointer(e.pointerId);
      };
      btnEl.addEventListener("pointerup", up);
      btnEl.addEventListener("pointercancel", up);
      btnEl.addEventListener("lostpointercapture", up);
    });

    const releaseAllTouch = () => {
      for (const pid of Array.from(pressedButtons.keys())) releasePointer(pid);
      dpadPointerId = null;
      if (activeDpadDirs.size) applyDpadSet(new Set());
    };
    root.addEventListener("blur", releaseAllTouch);
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) releaseAllTouch();
    });
  }

  function wireGlobalKeyboardHelpers() {
    // Prevent page scroll on Arrow/Space while PS1 canvas is active, map Space -> Cross (b), and F -> Fullscreen
    window.addEventListener("keydown", (e) => {
      if (!nostalInstance) return;
      const tag = (document.activeElement && document.activeElement.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.metaKey && !e.altKey && !e.repeat) {
        e.preventDefault();
        toggleFullscreen();
        return;
      }
      if (isPaused) return;
      if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space", " "].includes(e.key) || e.code === "Space") {
        e.preventDefault();
      }
      if (e.code === "Space" && !e.repeat) {
        try { nostalInstance.pressDown("b"); } catch (_) {}
      }
    }, { passive: false });

    window.addEventListener("keyup", (e) => {
      if (!nostalInstance) return;
      if (e.code === "Space") {
        try { nostalInstance.pressUp("b"); } catch (_) {}
      }
    });

    // Gamepad connect / disconnect status pill
    const updateGamepadPill = () => {
      if (!els.gamepadBadge) return;
      const pads = (navigator.getGamepads ? Array.from(navigator.getGamepads()) : []).filter(Boolean);
      if (pads.length) {
        const nm = pads[0].id.replace(/\s*\(STANDARD GAMEPAD.*?\)/i, "").slice(0, 36);
        els.gamepadBadge.textContent = `Controle conectado: ${nm}`;
        els.gamepadBadge.className = "pill pill-green";
      } else {
        els.gamepadBadge.textContent = "Gamepad USB/BT: pronto (plug-and-play)";
        els.gamepadBadge.className = "pill";
      }
    };
    window.addEventListener("gamepadconnected", updateGamepadPill);
    window.addEventListener("gamepaddisconnected", updateGamepadPill);
    updateGamepadPill();

    window.addEventListener("beforeunload", () => {
      if (nostalInstance && Vault()) {
        // Best-effort sync before leaving page
        syncMemcardToVault(true);
      }
    });
  }

  function mount(elements) {
    els = elements || {};

    if (els.localBtn) els.localBtn.addEventListener("click", bootFromLocalServer);
    if (els.vaultPlayBtn) els.vaultPlayBtn.addEventListener("click", bootFromVault);
    if (els.vaultClearBtn) {
      els.vaultClearBtn.addEventListener("click", async () => {
        if (Vault()) await Vault().clearDisc();
        await refreshVaultBanner();
        setStatus("Cofre de disco limpo com sucesso.", "info");
      });
    }

    // File System Access API Zero-Copy Picker (Chrome/Edge)
    if (els.fsPickerBtn) {
      if (typeof window.showOpenFilePicker === "function") {
        els.fsPickerBtn.addEventListener("click", async () => {
          try {
            const handles = await window.showOpenFilePicker({
              multiple: true,
              types: [{
                description: "Imagens de Disco PlayStation 1 (.chd, .cue, .bin, .pbp, .iso)",
                accept: { "application/octet-stream": [".chd", ".cue", ".bin", ".pbp", ".iso"] },
              }],
            });
            const files = [];
            for (const h of handles) files.push(await h.getFile());
            await handleSelectedFiles(files, handles);
          } catch (err) {
            if (err && err.name !== "AbortError") {
              setStatus(`Erro ao abrir seletor nativo: ${err.message}`, "error");
            }
          }
        });
      } else {
        els.fsPickerBtn.style.display = "none";
      }
    }

    if (els.romInput) {
      els.romInput.addEventListener("change", (e) => {
        if (e.target.files && e.target.files.length) {
          handleSelectedFiles(e.target.files);
          e.target.value = "";
        }
      });
    }

    if (els.biosInput) {
      els.biosInput.addEventListener("change", async (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f || !Inspector()) return;
        const res = await Inspector().inspectBiosFile(f);
        if (!res.ok) {
          setStatus(res.error, "error");
          if (els.biosLabel) els.biosLabel.textContent = res.error;
          return;
        }
        pendingUserBios = { fileName: f.name, blob: f, kind: res.kind, label: res.label };
        if (els.biosLabel) els.biosLabel.textContent = `BIOS Pronta: ${res.label}`;
        if (Vault()) await Vault().saveBios(f, res).catch(() => {});
        setStatus(`BIOS verificada: ${res.label}`, "ok");
      });
    }

    if (els.biosClearBtn) {
      els.biosClearBtn.addEventListener("click", async () => {
        pendingUserBios = null;
        if (Vault()) await Vault().clearBios();
        if (els.biosLabel) els.biosLabel.textContent = "BIOS Padrão: OpenBIOS (PCSX-Redux · Licença MIT Clean-Room · 512 KiB)";
        setStatus("BIOS customizada removida. Usando OpenBIOS MIT padrão.", "info");
      });
    }

    if (els.dropzone) {
      els.dropzone.addEventListener("dragover", (e) => {
        e.preventDefault();
        els.dropzone.classList.add("drag-over");
      });
      els.dropzone.addEventListener("dragleave", () => els.dropzone.classList.remove("drag-over"));
      els.dropzone.addEventListener("drop", (e) => {
        e.preventDefault();
        els.dropzone.classList.remove("drag-over");
        if (e.dataTransfer?.files?.length) handleSelectedFiles(e.dataTransfer.files);
      });
    }

    // Private Remote Backup URL (BYOR / Cloudflare R2)
    if (els.remoteRomInput && Vault()) {
      const cfg = Vault().getRemoteConfig();
      const params = new URLSearchParams(location.search);
      const urlParamRom = params.get("romUrl") || "";
      const urlParamBios = params.get("biosUrl") || "";
      els.remoteRomInput.value = urlParamRom || cfg.romUrl || "";
      if (els.remoteBiosInput) els.remoteBiosInput.value = urlParamBios || cfg.biosUrl || "";
      if (urlParamRom) {
        Vault().setRemoteConfig(urlParamRom, urlParamBios || cfg.biosUrl || "");
        if (els.remoteDetails) els.remoteDetails.open = true;
      }
      els.remoteRomInput.addEventListener("input", refreshRemoteBanner);
    }
    const triggerRemoteBoot = () => {
      bootFromRemoteUrl(els.remoteRomInput?.value || "", els.remoteBiosInput?.value || "");
    };
    if (els.remoteLoadBtn) els.remoteLoadBtn.addEventListener("click", triggerRemoteBoot);
    if (els.remoteBannerBootBtn) els.remoteBannerBootBtn.addEventListener("click", triggerRemoteBoot);
    if (els.remoteBannerClearBtn) {
      els.remoteBannerClearBtn.addEventListener("click", () => {
        if (els.remoteRomInput) els.remoteRomInput.value = "";
        if (els.remoteBiosInput) els.remoteBiosInput.value = "";
        if (Vault()) Vault().setRemoteConfig("", "");
        refreshRemoteBanner();
        setStatus("URL de backup remoto removida.", "info");
      });
    }
    if (els.copyRemoteLinkBtn) {
      els.copyRemoteLinkBtn.addEventListener("click", async () => {
        const link = buildShareableRemoteLink(els.remoteRomInput?.value || "", els.remoteBiosInput?.value || "");
        if (!link) {
          setStatus("Cole primeiro a URL HTTPS do seu arquivo .chd no campo acima.", "warn");
          return;
        }
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(link);
            setStatus("Link de 1 clique copiado! Salve nos favoritos para abrir em qualquer lugar.", "ok");
          } else {
            setStatus(`Link de 1 clique: ${link}`, "ok");
          }
        } catch (_) {
          setStatus(`Link de 1 clique: ${link}`, "ok");
        }
      });
    }

    // Console Toolbar controls
    if (els.pauseBtn) {
      els.pauseBtn.addEventListener("click", () => {
        if (!nostalInstance) return;
        if (isPaused) {
          nostalInstance.resume();
          isPaused = false;
          setStatus(`Retomado: ${activeDiscSummary}`, "ok");
        } else {
          nostalInstance.pause();
          isPaused = true;
          syncMemcardToVault(true);
          setStatus("PlayStation 1 pausado.", "info");
        }
        updateToolbarState(true);
      });
    }

    if (els.resetBtn) {
      els.resetBtn.addEventListener("click", async () => {
        if (!nostalInstance) return;
        await syncMemcardToVault(true);
        nostalInstance.restart();
        isPaused = false;
        updateToolbarState(true);
        setStatus("PlayStation 1 reiniciado (Soft Reset).", "info");
      });
    }

    if (els.stopBtn) els.stopBtn.addEventListener("click", () => shutdown(true));

    if (els.muteBtn) {
      els.muteBtn.addEventListener("click", () => {
        if (!nostalInstance) return;
        try { nostalInstance.sendCommand("MUTE"); } catch (_) {}
        isMuted = !isMuted;
        updateToolbarState(true);
      });
    }

    if (els.fsBtn) {
      els.fsBtn.addEventListener("click", () => {
        toggleFullscreen();
      });
    }

    if (els.stageFsBtn) {
      els.stageFsBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        toggleFullscreen();
      });
    }

    if (els.screenLockBtn) {
      els.screenLockBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        setScreenLock(!isScreenLocked);
      });
    }

    // Accidental touch / context-menu guard while Screen Lock is active + idle UI illumination
    if (els.stageWrap) {
      els.stageWrap.addEventListener("contextmenu", (e) => {
        if (nostalInstance || isFullscreenActive || isScreenLocked) e.preventDefault();
      });
      els.stageWrap.addEventListener("pointermove", (e) => {
        if (e.pointerType === "mouse" && isFullscreenActive) bumpUiActivity();
      });
    }

    if (els.screenShell) {
      els.screenShell.addEventListener("pointerdown", (e) => {
        if (e.target && e.target.closest && e.target.closest(".psx-stage-overlay-bar")) return;
        if (isScreenLocked) {
          e.preventDefault();
          e.stopPropagation();
          bumpUiActivity();
          showLockToast("Tela travada — toque no cadeado para destravar");
        } else if (isFullscreenActive) {
          bumpUiActivity();
        }
      });
    }

    const onFullscreenChange = () => {
      const nowNative = isNativeFullscreenElement(els.stageWrap);
      if (!nowNative && isFullscreenActive && !isPseudoFullscreen) {
        if (isScreenLocked) {
          // OS forcibly dismissed native fullscreen (e.g., edge swipe) while Screen Lock is ON:
          // Keep the user safely locked inside immersive pseudo-fullscreen until they unlock the padlock!
          isPseudoFullscreen = true;
          isFullscreenActive = true;
          syncViewportControls();
          bumpUiActivity();
          showLockToast("Tela mantida travada — toque no cadeado para destravar");
          return;
        }
        isFullscreenActive = false;
        isPseudoFullscreen = false;
        isCssLandscape = false;
        try {
          if (root.screen && root.screen.orientation && typeof root.screen.orientation.unlock === "function") {
            root.screen.orientation.unlock();
          }
        } catch (_) {}
        releaseWakeLockSafe();
      } else if (nowNative) {
        isFullscreenActive = true;
        isPseudoFullscreen = false;
      }
      syncViewportControls();
    };
    document.addEventListener("fullscreenchange", onFullscreenChange);
    document.addEventListener("webkitfullscreenchange", onFullscreenChange);

    root.addEventListener("popstate", () => {
      if (isScreenLocked) {
        try {
          root.history.pushState({ psxScreenLock: true }, "", root.location.href);
          lockHistoryPushed = true;
        } catch (_) {}
        bumpUiActivity();
        showLockToast("Botão Voltar bloqueado — destrave o cadeado primeiro");
      } else {
        lockHistoryPushed = false;
      }
    });

    const onViewportGeometryChange = () => {
      syncViewportControls();
    };
    root.addEventListener("resize", onViewportGeometryChange);
    root.addEventListener("orientationchange", onViewportGeometryChange);
    if (root.screen && root.screen.orientation && typeof root.screen.orientation.addEventListener === "function") {
      root.screen.orientation.addEventListener("change", onViewportGeometryChange);
    }

    // Selectors: BIOS mode, Pad type, Key preset, Filter, Aspect, Touch
    if (els.biosModeSelect) {
      els.biosModeSelect.addEventListener("change", (e) => {
        biosPreference = e.target.value;
      });
    }
    if (els.padTypeSelect) {
      els.padTypeSelect.addEventListener("change", (e) => {
        padType = e.target.value;
        updateTelemetryHud();
      });
    }
    if (els.keyPresetSelect) {
      els.keyPresetSelect.addEventListener("change", (e) => {
        keyPreset = e.target.value;
      });
    }
    if (els.videoFilterSelect) {
      els.videoFilterSelect.addEventListener("change", (e) => {
        videoFilter = e.target.value;
        applyStageVisualSettings();
      });
    }
    if (els.aspectSelect) {
      els.aspectSelect.addEventListener("change", (e) => {
        aspectMode = e.target.value;
        applyStageVisualSettings();
      });
    }
    if (els.touchToggleBtn) {
      els.touchToggleBtn.addEventListener("click", () => {
        touchMode = touchMode === "auto" ? "on" : (touchMode === "on" ? "off" : "auto");
        els.touchToggleBtn.textContent = touchMode === "auto" ? "Touch: Auto" : (touchMode === "on" ? "Touch: On" : "Touch: Off");
        applyStageVisualSettings();
      });
    }

    // Memory Card Export / Import (.mcr / .srm — 128 KiB)
    if (els.mcExportBtn) {
      els.mcExportBtn.addEventListener("click", async () => {
        let blob = null;
        if (nostalInstance) {
          blob = await syncMemcardToVault(false);
        }
        if (!blob && Vault()) {
          const mc = await Vault().loadMemcard();
          if (mc) blob = mc.blob;
        }
        if (!blob) {
          blob = new Blob([new Uint8Array(131072)], { type: "application/octet-stream" });
        }
        downloadBlobFile(blob, "Crash_Bandicoot_3_Warped_SCUS94244_Card1.mcr");
        setStatus(`Memory Card exportado (${fmtSize(blob.size)} · compatível com DuckStation/RetroArch/PS1).`, "ok");
      });
    }

    if (els.mcImportInput) {
      els.mcImportInput.addEventListener("change", async (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f || !Vault()) return;
        const size = await Vault().saveMemcard(f, activeGameName);
        lastMemcardBytes = null;
        await refreshMemcardBadge();
        setStatus(`Memory Card "${f.name}" importado (${fmtSize(size)}). Reinicie o jogo para ler o novo cartão.`, "ok");
        e.target.value = "";
      });
    }

    // Save States Slots 1..4 (Save / Load / Export / Import)
    if (els.stateSlotsWrap) {
      els.stateSlotsWrap.addEventListener("click", async (e) => {
        const saveBtn = e.target.closest("[data-state-save]");
        const loadBtn = e.target.closest("[data-state-load]");
        const expBtn = e.target.closest("[data-state-export]");

        if (saveBtn && nostalInstance && Vault()) {
          const slot = Number(saveBtn.dataset.stateSave);
          try {
            setStatus(`Gravando Save State no Slot ${slot}...`, "info");
            const thumb = await captureLiveThumbnail();
            const { state } = await nostalInstance.saveState();
            await Vault().saveStateSlot(slot, state, thumb, activeGameName);
            await refreshStateSlotsUI();
            setStatus(`Save State salvo no Slot ${slot} (${fmtSize(state.size)}).`, "ok");
          } catch (err) {
            setStatus(`Erro ao gravar Slot ${slot}: ${err.message}`, "error");
          }
        } else if (loadBtn && nostalInstance && Vault()) {
          const slot = Number(loadBtn.dataset.stateLoad);
          try {
            const rec = await Vault().loadStateSlot(slot);
            if (!rec) return;
            await nostalInstance.loadState(rec.blob);
            setStatus(`Save State do Slot ${slot} restaurado com sucesso!`, "ok");
          } catch (err) {
            setStatus(`Erro ao carregar Slot ${slot}: ${err.message}`, "error");
          }
        } else if (expBtn && Vault()) {
          const slot = Number(expBtn.dataset.stateExport);
          const rec = await Vault().loadStateSlot(slot);
          if (rec) downloadBlobFile(rec.blob, `Crash3_Warped_Slot${slot}.state`);
        }
      });
    }

    if (els.stateImportInput) {
      els.stateImportInput.addEventListener("change", async (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f || !nostalInstance) return;
        try {
          await nostalInstance.loadState(f);
          setStatus(`Save State "${f.name}" carregado diretamente no PS1!`, "ok");
        } catch (err) {
          setStatus(`Falha ao carregar Save State externo: ${err.message}`, "error");
        }
        e.target.value = "";
      });
    }

    wireTouchOverlay();
    wireGlobalKeyboardHelpers();
    updateToolbarState(false);
    updateTelemetryHud();
    applyStageVisualSettings();
    probeLocalServer();
    refreshVaultBanner();
    refreshRemoteBanner();
    refreshMemcardBadge();
    refreshStateSlotsUI();
  }

  root.PSXEmulatorBridge = {
    mount,
    shutdown,
    bootFromLocalServer,
    bootFromVault,
    bootFromRemoteUrl,
    handleSelectedFiles,
    syncMemcardToVault,
    enterFullscreen,
    exitFullscreen,
    toggleFullscreen,
    setScreenLock,
    saveStateToSlot: async (slot = 1) => {
      if (!nostalInstance || !Vault()) throw new Error("Emulador não está em execução.");
      const thumb = await captureLiveThumbnail();
      const { state } = await nostalInstance.saveState();
      const meta = await Vault().saveStateSlot(slot, state, thumb, activeGameName);
      await refreshStateSlotsUI();
      return meta;
    },
    loadStateFromSlot: async (slot = 1) => {
      if (!nostalInstance || !Vault()) throw new Error("Emulador não está em execução.");
      const rec = await Vault().loadStateSlot(slot);
      if (!rec) throw new Error(`Slot ${slot} vazio.`);
      await nostalInstance.loadState(rec.blob);
      return rec;
    },
    exportMemcardBytes: async () => {
      if (nostalInstance) {
        const b = await syncMemcardToVault(true);
        if (b) return new Uint8Array(await b.arrayBuffer());
      }
      if (Vault()) {
        const mc = await Vault().loadMemcard();
        if (mc) return mc.bytes;
      }
      return null;
    },
    pressButton: (btn, down) => {
      if (!nostalInstance) return;
      if (down) nostalInstance.pressDown(btn);
      else nostalInstance.pressUp(btn);
    },
    getStatus: () => ({
      running: Boolean(nostalInstance),
      paused: isPaused,
      booting: isBooting,
      localAvailable: Boolean(localInfo && localInfo.available),
      primaryRom: localInfo?.primary_rom?.name || null,
      launchMode: localInfo?.launch_mode || null,
      runtimeMode,
      activeBiosLabel,
      activeGameName,
      fps: fpsCounter.value,
      isTouchDevice,
      isFullscreen: isFullscreenActive,
      isPseudoFullscreen,
      isCssLandscape,
      isScreenLocked,
      canvasSize: activeCanvas ? { width: activeCanvas.width, height: activeCanvas.height } : null,
    }),
  };
})(typeof window !== "undefined" ? window : globalThis);
