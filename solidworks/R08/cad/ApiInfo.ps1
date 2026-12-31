param($pat)
Add-Type -Path "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist\SolidWorks.Interop.sldworks.dll"; Add-Type -Path "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\api\redist\SolidWorks.Interop.swconst.dll"
foreach ($q in $pat -split ',') { $t,$m = $q -split '\.'; $ty = ("SolidWorks.Interop.sldworks.$t" -as [type]); if (-not $ty) { $ty = "SolidWorks.Interop.swconst.$t" -as [type]; [enum]::GetNames($ty) | ForEach-Object { "$t.$_ = " + [int]($ty::$_) }; continue }; $ty.GetMembers() | Where-Object { $_.Name -match $m } | ForEach-Object { "$t : $_" } }
