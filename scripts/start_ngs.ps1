# Start NEXUS GAME STUDIO bound to localhost (127.0.0.1:8787)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$VenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    & (Join-Path $PSScriptRoot "setup_environment.ps1")
}

$PidFile = Join-Path $RepoRoot "data\ngs_server.pid"
if (Test-Path $PidFile) {
    $existingPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($existingPid -and (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
        Write-Host "[NGS] Already running (PID $existingPid) at http://127.0.0.1:8787"
        exit 0
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }
$StdoutLog = Join-Path $RepoRoot "logs\ngs_stdout.log"
$StderrLog = Join-Path $RepoRoot "logs\ngs_stderr.log"

$env:NGS_HOST = "127.0.0.1"
$env:NGS_PORT = "8787"

$proc = Start-Process -FilePath $VenvPy -ArgumentList "scripts\start_studio.py" -WorkingDirectory $RepoRoot -RedirectStandardOutput $StdoutLog -RedirectStandardError $StderrLog -PassThru -WindowStyle Hidden
Set-Content -Path $PidFile -Value $proc.Id

Start-Sleep -Seconds 2
try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:8787/api/health" -TimeoutSec 5
    Write-Host "[NGS] Started successfully (PID $($proc.Id)) -> http://127.0.0.1:8787 | status=$($health.status)"
    Write-Host "[NGS] Login token: data\auth_token (keep it private)"
} catch {
    Write-Warning "[NGS] Process started (PID $($proc.Id)) but health check did not respond yet. Check logs\ngs_stderr.log"
}
