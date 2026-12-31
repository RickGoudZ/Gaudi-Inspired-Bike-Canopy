# Builds ONLY the primary arches into "Barca Roof A Frame.SLDPRT"
# as a single Structural Member weldment feature.
#   powershell -ExecutionPolicy Bypass -File build_primary_arches.ps1
param(
    [string]$Size = "CHS114.3x5.0",
    [string]$Profile = "C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\weldment profiles\BSI\chs.sldlfp",
    [string]$SolidWorks = "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS"
)
$ErrorActionPreference = "Stop"
$dlls = "sldworks", "swconst" | ForEach-Object { "$SolidWorks\api\redist\SolidWorks.Interop.$_.dll" }
$dlls | ForEach-Object { Add-Type -Path $_ }
Add-Type -Path "$PSScriptRoot\BuildPrimaryArches.cs" `
    -ReferencedAssemblies ($dlls + "System.Core", "System.Web.Extensions")

$outPart = "$PSScriptRoot\Barca Roof A Frame.SLDPRT"
$isoBmp = "$PSScriptRoot\primary_arches.bmp"
$zoomBmp = "$PSScriptRoot\primary_arches_joints.bmp"

$log = [BuildPrimaryArches]::Build("$PSScriptRoot\arches.json", $Profile, $Size, $outPart, $isoBmp, $zoomBmp)

Add-Type -AssemblyName System.Drawing
foreach ($pair in @(
    @($isoBmp, "$PSScriptRoot\primary_arches.png"),
    @($zoomBmp, "$PSScriptRoot\primary_arches_joints.png")
)) {
    if (Test-Path $pair[0]) {
        $image = [System.Drawing.Image]::FromFile($pair[0])
        $image.Save($pair[1], [System.Drawing.Imaging.ImageFormat]::Png)
        $image.Dispose()
        Remove-Item $pair[0]
    }
}
