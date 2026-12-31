# Start NEXUS GAME STUDIO
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$VenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    & (Join-Path $PSScriptRoot "setup_environment.ps1")
}

# Host and port come from .env (default 127.0.0.1:8787)
$Url = & $VenvPy (Join-Path $PSScriptRoot "start_studio.py") --print-url

$PidFile = Join-Path $RepoRoot "data\ngs_server.pid"
if (Test-Path $PidFile) {
    $existingPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($existingPid -and (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
        Write-Host "[NGS] Already running (PID $existingPid) at $Url"
        exit 0
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

if (-not (Test-Path "data")) { New-Item -ItemType Directory -Path "data" | Out-Null }
if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }
$StdoutLog = Join-Path $RepoRoot "logs\ngs_stdout.log"
$StderrLog = Join-Path $RepoRoot "logs\ngs_stderr.log"

$proc = Start-Process -FilePath $VenvPy -ArgumentList "scripts\start_studio.py" -WorkingDirectory $RepoRoot -RedirectStandardOutput $StdoutLog -RedirectStandardError $StderrLog -PassThru -WindowStyle Hidden
Set-Content -Path $PidFile -Value $proc.Id

Start-Sleep -Seconds 2
try {
    $health = Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 5
    Write-Host "[NGS] Started successfully (PID $($proc.Id)) -> $Url | status=$($health.status)"
    Write-Host "[NGS] Login token: data\auth_token (keep it private)"
} catch {
    Write-Warning "[NGS] Process started (PID $($proc.Id)) but health check did not respond yet. Check logs\ngs_stderr.log"
}
