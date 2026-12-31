# Roof A R04    /    Frame and full panel fit

Open Roof-A-R04.blend. Scene 01 has 180 fitted panels. Compare frame scenes 03 (source) and 02 (revised) at frame 11 in plan and 41 near the crossing. Frame 1 is the whole roof, 21 the southwest edge and 31 a crown detail. The optional Stations collection contains axis-to-edge lines. Show overlays to read the labels. Entry shows each panel backed out by 24 mm. Use the cut profiles one at a time in local XY.

## Frame decision

The source is Barca Roof A Frame.SLDPRT, Default<As Machined>. The separate Roof A R04.SLDPRT was rebuilt with the project's declustered-frame weldment generator. Original primary spans, perimeter arches, six baseplates, 350 mm perimeter pickups and 600 mm secondary pickups remain. The secondary pairs now follow the straight plan chord from one lifted connection to the opposite one. Their north and south crossings move from ±5157.37 to ±4815.82 mm in Blender Y. Each pair meets with horizontal tangents at the previous 5495.77 mm elevation. Circular biarcs start at 1.09 radians to horizontal with a distance ratio of 0.85. The former 4.091° heading change is removed. This is a geometry revision. The effect on thrust, joint capacity and support loads remains unverified.

The generator reported 23 solids, zero feature errors, zero bad bases, zero joint overlaps above 0.5 cm³ and zero joint gaps above 0.05 mm among the checked pairs. See build.log. The CAD file is from SOLIDWORKS Student Edition, academic use only. The R04 mesh is from that rebuilt part. The STL deviation setting was 0.20003 mm. Map SOLIDWORKS XYZ to Blender X,−Z,Y and scale STL millimetres by 0.001. The origin is unchanged.

## Blanks and attachment points

Reused the approved layout and panel IDs. The unclipped seam nodes now reference the raised arches, with the original central vent offset retained. Stock is provisionally 25 mm centered in the panel plane. The panels remain flat. Tube relief consists of straight segments connected to an outer edge. No holes or separate islands. R04.json stores each local basis, world origin, perimeter, retraction vector and attachment coordinates in mm. Previous DXFs and schedules are superseded for this geometry.

The preferred seam hardware remains R03 A, two short removable clamps. No hardware is installed in this study. Each panel has one candidate edge seat on a straight segment at least 24 mm long. The search used a maximum radial reach of 34 mm beyond the tube skin and a maximum centerline offset of 12.5 mm normal to the panel. Of the 180 proposed edge points, 145 are within 3 mm of the beam center plane. See stations.csv for each contact and in-plane slide. These are geometric candidates. No claim is made that one attachment supports a panel or that the R03 collar and shoe sizes fit unchanged.

The 174 independently selected positions have at least 42 mm axis-point spacing. The following six pairs use a common station ID because their individual projected stations are within 12 mm. Check a multi-shoe collar at those positions before fixing the bracket dimensions.

|Station|Panels|
|---|---|
|S-C030|C030 and C002|
|S-C032|C032 and C008|
|S-C001|C001 and C029|
|S-C007|C007 and C031|
|S-B084|B084 and B082|
|S-B086|B086 and B088|

## Fit checks

The reopened Blender geometry differed from the calculated solids by at most 0.0015 mm at the vertices. All 181 visible meshes passed pairwise surface-intersection tests. See verify.log. The in-plane 24 mm slide was screened individually against the exported steel and the uncut bounds of seated neighbors. The frame passed a 4 mm clearance screen and neighbors passed 1.5 mm. audit.csv records projected distances within expanded slabs. Infinite means the slab has no nearby geometry. This is a mesh check of the final stroke. Approach from outside the roof, simultaneous installation, tool access and hardware fit are untested.

B065 and B067 lose 13.78% and 16.93% of their approved areas. Across the entire model 28 blanks lose at least 30%. B039 and B051 lose 39.99% and the greatest wall loss is 41.05%. Some area changes are due to relocation of the panel boundaries. Check edge stiffness, drainage, small facets, stock tolerances and withdrawal restraint before releasing blanks.
