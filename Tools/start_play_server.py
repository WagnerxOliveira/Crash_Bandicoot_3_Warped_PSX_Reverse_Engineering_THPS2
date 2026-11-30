"""Turnkey Local & Wi-Fi LAN PlayStation 1 Server for Crash Bandicoot 3: Warped.

Features (Python stdlib only):
  - Serves the full web app on http://127.0.0.1:8765 (or LAN IP with --lan)
  - Full HTTP Range 206 Partial Content support for BOTH GET and HEAD requests
  - Read-only /local-rom/status and /local-rom/<file> exposing the user's local
    Crash 3 disc outside Git (priority: .chd > .cue+.bin pair > .pbp > .bin > .iso > .zip)
  - Strict whitelist & path-traversal protection (never exposes repo/system files)
  - Automatically detects local retail PS1 BIOS (scph5501.bin, scph1001.bin, psxonpsp660.bin)
    and reports bundled MIT OpenBIOS (web/assets/bios/openbios.bin) + local offline WASM runtime
  - Optional --open flag to launch the browser directly into #jogar-crash3
"""

from __future__ import annotations

import argparse
import http.server
import json
import mimetypes
import re
import socket
import socketserver
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = REPO_ROOT / "web" / "assets" / "psx_runtime"
OPENBIOS_PATH = REPO_ROOT / "web" / "assets" / "bios" / "openbios.bin"

ALLOWED_ROM_EXTS = {".chd", ".cue", ".bin", ".pbp", ".iso", ".zip", ".rom"}
BIOS_PAT = re.compile(r"^(scph\d+|psxonpsp660|bios|openbios).*\.(bin|rom)$", re.IGNORECASE)

mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("video/webm", ".webm")
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/octet-stream", ".bin")
mimetypes.add_type("application/octet-stream", ".chd")
mimetypes.add_type("application/octet-stream", ".pbp")
mimetypes.add_type("application/zip", ".zip")
mimetypes.add_type("text/plain; charset=utf-8", ".cue")


def get_lan_ip() -> Optional[str]:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except OSError:
        return None


def _parse_cue_bin_refs(cue_path: Path) -> List[str]:
    try:
        text = cue_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    return re.findall(r'FILE\s+"([^"]+)"\s+\S+', text, re.IGNORECASE)


def _runtime_offline_ready() -> bool:
    req = ("nostalgist.umd.js", "pcsx_rearmed_libretro.js", "pcsx_rearmed_libretro.wasm")
    return all((RUNTIME_DIR / f).is_file() and (RUNTIME_DIR / f).stat().st_size > 1024 for f in req)


def scan_local_roms(rom_dir: Path) -> Dict[str, object]:
    roms: List[Dict[str, object]] = []
    bios: Optional[Dict[str, object]] = None
    files_by_lower: Dict[str, Path] = {}

    if rom_dir.exists():
        for p in sorted(rom_dir.iterdir()):
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext not in ALLOWED_ROM_EXTS:
                continue
            sz = p.stat().st_size
            files_by_lower[p.name.lower()] = p
            if (BIOS_PAT.match(p.name) or sz == 524288) and sz <= 1024 * 1024 and ext in {".bin", ".rom"}:
                if bios is None or "5501" in p.name.lower() or "1001" in p.name.lower():
                    bios = {
                        "name": p.name,
                        "size": sz,
                        "kind": "openbios" if "openbios" in p.name.lower() else "retail",
                        "url": "/local-rom/" + urllib.parse.quote(p.name),
                    }
                continue
            roms.append({
                "name": p.name,
                "ext": ext,
                "size": sz,
                "url": "/local-rom/" + urllib.parse.quote(p.name),
            })

    def rom_sort_key(r: Dict[str, object]):
        nm = str(r["name"]).lower()
        return ("crash" not in nm and "warped" not in nm, -int(r["size"]))

    primary: Optional[Dict[str, object]] = None
    paired_files: List[Dict[str, object]] = []
    launch_mode = "none"

    # Priority: 1) .chd  2) .cue + .bin pair  3) .pbp  4) .bin  5) .iso  6) .zip
    chds = sorted([r for r in roms if r["ext"] == ".chd"], key=rom_sort_key)
    cues = sorted([r for r in roms if r["ext"] == ".cue"], key=rom_sort_key)
    pbps = sorted([r for r in roms if r["ext"] == ".pbp"], key=rom_sort_key)
    bins = sorted([r for r in roms if r["ext"] == ".bin"], key=rom_sort_key)
    isos = sorted([r for r in roms if r["ext"] == ".iso"], key=rom_sort_key)
    zips = sorted([r for r in roms if r["ext"] == ".zip"], key=rom_sort_key)

    if chds:
        primary = chds[0]
        paired_files = [primary]
        launch_mode = "chd"
    elif cues:
        for cue in cues:
            cue_path = rom_dir / str(cue["name"])
            refs = _parse_cue_bin_refs(cue_path)
            matched: List[Dict[str, object]] = []
            for ref in refs:
                hit = files_by_lower.get(Path(ref).name.lower())
                if hit and hit.is_file():
                    matched.append({
                        "name": hit.name,
                        "ext": hit.suffix.lower(),
                        "size": hit.stat().st_size,
                        "url": "/local-rom/" + urllib.parse.quote(hit.name),
                    })
            if not matched:
                # Fallback: same stem .bin
                stem_bin = cue_path.with_suffix(".bin")
                if stem_bin.is_file():
                    matched.append({
                        "name": stem_bin.name,
                        "ext": ".bin",
                        "size": stem_bin.stat().st_size,
                        "url": "/local-rom/" + urllib.parse.quote(stem_bin.name),
                    })
            if matched:
                primary = {
                    "name": matched[0]["name"],
                    "cue_name": cue["name"],
                    "ext": ".cue",
                    "size": sum(int(m["size"]) for m in matched) + int(cue["size"]),
                    "url": cue["url"],
                }
                paired_files = [cue] + matched
                launch_mode = "cue+bin"
                break

    if primary is None and pbps:
        primary = pbps[0]
        paired_files = [primary]
        launch_mode = "pbp"
    elif primary is None and bins:
        primary = bins[0]
        paired_files = [primary]
        launch_mode = "bin"
    elif primary is None and isos:
        primary = isos[0]
        paired_files = [primary]
        launch_mode = "iso"
    elif primary is None and zips:
        primary = zips[0]
        paired_files = [primary]
        launch_mode = "zip"

    bundled_openbios = None
    if OPENBIOS_PATH.is_file() and OPENBIOS_PATH.stat().st_size == 524288:
        bundled_openbios = {
            "name": "openbios.bin",
            "size": 524288,
            "kind": "openbios",
            "license": "MIT (PCSX-Redux clean-room)",
            "url": "/web/assets/bios/openbios.bin",
        }

    return {
        "available": primary is not None,
        "launch_mode": launch_mode,
        "rom_dir": str(rom_dir),
        "primary_rom": primary,
        "paired_files": paired_files,
        "bios": bios,
        "bundled_openbios": bundled_openbios,
        "runtime_offline_ready": _runtime_offline_ready(),
        "files": roms,
    }


def make_handler(repo_dir: Path, rom_dir: Path, enable_coi: bool = False):
    class Crash3PlayHandler(http.server.SimpleHTTPRequestHandler):
        disable_nagle_algorithm = True

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(repo_dir), **kwargs)

        def setup(self):
            super().setup()
            try:
                self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
            except OSError:
                pass

        def end_headers(self):
            if enable_coi:
                self.send_header("Cross-Origin-Opener-Policy", "same-origin")
                self.send_header("Cross-Origin-Embedder-Policy", "credentialless")
            self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
            self.send_header("Accept-Ranges", "bytes")
            super().end_headers()

        def _serve_file_with_range(self, file_path: Path, ctype: str = "application/octet-stream", head_only: bool = False) -> None:
            if not file_path.is_file():
                self.send_error(404, "Arquivo nao encontrado")
                return
            total = file_path.stat().st_size
            rng = self.headers.get("Range")
            start, end = 0, total - 1
            status = 200
            if rng and rng.startswith("bytes="):
                m = re.match(r"bytes=(\d*)-(\d*)", rng)
                if m:
                    s_str, e_str = m.group(1), m.group(2)
                    if s_str and e_str:
                        start = int(s_str)
                        end = min(total - 1, int(e_str))
                    elif s_str and not e_str:
                        start = int(s_str)
                        end = total - 1
                    elif not s_str and e_str:
                        suffix = int(e_str)
                        start = max(0, total - suffix)
                        end = total - 1
                    if start > end or start >= total or total == 0:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{total}")
                        self.end_headers()
                        return
                    status = 206

            length = max(0, end - start + 1) if total > 0 else 0
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.end_headers()

            if head_only or length == 0:
                return

            with file_path.open("rb") as f:
                f.seek(start)
                rem = length
                while rem > 0:
                    chunk = f.read(min(4 * 1024 * 1024, rem))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        break
                    rem -= len(chunk)

        def _resolve_local_rom_path(self, raw_rel: str) -> Optional[Path]:
            rel = urllib.parse.unquote(raw_rel)
            if not rel or "/" in rel or "\\" in rel or rel in (".", "..") or "\x00" in rel:
                return None
            candidate = (rom_dir / rel).resolve()
            if candidate.parent != rom_dir.resolve():
                return None
            if candidate.suffix.lower() not in ALLOWED_ROM_EXTS:
                return None
            return candidate

        def _handle_request(self, head_only: bool) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/local-rom/status":
                info = scan_local_roms(rom_dir)
                body = json.dumps(info, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return

            if parsed.path.startswith("/local-rom/"):
                candidate = self._resolve_local_rom_path(parsed.path[len("/local-rom/") :])
                if candidate is None:
                    self.send_error(403, "Caminho ou extensao nao autorizada")
                    return
                ctype = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
                self._serve_file_with_range(candidate, ctype, head_only=head_only)
                return

            if self.headers.get("Range"):
                local_path = Path(self.translate_path(self.path))
                if local_path.is_file():
                    ctype = mimetypes.guess_type(local_path.name)[0] or "application/octet-stream"
                    self._serve_file_with_range(local_path, ctype, head_only=head_only)
                    return

            if head_only:
                super().do_HEAD()
            else:
                super().do_GET()

        def do_HEAD(self):
            self._handle_request(head_only=True)

        def do_GET(self):
            self._handle_request(head_only=False)

        def log_message(self, format, *args):
            pass

    return Crash3PlayHandler


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor local 1-clique para Crash Bandicoot 3: Warped (PS1 Real WASM)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--rom-dir", type=Path, default=REPO_ROOT.parent)
    parser.add_argument("--lan", action="store_true", help="Escuta na rede Wi-Fi local (0.0.0.0) para jogar em celular/tablet.")
    parser.add_argument("--open", action="store_true", help="Abre automaticamente o navegador em #jogar-crash3.")
    parser.add_argument("--coi", action="store_true", help="Ativa cabecalhos COOP/COEP para SharedArrayBuffer.")
    args = parser.parse_args()

    bind_host = "0.0.0.0" if args.lan else args.host
    rom_dir = args.rom_dir.resolve()
    info = scan_local_roms(rom_dir)
    handler = make_handler(REPO_ROOT, rom_dir, enable_coi=args.coi)
    srv = ThreadedServer((bind_host, args.port), handler)

    local_url = f"http://127.0.0.1:{args.port}/index.html#jogar-crash3"
    lan_ip = get_lan_ip() if args.lan else None

    print("=== CRASH BANDICOOT 3: WARPED (PS1 REAL WASM) — PLAY SERVER ===")
    print(f"  URL Local      : {local_url}")
    if lan_ip:
        print(f"  URL Wi-Fi LAN  : http://{lan_ip}:{args.port}/index.html#jogar-crash3")
    if info["available"] and info["primary_rom"]:
        pr = info["primary_rom"]
        print(f"  Disco Local    : {pr['name']} ({info['launch_mode']} · {int(pr['size'])/(1024*1024):.2f} MiB)")
    else:
        print(f"  Disco Local    : Nenhum detectado em {rom_dir}")
    if info["bios"]:
        print(f"  BIOS Local     : {info['bios']['name']} ({info['bios']['kind']})")
    elif info["bundled_openbios"]:
        print("  BIOS Padrao    : OpenBIOS (PCSX-Redux MIT Clean-Room · 512 KiB)")
    print(f"  Runtime Offline: {'PRONTO (web/assets/psx_runtime/)' if info['runtime_offline_ready'] else 'CDN jsDelivr (rode python Tools/setup_local_psx_runtime.py para 100% offline)'}")
    print("  Pressione Ctrl+C para encerrar.")

    if args.open:
        def _open_browser():
            time.sleep(0.7)
            webbrowser.open(local_url)
        threading.Thread(target=_open_browser, daemon=True).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
        srv.shutdown()


if __name__ == "__main__":
    main()
