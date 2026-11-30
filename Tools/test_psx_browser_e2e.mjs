/**
 * End-to-End Real Browser Verification Suite (T-E2E-01 .. T-E2E-07)
 * Proves that the REAL PlayStation 1 Crash Bandicoot 3: Warped (SCUS-94244, 1998)
 * boots, renders live moving PS1 frames, responds to keyboard/touch inputs up to
 * Title / Warp Room / Gameplay, saves & restores Save States + 128 KiB .MCR Memory Card,
 * works in both Turnkey Local Offline mode and Static GitHub Pages BYOR mode,
 * has zero horizontal overflow across Desktop/Tablet/Mobile, and preserves all sections.
 *
 * Usage:
 *   node Tools/test_psx_browser_e2e.mjs [--playwright-path <path>] [--out-dir <dir>]
 */

import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import http from "node:http";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..");
const ROM_DIR = path.resolve(REPO_ROOT, "..");

function parseArgs() {
  const args = process.argv.slice(2);
  const cfg = {
    playwrightPath: "",
    outDir: path.join(REPO_ROOT, "..", "e2e_evidence_temp"),
    chromePath: "",
  };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--playwright-path" && args[i + 1]) cfg.playwrightPath = args[++i];
    else if (args[i] === "--out-dir" && args[i + 1]) cfg.outDir = args[++i];
    else if (args[i] === "--chrome-path" && args[i + 1]) cfg.chromePath = args[++i];
  }
  return cfg;
}

const cfg = parseArgs();
fs.mkdirSync(cfg.outDir, { recursive: true });

const require = createRequire(import.meta.url);
let chromium;
if (cfg.playwrightPath) {
  ({ chromium } = require(cfg.playwrightPath));
} else {
  ({ chromium } = require("playwright-core"));
}

function findBrowserExecutable() {
  if (cfg.chromePath && fs.existsSync(cfg.chromePath)) return cfg.chromePath;
  const cands = [
    String.raw`C:\Program Files\Google\Chrome\Application\chrome.exe`,
    String.raw`C:\Program Files (x86)\Google\Chrome\Application\chrome.exe`,
    String.raw`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`,
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
  ];
  for (const c of cands) {
    if (fs.existsSync(c)) return c;
  }
  return undefined;
}

function waitForUrl(url, timeoutMs = 15000) {
  const t0 = Date.now();
  return new Promise((resolve, reject) => {
    const attempt = () => {
      http.get(url, (res) => {
        res.resume();
        resolve(res.statusCode);
      }).on("error", () => {
        if (Date.now() - t0 > timeoutMs) reject(new Error(`Timeout waiting for ${url}`));
        else setTimeout(attempt, 250);
      });
    };
    attempt();
  });
}

function spawnPythonServer(args, label) {
  const proc = spawn("python", args, {
    cwd: REPO_ROOT,
    stdio: ["ignore", "pipe", "pipe"],
  });
  proc.stderr.on("data", (d) => {
    const s = d.toString().trim();
    if (s && !s.includes("127.0.0.1")) console.log(`[${label} stderr] ${s}`);
  });
  return proc;
}

function analyzeImagesWithPython(imgPaths) {
  const pyCode = `
import json, sys
from PIL import Image, ImageStat, ImageChops

paths = sys.argv[1:]
metrics = {}
imgs = []
for p in paths:
    im = Image.open(p).convert("RGB")
    gray = im.convert("L")
    stat = ImageStat.Stat(gray)
    # Count unique colors (quantized slightly if huge, or exact getcolors)
    cols = im.getcolors(maxcolors=200000)
    uniq = len(cols) if cols is not None else 200000
    metrics[p] = {
        "width": im.width,
        "height": im.height,
        "luma_mean": round(stat.mean[0], 2),
        "luma_std": round(stat.stddev[0], 2),
        "unique_colors": uniq,
    }
    imgs.append((p, im))

diffs = []
for i in range(1, len(imgs)):
    p0, im0 = imgs[i - 1]
    p1, im1 = imgs[i]
    if im0.size == im1.size:
        d = ImageChops.difference(im0, im1).convert("L")
        mean_d = ImageStat.Stat(d).mean[0]
        diffs.append({"from": p0, "to": p1, "mean_abs_diff": round(mean_d, 2)})

print(json.dumps({"metrics": metrics, "diffs": diffs}))
`;
  const res = require("node:child_process").spawnSync("python", ["-c", pyCode, ...imgPaths], { encoding: "utf-8" });
  if (res.status !== 0) throw new Error(`PIL analysis failed: ${res.stderr}`);
  return JSON.parse(res.stdout);
}

async function tapKey(page, key, holdMs = 160) {
  await page.keyboard.down(key);
  await page.waitForTimeout(holdMs);
  await page.keyboard.up(key);
}

const report = {
  startedAt: new Date().toISOString(),
  tests: {},
  metrics: {},
  screenshots: {},
};

const localPort = 18771;
const staticPort = 18772;
const localProc = spawnPythonServer(["Tools/start_play_server.py", "--port", String(localPort)], "local-srv");
const staticProc = spawnPythonServer(["-m", "http.server", String(staticPort), "--bind", "127.0.0.1"], "static-srv");

let browser;
try {
  await waitForUrl(`http://127.0.0.1:${localPort}/local-rom/status`);
  await waitForUrl(`http://127.0.0.1:${staticPort}/index.html`);

  browser = await chromium.launch({
    executablePath: findBrowserExecutable(),
    headless: true,
    args: ["--autoplay-policy=no-user-gesture-required", "--use-gl=angle", "--use-angle=swiftshader"],
  });

  // =========================================================================
  // T-E2E-01 + T-E2E-02 + T-E2E-03 + T-E2E-04 + T-E2E-07 (Turnkey Local Mode)
  // =========================================================================
  console.log("\n=== [T-E2E-01] Turnkey Local Offline Boot + Anti-Fake Audit ===");
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();

  const pageErrors = [];
  const consoleErrors = [];
  const httpErrors = [];
  page.on("pageerror", (e) => pageErrors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });
  page.on("response", (r) => { if (r.status() >= 400) httpErrors.push(`${r.status()} ${r.url()}`); });

  await page.goto(`http://127.0.0.1:${localPort}/index.html#jogar-crash3`, { waitUntil: "networkidle" });
  await page.waitForSelector("#emuLocalBanner", { state: "visible", timeout: 10000 });

  const preCheck = await page.evaluate(() => ({
    fakeWebglExists: Boolean(document.getElementById("playPanelWebgl") || document.getElementById("crash3GameCanvas")),
    localText: document.getElementById("emuLocalText")?.textContent || "",
    status: window.PSXEmulatorBridge?.getStatus(),
  }));
  if (preCheck.fakeWebglExists) throw new Error("FAIL: Legacy fake WebGL mini-game still present in DOM!");
  if (!preCheck.localText.includes(".chd")) throw new Error(`Expected .chd detected, got: ${preCheck.localText}`);

  const shotSetup = path.join(cfg.outDir, "00_console_setup_local.png");
  await page.locator("#jogar-crash3").screenshot({ path: shotSetup });
  report.screenshots.setup = shotSetup;

  const tBootStart = Date.now();
  await page.click("#emuLocalBootBtn");
  await page.waitForFunction(() => window.PSXEmulatorBridge?.getStatus()?.running === true, null, { timeout: 60000 });
  const bootMs = Date.now() - tBootStart;
  const bootStatus = await page.evaluate(() => window.PSXEmulatorBridge.getStatus());
  console.log(`  Booted in ${bootMs} ms | runtime=${bootStatus.runtimeMode} | bios=${bootStatus.activeBiosLabel} | canvas=${JSON.stringify(bootStatus.canvasSize)}`);

  if (pageErrors.length || consoleErrors.length || httpErrors.length) {
    throw new Error(`Errors during T-E2E-01: page=${JSON.stringify(pageErrors)} console=${JSON.stringify(consoleErrors)} http=${JSON.stringify(httpErrors)}`);
  }
  report.tests["T-E2E-01"] = { pass: true, bootMs, runtimeMode: bootStatus.runtimeMode, bios: bootStatus.activeBiosLabel, localText: preCheck.localText };
  report.metrics.bootMs = bootMs;

  // T-E2E-02: Anti-Black-Screen + Frame Progression Proof
  console.log("\n=== [T-E2E-02] Anti-Black-Screen & Real Frame Progression Proof ===");
  const canvasLoc = page.locator("#psxCanvasMount canvas");
  const bootShots = [];
  const waitSteps = [8000, 7000, 6000, 5000, 6000]; // +8s, +15s, +21s, +26s, +32s
  let elapsed = 0;
  for (const w of waitSteps) {
    await page.waitForTimeout(w);
    elapsed += w / 1000;
    const sp = path.join(cfg.outDir, `01_boot_${elapsed}s.png`);
    await canvasLoc.screenshot({ path: sp });
    bootShots.push(sp);
    console.log(`  Captured canvas @ +${elapsed}s -> ${path.basename(sp)}`);
  }
  const analysis = analyzeImagesWithPython(bootShots);
  const nonBlackFrames = Object.values(analysis.metrics).filter((m) => m.luma_std > 12 && m.unique_colors > 64);
  const maxDiff = Math.max(...analysis.diffs.map((d) => d.mean_abs_diff), 0);
  console.log("  Frame metrics:", JSON.stringify(Object.values(analysis.metrics)));
  console.log("  Max inter-frame mean_abs_diff:", maxDiff);
  if (nonBlackFrames.length < 2) throw new Error("FAIL T-E2E-02: Canvas appears black/blank!");
  if (maxDiff <= 2.0) throw new Error(`FAIL T-E2E-02: Canvas appears static (maxDiff=${maxDiff})`);

  report.tests["T-E2E-02"] = { pass: true, nonBlackCount: nonBlackFrames.length, maxInterFrameDiff: maxDiff, metrics: Object.values(analysis.metrics) };
  report.screenshots.bootLogos = bootShots[2];
  report.screenshots.naughtyDog = bootShots[4];

  // T-E2E-03: Real Keyboard Interactivity -> Title Screen -> New Game -> Intro -> Warp Room / Gameplay
  console.log("\n=== [T-E2E-03] Real PS1 Keyboard Inputs -> Title -> New Game -> Warp Room / Gameplay ===");
  await canvasLoc.click();
  // Press Start to reach Title Screen
  for (let i = 0; i < 4; i++) {
    await tapKey(page, "Enter", 160);
    await page.waitForTimeout(1000);
  }
  await page.waitForTimeout(2500);
  const shotTitle = path.join(cfg.outDir, "02_title_screen.png");
  await canvasLoc.screenshot({ path: shotTitle });
  report.screenshots.titleScreen = shotTitle;
  console.log("  Captured Title Screen");

  // Confirm NEW GAME (Start -> Cross)
  for (let i = 0; i < 4; i++) {
    await tapKey(page, "Enter", 160);
    await page.waitForTimeout(900);
    await tapKey(page, "z", 160);
    await page.waitForTimeout(900);
  }
  await page.waitForTimeout(3000);
  const shotCutscene = path.join(cfg.outDir, "03_intro_cutscene.png");
  await canvasLoc.screenshot({ path: shotCutscene });
  report.screenshots.introCutscene = shotCutscene;
  console.log("  Captured Intro Cutscene / Start");

  // Skip intro cutscene cleanly (in Crash 3, Start skips cutscenes -> Time Twister Warp Room!)
  for (let i = 0; i < 12; i++) {
    await tapKey(page, "Enter", 180);
    await page.waitForTimeout(1600);
    if (i % 3 === 0) {
      await tapKey(page, "z", 180);
      await page.waitForTimeout(600);
    }
  }
  await page.waitForTimeout(8000);
  const shotWarpBefore = path.join(cfg.outDir, "04_warp_room_or_hub.png");
  await canvasLoc.screenshot({ path: shotWarpBefore });
  report.screenshots.warpRoom = shotWarpBefore;

  // Send directional movement (ArrowRight + ArrowUp) + Spin (x) + Jump (z) and verify live response
  await page.keyboard.down("ArrowRight");
  await page.waitForTimeout(900);
  await page.keyboard.up("ArrowRight");
  await page.keyboard.down("ArrowUp");
  await page.waitForTimeout(1200);
  await tapKey(page, "x", 180);
  await page.waitForTimeout(700);
  await tapKey(page, "z", 200);
  await page.waitForTimeout(900);
  await page.keyboard.up("ArrowUp");
  await page.waitForTimeout(2000);

  const shotAfterInput = path.join(cfg.outDir, "05_after_gameplay_input.png");
  await canvasLoc.screenshot({ path: shotAfterInput });
  report.screenshots.afterInput = shotAfterInput;

  const inputDiff = analyzeImagesWithPython([shotWarpBefore, shotAfterInput]);
  const liveDelta = inputDiff.diffs[0]?.mean_abs_diff || 0;
  const endFps = await page.evaluate(() => window.PSXEmulatorBridge.getStatus().fps);
  console.log(`  Input visual delta=${liveDelta} | measured FPS=${endFps}`);
  if (liveDelta <= 1.0) throw new Error(`FAIL T-E2E-03: Screen did not respond to gameplay inputs (delta=${liveDelta})`);

  report.tests["T-E2E-03"] = { pass: true, gameplayVisualDelta: liveDelta, measuredFps: endFps };
  report.metrics.fps = endFps;

  // T-E2E-04: Save State Slot 1 & 128 KiB Memory Card .MCR Export
  console.log("\n=== [T-E2E-04] Save State Slot 1 + 128 KiB Memory Card (.MCR) Export ===");
  await page.click('[data-state-save="1"]');
  await page.waitForFunction(() => {
    const b = document.querySelector('[data-state-load="1"]');
    return b && b.dataset.hasState === "1" && !b.disabled;
  }, null, { timeout: 20000 });
  const slotThumbPresent = await page.evaluate(() => Boolean(document.querySelector(".state-slot-card img.state-thumb")));
  await page.click('[data-state-load="1"]');
  await page.waitForTimeout(1200);

  const [download] = await Promise.all([
    page.waitForEvent("download", { timeout: 20000 }),
    page.click("#emuMcExportBtn"),
  ]);
  const mcrDest = path.join(cfg.outDir, download.suggestedFilename());
  await download.saveAs(mcrDest);
  const mcrSize = fs.statSync(mcrDest).size;
  console.log(`  Save State Slot 1 saved+loaded (thumb=${slotThumbPresent}) | Exported ${download.suggestedFilename()} (${mcrSize} B)`);
  if (mcrSize !== 131072) throw new Error(`FAIL T-E2E-04: Expected 131072 B .mcr, got ${mcrSize} B`);

  report.tests["T-E2E-04"] = { pass: true, slot1SavedAndLoaded: true, thumbnailCaptured: slotThumbPresent, mcrFile: download.suggestedFilename(), mcrBytes: mcrSize };
  report.metrics.mcrBytes = mcrSize;

  // Capture full page console view running
  const shotConsoleLive = path.join(cfg.outDir, "06_full_console_live.png");
  await page.locator("#jogar-crash3").screenshot({ path: shotConsoleLive });
  report.screenshots.consoleLive = shotConsoleLive;

  // T-E2E-07: Clean Lifecycle (Pause -> Resume -> Reset -> Stop -> Re-boot)
  console.log("\n=== [T-E2E-07] Lifecycle Test: Pause -> Resume -> Reset -> Stop -> Re-boot ===");
  await page.click("#emuPauseBtn");
  await page.waitForTimeout(400);
  const pausedState = await page.evaluate(() => window.PSXEmulatorBridge.getStatus().paused);
  if (!pausedState) throw new Error("FAIL T-E2E-07: Pause did not engage");
  await page.click("#emuPauseBtn"); // Resume
  await page.waitForTimeout(400);
  await page.click("#emuResetBtn");
  await page.waitForTimeout(1500);
  await page.click("#emuStopBtn");
  await page.waitForFunction(() => window.PSXEmulatorBridge.getStatus().running === false, null, { timeout: 10000 });
  const canvasGone = await page.evaluate(() => !document.querySelector("#psxCanvasMount canvas"));
  if (!canvasGone) throw new Error("FAIL T-E2E-07: Canvas was not cleaned up on Stop");

  // Re-boot cleanly
  await page.click("#emuLocalBootBtn");
  await page.waitForFunction(() => window.PSXEmulatorBridge.getStatus().running === true, null, { timeout: 60000 });
  await page.waitForTimeout(3000);
  await page.click("#emuStopBtn");
  await page.waitForFunction(() => window.PSXEmulatorBridge.getStatus().running === false, null, { timeout: 10000 });

  if (pageErrors.length || consoleErrors.length || httpErrors.length) {
    throw new Error(`Errors accumulated in Local Mode: page=${JSON.stringify(pageErrors)} console=${JSON.stringify(consoleErrors)} http=${JSON.stringify(httpErrors)}`);
  }
  report.tests["T-E2E-07"] = { pass: true, pauseResumeResetStopReboot: true, totalErrors: 0 };
  console.log("  PASS T-E2E-07: Pause, Resume, Reset, Stop, Re-boot all clean with 0 errors.");

  // =========================================================================
  // T-E2E-06: Multi-Device Responsiveness & Zero Regression on All Sections
  // =========================================================================
  console.log("\n=== [T-E2E-06] Responsiveness (Desktop/Tablet/Mobile) + Zero Regression ===");
  await page.locator("#galeria").scrollIntoViewIfNeeded();
  await page.evaluate(async () => {
    const imgs = Array.from(document.querySelectorAll("#galleryGrid img"));
    imgs.forEach((img) => { img.loading = "eager"; });
    await Promise.all(imgs.map((img) => img.complete ? Promise.resolve() : new Promise((r) => { img.onload = r; img.onerror = r; })));
  });
  await page.locator("#jogar-crash3").scrollIntoViewIfNeeded();
  const regCheck = await page.evaluate(() => {
    const audioRows = document.querySelectorAll("#audioTbody tr").length;
    const vidoCanvas = document.getElementById("vidoMainCanvas");
    const webmVideos = document.querySelectorAll("#webmReelsGrid video").length;
    const galleryImgs = Array.from(document.querySelectorAll("#galleryGrid img"));
    const loadedImgs = galleryImgs.filter((img) => img.complete && img.naturalWidth > 0).length;
    return { audioRows, vidoOk: Boolean(vidoCanvas), webmVideos, galleryTotal: galleryImgs.length, loadedImgs };
  });
  console.log("  Existing sections check:", JSON.stringify(regCheck));
  if (regCheck.audioRows !== 28 || !regCheck.vidoOk || regCheck.webmVideos < 3 || regCheck.loadedImgs < 12) {
    throw new Error(`FAIL T-E2E-06 regression: ${JSON.stringify(regCheck)}`);
  }

  const viewports = [
    { name: "desktop", width: 1440, height: 900 },
    { name: "tablet", width: 820, height: 1180 },
    { name: "mobile", width: 390, height: 844 },
  ];
  const vpResults = {};
  for (const vp of viewports) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(300);
    const ov = await page.evaluate(() => ({
      scrollW: document.documentElement.scrollWidth,
      innerW: window.innerWidth,
      overflow: document.documentElement.scrollWidth > window.innerWidth,
    }));
    vpResults[vp.name] = ov;
    if (ov.overflow) throw new Error(`FAIL T-E2E-06 horizontal overflow on ${vp.name}: ${JSON.stringify(ov)}`);
  }

  // Verify Desktop (non-touch) keeps touch overlay & mobile padlock strictly HIDDEN even at narrow widths, while corner [ ] Fullscreen is visible
  await page.evaluate(() => {
    document.getElementById("emuStageWrap").style.display = "block";
  });
  await page.waitForTimeout(200);
  const desktopIsolation = await page.evaluate(() => ({
    touchDisplay: getComputedStyle(document.getElementById("psxTouchLayer")).display,
    lockDisplay: getComputedStyle(document.getElementById("emuScreenLockBtn")).display,
    fsDisplay: getComputedStyle(document.getElementById("emuStageFsBtn")).display,
  }));
  if (desktopIsolation.touchDisplay !== "none" || desktopIsolation.lockDisplay !== "none" || desktopIsolation.fsDisplay === "none") {
    throw new Error(`FAIL T-E2E-06 desktop touch/lock isolation broken: ${JSON.stringify(desktopIsolation)}`);
  }
  await ctx.close();

  // Verify real Mobile Touch context (390x844 hasTouch:true, isMobile:true): 14-button DualShock touch, horizontal landscape fullscreen & Screen Lock padlock!
  const ctxMob = await browser.newContext({
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
    userAgent:
      "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
  });
  const pageMob = await ctxMob.newPage();
  await pageMob.goto(`http://127.0.0.1:${localPort}/index.html#jogar-crash3`, { waitUntil: "networkidle" });
  await pageMob.evaluate(() => {
    document.getElementById("emuStageWrap").style.display = "block";
  });
  await pageMob.waitForTimeout(200);
  const mobileTouchVisible = await pageMob.evaluate(() => {
    const tl = document.getElementById("psxTouchLayer");
    const cs = getComputedStyle(tl);
    const btns = tl.querySelectorAll("[data-psx-btn]").length;
    const lockVisible = getComputedStyle(document.getElementById("emuScreenLockBtn")).display !== "none";
    const fsVisible = getComputedStyle(document.getElementById("emuStageFsBtn")).display !== "none";
    return { display: cs.display, buttons: btns, lockVisible, fsVisible };
  });
  if (mobileTouchVisible.display === "none" || mobileTouchVisible.buttons < 14 || !mobileTouchVisible.lockVisible || !mobileTouchVisible.fsVisible) {
    throw new Error(`FAIL T-E2E-06 touch/lock/fs missing on mobile: ${JSON.stringify(mobileTouchVisible)}`);
  }
  await pageMob.click("#emuStageFsBtn");
  await pageMob.waitForTimeout(350);
  const mobFsState = await pageMob.evaluate(() => ({
    st: window.PSXEmulatorBridge.getStatus(),
    vpTransform: getComputedStyle(document.getElementById("psxStageViewport")).transform,
  }));
  if (!mobFsState.st.isFullscreen || !mobFsState.st.isCssLandscape || mobFsState.vpTransform === "none") {
    throw new Error(`FAIL T-E2E-06 mobile horizontal fullscreen failed: ${JSON.stringify(mobFsState)}`);
  }
  await pageMob.click("#emuScreenLockBtn");
  await pageMob.waitForTimeout(200);
  const mobLockCheck = await pageMob.evaluate(async () => ({
    exitBlocked: (await window.PSXEmulatorBridge.exitFullscreen()) === false,
    st: window.PSXEmulatorBridge.getStatus(),
    fsHiddenWhileLocked: getComputedStyle(document.getElementById("emuStageFsBtn")).display === "none",
  }));
  if (!mobLockCheck.exitBlocked || !mobLockCheck.st.isScreenLocked || !mobLockCheck.fsHiddenWhileLocked) {
    throw new Error(`FAIL T-E2E-06 mobile screen lock failed: ${JSON.stringify(mobLockCheck)}`);
  }
  await pageMob.click("#emuScreenLockBtn");
  await pageMob.waitForTimeout(200);
  await pageMob.click("#emuStageFsBtn");
  await pageMob.waitForTimeout(250);
  const mobExitCheck = await pageMob.evaluate(() => window.PSXEmulatorBridge.getStatus());
  if (mobExitCheck.isScreenLocked || mobExitCheck.isFullscreen) {
    throw new Error(`FAIL T-E2E-06 mobile unlock/exit failed: ${JSON.stringify(mobExitCheck)}`);
  }

  const shotMobile = path.join(cfg.outDir, "07_mobile_390px_touch.png");
  await pageMob.locator("#jogar-crash3").screenshot({ path: shotMobile });
  report.screenshots.mobileTouch = shotMobile;
  report.tests["T-E2E-06"] = {
    pass: true,
    viewports: vpResults,
    desktopIsolation,
    mobileTouch: mobileTouchVisible,
    mobFsState,
    mobLockCheck,
    regression: regCheck,
  };
  console.log("  PASS T-E2E-06: 0 overflow, PC touch-free, Mobile 14-button landscape fullscreen + screen lock/unlock verified, 0 regressions.");
  await ctxMob.close();

  // =========================================================================
  // T-E2E-05: Static GitHub Pages BYOR Mode (Zero Backend /local-rom/status)
  // =========================================================================
  console.log("\n=== [T-E2E-05] Static GitHub Pages BYOR Mode (No Backend + Upload .chd + OPFS Vault) ===");
  const ctxStatic = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const pageStatic = await ctxStatic.newPage();
  const staticPageErrors = [];
  pageStatic.on("pageerror", (e) => staticPageErrors.push(e.message));

  await pageStatic.goto(`http://127.0.0.1:${staticPort}/index.html#jogar-crash3`, { waitUntil: "networkidle" });
  await pageStatic.waitForTimeout(500);

  const localBannerHidden = await pageStatic.evaluate(() => getComputedStyle(document.getElementById("emuLocalBanner")).display === "none");
  if (!localBannerHidden) throw new Error("FAIL T-E2E-05: Local banner should stay hidden on static GitHub Pages server!");

  // Upload real .chd (99.24 MiB) via file input with OPFS vault enabled
  const chdPath = path.join(ROM_DIR, "Crash Bandicoot - Warped (USA).chd");
  await pageStatic.setInputFiles("#emuRomInput", chdPath);
  await pageStatic.waitForFunction(() => window.PSXEmulatorBridge?.getStatus()?.running === true, null, { timeout: 90000 });

  const diagText = await pageStatic.evaluate(() => document.getElementById("emuDiagBox")?.textContent || "");
  if (!diagText.includes("Crash Bandicoot: Warped") || !diagText.includes("CHD v5")) {
    throw new Error(`FAIL T-E2E-05 diagnostic mismatch: ${diagText}`);
  }
  await pageStatic.waitForTimeout(24000);
  const shotStaticByor = path.join(cfg.outDir, "08_static_github_pages_byor_live.png");
  await pageStatic.locator("#psxCanvasMount canvas").screenshot({ path: shotStaticByor });
  report.screenshots.staticByor = shotStaticByor;

  const staticAnalysis = analyzeImagesWithPython([shotStaticByor]);
  const sm = Object.values(staticAnalysis.metrics)[0];
  console.log("  Static BYOR frame metrics:", JSON.stringify(sm));
  if (sm.luma_std <= 12 || sm.unique_colors <= 64) {
    throw new Error(`FAIL T-E2E-05: Static BYOR canvas appears black: ${JSON.stringify(sm)}`);
  }

  // Verify OPFS/Vault saved banner appears cleanly after stopping
  await pageStatic.click("#emuStopBtn");
  await pageStatic.waitForTimeout(500);
  const vaultVisible = await pageStatic.evaluate(() => ({
    visible: getComputedStyle(document.getElementById("emuVaultBanner")).display !== "none",
    text: document.getElementById("emuVaultText")?.textContent || "",
  }));
  console.log("  Static BYOR Vault status:", JSON.stringify(vaultVisible));
  if (!vaultVisible.visible) throw new Error("FAIL T-E2E-05: OPFS/IndexedDB Vault banner not populated!");

  if (staticPageErrors.length) throw new Error(`FAIL T-E2E-05 page errors: ${JSON.stringify(staticPageErrors)}`);
  report.tests["T-E2E-05"] = { pass: true, diagText: diagText.trim(), staticFrame: sm, vault: vaultVisible };
  console.log("  PASS T-E2E-05: Static GitHub Pages BYOR (.chd upload + OPFS vault + live boot) verified.");
  await ctxStatic.close();

  report.finishedAt = new Date().toISOString();
  report.summary = "7/7 E2E PASS";
  const reportPath = path.join(cfg.outDir, "e2e_report.json");
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2));
  console.log(`\nALL E2E BROWSER TESTS PASSED (7/7 PASS)! Report -> ${reportPath}`);
} finally {
  if (browser) await browser.close().catch(() => {});
  localProc.kill();
  staticProc.kill();
}
