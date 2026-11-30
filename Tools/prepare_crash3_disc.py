"""Stage Utility: PlayStation 1 Disc Forensic Verifier & Lossless CHD Converter.

Validates the user's local Crash Bandicoot: Warped (USA) MODE2/2352 disc image
(SCUS-94244) outside Git and converts .cue/.bin (~272 MiB) into a single lossless
CHD v5 image (~99 MiB) via MAME chdman for 65% lower browser RAM/storage usage.

Usage:
  python Tools/prepare_crash3_disc.py
  python Tools/prepare_crash3_disc.py --rom-dir .. --download-chdman
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_BIN_DIR = REPO_ROOT / "Tools" / "bin"
MAME_RELEASE_URL = "https://github.com/mamedev/mame/releases/download/mame0289/mame0289b_x64.exe"
RAW_SYNC = b"\x00" + (b"\xff" * 10) + b"\x00"


def inspect_bin_disc(bin_path: Path) -> Dict[str, Any]:
    size = bin_path.stat().st_size
    with bin_path.open("rb") as f:
        s0 = f.read(24)
        is_raw = len(s0) >= 16 and s0[:12] == RAW_SYNC
        sector_size = 2352 if is_raw else 2048
        user_offset = 24 if is_raw else 0
        mode_byte = s0[15] if is_raw else 1
        track_mode = "MODE2/2352" if (is_raw and mode_byte == 2) else ("MODE1/2352" if is_raw else "MODE1/2048")

        f.seek(16 * sector_size + user_offset)
        pvd = f.read(2048)
        iso_valid = len(pvd) >= 256 and pvd[0] == 1 and pvd[1:6] == b"CD001"
        system_id = pvd[8:40].decode("ascii", "ignore").strip() if iso_valid else ""
        volume_id = pvd[40:72].decode("ascii", "ignore").strip() if iso_valid else ""
        boot_exe = ""
        system_cnf = ""

        if iso_valid:
            root_lba = struct.unpack_from("<I", pvd, 156 + 2)[0]
            f.seek(root_lba * sector_size + user_offset)
            rdir = f.read(2048)
            pos = 0
            while pos + 34 < len(rdir) and rdir[pos] > 0:
                rec_len = rdir[pos]
                lba = struct.unpack_from("<I", rdir, pos + 2)[0]
                flen = struct.unpack_from("<I", rdir, pos + 10)[0]
                nlen = rdir[pos + 32]
                name = rdir[pos + 33 : pos + 33 + nlen].decode("ascii", "ignore")
                if name.upper().startswith("SYSTEM.CNF") and 0 < flen <= 2048:
                    f.seek(lba * sector_size + user_offset)
                    system_cnf = f.read(flen).decode("ascii", "ignore").strip()
                    m = re.search(r"BOOT\s*=\s*cdrom:\\?([A-Z0-9_.\-;]+)", system_cnf, re.IGNORECASE)
                    if m:
                        boot_exe = m.group(1)
                    break
                pos += rec_len

    return {
        "file": str(bin_path),
        "size_bytes": size,
        "sector_size": sector_size,
        "sector_count": size // sector_size,
        "exact_sector_multiple": (size % sector_size) == 0,
        "track_mode": track_mode,
        "iso_valid": iso_valid,
        "system_id": system_id,
        "volume_id": volume_id,
        "boot_exe": boot_exe,
        "system_cnf": system_cnf,
        "is_crash3_usa": ("SCUS_942.44" in boot_exe.upper()) or (volume_id.upper() == "SCUS-94244"),
    }


def inspect_chd_header(chd_path: Path) -> Dict[str, Any]:
    with chd_path.open("rb") as f:
        hdr = f.read(124)
    magic = hdr[:8]
    if magic != b"MComprHD":
        return {"valid": False, "error": "Missing MComprHD signature"}
    header_len, version = struct.unpack_from(">II", hdr, 8)
    logical_bytes = struct.unpack_from(">Q", hdr, 32)[0] if version >= 5 and len(hdr) >= 40 else 0
    hunk_bytes = struct.unpack_from(">I", hdr, 56)[0] if version >= 5 and len(hdr) >= 60 else 0
    return {
        "valid": version >= 4,
        "file": str(chd_path),
        "size_bytes": chd_path.stat().st_size,
        "version": version,
        "header_len": header_len,
        "logical_bytes": logical_bytes,
        "hunk_bytes": hunk_bytes,
    }


def find_chdman(extra_dir: Optional[Path] = None) -> Optional[Path]:
    candidates = []
    if extra_dir:
        candidates.append(extra_dir / "chdman.exe")
        candidates.append(extra_dir / "chdman")
    candidates.extend([
        TOOLS_BIN_DIR / "chdman.exe",
        TOOLS_BIN_DIR / "chdman",
    ])
    for c in candidates:
        if c.is_file():
            return c.resolve()
    which = shutil.which("chdman")
    return Path(which).resolve() if which else None


def download_official_chdman() -> Path:
    if os.name != "nt":
        raise RuntimeError("Automatic MAME Windows SFX extraction is only supported on Windows; install mame-tools via your OS package manager.")
    TOOLS_BIN_DIR.mkdir(parents=True, exist_ok=True)
    target = TOOLS_BIN_DIR / "chdman.exe"
    if target.is_file():
        return target
    with tempfile.TemporaryDirectory(prefix="mame_chdman_") as td:
        td_path = Path(td)
        sfx_path = td_path / "mame0289b_x64.exe"
        print(f"Downloading official MAME release to extract chdman.exe ({MAME_RELEASE_URL})...")
        urllib.request.urlretrieve(MAME_RELEASE_URL, sfx_path)
        subprocess.run([str(sfx_path), f"-o{td_path}", "-y", "chdman.exe"], check=True)
        extracted = td_path / "chdman.exe"
        if not extracted.is_file():
            raise FileNotFoundError("chdman.exe was not extracted from official MAME archive.")
        shutil.copy2(extracted, target)
    return target


def ensure_cue_file(bin_path: Path) -> Path:
    cue_path = bin_path.with_suffix(".cue")
    if cue_path.is_file():
        return cue_path
    info = inspect_bin_disc(bin_path)
    cue_text = f'FILE "{bin_path.name}" BINARY\r\n  TRACK 01 {info["track_mode"]}\r\n    INDEX 01 00:00:00\r\n'
    cue_path.write_text(cue_text, encoding="utf-8")
    return cue_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Crash Bandicoot 3 PS1 disc and convert .cue/.bin to lossless .chd v5.")
    parser.add_argument("--rom-dir", type=Path, default=REPO_ROOT.parent, help="Directory containing the user's PS1 .bin/.cue (outside Git).")
    parser.add_argument("--chdman", type=Path, default=None, help="Optional explicit path to chdman executable.")
    parser.add_argument("--download-chdman", action="store_true", help="Download official MAME Windows build to Tools/bin/chdman.exe if missing.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing .chd if already present.")
    parser.add_argument("--verify-only", action="store_true", help="Inspect disc without converting.")
    args = parser.parse_args()

    rom_dir = args.rom_dir.resolve()
    bins = sorted(
        [p for p in rom_dir.glob("*.bin") if p.stat().st_size > 1024 * 1024],
        key=lambda p: ("crash" not in p.name.lower(), -p.stat().st_size),
    )
    if not bins:
        print(f"ERROR: No PlayStation 1 .bin disc image (> 1 MiB) found in {rom_dir}", file=sys.stderr)
        sys.exit(1)

    bin_path = bins[0]
    disc_info = inspect_bin_disc(bin_path)
    print("=== PS1 DISC FORENSIC INSPECTION ===")
    print(json.dumps(disc_info, indent=2, ensure_ascii=False))
    if not disc_info["iso_valid"]:
        print("ERROR: Invalid ISO-9660 Primary Volume Descriptor (CD001 missing).", file=sys.stderr)
        sys.exit(2)

    chd_path = bin_path.with_suffix(".chd")
    if args.verify_only:
        if chd_path.is_file():
            print("=== EXISTING CHD HEADER ===")
            print(json.dumps(inspect_chd_header(chd_path), indent=2, ensure_ascii=False))
        return

    chdman_path = args.chdman.resolve() if args.chdman else find_chdman()
    if not chdman_path and args.download_chdman:
        chdman_path = download_official_chdman()
    if not chdman_path or not chdman_path.is_file():
        print("WARNING: chdman not found in PATH or Tools/bin/. Re-run with --download-chdman or install MAME chdman.", file=sys.stderr)
        sys.exit(3)

    cue_path = ensure_cue_file(bin_path)
    if chd_path.is_file() and not args.force:
        print(f"CHD already exists: {chd_path} ({chd_path.stat().st_size:,} B). Verifying...")
    else:
        cmd = [str(chdman_path), "createcd", "-i", str(cue_path), "-o", str(chd_path)]
        if args.force:
            cmd.append("--force")
        print("Running:", " ".join(cmd))
        subprocess.run(cmd, check=True)

    print("Verifying lossless CHD integrity via chdman verify...")
    subprocess.run([str(chdman_path), "verify", "-i", str(chd_path)], check=True)

    chd_meta = inspect_chd_header(chd_path)
    ratio = (1.0 - (chd_meta["size_bytes"] / disc_info["size_bytes"])) * 100.0
    print("=== CHD CONVERSION SUMMARY ===")
    print(f"  Original BIN : {disc_info['size_bytes']:,} B ({disc_info['size_bytes'] / (1024*1024):.2f} MiB)")
    print(f"  Lossless CHD : {chd_meta['size_bytes']:,} B ({chd_meta['size_bytes'] / (1024*1024):.2f} MiB)")
    print(f"  Savings      : {ratio:.1f}% smaller (single self-contained file, chdman verify PASS)")


if __name__ == "__main__":
    main()
