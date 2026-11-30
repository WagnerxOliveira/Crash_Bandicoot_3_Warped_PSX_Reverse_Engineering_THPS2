"""Downloads the lightweight PlayStation 1 WebAssembly runtime locally so
`Tools/start_play_server.py` can run Crash Bandicoot 3: Warped 100% OFFLINE
without depending on any external CDN.

Files cached under `web/assets/psx_runtime/` (ignored by Git):
  - nostalgist.umd.js          (~120 KiB, MIT License)
  - pcsx_rearmed_libretro.js   (~360 KiB, GPLv2 Libretro Emscripten build)
  - pcsx_rearmed_libretro.wasm (~2.5 MiB, GPLv2 Libretro Emscripten build)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Dict, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = REPO_ROOT / "web" / "assets" / "psx_runtime"

RUNTIME_FILES: Dict[str, str] = {
    "nostalgist.umd.js": "https://cdn.jsdelivr.net/npm/nostalgist@0.17.1/dist/nostalgist.umd.js",
    "pcsx_rearmed_libretro.js": "https://cdn.jsdelivr.net/gh/arianrhodsandlot/retroarch-emscripten-build@v1.22.0/retroarch/pcsx_rearmed_libretro.js",
    "pcsx_rearmed_libretro.wasm": "https://cdn.jsdelivr.net/gh/arianrhodsandlot/retroarch-emscripten-build@v1.22.0/retroarch/pcsx_rearmed_libretro.wasm",
}


def download_file(url: str, dest: Path, force: bool = False) -> Tuple[int, str]:
    if dest.is_file() and dest.stat().st_size > 1024 and not force:
        data = dest.read_bytes()
        return len(data), hashlib.sha256(data).hexdigest()
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Crash3-PSX-Runtime-Setup/3.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    if len(data) < 1024:
        raise RuntimeError(f"Downloaded file too small ({len(data)} B) from {url}")
    if dest.suffix == ".wasm" and data[:4] != b"\x00asm":
        raise RuntimeError(f"Invalid WebAssembly magic in {dest.name} from {url}")
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data), hashlib.sha256(data).hexdigest()


def ensure_local_runtime(force: bool = False) -> Dict[str, Dict[str, object]]:
    manifest: Dict[str, Dict[str, object]] = {}
    for fname, url in RUNTIME_FILES.items():
        dest = RUNTIME_DIR / fname
        size, sha = download_file(url, dest, force=force)
        manifest[fname] = {"size": size, "sha256": sha, "source": url}
        print(f"  [OK] {fname:28s} {size:>10,} B  sha256={sha[:16]}...")
    (RUNTIME_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def is_runtime_ready() -> bool:
    return all(
        (RUNTIME_DIR / fname).is_file() and (RUNTIME_DIR / fname).stat().st_size > 1024
        for fname in RUNTIME_FILES
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Cache local offline PlayStation 1 WASM runtime (Nostalgist + pcsx_rearmed).")
    parser.add_argument("--force", action="store_true", help="Re-download all files even if already cached.")
    args = parser.parse_args()
    print(f"=== SETUP LOCAL PS1 WASM RUNTIME ({RUNTIME_DIR}) ===")
    try:
        ensure_local_runtime(force=args.force)
    except Exception as exc:
        print(f"ERROR: Failed to fetch offline PS1 WASM runtime: {exc}", file=sys.stderr)
        sys.exit(1)
    print("Local PS1 WASM runtime is READY for 100% offline play.")


if __name__ == "__main__":
    main()
