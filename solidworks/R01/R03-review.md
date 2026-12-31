# Roof A R03    /    Inside-frame trial

**Scope**    Only B065 through B068 in the southwest edge bay change. All remaining panels and previous cutting data are R01 references. Use the scene selector for R01, A, B and slide entry. Frames 1, 11, 21, 31 and 41 show bay, central saddle, seam, underside and context.

## Connection path

The Ø114.3 mm arch runs inside the original outlines. The R02 lift bypassed this joint. R03 fits three split collars concentrically to the actual curved tube and keeps the approved panel planes. The straight cut line is 320 mm from B065's original perimeter edge, about 91 mm inboard of the tube axis and 34 mm clear of its inner tangent in plan. A saddle bridges the remaining distance. Dimensions are trial values in mm.

|Collar |Fitted center XYZ in Blender mm |Shoes |
|---|---|---|
|H1|−3591.58, −9758.74, 2348.95|B065|
|H2|−3102.41, −9758.74, 2917.60|B065, B066, B067|
|H3|−2596.79, −9758.74, 3433.52|B067, B068|

Each 36 mm wide collar has two shells, nominal 2 mm compliant lining, bolt ears and a welded pedestal. The common rail carries individually angled shoes. Riser, cap, stop and bed are separate design solids. Treat the rigid pieces as a welded or machined assembly. Collar liners are nominal contact geometry and require curvature and compression allowance. The collar datum lies on the tube centerline. The panel edges stop inside the frame.

A uses six short two-sided clamps, each with a single M8-size bolt through the joint. B uses three longer two-sided bridges with two bolts each. Both have 9 mm clearance holes in metal only and require shaped liners to match the dihedral angles. A leaves more of the seam visible. B limits plate rotation geometrically but has more bearing surface to fit and more potential to trap water. Neither provides a continuous weather seal.

## Slide sequence

1. Fit split collars around the tube. Align the empty shoes using a common fixture. Leave seam plates off. Temporarily support panels during fitting.
2. Position each blank 24 mm back along the bay's inward Y direction with a compensating rise in its own plane. Approach normal to the panel. The last 500 mm of this approach was checked with the other panels seated.
3. Slide toward the tube along the face until against the padded stop. The modeled travel is 24.4–24.7 mm along the face. The 18 mm shoe lip overlaps the face and the nominal free gap above the panel is 0.5 mm along the local shoe height. The underside sits on the liner.
4. Offer lower seam plates from below and install top plates from outside. Insert bolts through the clear joint and retain from underneath. Reverse for removal. Verify driver and wrench access on a mock-up.

## Geometry checks and limits

|ID|Loss relative to original|Minimum separating projection during slide vs adjacent panels, mm|
|---|---:|---:|
|B065|42.66%|14.84|
|B066|2.34%|17.37|
|B067|39.70%|10.45|
|B068|2.98%|16.63|

The four profiles in R03-panels.json are planar local XY outlines in mm. Each is a single convex polygon with straight edges and no internal cuts. The associated Blender collection is R03 Local flat profiles. Existing R01 schedules exclude these revisions.

The nominal 25 mm solids and their linear approach and slide envelopes passed a 4 mm offset plane screen against the SOLIDWORKS mesh (0.20 mm export deviation). The trial hardware meshes were checked for positive intersection against one another per layout and against relevant panel solids, including the slide through the shoes. An approach check included fixed saddle hardware. Contact at stops and liners is intentional. The tube fits were taken from both inner and outer wall samples. Steel-to-collar pressure, welds and tolerances are unverified.

**Prototype only.** Confirm actual material, thickness tolerance and coating before sizing the slots. Verify liner wear, thermal travel, clamp slip and uplift, retention against withdrawal, edge bearing, wrench access, load paths at the far corners and open drainage before repeating the detail. No verified structural capacity or production hardware specification. Fastener threads and weld beads are omitted. No exact SOLIDWORKS assembly check was performed for R03.
