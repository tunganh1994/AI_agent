# Idempotent local environment setup for NEXUS GAME STUDIO (Python 3.13)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$PythonBase = "C:\Users\tunga\AppData\Local\Python\pythoncore-3.13-64\python.exe"
if (-not (Test-Path $PythonBase)) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $cmd) { throw "Python 3.13 not found. Install Python 3.13 first." }
    $PythonBase = $cmd.Source
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[NGS] Creating isolated .venv with $PythonBase..."
    & $PythonBase -m venv --system-site-packages .venv
} else {
    Write-Host "[NGS] Existing .venv found."
}

& ".venv\Scripts\python.exe" -c "import yaml, sqlite3; print('[NGS] Verified PyYAML', yaml.__version__, '| SQLite', sqlite3.sqlite_version)"

if (-not (Test-Path "data")) { New-Item -ItemType Directory -Path "data" | Out-Null }
if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }
if (-not (Test-Path ".env")) {
    Write-Host "[NGS] NOTE: .env not found (optional). Copy .env.example to .env only if enabling optional remote/cloud providers."
}

Write-Host "[NGS] Setup complete. Run scripts\start_ngs.ps1 to start Studio UI at http://127.0.0.1:8787"
