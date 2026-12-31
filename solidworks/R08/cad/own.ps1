# A SolidWorks of our own beside the one of the user:   own.ps1 start | stop | check. Only ever stops the process it started.
# sw.pid holds its process id, sw.start the moment it started: an id that Windows gave to another process later is never ours.
param([string]$What)
$ErrorActionPreference = "Stop"
$f = "$PSScriptRoot\sw.pid"; $g = "$PSScriptRoot\sw.start"
function Get-Own {
    if (-not ((Test-Path $f) -and (Test-Path $g))) { return $null }
    $p = Get-Process -Id ([int](Get-Content $f)) -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -eq "SLDWORKS" -and "$($p.StartTime.Ticks)" -eq (Get-Content $g -Raw).Trim()) { return $p }
}
$own = Get-Own
if ($What -eq "start") {
    if ($own) { "there is one already: $($own.Id)"; exit 0 }
    $p = Start-Process "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\SLDWORKS.exe" -ArgumentList "/r" -PassThru; $p.Id | Out-File $f -Encoding ascii; "$($p.StartTime.Ticks)" | Out-File $g -Encoding ascii; "started $($p.Id)"
} elseif ($What -eq "stop") {
    if ($own) { Stop-Process -Id $own.Id -Force; [void]$own.WaitForExit(30000); "stopped $($own.Id)" } else { "none of ours" }
    foreach ($x in $f, $g) { if (Test-Path -LiteralPath $x) { Remove-Item -LiteralPath $x } }
} elseif ($What -eq "check") {
    if ($own) { "$($own.Id)"; exit 0 } else { exit 1 }
} else { "own.ps1 start | stop | check"; exit 2 }
