$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'SHUCampusGuard'
$linkPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'SHUCampusGuard.lnk'
if (Test-Path -LiteralPath $root) {
    Set-Content -LiteralPath (Join-Path $root 'stop.flag') -Value 'stop' -Encoding ascii
}
if (Test-Path -LiteralPath $linkPath) {
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($linkPath)
    if ($shortcut.Arguments -eq ('-I -B "' + (Join-Path $root 'guard.py') + '" --watch')) {
        Remove-Item -LiteralPath $linkPath
    }
}
Write-Output 'SHUCampusGuard disabled. Wi-Fi and browser settings were left unchanged.'
