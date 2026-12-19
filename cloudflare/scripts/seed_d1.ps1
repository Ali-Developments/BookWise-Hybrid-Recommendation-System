# Upload all generated BookWise D1 SQL seed files to remote bookwise-db
# Requires: npx wrangler login (authenticated to account 844ffff550d3a3ef6861dd326cd8d00e)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$WorkerDir = Join-Path $RepoRoot "cloudflare\worker"
$SqlDir = Join-Path $RepoRoot "cloudflare\sql"

$Files = @()
$Files += Get-ChildItem -Path $SqlDir -Filter "0002_seed_models_p*.sql" | Sort-Object { [int]($_.BaseName -replace '.*_p','') }
$Files += Get-ChildItem -Path $SqlDir -Filter "0003_seed_catalog_p*.sql" | Sort-Object { [int]($_.BaseName -replace '.*_p','') }

Write-Host "Uploading $($Files.Count) SQL seed files to D1 database 'bookwise-db' (--remote)..."
$i = 0
foreach ($f in $Files) {
    $i++
    $mb = [math]::Round($f.Length / 1MB, 2)
    Write-Host "[$i/$($Files.Count)] Executing $($f.Name) ($mb MB)..."
    Push-Location $WorkerDir
    try {
        npx wrangler d1 execute bookwise-db --remote --yes --file="$($f.FullName)"
        if ($LASTEXITCODE -ne 0) {
            throw "wrangler d1 execute failed on $($f.Name) with exit code $LASTEXITCODE"
        }
    } finally {
        Pop-Location
    }
}
Write-Host "ALL $($Files.Count) D1 SQL seed files uploaded successfully."

