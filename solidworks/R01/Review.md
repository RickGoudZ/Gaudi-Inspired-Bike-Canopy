# Roof A   /   R01 design review

**Keep A as the fit reference. Prototype C for rain shedding. Hold fabrication.** F045 passed the installed solid test. The complete roof needs a visual and support review before adoption. See [matched plans](plan.png) and [trial details](options.png). Red in plan indicates removed panel area. The frame itself will occupy some of these strips.

## Basis and registration

I used the saved Downloads/Barca Roof Variations.blend, Roof_A_CalmCrown, since I could not verify an open Blender session. Roof-A-baseline.blend preserves the collection. In Roof-A-R01.blend isolate the locked original for comparison. Switch A, B and C exclusively with both viewport and render toggles. Keep 01 on for the rest of the roof. CUT objects share a local XY plane, so isolate them individually. No separate coupler existed in the saved collection. All three details are new.

The reference is Barca Roof A Frame.SLDPRT, Default<As Machined>, 23 solids including six baseplates. No v2 or assumed secondary network. Both use a common zero. SOLIDWORKS API metres, Y up. Binary STL mm, custom deviation read back 0.200033 mm. Blender metres, Z up. Map (X,Y,Z) to (X,-Z,Y) then scale STL by 0.001. No other translation. Blender discarded 12 duplicate triangles. Body boxes in bodies.txt and STL bottom face bounding centres independently matched these Blender pillar empties in mm.

|Plate|Pillar|X|Y|Z|
|---|---|---:|---:|---:|
|1|P6|-5000|10000|0|
|2|P5|-5000|0|0|
|5|P4|5000|0|0|

P5–P4 measures 10000 mm in both. The three centre offsets round to zero at 0.01 mm. Registration uses support centres, not the fitted arch curves.

## Fit evidence

- [Frame survey](frame.csv) reports connected areas of projected frame skin inside the modeled slab, indexed to the whole SW23 reference. Coordinates are witnesses on the panel plane. Depth measures inward from the panel perimeter there, not a 3D minimum translation. Individual SW body attribution was not retained. 172 panels showed positive overlap. No bearing was assumed. The scan tests surface crossings and cannot rule out complete containment.
- I intersected frame triangles with each local slab expanded 4 mm on both faces, buffered the footprint by 5 mm and simplified the largest connected remainder while keeping at least 4 mm in plane. Small disconnected tips were dropped. Minimum final in-plane distance to that expanded slice was 4.102 mm at B001. This supports a 4 mm mesh clearance bound before export error. It is not a measured exact CAD minimum. No remaining crossings detected.
- [Neighbour checks](neighbors.csv) use separating axes on original triangular prisms and triangulated corrected profiles for interfering pairs. Negative values are penetration. Eight crown clashes reached 32.10 mm. Four wall pairs were within 0.0002 mm of contact and received relief too. Minimum reported post-edit separating gap is 2.060 mm. C001/C007 meet C029 and C003/C005 meet C031 at crown corners. C001/2, C003/4, C005/6 and C007/8 meet along the crown seams. Wall pairs W001/2 through W007/8 meet along paired edges.
- Total face area falls 4.81%. [Register](register.csv) lists 60 losses over 10%. B053, B057, B061 and B065 each lose 36.98%. Broad diagonal slots and deep notches are visible. Revisit support height, edge strength, minimum radii, bridging and attachment before accepting those trims. Only the trial bay has couplers. The other panels have no verified load path.

## Trial bay F046 above F045

The F045 corner cut removes 1.19% and leaves a straight 139.940 mm relief. F036 shares the opposite edge beside a raised arch. F046 instead drains across the long F045 edge. Section origin is the second F045 source vertex. X runs toward its third vertex, Y across the joint into F045, Z along the outward normal. Along +Y world height falls about 0.30 mm/mm on F046 and 0.55 on F045. Water also travels along +X. Blue arrows indicate flow. The matched local projections show the section at X 1330. Section vertical is local normal.

|Detail|Assembly and access|Rain assessment|
|---|---|---|
|A|Seat F045 then F046 from outside. Offer 60 mm wide saddles from below at 580, 1330 and 2080. Allow tool access below before enclosing.|24.4 mm projected gap preserves the seam. Direct drips and wet saddle pockets likely.|
|B|Lower F045 first. Bring F046 with a 2 mm residual upper skin over it. Use 48 mm wide stepped saddles below. Tip reaches 14.6 above F045, about 39.6 total stack.|32 mm cover over central 2190 mm. Square ends admit driven rain. Water can wick under the skin and track to the low end.|
|C|Same order with 40 mm saddles, 24 mm cover and 150 mm tapered returns at each end. Tip about 12.0 above F045, 37.0 stack.|Taper removes abrupt projecting corners and reduces catch points. Shorter cover increases wind exposure. Open ends still drip.|

The skin is a conceptual integral rebate represented separately, with about 2.1 mm underside clearance at the receiving edge. Its root needs fabrication detailing. Saddle pads nominally touch F045 and sit 0.01 mm off F046 for numerical separation. These are intended seats. Frame triangle bounds clear all detail boxes by 2 mm and other panel prisms separate from them. No fasteners, bond line, insertion sweep, tool envelope, load or water test has been validated. Confirm stock, actual thickness, allowable residual web, thermal movement, tolerances, material compatibility, fastening, drainage outlets and allowable leakage.

## Cutting and reproduction

[Schedule](schedule.csv) covers A only. 180 planar instances, 170 face-up profiles grouped by cyclic rigid alignment rounded to 0.01 mm without reflection. RH means as drawn from outside. No flipped substitution. No developed or curved blanks. F043 and F045 have identical local coordinates. Alternatives require separate rebate machining information.

faces.json contains original ordered vertices in Blender world mm. For each panel use the register offset from P5, X along E01, Z outward and Y = Z cross X. profiles.json gives each local perimeter in mm. Extrude inward 25 mm except walls centred ±12.5. This is display stock only. SW pose.txt gives F045 basis rows and origin in metres. The part is local. A temporary transformed body was intersected with copies of all 23 solids in SOLIDWORKS. All returned zero errors and zero solids in fit.txt. No installed assembly was saved.

F045.SLDPRT stores PanelID, Hand, Thickness_mm, Qty 2 and Instances F045 F043 as file properties. Quantity was read back. Native weldment cut-list population remains unverified. F045.dxf is the direct selected-face export. F045-checked.dxf retains both educational notices on NOTICES. Layer 0 contains four unique lines, one closed ring and zero expected or found holes. Reopened in ezdxf at 1:1 mm. E01 1616.357 mm and relief 139.940 mm match the blank. Maximum contour discrepancy below 0.001 mm. **SOLIDWORKS Educational Product. For Instructional Use Only.**

Edit parameters.json for generator inputs in mm. In a separate R01 copy run scan.py, fit.py, check.py, options.py and review.py using the supplied environment packages, then run model.py in Blender 5.2 background mode on Roof-A-baseline.blend from that directory. This is a scripted rebuild. The Blender geometry has no live parameter drivers. The original neighbour list seeds the relief pairs. Recheck new contacts, labels and sections after changes. CAD and DXF are fixed R01 samples. trial.py changed F045 fit 4 → 6 → 4 mm and observed 4.695 → 6.745 → 4.695 mm slice clearance. The options generator also tested 25 → 26 → 25 mm on the saddle pads and bridge. These were generator tests only.
