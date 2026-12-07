# ParcelHub for Windows PowerShell.  Run:  .\start.ps1
# If Windows blocks scripts, run once:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

# Find Python: the "py" launcher first, then "python".
$py = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $py = @("py", "-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $py = @("python") }
if (-not $py) {
    Write-Host "Python 3.10+ is needed. Install it from https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "and tick 'Add python.exe to PATH' in the installer. Then run this again." -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python environment (first run only)..."
    & $py[0] $py[1..9] -m venv .venv
}
& ".\.venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
& ".\.venv\Scripts\python.exe" run.py @args
