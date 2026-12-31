# Compile one C# file together with Sw.cs and run Cad.Run(args).   powershell -ExecutionPolicy Bypass -File run.ps1 Info.cs [args]
# With SW_OWN=1 (port.sh) it only ever talks to the SolidWorks that own.ps1 started, never to another one.
param([string]$File, [Parameter(ValueFromRemainingArguments=$true)][string[]]$Rest)
$ErrorActionPreference = "Stop"
$dlls = "sldworks", "swconst" | ForEach-Object { "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist\SolidWorks.Interop.$_.dll" }
$dlls | ForEach-Object { Add-Type -Path $_ }
Add-Type -Path "$PSScriptRoot\Sw.cs", "$PSScriptRoot\$File" -ReferencedAssemblies ($dlls + "System.Core", "System.Web.Extensions")
if ($null -eq $Rest) { $Rest = @() }
if ($env:SW_OWN) {
    $id = & "$PSScriptRoot\own.ps1" check
    if (-not $id) { Write-Output "no SolidWorks of our own is running (own.ps1 start)"; exit 1 }
    [Sw]::Pid = "$id"
} elseif ($env:SWPID) { [Sw]::Pid = $env:SWPID } elseif (Test-Path "$PSScriptRoot\sw.pid") { [Sw]::Pid = (Get-Content "$PSScriptRoot\sw.pid" -Raw).Trim() }
try { [Cad]::Run([string[]]$Rest) } catch { $x = $_.Exception; while ($x.InnerException) { $x = $x.InnerException }; Write-Output "FAILED: $($x.Message)"; exit 1 }
