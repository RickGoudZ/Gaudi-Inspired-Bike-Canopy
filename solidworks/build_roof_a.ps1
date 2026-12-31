# Builds "Barca Roof A Frame.SLDPRT" in SolidWorks from arches.json and roof_a_frame.json.
#   powershell -ExecutionPolicy Bypass -File build_roof_a.ps1
param(
    [string]$Profile = "C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\weldment profiles\BSI\chs.sldlfp",
    [string]$SolidWorks = "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS"
)
$ErrorActionPreference = "Stop"
$dlls = "sldworks", "swconst" | ForEach-Object { "$SolidWorks\api\redist\SolidWorks.Interop.$_.dll" }
$dlls | ForEach-Object { Add-Type -Path $_ }
Add-Type -Path "$PSScriptRoot\BuildRoofA.cs" `
    -ReferencedAssemblies ($dlls + "System.Core", "System.Web.Extensions")

$outPart = "$PSScriptRoot\Barca Roof A Frame.SLDPRT"
$isoBmp = "$PSScriptRoot\roof_a_frame.bmp"
$zoomBmp = "$PSScriptRoot\roof_a_joints.bmp"

$log = [BuildRoofA]::Build("$PSScriptRoot\arches.json", "$PSScriptRoot\roof_a_frame.json",
    $Profile, $outPart, $isoBmp, $zoomBmp)
Write-Output $log

Add-Type -AssemblyName System.Drawing
foreach ($pair in @(
    @($isoBmp, "$PSScriptRoot\roof_a_frame.png"),
    @($zoomBmp, "$PSScriptRoot\roof_a_joints.png")
)) {
    if (Test-Path $pair[0]) {
        $image = [System.Drawing.Image]::FromFile($pair[0])
        $image.Save($pair[1], [System.Drawing.Imaging.ImageFormat]::Png)
        $image.Dispose()
        Remove-Item $pair[0]
    }
}
