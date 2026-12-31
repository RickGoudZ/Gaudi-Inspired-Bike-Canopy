# Renders solidworks/critical_points_diagram.png from solidworks/critical_points.json
# Side-by-side Top Plan (X-Y Blender / X-Z SW) and 3D Isometric view with color-coded Tiers.
param(
    [string]$InJson = "$PSScriptRoot\critical_points.json",
    [string]$OutPng = "$PSScriptRoot\critical_points_diagram.png"
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$data = Get-Content $InJson -Raw | ConvertFrom-Json
$W = 2200; $H = 1150
$bmp = New-Object System.Drawing.Bitmap $W, $H
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$g.Clear([System.Drawing.Color]::White)

$titleFont = New-Object System.Drawing.Font("Segoe UI", 22, [System.Drawing.FontStyle]::Bold)
$subFont   = New-Object System.Drawing.Font("Segoe UI", 14, [System.Drawing.FontStyle]::Bold)
$lblFont   = New-Object System.Drawing.Font("Segoe UI", 10.5, [System.Drawing.FontStyle]::Bold)
$smallFont = New-Object System.Drawing.Font("Segoe UI", 10, [System.Drawing.FontStyle]::Regular)

$darkBrush  = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(30, 35, 45))
$mutedBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(100, 110, 125))
$crossPen   = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(35, 65, 115), 3.6)
$otherPen   = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(155, 165, 180), 2.0)
$dashPen    = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(180, 185, 195), 1.4)
$dashPen.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash
$boxPen     = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(220, 224, 232), 1.5)

$tierColor = @{
    1 = [System.Drawing.Color]::FromArgb(220, 38, 38)    # Red
    2 = [System.Drawing.Color]::FromArgb(234, 115, 15)   # Orange
    3 = [System.Drawing.Color]::FromArgb(192, 38, 211)   # Magenta
}

# Header
$g.DrawString("Gaudi Canopy Primary Frame - Proposed Critical Points (23 Points across 3 Tiers)", $titleFont, $darkBrush, 45, 24)
$g.DrawString("Thick blue = 3 primary cross-beams (22.36m diagonals + C13) | Grey = perimeter & half-arches | Ground bases excluded", $smallFont, $mutedBrush, 48, 64)

# Panel borders
$g.DrawRectangle($boxPen, 40, 100, 920, 880)
$g.DrawRectangle($boxPen, 990, 100, 1170, 880)
$g.DrawString("TOP PLAN VIEW (20.0 m x 10.0 m)", $subFont, $darkBrush, 65, 118)
$g.DrawString("3D ISOMETRIC VIEW", $subFont, $darkBrush, 1015, 118)

# ---- LEFT PANEL: TOP PLAN (X in [-5,5], Blender Y = -SW Z in [-10, 10]) ----
# Map X [-6.5, 6.5] -> [80, 920], Y_blend [-11.5, 11.5] -> [940, 165] (equal aspect!)
$planScale = 34.0
$planCx = 500.0; $planCy = 555.0
function ToPlan($sw) {
    $x = [double]$sw[0]; $yb = -[double]$sw[2]
    return New-Object System.Drawing.PointF ([float]($planCx + $x * $planScale)), ([float]($planCy - $yb * $planScale))
}

# Footprint 10x20m dashed rectangle
$pTL = ToPlan @(-5, 0, -10); $pBR = ToPlan @(5, 0, 10)
$rectX = [Math]::Min($pTL.X, $pBR.X); $rectY = [Math]::Min($pTL.Y, $pBR.Y)
$rectW = [Math]::Abs($pBR.X - $pTL.X); $rectH = [Math]::Abs($pBR.Y - $pTL.Y)
$g.DrawRectangle($dashPen, $rectX, $rectY, $rectW, $rectH)
$g.DrawString("10.0 m", $smallFont, $mutedBrush, [float]($planCx - 22), [float]($rectY - 44))
$g.DrawString("20.0 m", $smallFont, $mutedBrush, [float]($rectX + $rectW + 14), [float]($planCy - 10))

# Draw arches (grey first, cross-beams on top)
foreach ($pass in @($false, $true)) {
    foreach ($arch in $data.arches_sampled) {
        if ($arch.is_cross_beam -ne $pass) { continue }
        $pen = if ($pass) { $crossPen } else { $otherPen }
        $pts = New-Object System.Collections.Generic.List[System.Drawing.PointF]
        foreach ($p in $arch.sw_points) { $pts.Add((ToPlan $p)) }
        $g.DrawLines($pen, $pts.ToArray())
    }
}

# Ground bases markers (small open grey squares for reference, excluded from critical points)
$basePen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(120, 130, 145), 1.8)
foreach ($bx in @(-5, 5)) {
    foreach ($bz in @(-10, 0, 10)) {
        $bp = ToPlan @($bx, 0, $bz)
        $g.DrawRectangle($basePen, $bp.X - 5, $bp.Y - 5, 10, 10)
    }
}

# Plot points in Top Plan; group coincident (X,Z) points (like K_hi / K_lo) so labels never collide
$planGroups = @{}
foreach ($pt in $data.points) {
    $k = ("{0:0.00}_{1:0.00}" -f [double]$pt.sw_xyz[0], [double]$pt.sw_xyz[2])
    if (-not $planGroups.ContainsKey($k)) { $planGroups[$k] = New-Object System.Collections.ArrayList }
    [void]$planGroups[$k].Add($pt)
}

$whiteBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::White)
$ringPen    = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(20, 20, 20), 1.5)
foreach ($kv in $planGroups.GetEnumerator()) {
    $grp = $kv.Value
    $first = $grp[0]
    $pp = ToPlan $first.sw_xyz
    # Draw largest tier marker first, smaller on top if stacked
    $sorted = $grp | Sort-Object tier -Descending
    foreach ($pt in $sorted) {
        $r = if ($pt.tier -eq 1) { 9.0 } elseif ($pt.tier -eq 2) { 6.5 } else { 6.0 }
        $br = New-Object System.Drawing.SolidBrush($tierColor[[int]$pt.tier])
        $g.FillEllipse($br, [float]($pp.X - $r), [float]($pp.Y - $r), [float](2*$r), [float](2*$r))
        $g.DrawEllipse($ringPen, [float]($pp.X - $r), [float]($pp.Y - $r), [float](2*$r), [float](2*$r))
        $br.Dispose()
    }
    $lbl = ($grp | Sort-Object id | ForEach-Object { $_.id }) -join "/"
    $dx = 10; $dy = -16
    if ([double]$first.sw_xyz[0] -lt -4.5) { $dx = -48; $dy = -10 }
    elseif ([double]$first.sw_xyz[0] -gt 4.5) { $dx = 12; $dy = -10 }
    elseif ([Math]::Abs([double]$first.sw_xyz[2]) -lt 0.1 -and [Math]::Abs([double]$first.sw_xyz[0]) -gt 1.0) { $dx = -22; $dy = -26 }
    elseif ([double]$first.sw_xyz[0] -lt -0.1) { $dx = -96; $dy = -10 }
    if ([double]$first.sw_xyz[2] -lt -9.5) { $dy = -24; $dx = -18 }
    elseif ([double]$first.sw_xyz[2] -gt 9.5) { $dy = 12; $dx = -18 }
    $brText = New-Object System.Drawing.SolidBrush($tierColor[[int]$first.tier])
    $g.DrawString($lbl, $lblFont, $brText, [float]($pp.X + $dx), [float]($pp.Y + $dy))
    $brText.Dispose()
}

# ---- RIGHT PANEL: 3D ISOMETRIC VIEW ----
# Standard isometric projection of Blender coords (x, yb=-z_sw, zb=y_sw)
# Azimuth -22 deg, elevation 30 deg spreads all 23 points cleanly in 3D
$az = -22.0 * [Math]::PI / 180.0
$el = 30.0 * [Math]::PI / 180.0
$isoScale = 44.0
$isoCx = 1575.0; $isoCy = 685.0
function ToIso($sw) {
    $x = [double]$sw[0]; $y = -[double]$sw[2]; $z = [double]$sw[1]
    $xr = $x * [Math]::Cos($az) - $y * [Math]::Sin($az)
    $yr = $x * [Math]::Sin($az) + $y * [Math]::Cos($az)
    $px = $isoCx + $xr * $isoScale
    $py = $isoCy - ($z * [Math]::Cos($el) + $yr * [Math]::Sin($el)) * $isoScale
    return New-Object System.Drawing.PointF ([float]$px), ([float]$py)
}

# Ground footprint dashed box in 3D
$c1 = ToIso @(-5, 0, -10); $c2 = ToIso @(5, 0, -10); $c3 = ToIso @(5, 0, 10); $c4 = ToIso @(-5, 0, 10)
$g.DrawLines($dashPen, @($c1, $c2, $c3, $c4, $c1))

foreach ($pass in @($false, $true)) {
    foreach ($arch in $data.arches_sampled) {
        if ($arch.is_cross_beam -ne $pass) { continue }
        $pen = if ($pass) { $crossPen } else { $otherPen }
        $pts = New-Object System.Collections.Generic.List[System.Drawing.PointF]
        foreach ($p in $arch.sw_points) { $pts.Add((ToIso $p)) }
        $g.DrawLines($pen, $pts.ToArray())
    }
}

foreach ($bx in @(-5, 5)) {
    foreach ($bz in @(-10, 0, 10)) {
        $bp = ToIso @($bx, 0, $bz)
        $g.DrawRectangle($basePen, $bp.X - 5, $bp.Y - 5, 10, 10)
    }
}

# Plot all 23 points in 3D Isometric with small tailored label offsets
$isoOffsets = @{
    "T1-1"  = @(-18, -28)
    "T1-2"  = @(-18, -28)
    "T1-3"  = @(10, -16)
    "T2-1"  = @(10, -18)
    "T2-2"  = @(-56, -18)
    "T2-3"  = @(10, -14)
    "T2-4"  = @(-56, -14)
    "T2-5"  = @(-56, -14)
    "T2-6"  = @(10, -14)
    "T2-7"  = @(-56, -12)
    "T2-8"  = @(10, -10)
    "T2-9"  = @(-56, 4)
    "T2-10" = @(10, 4)
    "T2-11" = @(10, 6)
    "T2-12" = @(-56, 6)
    "T2-13" = @(-56, -12)
    "T2-14" = @(10, -12)
    "T3-1"  = @(-18, -26)
    "T3-2"  = @(-18, 12)
    "T3-3"  = @(-56, -14)
    "T3-4"  = @(10, -16)
    "T3-5"  = @(-56, -12)
    "T3-6"  = @(10, -10)
}

foreach ($pt in $data.points) {
    $ip = ToIso $pt.sw_xyz
    $r = if ($pt.tier -eq 1) { 8.5 } elseif ($pt.tier -eq 2) { 6.5 } else { 6.0 }
    $br = New-Object System.Drawing.SolidBrush($tierColor[[int]$pt.tier])
    $g.FillEllipse($br, [float]($ip.X - $r), [float]($ip.Y - $r), [float](2*$r), [float](2*$r))
    $g.DrawEllipse($ringPen, [float]($ip.X - $r), [float]($ip.Y - $r), [float](2*$r), [float](2*$r))
    $off = $isoOffsets[$pt.id]
    $g.DrawString($pt.id, $lblFont, $br, [float]($ip.X + $off[0]), [float]($ip.Y + $off[1]))
    $br.Dispose()
}

# ---- LEGEND BAR ----
$g.DrawRectangle($boxPen, 40, 1000, 2120, 115)
$lx = 70; $ly = 1022
$legItems = @(
    @(1, "TIER 1 (Red) - 3 Points: Primary multi-arch crown & side hubs (O at 6.50 m, H_N / H_S at 5.50 m)"),
    @(2, "TIER 2 (Orange) - 14 Points: Long-diagonal K_hi & lower haunches (Y=3.60 m), 7.18 m half-arch K_lo, C13 haunches (Y=4.60 m)"),
    @(3, "TIER 3 (Magenta) - 6 Points: Perimeter end & side arch crown peaks (10.00 m span / 4.50 m height)")
)
for ($i = 0; $i -lt $legItems.Count; $i++) {
    $t = $legItems[$i][0]; $txt = $legItems[$i][1]
    $y = $ly + $i * 28
    $br = New-Object System.Drawing.SolidBrush($tierColor[$t])
    $g.FillEllipse($br, $lx, $y + 3, 14, 14)
    $g.DrawEllipse($ringPen, $lx, $y + 3, 14, 14)
    $g.DrawString($txt, $smallFont, $darkBrush, $lx + 26, $y)
    $br.Dispose()
}
$g.DrawRectangle($basePen, 1650, 1026, 12, 12)
$g.DrawString("6 Ground base locations (excluded from points)", $smallFont, $mutedBrush, 1672, 1023)

$bmp.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Host "Saved diagram: $OutPng"
