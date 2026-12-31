# Roof A R05    /    Seam redistribution trial

Open Roof-A-R05.blend. Scenes 01 and 02 show the original 28 in orange and their replacements in teal. Scenes 03 and 04 isolate them on the R04 frame. Scene 05 pairs every blank at the same scale, rotated for comparison. Each label gives the loss relative to that panel's approved area. Camera frames 1, 11, 21, 31 and 41 show overall, northeast border, northeast walls, central walls and plan. The frame and original files are unchanged.

## Decision

Use R05 for the next clamp study. It removes the largest individual area deficits with little change to total trimming. It shifts some area from the neighboring field and border panels. F034, F036, F038 and F040 reach 29.43% loss. A stock or tolerance change could put these back over the threshold.

|Group|Count|R04 fitted m²|R05 fitted m²|R04 trim m²|R05 trim m²|
|---|---:|---:|---:|---:|---:|
|Original over 30%|28|14.382|16.588|5.700|6.018|
|Affected neighbors|92|61.512|60.609|4.846|4.376|
|Unchanged|60|150.197|150.197|6.151|6.151|
|All|180|226.091|227.395|16.697|16.544|

Loss compares fitted area with the original approved Blender face including the seam inset. Trim compares the current inset face with the final outline after beam and slide relief. The 28 gain 2.206 m² of face area but require 0.317 m² more trimming. Their neighbors offset this, giving 0.153 m² less trim overall. These are geometric areas. Sheet yield depends on nesting.

## Fit

I adjusted shared junctions together using mirrored locations and kept the triangular seam network. The corner wall tops rise 135 mm and the middle wall tops rise 90 mm. The largest junction movement is 172 mm in 3D. The 58 moved arch junctions are within 0.009 mm of the sampled centerlines before seam inset and cutback. The six wall intersections move vertically on their previous lines. No closed internal beam cuts. All 180 faces are flat. The 25 mm thickness remains provisional.

I tried alternative in-plane slide directions, then reduced the extra tube allowance in the cut generator from 8 to 6.6 mm and the neighbor allowance from 3.5 to 3.05 mm for the affected faces. R04 clearance tests were retained. All 24 mm strokes cleared the R04 frame mesh at the 4 mm screen and the bounds of seated neighbors at the 1.5 mm screen. The project mesh uses a 0.20 mm export setting. The reopened Blender solids passed a second surface intersection test. The tests cover the final stroke individually. Full approach, installation sequence, fabrication variation and physical mounting remain unverified.

Short R03 A clamps remain a preference. No hardware modeled. The 174 candidate stations include six pairs for shared collars. Use stations.csv for seat and retraction coordinates, comparison.csv for all 180 area results, junctions.csv for seam movements and audit.csv for projected clearance data. R05.json uses millimetres and local axes. R04 cutting files do not describe the changed panels.
