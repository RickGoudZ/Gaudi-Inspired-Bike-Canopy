# Roof A R08 | Rain-tight clear panels

**Status: whole roof built (`Roof-A-R08.blend`). Rick approved the rain design on 24 December 2026, the rails on 25 December 2026 and the look on 26 December 2026. Every part now has a way to be made and a way to be put in place, tested with the real solids. The strength check is a concept check: an engineer must repeat it before anyone builds this.**

## Goal

Keep the bike area dry (UR-G09) and lead the water away in a controlled way (UR-G13), without changing the shape of Roof A.

R08 keeps the R06 frame, seams, light lines and clamp places. Panel edges move in a little where a bar or a seal needs it, and the clamps sit 3.5 mm higher. The slide-in order is new (`mount.json`), because the supports under the roof take up room. Panels stay flat and have no holes. The clamps get no extension arms.

## Decided

- Roof A stays the main design for now.
- Panels may be polymer. The material used here is translucent polycarbonate.
- Rain is solved before the strength check.
- The rails under the roof stay ("Keep the rails", 25 December 2026). They are dark, like the arches.
- The look is approved ("Looks really good", 26 December 2026). The panels must be fully manufacturable, then the roof goes to SolidWorks.

## Result

| Item | Value |
|---|---|
| Panels | 180, made of 240 sheets; 42 panels have one joint bar, 6 have three |
| Seams with a strip | 196 (194 clamped, 2 without clamps) |
| Weight of the skin, without supports, steel frame and collars | 1.82 t, of which rims 0.71 t, sheets 0.54 t, strips 0.12 t |
| Supports under the skin | 134 rails, 124 joints, 430 clips, 210 hangers: 1.89 t, studs, bolts and rubber pads included |
| Fullest part in the concept strength check | 98% of its limit (a sheet) |
| Drains | 6. Concrete 0.59 t and gratings 0.32 t in total |
| Rain that lands on a drain in the model | 94% of 195 m² |
| Puddles deeper than 8 mm and over 0.3 litre | none |
| Open gaps against straight rain and rain at 35 degrees | none |

`BUILD.md` has the exact dimensions, `check.py` the measurements, `parts.csv` every part and `renders/` the pictures. The rain numbers come from a geometric model with a 20 mm grid. They are not a spray test.

## Design

### 1. Panel: clear sheet in a thin aluminium rim

A 16 mm multiwall polycarbonate sheet sits in an aluminium rim. The rim is 25 mm thick on the outside, so the R06 clamp geometry still fits.

| Approach | Good | Bad |
|---|---|---|
| Bare 25 mm multiwall sheet | Lightest and simplest | Clamps can crush it, the cell ends are exposed, and 56 of 388 clamps have too little room for heat growth |
| **Sheet in aluminium rim (chosen)** | The clamp grips metal, the cell ends are sealed, and the sheet can grow inside the rim | Many different rims to make, and more cost |
| Solid polycarbonate sheet | No cells to seal | About 2.7 t at 10 mm |

- **Weight:** a bare 25 mm multiwall skin is about 0.8 t, against about 3.9 t for 25 mm plywood. With 16 mm sheets, rims, gaskets, strips and clamps the built skin comes to 1.82 t.
- **Sheet size:** the widest standard sheet is 2.1 m. The cells should run downhill so condensation can drain. That makes 48 of the 180 panels too wide for one sheet, so 42 get one slim joint bar running downhill and 6 get three.
- **Heat growth:** polycarbonate grows about 0.065 mm per metre per degree. With a 40 degree rise, 36 clamps are still tight with an aluminium rim. This is a cautious count, because it uses the narrowest gap along the whole seam. Those rims are trimmed by up to 5 mm along the tight seam.
- **Rim lip:** the lip is 2 mm thick and stands 4.5 mm above the sheet. It holds a thin film of water at the low edge, below the 8 mm puddle limit. Drain notches are still an option.

### 2. Seams: cover strips under the clamps

![Water paths and seam options](rain-options.png)

- Option A in the figure, on all 194 clamped seams (about 386 m).
- The strip is about 95 mm wide and goes on after the panels, under the clamp's top plate.
- Each strip is one folded piece. Where strips end, a junction cover lies over them.
- Two lines of rubber stop the water: a lip along the strip edge and the tape behind it. Both close round the corners.
- Shallow folds get a clear 2 mm strip. Sharp folds get folded aluminium.
- Each clamp bolt passes through a hole with 2 mm room all round, under the clamp's top plate. The sealing washer is not modelled.

### 3. Tubes, junctions and feet

- Flexible EPDM flashing along every panel edge beside a tube.
- A small aluminium cover where three or more panels meet, with a soft EPDM boot under it where a tube passes.
- Soft plugs at eight corners where a tube left a small gap.
- A clear folded cover over each half of the crown light slit.
- A drain at each of the six feet, with an arm under both walls. At the two middle feet rain also runs down the tube, so the drain closes round the foot plate.

### 4. Supports under the skin

The first strength check showed that the panels, held only by the R06 collars and clamps, are not stiff enough on the long edges. Rails under the long seams solve that.

- A round steel tube (34 to 89 mm) hangs under each long seam and ends on a welded joint of solid bars on the arch tubes. 37 of the 134 rails go up last, because a panel has to pass there first. These have a flange with 4 M10 bolts at each end, so no welding is needed under the roof. A 3 mm pack of shims at each end gives the play to bring such a rail up between two fixed joints.
- Clips join the rail to the rims, hangers join the arch tubes to the rims. Both hold in a groove on the underside of the rim, so no panel needs a hole. An M6 stud with a T-nut hangs in that groove. It is pushed sideways into an open notch of the clip, and a flat spanner turns the nut from the side. Each clip lets its panel slide a few mm along the seam: this keeps the rims from bending in a storm and leaves room for heat.
- Four crown arches float above the rain skin. Nothing may hang from them there, because it would go through the flashing. A thicker rail under those seams does the work.
- All collars keep their R06 shape and normal steel (S355).
- 26 planned seats are left out: 17 had no room or sat right beside another one, four hangers at C029 and C031 would stand in the way of the panel, and five sit so close to another seat that no stud can wait there. The strength check counts only the seats that are built.

## Strength, concept level

Loads follow EN 1991: own weight, wind with 0.65 kN/m² peak pressure, and snow with 0.56 kN/m² on plan, also on half the roof.

| Part | Fullest one, share of its limit |
|---|---|
| Sheet | 98% |
| Rim | 79% |
| Weld of a rim corner | 92% |
| Joint of the two rim halves | 81% |
| Joint bar in a panel | 55% |
| Rail | 98% |
| Bolted end of a rail | 82% |
| Joint bar under the roof | 66% |
| Collar | 42% |
| Clamp | 84% |
| Clip | 52% |
| Hanger | 35% |
| Arch tube | 44% |

- **Feet:** at most 34 kN pull, 58 kN press and 36 kN sideways per foot. `BASEPLATE_DESIGN.md` counts on 35, 98 and 78 kN. The pull is close to that value, so check the base plate for it.
- **Movement:** the steel moves up to 32 mm and the skin up to 53 mm.
- **Buckling:** the frame buckles at 9 times the load. Bending from the moved shape adds 13%, and that is in the numbers.
- **Clamps only press:** their 4 mm plates bend if the bolt is tight, so the bolt turns only 0.3 mm after the cap touches (a quarter turn on M8). The check counts the pull with the stiffest rubber, and does not count on them to hold a panel along the seam. The clips, hangers and collars do that. The bolts are set by turns, not by torque (`make/README.md`).
- **The sheet has no spare:** the 98% counts a sheet that is narrower than the maker's table as stronger. If only the grip of its edges counts, four sheets reach 107% at 0.65 kN/m² wind, and 98% at the 0.60 kN/m² that EN 1991-1-4 gives for open land in wind area III. Ask the maker for the value of an 825 x 3200 mm sheet before ordering.
- **Not in this check:** a person on the roof (work from a lift, never step on the skin), drifting snow, fatigue and shaking, wind on the bare steel, a car against a leg, the welds of the feet on the tubes, joins in the 22 m tubes, and the weight of the foundation against the 34 kN pull. Another place than wind area III needs a new check.
- **Assumed values:** the strength of clips, slot nuts and collars, and the stiffness of the rubber. The sum was repeated with rubber half as stiff, twice as stiff, and stuck hard (`loop/sensitivity.txt`): no part passes 101%. With fully fixed feet instead of pinned ones, most values drop. Four rails at the feet (W002, W004, W006, W008) then show 175%, but only because the sum counts their 12 kN of push over the whole 2.6 m. It works over the last 0.4 m, and there the tube is used for about 15%.
- **Clips hold by shape:** across the seam the stud sits in a notch and the T-nut in its groove. Friction only counts along the seam.

## Making and mounting

`make/` holds the work papers: saw lists, stock plan, flat patterns, rail list, tape list, joints, clips and hangers with their place, flanges, fasteners and the mounting list step by step. `cad/step/` holds a STEP file of every joint and of every type of clip and hanger. `check.py` tests these steps with the real solids.

- **Rim:** sawn from one bar profile (47 x 25 mm), with mitred or solid corners, welded into two halves. The halves slide on from both sides round the finished sheet. An L block and spring pins close the two joints. A broken sheet can be changed.
- **Special profile:** the rim bar is not a stock profile, so a die is needed. About 145 lengths of 6 m, about 0.7 t.
- **Milling:** only an 8 mm cutter and a T-slot cutter are needed. Corner blocks have no pockets that a cutter cannot reach.
- **Strips, covers and flashings:** cut flat and folded. Flanges under 10 mm are cut longer, folded, and trimmed to a line in the drawing. The small rubber boots round the tubes cannot be laid flat, so they are formed on site from uncured EPDM membrane (`boots.csv`).
- **Order on site:** 1. frame, collars, joints, hangers and 97 rails, all welded and painted. No zinc bath: the tubes are airtight, and a closed tube can burst in hot zinc. 2. The 180 panels in the order of `mount.json`: 168 from above, 12 from below. Each one slides 24 mm into its collars, C029 and C031 28 mm. 3. The 37 bolted rails from below, with their clips and shims. 4. Strips, flashings, covers and clamps.
- **Studs wait beside their clip:** `studs.py` finds a free waiting place for all 1018 studs while the panels come in (`make/mount.csv`). A plastic spacer round the stud clamps it to the rim there. 31 notches look the other way and four clips moved about 75 mm for this. Two more clips (C020-C027, C022-C026) moved about 165 mm away from a rim corner, because they twisted that corner.
- **T-nuts:** they go into the groove before the panel goes up. Where the only opening is a joint pocket, they go in before that joint is closed.
- **Bolted rails are their own jig:** the two joints are bolted to the rail first, then welded to the frame, so the holes always match.
- **Nothing comes loose:** every M6 nut is an all-metal lock nut. The M10 bolts and the clamp bolts have a locking patch.
- **Nobody has to hold a nut:** the M10 nuts are welded to the joint flange and the clamp nuts are pressed into the back plate. Rails hang close under the skin, so a spanner would not fit there.
- **Tools:** a flat 10 mm spanner reaches every nut of a clip or hanger, with room to swing 30 degrees.

## First bay

This bay was built and checked first, then the same scripts built the whole roof. It holds C008, C015, C016, F010, F029 and F030, on the southwest side. This bay has the narrowest seam in the roof (5 mm, with M3 bolts), another tight seam (11 mm), a tube crossing and panels wider than one sheet. If the details work here, they should work in most other places. It has no foot, so the drain is designed separately.

It was accepted on these points:

1. Rims, sheets, strips and clamps do not collide, and the panels slide in one by one (R08 has its own order).
2. Every clamp has room for a 40 degree temperature rise.
3. A water check with the real rims and strips shows no puddles and no uncovered gaps.
4. Rick approves the look in Blender: done on 26 December 2026, on the whole roof.

R06 stays untouched.

## Not solved here

- **Strength for real:** an engineer must check the roof, with test values from the makers of the sheet and the connectors.
- **Weight and cost of the supports:** the rails and joints weigh more than all rims and sheets together. Fewer or lighter rails are worth a study.
- **Fire class, UV life and vandal resistance:** to be checked with the chosen product. The target life in the report is 20 years.
- **Condensation:** where water from the cell ends goes at each seam is still to be drawn.
- **Strip edges:** water now meets two closed lines of rubber, a lip along the strip edge and the tape behind it. The checks show that both lines are closed, not that they stay tight for years.
- **Real rain:** wind-driven rain and leaks need a spray test on a full-size joint.

## Sources

- R06 geometry in `../R06`, `../R05/R05.json` and `../R06/links.json`.
- Sheet widths and heat growth: [Exolon multi UV 7/25-14](https://source.thenbs.com/product/exolon-multi-uv-725-14/qKb2UYnEZBV4GiGRsxUKZP) (search extract, not the full datasheet).
- Weight, 3.1 kg/m² listed for 25 mm sheet (3.5 used here): [Wickes](https://media.wickes.co.uk/is/content/wickes/GPID_5000206903_TECH_0).
- Cells along the slope, minimum 10 degrees: [Polygal guide](https://interstateam.com/docs/Twinwall_Installation_Brochure.pdf). The flattest Roof A panel is 10.6 degrees.
- Sealed top ends and vented bottom ends: [AC Plastics guide](https://www.acplasticsinc.com/media/documents/Installation%20Guide.PDF).

## SolidWorks

The whole roof is in `cad/asm/Roof A R08.SLDASM` (see `cad/README.md`). On 28 December 2026 `cad_check.py` compared 15,961 bodies with 14,438 design parts and all six groups passed: every part is there once, with the right volume, place, shape and material. The frame is not in that compare. Limits: volume 0.5 %, centre 0.5 mm, box 1 mm, corners 0.6 mm.

One difference is accepted. In the design the T-slot of a rim follows the corner over the last 12 mm of a bar; a real extrusion, and SolidWorks, runs straight to the saw cut. So rim corners in the slot lie up to 3.8 mm apart, and 20 rims have 1 to 1.7 cm3 less metal at one corner.

Do the compare again with `bash cad/check.sh` (about 30 minutes for everything).
