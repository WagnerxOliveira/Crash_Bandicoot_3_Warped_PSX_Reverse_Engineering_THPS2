@echo off
setlocal
cd /d "%~dp0"
echo ====================================================================
echo   CRASH BANDICOOT 3: WARPED (PS1 REAL WASM) - SERVIDOR 1-CLIQUE
echo ====================================================================
if not exist "web\assets\psx_runtime\pcsx_rearmed_libretro.wasm" (
  echo [1/2] Baixando runtime offline PlayStation 1 WASM (~3 MiB)...
  python Tools\setup_local_psx_runtime.py
)
echo [2/2] Iniciando servidor local e abrindo o jogo no navegador...
python Tools\start_play_server.py --port 8765 --open %*
pause
