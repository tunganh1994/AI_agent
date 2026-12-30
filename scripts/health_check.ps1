# Run live subsystem health checks for NEXUS GAME STUDIO
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "=== NGS LOCAL HEALTH CHECK ==="
$VenvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
Write-Host ("Venv Python : " + (Test-Path $VenvPy))
Write-Host (".env file   : " + (Test-Path (Join-Path $RepoRoot ".env")))

$Url = & $VenvPy (Join-Path $PSScriptRoot "start_studio.py") --print-url
try {
    $h = Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 5
    Write-Host ("API Server  : OK (" + $h.service + " / " + $h.runtime + ")")
    $token = (Get-Content (Join-Path $RepoRoot "data\auth_token") -Raw).Trim()
    $d = Invoke-RestMethod -Uri "$Url/api/dashboard" -Headers @{ Authorization = "Bearer $token" } -TimeoutSec 5
    Write-Host ("Dashboard   : projects=" + $d.projects_count + " runs=" + $d.runs_count + " tasks=" + $d.tasks_count + " assets=" + $d.assets_count)
} catch {
    Write-Host ("API Server  : OFFLINE (" + $_.Exception.Message + ")")
}
