# Install brainrot-guard in a local venv (recommended on Windows).
param(
    [switch]$Full
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = Get-Command python -ErrorAction SilentlyContinue
if (-not $Python) {
    Write-Error "Python not found. Install Python 3.10+ and try again."
}

if (-not (Test-Path .venv)) {
    python -m venv .venv
}

$Bg = ".\.venv\Scripts\python.exe"
& $Bg -m pip install -U pip -q
& $Bg -m pip install -e ".[dev]" -q

$Cli = ".\.venv\Scripts\brainrot-guard.exe"
if (-not (Test-Path $Cli)) {
    $Cli = "$Bg -m brainrot_guard"
}

function Invoke-Bg {
    param([string[]]$Args)
    if ($Cli -like "*python.exe*") {
        & $Bg -m brainrot_guard @Args
    } else {
        & $Cli @Args
    }
}

if ($Full) {
    Write-Host ""
    Write-Host "Full setup: Chrome mode + Windows service (UAC prompt next)..." -ForegroundColor Cyan
    Invoke-Bg @("config", "set", "general.auto_start_on_boot", "true")
    Invoke-Bg @("config", "set", "chrome.enabled", "true")
    Invoke-Bg @("install")
    Invoke-Bg @("repair")
    Write-Host ""
    Write-Host "Last step — Chrome:" -ForegroundColor Green
    Write-Host "  1. chrome://extensions -> Developer mode -> Load unpacked -> extension\"
    Write-Host "  2. Click extension icon -> Sync rules now"
    Write-Host "  3. Open facebook.com to test"
    Write-Host ""
    Invoke-Bg @("status")
} else {
    Write-Host ""
    Write-Host "Installed. Quick path:" -ForegroundColor Green
    Write-Host "  .\scripts\install.ps1 -Full    # service + Chrome mode (one UAC)"
    Write-Host ""
    Write-Host "Or manual:" -ForegroundColor Green
    Write-Host '  .\.venv\Scripts\Activate.ps1'
    Write-Host '  brainrot-guard install'
    Write-Host '  brainrot-guard status'
    Write-Host ""
    Write-Host "Chrome extension: chrome://extensions -> Load unpacked -> extension\" -ForegroundColor Green
}

Write-Host ""
Write-Host "Note: run from PowerShell (not WSL) to block Chrome on Windows." -ForegroundColor Yellow
