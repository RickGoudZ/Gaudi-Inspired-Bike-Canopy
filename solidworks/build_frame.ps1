# Builds "Barca Roof Frame.SLDPRT" in SolidWorks from arches.json.
#   powershell -ExecutionPolicy Bypass -File build_frame.ps1
# -Size is a configuration name of the BSI CHS profile; -ListSizes prints them.
param(
    [string]$Size = "CHS114.3x5.0",
    [string]$Profile = "C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\weldment profiles\BSI\chs.sldlfp",
    [string]$SolidWorks = "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS",
    [switch]$ListSizes
)
$ErrorActionPreference = "Stop"
$dlls = "sldworks", "swconst" | ForEach-Object { "$SolidWorks\api\redist\SolidWorks.Interop.$_.dll" }
$dlls | ForEach-Object { Add-Type -Path $_ }
Add-Type -Path "$PSScriptRoot\BuildFrame.cs", "$PSScriptRoot\Joints.cs" `
    -ReferencedAssemblies ($dlls + "System.Core", "System.Web.Extensions")

if ($ListSizes) { [BuildFrame]::Sizes($Profile); return }
[BuildFrame]::Build("$PSScriptRoot\arches.json", $Profile, $Size,
    "$PSScriptRoot\Barca Roof Frame.SLDPRT", "$PSScriptRoot\frame.bmp")

# SolidWorks only writes bitmaps
Add-Type -AssemblyName System.Drawing
$image = [System.Drawing.Image]::FromFile("$PSScriptRoot\frame.bmp")
$image.Save("$PSScriptRoot\frame.png", [System.Drawing.Imaging.ImageFormat]::Png)
$image.Dispose()
Remove-Item "$PSScriptRoot\frame.bmp"
