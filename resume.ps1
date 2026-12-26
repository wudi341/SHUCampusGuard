$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'SHUCampusGuard'
$linkPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'SHUCampusGuard.lnk'
$scriptPath = Join-Path $root 'guard.py'
if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) { throw 'Monitor is not installed.' }
$exe = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
$params = '-I -B "' + $scriptPath + '" --watch'
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($linkPath)
if ((Test-Path -LiteralPath $linkPath) -and $link.Arguments -ne $params) {
    throw 'Existing shortcut has a different target.'
}
$link.TargetPath = $exe
$link.Arguments = $params
$link.WorkingDirectory = $root
$link.Description = 'SHU campus network monitor (current user)'
$link.Save()
$flag = Join-Path $root 'stop.flag'
if (Test-Path -LiteralPath $flag -PathType Leaf) { Remove-Item -LiteralPath $flag }
Start-Process -FilePath $exe -ArgumentList $params -WindowStyle Hidden -WorkingDirectory $root
Write-Output 'SHUCampusGuard enabled.'
