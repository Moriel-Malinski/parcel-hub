# Puts a "ParcelHub" icon on your Desktop that starts the app.
# Runs once automatically from start.bat / start.ps1. Run it again any time to recreate the icon.
param([switch]$Force)
Set-Location -Path $PSScriptRoot
$marker = Join-Path $PSScriptRoot "data\shortcut-created"
if ((Test-Path $marker) -and -not $Force) { exit 0 }
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path $desktop "ParcelHub.lnk"))
    $lnk.TargetPath = Join-Path $PSScriptRoot "start.bat"
    $lnk.WorkingDirectory = $PSScriptRoot
    $lnk.IconLocation = (Join-Path $PSScriptRoot "web\icon.ico") + ",0"
    $lnk.Description = "ParcelHub - all your packages in one place"
    $lnk.WindowStyle = 7   # start minimized; the app opens in your browser
    $lnk.Save()
    New-Item -ItemType Directory -Force -Path (Split-Path $marker) | Out-Null
    Set-Content -Path $marker -Value (Get-Date -Format o)
    Write-Host "Added a ParcelHub icon to your Desktop."
} catch {
    Write-Host "Could not create the Desktop icon: $($_.Exception.Message)"
}
