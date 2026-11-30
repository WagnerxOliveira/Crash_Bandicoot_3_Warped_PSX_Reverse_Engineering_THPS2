"""Automated Unit, Static, Server Security, Disc Inspector & Legal Git Audit Suite
(T-UNIT-01 .. T-UNIT-04) for Crash Bandicoot 3: Warped (PS1 Real WASM).
"""

from __future__ import annotations

import http.client
import json
import py_compile
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ROM_DIR = REPO_ROOT.parent

sys.path.insert(0, str(REPO_ROOT / "Tools"))
import prepare_crash3_disc  # noqa: E402
import start_play_server  # noqa: E402


def run_t_unit_01() -> None:
    print("[T-UNIT-01] Checking Python syntax (py_compile) & JavaScript syntax (node --check)...")
    py_files = sorted((REPO_ROOT / "Tools").glob("*.py"))
    assert py_files, "No Python scripts found in Tools/"
    for p in py_files:
        py_compile.compile(str(p), doraise=True)
    js_files = sorted((REPO_ROOT / "web" / "js").glob("*.js"))
    assert js_files, "No JS files found in web/js/"
    for j in js_files:
        res = subprocess.run(["node", "--check", str(j)], capture_output=True, text=True)
        assert res.returncode == 0, f"JS syntax error in {j.name}: {res.stderr}"
    print(f"  PASS: {len(py_files)} Python scripts + {len(js_files)} JS modules clean.")


def run_t_unit_02() -> None:
    print("[T-UNIT-02] Testing Tools/start_play_server.py (Status, HEAD/GET Range 206, 403 Security, .zip & .cue+.bin)...")
    handler = start_play_server.make_handler(REPO_ROOT, ROM_DIR, enable_coi=False)
    srv = start_play_server.ThreadedServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        # 1. /local-rom/status
        conn.request("GET", "/local-rom/status")
        r = conn.getresponse()
        body = json.loads(r.read().decode("utf-8"))
        assert r.status == 200, f"Expected 200, got {r.status}"
        assert body["available"] is True, "Expected local ROM available"
        assert body["launch_mode"] == "chd", f"Expected chd priority, got {body['launch_mode']}"
        assert body["runtime_offline_ready"] is True, "Expected offline WASM runtime ready"
        assert body["bundled_openbios"] and body["bundled_openbios"]["size"] == 524288

        # 2. HEAD + GET Range 206 on .bin sector 0 (2352 bytes)
        bin_url = "/local-rom/Crash%20Bandicoot%20-%20Warped%20(USA).bin"
        conn.request("HEAD", bin_url, headers={"Range": "bytes=0-2351"})
        rh = conn.getresponse()
        rh.read()
        assert rh.status == 206, f"HEAD Range expected 206, got {rh.status}"
        assert rh.getheader("Content-Length") == "2352"
        assert (rh.getheader("Content-Range") or "").startswith("bytes 0-2351/")

        conn.request("GET", bin_url, headers={"Range": "bytes=0-2351"})
        rg = conn.getresponse()
        s0 = rg.read()
        assert rg.status == 206, f"GET Range expected 206, got {rg.status}"
        assert len(s0) == 2352, f"Expected 2352 bytes, got {len(s0)}"
        assert s0[:12] == b"\x00" + (b"\xff" * 10) + b"\x00", "Invalid MODE2/2352 sync header"

        # 3. Path traversal & disallowed extension -> 403
        for bad_path in ("/local-rom/..%2F..%2Fwindows/win.ini", "/local-rom/README.md", "/local-rom/evil.py"):
            conn.request("GET", bad_path)
            rb = conn.getresponse()
            rb.read()
            assert rb.status == 403, f"Expected 403 for {bad_path}, got {rb.status}"
        conn.close()
    finally:
        srv.shutdown()
        srv.server_close()

    # 4. Temp dir tests: .zip must return 200 (fixing old 403 bug), and .cue+.bin pairing
    with tempfile.TemporaryDirectory(prefix="psx_srv_test_") as td:
        td_path = Path(td)
        (td_path / "test_game.zip").write_bytes(b"PK\x03\x04dummyzipdata")
        h2 = start_play_server.make_handler(REPO_ROOT, td_path)
        s2 = start_play_server.ThreadedServer(("127.0.0.1", 0), h2)
        p2 = s2.server_address[1]
        threading.Thread(target=s2.serve_forever, daemon=True).start()
        try:
            c2 = http.client.HTTPConnection("127.0.0.1", p2, timeout=10)
            c2.request("GET", "/local-rom/test_game.zip")
            rz = c2.getresponse()
            zdata = rz.read()
            assert rz.status == 200 and zdata.startswith(b"PK\x03\x04"), f".zip failed: {rz.status}"

            # Now add .cue + .bin pair and verify cue+bin priority over zip
            (td_path / "Crash3.bin").write_bytes(b"\x00" * (2 * 1024 * 1024))
            (td_path / "Crash3.cue").write_text('FILE "Crash3.bin" BINARY\r\n  TRACK 01 MODE2/2352\r\n    INDEX 01 00:00:00\r\n', encoding="utf-8")
            c2.request("GET", "/local-rom/status")
            rst = c2.getresponse()
            st = json.loads(rst.read().decode("utf-8"))
            assert st["launch_mode"] == "cue+bin", f"Expected cue+bin, got {st['launch_mode']}"
            assert len(st["paired_files"]) == 2
            c2.close()
        finally:
            s2.shutdown()
            s2.server_close()

    print("  PASS: Server status, HEAD/GET Range 206, 403 security, .zip fix, and .cue+.bin pairing verified.")


def run_t_unit_03() -> None:
    print("[T-UNIT-03] Testing Disc Forensic Inspector (Python + Node JS module) & OpenBIOS...")
    bin_path = ROM_DIR / "Crash Bandicoot - Warped (USA).bin"
    chd_path = ROM_DIR / "Crash Bandicoot - Warped (USA).chd"
    openbios_path = REPO_ROOT / "web" / "assets" / "bios" / "openbios.bin"

    binfo = prepare_crash3_disc.inspect_bin_disc(bin_path)
    assert binfo["iso_valid"] and binfo["is_crash3_usa"] and binfo["exact_sector_multiple"]
    assert binfo["boot_exe"].upper().startswith("SCUS_942.44")

    cinfo = prepare_crash3_disc.inspect_chd_header(chd_path)
    assert cinfo["valid"] and cinfo["version"] == 5 and cinfo["size_bytes"] < 110_000_000

    # Test web/js/psx_disc_inspector.js directly under Node 24
    node_script = r"""
const fs = require("fs");
const path = require("path");
require(process.argv[1]);
const I = globalThis.PSXDiscInspector;

function fileFromDisk(fp) {
  const buf = fs.readFileSync(fp);
  const b = new Blob([buf]);
  b.name = path.basename(fp);
  return b;
}

(async () => {
  // 1. Real CHD inspection
  const chd = fileFromDisk(process.argv[2]);
  const rChd = await I.inspectDiscSelection([chd]);
  if (!rChd.ok || rChd.mode !== "chd" || !rChd.meta.isCrash3) throw new Error("CHD inspect failed: " + JSON.stringify(rChd));

  // 2. Real standalone .bin -> auto synthetic .cue + SCUS_942.44 detection (read only first 256 KiB slice for speed)
  const fd = fs.openSync(process.argv[3], "r");
  const headBuf = Buffer.alloc(256 * 1024);
  fs.readSync(fd, headBuf, 0, headBuf.length, 0);
  fs.closeSync(fd);
  const fakeBin = new Blob([headBuf, Buffer.alloc(1024 * 1024)]); // >1 MiB
  fakeBin.name = "Crash Bandicoot - Warped (USA).bin";
  const rBin = await I.inspectDiscSelection([fakeBin]);
  if (!rBin.ok || rBin.mode !== "bin+synthetic-cue" || !rBin.meta.isCrash3 || rBin.launchFiles.length !== 2) {
    throw new Error("BIN synthetic cue failed: " + JSON.stringify(rBin));
  }

  // 3. Mismatched .cue auto-rewrite
  const norm = I.normalizeCueText('FILE "OldName.bin" BINARY\r\n  TRACK 01 MODE2/2352\r\n', 'RenamedCrash.bin');
  if (!norm.rewritten || !norm.text.includes('"RenamedCrash.bin"')) throw new Error("CUE normalize failed");

  // 4. OpenBIOS MIT inspection
  const ob = fileFromDisk(process.argv[4]);
  const rOb = await I.inspectBiosFile(ob);
  if (!rOb.ok || rOb.kind !== "openbios" || rOb.size !== 524288) throw new Error("OpenBIOS inspect failed: " + JSON.stringify(rOb));

  console.log("JS_INSPECTOR_OK", JSON.stringify({ chd: rChd.summary, binSerial: rBin.meta.bootSerial, bios: rOb.label }));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    res = subprocess.run(
        [
            "node",
            "-e",
            node_script,
            str(REPO_ROOT / "web" / "js" / "psx_disc_inspector.js"),
            str(chd_path),
            str(bin_path),
            str(openbios_path),
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"JS Disc Inspector test failed:\n{res.stdout}\n{res.stderr}"
    print(" ", res.stdout.strip())
    print("  PASS: Python & JS disc/BIOS inspectors verified against real SCUS-94244 .bin, .chd, and OpenBIOS.")


def run_t_unit_04() -> None:
    print("[T-UNIT-04] Running Legal & .gitignore Audit (ZERO commercial ROMs / Sony BIOS in Git)...")
    res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    all_paths = set(tracked)
    for line in res.stdout.splitlines():
        if len(line) >= 4:
            p = line[3:].strip().strip('"')
            if " -> " in p:
                p = p.split(" -> ", 1)[1].strip('"')
            all_paths.add(p)

    forbidden_exts = {".chd", ".cue", ".pbp", ".iso", ".img", ".zip", ".mcr", ".srm", ".state", ".exe"}
    for rel in sorted(all_paths):
        full = REPO_ROOT / rel
        if not full.exists():
            continue
        ext = full.suffix.lower()
        name_l = full.name.lower()
        assert ext not in forbidden_exts, f"LEGAL VIOLATION: forbidden extension tracked/untracked: {rel}"
        assert "scph" not in name_l and "psxonpsp" not in name_l, f"LEGAL VIOLATION: Sony BIOS in Git: {rel}"
        assert "psx_runtime/" not in rel.replace("\\", "/"), f"Local runtime cache must be gitignored: {rel}"
        assert "Tools/bin/" not in rel.replace("\\", "/"), f"Tools/bin must be gitignored: {rel}"
        if ext == ".bin":
            allowed_bin = rel.replace("\\", "/") in {
                "web/assets/bios/openbios.bin",
                "web/assets/media/audio/adio_bank.bin",
                "web/assets/media/audio/sdio_bank.bin",
                "web/assets/media/audio/vab_inst_bank.bin",
                "web/assets/media/audio/midi_seq_vh_bank.bin",
                "web/assets/media/video/vido_bank.bin",
            }
            assert allowed_bin, f"Unexpected .bin visible to Git: {rel}"
        assert full.stat().st_size < 10 * 1024 * 1024, f"Oversized file (>10 MiB) in Git: {rel} ({full.stat().st_size} B)"

    print("  PASS: 0 commercial ROMs, 0 Sony BIOS, 0 executables, 0 oversized blobs in Git.")


def main() -> None:
    run_t_unit_01()
    run_t_unit_02()
    run_t_unit_03()
    run_t_unit_04()
    print("\nALL UNIT & LEGAL AUDITS PASSED (4/4 PASS)!")


if __name__ == "__main__":
    main()
