"""One-click local development & PlayStation 1 emulator server.

Features (Python stdlib only):
  - Serves the repository web showcase on http://127.0.0.1:8765
  - Sends Cross-Origin Isolation headers (COOP: same-origin, COEP: credentialless)
    so EmulatorJS SharedArrayBuffer WASM threads work cleanly while allowing CDN assets
  - Full HTTP Range (206 Partial Content) support for fast PS1 .bin / .webm streaming
  - Exposes read-only /local-rom/status and /local-rom/<filename> pointing to the user's
    local Crash 3 ISO/BIN/CHD outside Git (default: parent folder ../).
"""

from __future__ import annotations

import argparse
import http.server
import json
import mimetypes
import os
import re
import socketserver
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional


REPO_ROOT = Path(__file__).resolve().parent.parent

mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("video/webm", ".webm")
mimetypes.add_type("model/gltf-binary", ".glb")
mimetypes.add_type("application/octet-stream", ".bin")
mimetypes.add_type("application/octet-stream", ".chd")
mimetypes.add_type("application/octet-stream", ".pbp")
mimetypes.add_type("text/plain; charset=utf-8", ".cue")


def scan_local_roms(rom_dir: Path) -> Dict[str, object]:
    exts = {".chd", ".bin", ".zip", ".pbp", ".iso", ".cue"}
    roms: List[Dict[str, object]] = []
    bios: Optional[Dict[str, object]] = None
    bios_pat = re.compile(r"^(scph\d+|psxonpsp660|bios).*\.bin$", re.IGNORECASE)

    if rom_dir.exists():
        for p in sorted(rom_dir.iterdir()):
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext not in exts:
                continue
            sz = p.stat().st_size
            if bios_pat.match(p.name) and sz <= 1024 * 1024:
                bios = {
                    "name": p.name,
                    "size": sz,
                    "url": "/local-rom/" + urllib.parse.quote(p.name),
                }
                continue
            roms.append({
                "name": p.name,
                "ext": ext,
                "size": sz,
                "url": "/local-rom/" + urllib.parse.quote(p.name),
            })

    # Choose best primary playable ROM (CHD > ZIP > PBP > BIN > ISO)
    primary = None
    for pref_ext in (".chd", ".zip", ".pbp", ".bin", ".iso"):
        cands = [r for r in roms if r["ext"] == pref_ext]
        if cands:
            cands.sort(key=lambda r: ("crash" not in str(r["name"]).lower(), -int(r["size"])))
            primary = cands[0]
            break

    return {
        "available": primary is not None,
        "rom_dir": str(rom_dir),
        "primary_rom": primary,
        "bios": bios,
        "files": roms,
    }


def make_handler(repo_dir: Path, rom_dir: Path):
    class Crash3PlayHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(repo_dir), **kwargs)

        def end_headers(self):
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Embedder-Policy", "credentialless")
            self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
            self.send_header("Accept-Ranges", "bytes")
            super().end_headers()

        def _serve_file_with_range(self, file_path: Path, ctype: str = "application/octet-stream") -> None:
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
                    if s_str:
                        start = int(s_str)
                    if e_str:
                        end = min(total - 1, int(e_str))
                    elif s_str and not e_str:
                        end = total - 1
                    if start > end or start >= total:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{total}")
                        self.end_headers()
                        return
                    status = 206

            length = max(0, end - start + 1)
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.end_headers()

            if self.command == "HEAD":
                return

            with file_path.open("rb") as f:
                f.seek(start)
                rem = length
                while rem > 0:
                    chunk = f.read(min(262144, rem))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        break
                    rem -= len(chunk)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/local-rom/status":
                info = scan_local_roms(rom_dir)
                body = json.dumps(info, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path.startswith("/local-rom/"):
                rel = urllib.parse.unquote(parsed.path[len("/local-rom/") :])
                if not rel or "/" in rel or "\\" in rel or rel in (".", ".."):
                    self.send_error(403, "Caminho invalido")
                    return
                candidate = (rom_dir / rel).resolve()
                if candidate.parent != rom_dir.resolve():
                    self.send_error(403, "Fora da pasta permitida")
                    return
                if candidate.suffix.lower() not in {".bin", ".cue", ".chd", ".pbp", ".iso"}:
                    self.send_error(403, "Extensao nao autorizada")
                    return
                ctype = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
                self._serve_file_with_range(candidate, ctype)
                return

            if self.headers.get("Range"):
                local_path = Path(self.translate_path(self.path))
                if local_path.is_file():
                    ctype = mimetypes.guess_type(local_path.name)[0] or "application/octet-stream"
                    self._serve_file_with_range(local_path, ctype)
                    return

            super().do_GET()

        def log_message(self, format, *args):
            # Keep terminal output quiet except startup banner
            pass

    return Crash3PlayHandler


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor local 1-clique para Crash 3 (Web + Emulador PS1 WASM)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--rom-dir", type=Path, default=REPO_ROOT.parent)
    args = parser.parse_args()

    rom_dir = args.rom_dir.resolve()
    info = scan_local_roms(rom_dir)
    handler = make_handler(REPO_ROOT, rom_dir)
    srv = ThreadedServer((args.host, args.port), handler)

    print(f"=== CRASH 3 PLAY SERVER ATIVO ===")
    print(f"  URL do Site : http://{args.host}:{args.port}/index.html")
    print(f"  ROM Local   : {info['primary_rom']['name'] if info['available'] else 'Nenhuma detectada'} em {rom_dir}")
    print(f"  Headers     : COOP=same-origin | COEP=credentialless | Accept-Ranges=bytes")
    print("  Pressione Ctrl+C para encerrar.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
        srv.shutdown()


if __name__ == "__main__":
    main()
