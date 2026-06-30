# Install brainrot-guard in a local venv (recommended on Windows).
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python not found. Install Python 3.10+ and try again."
}

if (-not (Test-Path .venv)) {
    python -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install -U pip
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"

Write-Host ""
Write-Host "Installed. Activate and run:" -ForegroundColor Green
Write-Host '  .\.venv\Scripts\Activate.ps1'
Write-Host '  brainrot-guard install'
Write-Host '  brainrot-guard status'
Write-Host ""
Write-Host "Optional Chrome block page:" -ForegroundColor Green
Write-Host '  brainrot-guard config set chrome.enabled true'
Write-Host '  schtasks /End /TN BrainrotGuard; schtasks /Run /TN BrainrotGuard'
Write-Host '  Chrome -> Extensions -> Load unpacked -> extension\'
Write-Host ""
Write-Host "Or without activating:" -ForegroundColor Green
Write-Host '  .\.venv\Scripts\brainrot-guard.exe config show'
Write-Host '  .\.venv\Scripts\python.exe -m pytest -q'
Write-Host ""
Write-Host "Note: run from PowerShell (not WSL) to block Chrome on Windows." -ForegroundColor Yellow
