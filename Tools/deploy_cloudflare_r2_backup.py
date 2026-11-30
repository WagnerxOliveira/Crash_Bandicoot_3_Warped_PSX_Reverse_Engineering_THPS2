"""Automated 1-Command Cloudflare R2 Personal Backup Deployer for Crash Bandicoot 3 (.chd).

Uses official Cloudflare Wrangler (`npx wrangler`) on the user's OWN Cloudflare account:
  1. Checks Cloudflare authentication (runs `npx wrangler login` interactively if needed)
  2. Creates the personal R2 bucket (default: `crash3-psx-backup`) if not already created
  3. Applies locked-down CORS policy (`Tools/r2_cors_policy.json`) restricted to
     `https://wagnerxoliveira.github.io` (+ localhost)
  4. Uploads the user's local lossless `Crash Bandicoot - Warped (USA).chd` (~99.24 MiB)
     located OUTSIDE Git (`../`) directly to `--remote` R2 storage
  5. Enables the managed `r2.dev` public URL and prints the exact ready-to-bookmark
     1-Click Play Link (`?romUrl=...#jogar-crash3`)!

Requires: Node.js (`npx`), a free Cloudflare account with R2 activated in Dashboard.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORS_FILE = REPO_ROOT / "Tools" / "r2_cors_policy.json"
DEFAULT_PAGES_URL = "https://wagnerxoliveira.github.io/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2/"
DEFAULT_OBJECT_KEY = "Crash3_Warped_USA.chd"


def wrangler_cmd(*args: str) -> list[str]:
    npx = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
    return [npx, "--yes", "wrangler@latest", *args]


def run_step(args: list[str], capture: bool = False, check: bool = True) -> subprocess.CompletedProcess:
    print("  >", " ".join(args))
    return subprocess.run(
        args,
        cwd=str(REPO_ROOT),
        capture_output=capture,
        text=True,
        check=check,
    )


def find_local_chd(rom_dir: Path) -> Path:
    cands = sorted(
        rom_dir.glob("*.chd"),
        key=lambda p: ("crash" not in p.name.lower() and "warped" not in p.name.lower(), -p.stat().st_size),
    )
    if cands:
        return cands[0]
    raise FileNotFoundError(
        f"Nenhum arquivo .chd encontrado em {rom_dir}. "
        "Rode primeiro: python Tools/prepare_crash3_disc.py --download-chdman"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Configura automaticamente o bucket Cloudflare R2 e gera o link de 1 clique do Crash 3.")
    parser.add_argument("--bucket", default="crash3-psx-backup", help="Nome do bucket Cloudflare R2 (padrao: crash3-psx-backup)")
    parser.add_argument("--rom-dir", type=Path, default=REPO_ROOT.parent, help="Pasta local com o arquivo .chd fora do Git")
    parser.add_argument("--object-key", default=DEFAULT_OBJECT_KEY, help="Nome do objeto dentro do bucket R2")
    parser.add_argument("--pages-url", default=DEFAULT_PAGES_URL, help="URL base do GitHub Pages")
    args = parser.parse_args()

    print("=========================================================================")
    print("  CLOUDFLARE R2 AUTO-SETUP — CRASH BANDICOOT 3: WARPED (LINK 1-CLIQUE)")
    print("=========================================================================")

    chd_path = find_local_chd(args.rom_dir.resolve())
    print(f"[OK] Disco lossless localizado: {chd_path.name} ({chd_path.stat().st_size / (1024*1024):.2f} MiB)")

    if not CORS_FILE.is_file():
        print(f"ERRO: Politica CORS ausente em {CORS_FILE}", file=sys.stderr)
        sys.exit(1)

    # 1. Verify Cloudflare Wrangler login
    print("\n[1/5] Verificando autenticacao na sua conta Cloudflare...")
    who = run_step(wrangler_cmd("whoami"), capture=True, check=False)
    if who.returncode != 0 or "You are not authenticated" in (who.stdout + who.stderr):
        print("  Abrindo login oficial da Cloudflare no seu navegador...")
        run_step(wrangler_cmd("login"), capture=False, check=True)
    else:
        print("  Autenticado na Cloudflare com sucesso.")

    # 2. Create R2 bucket (ignore if already exists)
    print(f"\n[2/5] Criando (ou reutilizando) bucket R2 '{args.bucket}'...")
    cr = run_step(wrangler_cmd("r2", "bucket", "create", args.bucket), capture=True, check=False)
    out_cr = (cr.stdout or "") + "\n" + (cr.stderr or "")
    if cr.returncode != 0:
        if "already exists" in out_cr.lower() or "10004" in out_cr:
            print(f"  Bucket '{args.bucket}' ja existe — reutilizando.")
        else:
            print(out_cr, file=sys.stderr)
            print(
                "\nDICA: Se a Cloudflare informar que o R2 ainda nao foi ativado na sua conta, "
                "ative o R2 no painel (https://dash.cloudflare.com -> R2 Object Storage, plano gratis 10 GB) "
                "e rode este comando novamente.",
                file=sys.stderr,
            )
            sys.exit(2)

    # 3. Apply locked-down CORS policy
    print(f"\n[3/5] Aplicando CORS restrito ao seu GitHub Pages ({CORS_FILE.name})...")
    run_step(wrangler_cmd("r2", "bucket", "cors", "set", args.bucket, "--file", str(CORS_FILE), "-y"), capture=False, check=True)

    # 4. Upload .chd directly to remote R2 bucket
    obj_target = f"{args.bucket}/{args.object_key}"
    print(f"\n[4/5] Enviando {chd_path.name} ({chd_path.stat().st_size / (1024*1024):.2f} MiB) para R2 '{obj_target}'...")
    run_step(
        wrangler_cmd(
            "r2", "object", "put", obj_target,
            "--file", str(chd_path),
            "--content-type", "application/octet-stream",
            "--remote",
        ),
        capture=False,
        check=True,
    )

    # 5. Enable & fetch public r2.dev URL
    print(f"\n[5/5] Ativando URL publica r2.dev do bucket '{args.bucket}'...")
    run_step(wrangler_cmd("r2", "bucket", "dev-url", "enable", args.bucket, "-y"), capture=True, check=False)
    dev_res = run_step(wrangler_cmd("r2", "bucket", "dev-url", "get", args.bucket), capture=True, check=False)
    dev_out = (dev_res.stdout or "") + "\n" + (dev_res.stderr or "")
    m = re.search(r"https://pub-[a-z0-9]+\.r2\.dev", dev_out, re.IGNORECASE)

    print("\n=========================================================================")
    if m:
        r2_base = m.group(0).rstrip("/")
        rom_url = f"{r2_base}/{urllib.parse.quote(args.object_key)}"
        play_link = f"{args.pages_url.rstrip('/')}/?romUrl={urllib.parse.quote(rom_url, safe='')}#jogar-crash3"
        print("  TUDO PRONTO! SALVE ESTE LINK NOS FAVORITOS DO SEU PC E CELULAR:")
        print("=========================================================================")
        print(f"  URL do arquivo R2 : {rom_url}")
        print(f"  LINK 1-CLIQUE     : {play_link}")
        print("=========================================================================")
        print("  Na 1a abertura em cada dispositivo, o jogo baixa os 99 MiB da sua nuvem")
        print("  e salva automaticamente no Cofre OPFS para abrir offline depois!")
    else:
        print("  Upload e CORS concluidos! Para obter a URL pub-xxxx.r2.dev:")
        print(f"  Abra https://dash.cloudflare.com -> R2 -> {args.bucket} -> Settings -> Public Development URL")
        print(f"  Depois monte seu link: {args.pages_url}?romUrl=https://pub-XXXX.r2.dev/{args.object_key}#jogar-crash3")
        print("=========================================================================")


if __name__ == "__main__":
    main()
