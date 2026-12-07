# Updates ParcelHub's code and keeps everything you set up.
#
#   .\update.ps1                      downloads the newest version from GitHub
#   .\update.ps1 C:\path\to\file.zip  uses that zip
#
# Never touched: data\ (your password, API keys, Gmail app password, packages), .env, .venv\, custom_carriers\
# A backup of data\ is made first in  %USERPROFILE%\parcel-hub-backups\
param([string]$Zip)
$ErrorActionPreference = "Stop"
$app = $PSScriptRoot
# Also works when the lines are pasted into PowerShell instead of run as a file.
if (-not $app) { $app = Join-Path $HOME "parcel-hub" }
if (-not (Test-Path (Join-Path $app "run.py"))) { Write-Host "ParcelHub folder not found: $app" -ForegroundColor Yellow; return }

if (-not $Zip) {
    # Download the newest version straight from GitHub.
    $Zip = Join-Path $env:TEMP "parcel-hub-latest.zip"
    try {
        Write-Host "Downloading the latest ParcelHub from GitHub..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/Moriel-Malinski/parcel-hub/zip/refs/heads/main" -OutFile $Zip
    } catch {
        Write-Host "Couldn't reach GitHub ($($_.Exception.Message)). Using the newest parcel-hub*.zip in Downloads." -ForegroundColor Yellow
        $found = Get-ChildItem (Join-Path $HOME "Downloads") -Filter "parcel-hub*.zip" -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $found) { Write-Host "No parcel-hub*.zip found in Downloads." -ForegroundColor Yellow; return }
        $Zip = $found.FullName
    }
}
Write-Host "Updating from: $Zip"

# 1. Back up your data first.
$data = Join-Path $app "data"
if (Test-Path $data) {
    $backup = Join-Path $HOME ("parcel-hub-backups\data-" + (Get-Date -Format "yyyy-MM-dd_HH-mm-ss"))
    New-Item -ItemType Directory -Force -Path $backup | Out-Null
    Copy-Item -Path (Join-Path $data "*") -Destination $backup -Recurse -Force
    Write-Host "Backed up your data to: $backup"
}

# 2. Unpack the new version somewhere temporary.
$tmp = Join-Path $env:TEMP ("parcelhub-update-" + [guid]::NewGuid())
Expand-Archive -LiteralPath $Zip -DestinationPath $tmp -Force
$src = Get-ChildItem $tmp -Directory | Where-Object { Test-Path (Join-Path $_.FullName "run.py") } | Select-Object -First 1 -ExpandProperty FullName
if (-not $src) { $src = $tmp }

# 3. Copy the code over, skipping your data, settings and Python environment.
robocopy $src $app /E /XD data .venv .git custom_carriers /XF .env /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host "Copy failed (robocopy code $LASTEXITCODE)." -ForegroundColor Red; return }
Remove-Item -Recurse -Force $tmp

Write-Host ""
Write-Host "ParcelHub is updated. Your settings and packages were kept." -ForegroundColor Green
Write-Host "If ParcelHub is running, close its window and start it again (start.bat or the Desktop icon)."
