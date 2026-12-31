# Builds the declustered frame + 6 ISO baseplates + 23 locked color-coded critical points
# in SolidWorks from arches_declustered.json and critical_points.json.
#   powershell -ExecutionPolicy Bypass -File build_declustered_frame.ps1
param(
    [string]$Profile = "C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\weldment profiles\BSI\chs.sldlfp",
    [string]$SolidWorks = "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS"
)
$ErrorActionPreference = "Stop"
$dlls = "sldworks", "swconst" | ForEach-Object { "$SolidWorks\api\redist\SolidWorks.Interop.$_.dll" }
$dlls | ForEach-Object { Add-Type -Path $_ }
Add-Type -Path "$PSScriptRoot\BuildDeclusteredFrame.cs" `
    -ReferencedAssemblies ($dlls + "System.Core", "System.Web.Extensions")

$outPart = "$PSScriptRoot\Barca Roof A Frame.SLDPRT"
$fallbackPart = "$PSScriptRoot\Barca Roof A Frame v2.SLDPRT"
$isoBmp = "$PSScriptRoot\declustered_sw_iso.bmp"
$baseBmp = "$PSScriptRoot\declustered_sw_base.bmp"
$apexBmp = "$PSScriptRoot\declustered_sw_apex.bmp"
$hubBmp = "$PSScriptRoot\declustered_sw_hub.bmp"

$log = [BuildDeclusteredFrame]::Build(
    "$PSScriptRoot\arches_declustered.json",
    "$PSScriptRoot\critical_points.json",
    $Profile,
    $outPart,
    $fallbackPart,
    $isoBmp,
    $baseBmp,
    $apexBmp,
    $hubBmp
)

Add-Type -AssemblyName System.Drawing
foreach ($pair in @(
    @($isoBmp, "$PSScriptRoot\declustered_sw_iso.png"),
    @($baseBmp, "$PSScriptRoot\declustered_sw_base.png"),
    @($apexBmp, "$PSScriptRoot\declustered_sw_apex.png"),
    @($hubBmp, "$PSScriptRoot\declustered_sw_hub.png")
)) {
    if (Test-Path $pair[0]) {
        $image = [System.Drawing.Image]::FromFile($pair[0])
        $image.Save($pair[1], [System.Drawing.Imaging.ImageFormat]::Png)
        $image.Dispose()
        Remove-Item $pair[0]
    }
}
