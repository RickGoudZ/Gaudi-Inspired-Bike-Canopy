$ErrorActionPreference="Stop"
$dlls="sldworks","swconst" | ForEach-Object {"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist\SolidWorks.Interop.$_.dll"}
$dlls | ForEach-Object {Add-Type -Path $_}
Add-Type -Path "$PWD\Export4.cs" -ReferencedAssemblies ($dlls+"System.Core")
[Cad]::Run("$PWD")
