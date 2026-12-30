# Gracefully stop NEXUS GAME STUDIO local server
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $RepoRoot "data\ngs_server.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "[NGS] No PID file found; server does not appear to be running."
    exit 0
}

$serverPid = Get-Content $PidFile -ErrorAction SilentlyContinue
if ($serverPid -and (Get-Process -Id $serverPid -ErrorAction SilentlyContinue)) {
    Stop-Process -Id $serverPid -Force
    Write-Host "[NGS] Stopped process PID $serverPid."
} else {
    Write-Host "[NGS] Process PID $serverPid is no longer running."
}
Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
