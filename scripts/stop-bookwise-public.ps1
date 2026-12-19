param([string]$Project = 'bookwise-phase4')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $root '..')

# Match the resource-name overrides used by start-bookwise-public.ps1 so that
# the verified bookwise-phase4 volume is the one preserved by compose down.
$env:BOOKWISE_BACKEND_CONTAINER = "${Project}-backend"
$env:BOOKWISE_FRONTEND_CONTAINER = "${Project}-frontend"
$env:BOOKWISE_NETWORK = "${Project}-network"
$env:BOOKWISE_DATA_VOLUME = "${Project}-data"

$pidFile = Join-Path (Get-Location) 'reports/phase5/cloudflared.pid'
if (Test-Path $pidFile) {
  $pid = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($pid) {
    $p = Get-Process -Id $pid -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -eq 'cloudflared') {
      Write-Host "Stopping BookWise cloudflared tunnel (PID $pid)..."
      Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue
    } else {
      Write-Host 'PID file found but process is not the BookWise cloudflared tunnel; leaving it alone.'
    }
  }
  Remove-Item $pidFile -ErrorAction SilentlyContinue
} else {
  Write-Host 'No BookWise tunnel PID file found; not stopping any cloudflared process.'
}

Write-Host "Stopping Docker stack ($Project)... (database volume preserved)"
docker compose -p $Project down
if ($LASTEXITCODE -ne 0) { throw 'docker compose down failed' }
Write-Host 'Stopped. Data volume was NOT removed.'