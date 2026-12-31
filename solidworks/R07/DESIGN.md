# Roof A R07 | Rain-tight clear panels

**Status: whole roof built (`Roof-A-R07.blend`). Rick approved the rain design on 24 December 2026 and the rails under the roof on 25 December 2026. The look as a whole is not approved yet. Prototype for review, not for fabrication: the strength check is a concept check and an engineer must repeat it.**

## Goal

Keep the bike area dry (UR-G09) and lead the water away in a controlled way (UR-G13), without changing the shape of Roof A.

R07 keeps the R06 frame, panel outlines, light lines, clamps and slide-in order. Panels stay flat and have no holes. The clamps get no extension arms.

## Decided

- Roof A stays the main design for now.
- Panels may be polymer. The material used here is translucent polycarbonate.
- Rain is solved before the strength check.
- The rails under the roof stay ("Keep the rails", 25 December 2026). They are dark, like the arches.

## Result

| Item | Value |
|---|---|
| Panels | 180, made of 240 sheets; 42 panels have one joint bar, 6 have three |
| Seams with a strip | 196 (194 clamped, 2 without clamps) |
| Weight of the skin, without supports, steel frame and collars | 1.75 t, of which rims 0.70 t, sheets 0.55 t, strips 0.12 t |
| Supports under the skin | 146 rails, 128 joints, 464 clips, 228 hangers: 1.83 t of steel |
| Fullest part in the concept strength check | 99% of its limit |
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

- **Weight:** a bare 25 mm multiwall skin is about 0.8 t, against about 3.9 t for 25 mm plywood. With 16 mm sheets, rims, gaskets, strips and clamps the built skin comes to 1.75 t.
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
- Soft plugs at six corners where a tube left a gap of about 1 cm².
- A clear folded cover over each half of the crown light slit.
- A drain at each of the six feet, with an arm under both walls. At the two middle feet rain also runs down the tube, so the drain closes round the foot plate.

### 4. Supports under the skin

The first strength check showed that the panels, held only by the R06 collars and clamps, are not stiff enough on the long edges. Rails under the long seams solve that.

- A round steel tube (34 to 89 mm) hangs under each long seam and ends on a welded joint of solid bars on the arch tubes.
- Clips join the rail to the rims. Each clip lets its panel slide a few mm along the seam: this keeps the rims from bending in a storm and leaves room for heat. The sleeve round the screw that makes this work is not drawn yet. Hangers join the arch tubes to the rims. Both hold in a groove on the underside of the rim, so no panel needs a hole.
- Four crown arches float above the rain skin. Nothing may hang from them there, because it would go through the flashing. A thicker rail under those seams does the work.
- All collars keep their R06 shape and normal steel (S355).
- 20 planned seats had no room and are left out. The strength check counts only the seats that are built.

## Strength, concept level

Loads follow EN 1991: own weight, wind with 0.65 kN/m² peak pressure, and snow with 0.56 kN/m² on plan, also on half the roof.

| Part | Fullest one, share of its limit |
|---|---|
| Sheet | 99% |
| Rim | 89% |
| Joint bar in a panel | 74% |
| Rail | 85% |
| Joint bar under the roof | 97% |
| Collar | 53% |
| Clamp | 78% |
| Clip | 74% |
| Hanger | 30% |
| Arch tube | 44% |

- **Feet:** at most 34 kN pull, 58 kN press and 36 kN sideways per foot. `BASEPLATE_DESIGN.md` counts on 35, 98 and 78 kN. The pull is close to that value, so check the base plate for it.
- **Movement:** the steel moves up to 29 mm and the skin up to 34 mm.
- **Limits of this check:** the strength of clips, slot nuts and collars, and the stiffness of the rubber, are assumed values. Welds, fatigue and drifting snow are not in it. The sheet is close to its limit, so there is little spare.

## First bay

This bay was built and checked first, then the same scripts built the whole roof. It holds C008, C015, C016, F010, F029 and F030, on the southwest side. This bay has the narrowest seam in the roof (5 mm, with M3 bolts), another tight seam (11 mm), a tube crossing and panels wider than one sheet. If the details work here, they should work in most other places. It has no foot, so the drain is designed separately.

It was accepted on these points, except the last:

1. Rims, sheets, strips and clamps do not collide, and the R06 slide-in order still works.
2. Every clamp has room for a 40 degree temperature rise.
3. A water check with the real rims and strips shows no puddles and no uncovered gaps.
4. Rick approves the look in Blender. **Still open:** Rick asked to go straight on to the whole roof, so this now applies to the whole model.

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
