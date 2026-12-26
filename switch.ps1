$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'SHUCampusGuard'
$flag = Join-Path $root 'stop.flag'
$state = Join-Path $root 'status.json'
$scriptPath = Join-Path $root 'guard.py'
$exe = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
$python = Join-Path (Split-Path -Parent $exe) 'python.exe'
& $python -I -B (Join-Path $PSScriptRoot 'prepare_browser.py') --switch
if ($LASTEXITCODE -ne 0) { exit 1 }
if (Test-Path -LiteralPath $flag) {
    Write-Host 'The monitor remains paused. Resume it when ready.'
    exit 0
}
# Let this installation exit cooperatively. Never terminate another Python process.
$monitor = $null
if (Test-Path -LiteralPath $state) {
    $previous = Get-Content -LiteralPath $state -Encoding UTF8 -Raw | ConvertFrom-Json
    $monitor = Get-Process -Id $previous.pid -ErrorAction SilentlyContinue
}
if ($monitor -and $monitor.ProcessName -eq 'pythonw') {
    New-Item -Path $flag -ItemType File | Out-Null
    try {
        if (-not $monitor.WaitForExit(25000)) {
            throw 'Monitor did not exit. Please stop and resume the monitor manually.'
        }
    } finally {
        Remove-Item -LiteralPath $flag
    }
}
$params = '-I -B "' + $scriptPath + '" --watch'
$next = Start-Process -FilePath $exe -ArgumentList $params -WindowStyle Hidden -WorkingDirectory $root -PassThru
for ($i = 0; $i -lt 50; $i++) {
    Start-Sleep -Milliseconds 500
    if ($next.HasExited) { break }
    if (Test-Path -LiteralPath $state) {
        $current = Get-Content -LiteralPath $state -Encoding UTF8 -Raw | ConvertFrom-Json
        if ($current.pid -eq $next.Id) {
            Write-Host "Monitor is running with $($current.browser)."
            exit 0
        }
    }
}
throw 'Could not confirm restart. Please check the monitor status.'
