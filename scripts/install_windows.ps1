$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (!(Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -e .
& .\.venv\Scripts\python.exe -m playwright install chromium
& .\.venv\Scripts\pairforge-lab.exe doctor
Write-Host "Installed pairforge-lab. Activate with: .\.venv\Scripts\Activate.ps1"
