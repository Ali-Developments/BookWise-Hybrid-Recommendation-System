param([string]$Project = 'bookwise-phase4')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $root '..')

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