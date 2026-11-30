param(
  [int]$Port = 8765,
  [switch]$Lan,
  [string]$RomDir = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$wasm = Join-Path $PSScriptRoot "web\assets\psx_runtime\pcsx_rearmed_libretro.wasm"
if (-not (Test-Path $wasm)) {
  Write-Host "[1/2] Baixando runtime offline PlayStation 1 WASM (~3 MiB)..." -ForegroundColor Cyan
  python Tools\setup_local_psx_runtime.py
}

$argsList = @("Tools\start_play_server.py", "--port", "$Port", "--open")
if ($Lan) { $argsList += "--lan" }
if ($RomDir) { $argsList += @("--rom-dir", $RomDir) }

Write-Host "[2/2] Iniciando servidor PlayStation 1 Real em http://127.0.0.1:$Port/index.html#jogar-crash3 ..." -ForegroundColor Green
python @argsList
