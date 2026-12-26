$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'SHUCampusGuard'
$linkPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'SHUCampusGuard.lnk'
$exe = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
if ((Test-Path -LiteralPath $root) -or (Test-Path -LiteralPath $linkPath)) {
    throw 'SHUCampusGuard already exists. No files replaced.'
}
$python = Join-Path (Split-Path -Parent $exe) 'python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Please install Python 3.10 or later.' }
& $python -I -B (Join-Path $PSScriptRoot 'prepare_edge.py')
if ($LASTEXITCODE -ne 0) { exit 1 }
$scriptPath = Join-Path $root 'guard.py'
$params = '-I -B "' + $scriptPath + '" --watch'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($linkPath)
$link.TargetPath = $exe
$link.Arguments = $params
$link.WorkingDirectory = $root
$link.Description = 'SHU campus network monitor (current user)'
$link.Save()
Start-Process -FilePath $exe -ArgumentList $params -WindowStyle Hidden -WorkingDirectory $root -PassThru |
    Select-Object Id,ProcessName
Write-Host 'Open edge://extensions to load the local extension.'
