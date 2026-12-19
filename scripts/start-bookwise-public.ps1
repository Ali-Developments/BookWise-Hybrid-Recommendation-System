param(
  [string]$Project = 'bookwise-phase4',
  [int]$Port = 8080
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $root '..')
New-Item -ItemType Directory -Force -Path reports/phase5 | Out-Null

# docker-compose.yml declares fixed resource names. These overrides keep the
# verified bookwise-phase4 container/network/volume names (and the existing
# persistent account database) instead of creating a fresh bookwise-data volume.
$env:BOOKWISE_BACKEND_CONTAINER = "${Project}-backend"
$env:BOOKWISE_FRONTEND_CONTAINER = "${Project}-frontend"
$env:BOOKWISE_NETWORK = "${Project}-network"
$env:BOOKWISE_DATA_VOLUME = "${Project}-data"

Write-Host 'Starting BookWise Docker stack...'
docker compose -p $Project up -d
if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed' }

Write-Host 'Waiting for backend readiness...'
$ok = $false
for ($i=0; $i -lt 90; $i++) {
  try {
    $r = Invoke-WebRequest -UseBasicParsing "http://localhost:$Port/health/ready" -TimeoutSec 5
    if ($r.StatusCode -eq 200) { $ok = $true; break }
  } catch {}
  Start-Sleep -Seconds 2
}
if (-not $ok) { throw "Backend did not become ready on http://localhost:$Port" }

$cf = Join-Path $env:TEMP 'cloudflared\cloudflared.exe'
if (!(Test-Path $cf)) {
  $dir = Split-Path -Parent $cf
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  Write-Host 'Downloading cloudflared (official Cloudflare release)...'
  Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile $cf -UseBasicParsing
}

$log = Join-Path (Get-Location) 'reports/phase5/cloudflared.log'
$err = Join-Path (Get-Location) 'reports/phase5/cloudflared.err.log'
Write-Host 'Starting Cloudflare Quick Tunnel...'
$proc = Start-Process -FilePath $cf -ArgumentList @('tunnel','--url',"http://localhost:$Port",'--no-autoupdate') -PassThru -RedirectStandardOutput $log -RedirectStandardError $err
$proc.Id | Set-Content (Join-Path (Get-Location) 'reports/phase5/cloudflared.pid') -Encoding ascii

$url = $null
for ($i=0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 2
  foreach ($path in @($log, $err)) {
    if (Test-Path $path) {
      $m = Select-String -Path $path -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -AllMatches | Select-Object -First 1
      if ($m) { $url = $m.Matches[0].Value; break }
    }
  }
  if ($url) { break }
}
if (-not $url) { Write-Warning 'Tunnel started but URL not detected yet. Check reports/phase5/cloudflared.err.log'; exit 0 }

$url | Set-Content (Join-Path (Get-Location) 'reports/phase5/public_url.txt') -Encoding ascii
Write-Host ""
Write-Host "BookWise is running."
Write-Host "Local:  http://localhost:$Port"
Write-Host "Public: $url"
Write-Host "DB volume is preserved across restarts (bookwise-phase4-data)."