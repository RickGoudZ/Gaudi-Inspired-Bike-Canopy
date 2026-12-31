# R08 build contract

What to build, in exact terms. `check.py` measures the result. Builders may not edit this file, `ctx.py`, `check.py` or `done.json`. If a rule here cannot be met, say so in your report with numbers. Do not work around it.

`DESIGN.md` holds the reasons. Approved by Rick on 24 December 2026.

## How to work

- Python: `../R01/.venv/Scripts/python.exe`, run from `solidworks/R08`. Start every script with `from ctx import *`. Read the top of `ctx.py` first.
- Geometry is `manifold3d` (`M` = Manifold, `CS` = CrossSection), 2D is `shapely` (`s`), arrays are numpy (`np`). Millimetres, world axes.
- Each script writes one group with `save(group, parts)`. A part has `id`, `kind`, `panels`, `material`, `solid`. Every solid is valid and closed.
- A stage that is run often (rims, covers, clamps) stays under about 3 minutes; `under.py`, `mount.py` and `studs.py` may take longer. Use `multiprocessing` with at most 6 processes if needed.
- Heights are measured from the panel mid-plane along the OUTWARD normal (`up[k] * R[k][2]`). The panel is 25 mm thick, so its top is at +12.5.
- Subtract, do not overlap. Touching is fine.

## Layers at a seam

| Height | Part |
|---|---|
| -12.5 to 12.5 | rim |
| 12.5 to 14 | clamp pad at the clamps, tape elsewhere |
| 14 to 16 | strip, flashing or slit cover |
| 8 to 16 | lip: soft wedge along the edge of the strip, on the rim and the sheet |
| 16 to 17.5 | bed: rubber under every clamp top plate and junction cover |
| 17.5 to 19.5 | junction cover, only at junctions |
| 17.5 to 21.5 | clamp top plate, 3.5 mm higher than in R06 |

**Two lines of rubber.** Water that runs towards a seam meets the lip first and the tape second. Both are closed rings on each panel, except along an open perimeter edge. Metal and clear strips never rely on touching each other: what lies on a strip lies on rubber, and a butt joint between two strips has rubber under it or over it. `check.py lap` measures this.

## 1. `rims.py` -> group `rims`

For each panel: one `Rim` (aluminium), one or more `Sheet` (polycarbonate sheet 16), and a `Bar` (aluminium) between sheet pieces.

- **Outline:** a few straight edges (3 to 11 corners, no edge under 24 mm), inside the R06 outline: `cutline.py`. At a clamp bolt with less room than the heat growth (check `heat`) the whole edge along that seam moves inward. In the middle third of an open seam the edge lies at most 5 mm inside the R06 edge. Towards the ends, where a bar is cut at a slant, it may lie up to 65 mm in; strips and flashings are made for that (check `cover`). A panel keeps at least 97% of its area. No holes.
- **Rim section**, by distance d inward from the edge: d 0 to 20 is a hollow box with 2 mm walls. d 20 to 47 is a pocket with 2 mm lips top and bottom, open to the inside. Outside height 25.
- **Sheet:** 16 mm thick, centred, edge at d = 27, so it has 7 mm to grow and 20 mm bite. The maker's load table for this sheet holds only with 20 mm (Makrolon multi UV 3/16-20 data sheet).
- **Joint bar:** a sheet piece may be at most 2060 mm wide, measured across the downhill direction. Each sheet also has to carry the wind by that load table. `strength.py bar_at` gives the number of bars. Bars are straight and run downhill: an I section 25 high and 56 wide with a 2 mm web and 2 mm flanges, with 7 mm growth room each side of the web. Under the panel hangs a fin, 3 mm web and a 40 x 4 foot, 50 mm deep, that stops 80 mm from the panel edge. Bars end against the rim pocket. Store `downhill` (local xy unit vector) and `width` on each `Sheet`.
- **Gasket** (EPDM, one part per panel, kind `Gasket`): fills the 2.5 mm between sheet and lips on both faces (heights 8 to 10.5 and -10.5 to -8), from d = 30 to d = 47 all round, and in the same way under both flanges on each side of every joint bar.
- **Made from bars:** a rim is sawn from one extrusion (47 x 25, EN AW-6005A T6): straight bars of 90 to 6000 mm, saw cuts of 20 degrees or more, joined by mitres or by solid corner blocks (`barwork.py`). Cuts under 30 degrees need a profile machining centre or a saw that turns that far. A corner block is a 21 mm core with 6 mm radius inside, cut from plate, with a 2 mm lip plate welded on top and one below: so the pocket for the sheet needs no undercut milling. A mitred point sharper than 32 mm is cut off and closed with a 2 mm plate. Corners are welded, except two.
- **Two halves:** the sheet sits in a closed pocket, so the welded rim comes in two halves that slide on from the side round the finished sheet pack. The two open joints lie where the rim bends least and away from clips; mirror twins open at the same corners (`split.json`, written by `strength.py --splits`).
- **Joint of the halves:** both bar ends (or the corner block) are milled open from below. After closing, a solid L block of 15.6 x 22.8 (`Cleat`, EN AW-6082 T6, legs about 70 mm) goes up from below, and two 6 x 20 stainless spring pins per leg (`Pin`) go in from the outer edge. So the top stays whole, and a broken sheet can be changed.
- **Entry slots:** each bar with clips has one milled opening of 24 x 14 mm in the groove wall, or a joint pocket at its end, to put the T-nuts in. In a corner block the groove is cut with a T-slot cutter; a block with a clip has its own opening, where the cutter goes in too.
- **Drain holes:** 6 mm, in the bottom lip: one at the lowest point of every stretch of the pocket between two joint bars, two in the lowest stretch.
- **Cutter:** joint pockets and joint blocks have the radii of an 8 mm cutter: the block has rounder outer corners and a relief at its inner corner.
- **Gasket:** drawn in place, 2.5 mm thick. Bought as a 3 mm wedge gasket, and pushed in from the inner side of the lip after the two halves are closed, so nothing drags over it.
- `out/make.json` holds all of this per panel in numbers; `out/bare.z` holds the rims before milling. `fabricate.py` writes cut lists and flat drawings to `make/`; `supports.py` does the same for joints, clips, hangers, flanges, fasteners and the mounting list. Check `make` tries it with real solids: bars, sliding halves, blocks, pins, nuts, flat patterns.
- Also write `out/outlines.json`: `{panel: outline as local xy list}`. Later scripts use it in place of `polys`.

## 2. `clamps.py` -> group `clamps`

The 388 R06 seam clamps on the R08 rims: same seam, same fraction and same bolt size as `links`. `r06seams.seam` shows how one is made. Differences: the top plate sits 3.5 mm higher (its underside is at +17.5), the bolt is 3.5 mm longer, and the top pads stay at 12.5 to 14. Below the panel nothing changes. Part ids: link key plus tag. Kinds: `Pad` (EPDM), `Bed` (EPDM, tag `Bed`, one per clamp), `Cap`, `Back`, `Bolt` (stainless). Store `link` on each part. The bed fills the whole space between the strip (its top at +16 on both panels, folded on the halfway plane) and the underside of the top plate, over the full footprint of the plate, and closes round the bolt. So water cannot reach the bolt hole in the strip. The nut is a press nut in the under side of the back plate. The back plate comes in from the side between rim and rail; in a steep fold over a rail it waits on the rail before the panels come (66), and on a bolted rail it is taped to the rims before that rail goes up (42). The column `back plate` of `make/clamps.csv` says which. The bolt comes from above and is turned from above (`clampway.py` tests all 388).

## 3. `covers.py` -> group `covers`

- **`Strip`:** one folded strip on each of the 194 `direct` seams and on the two seams C021-C030 and C023-C032, which have no clamps. 2 mm thick at height 14 to 16, reaching 36 mm onto each panel from the R06 panel edge. The two halves meet on the plane halfway between the panels. Fold over 45 degrees: aluminium. Otherwise: polycarbonate 2. Bolt holes have 2 mm room all round for sliding.
- **`Tape`** (EPDM): height 12.5 to 14, 10 mm wide, 24 to 34 mm in from the panel edge, along both sides of every strip and under every flashing. Leave it out where a pad or collar is in the way. Also a 10 mm wide tape under every butt joint between two pieces of strip, flashing, slit cover or boot, from the lip to the panel edge.
- **`Lip`** (EPDM, one or more per panel, id `Lip-<panel>-<number>`): a wedge along the inner edge of every strip, flashing, boot and slit cover, closed round the corners. Section by distance d from the panel edge: it touches the edge of the strip at d = 36 from height 12.5 to 16, lies on the rim to d = 47 and on the sheet (height 8) from d = 47 to 69, and its top slopes from height 16 at d = 36 to 8.5 at d = 69. So water rolls over the strip edge and also stays off the gasket joint between rim and sheet. Cut round joint bars, clamps and collars. Leave it out along open perimeter edges.
- **`Flashing`** (EPDM): along every panel edge that runs beside a tube, height 14 to 16. It starts 36 mm onto the panel and runs on in the plane of the panel until it touches the tube. Cut around collars.
- **`Slit`** (polycarbonate 2): the crown light slit between y = -150 and y = 150, on both ends of the roof, gets a clear folded cover that rests on the panels on both sides like a strip and carries water down to the tube at the lower end. The slit stays a line of light.
- **`Cover`** (aluminium): one at every point where three or more panels meet and strips or flashings end. Height 17.5 to 19.5 on a `Bed` (EPDM, height 16 to 17.5, same outline, id `Bed-<cover id>`), about 70 mm radius, smaller where a clamp is in the way. Laser-cut from 2 mm sheet as one blank with folds (two blanks where the petals would overlap), closed with one short weld. It follows the folds, so it lies on all panels that meet there, and it is trimmed against tubes and collars.
- **Plug** (EPDM, kind `Cover`): where a tube slips past a corner and leaves a gap open to slanting rain, a soft plug fills the gap below the panel top (height -12.5 to 12.5), so it cannot dam water.
- Perimeter edges beside the open facade stay open.

## 4. `drains.py` -> group `drains`

Six drains, one per foot: `Channel` (concrete) set in the ground with its rim at z = 0, and `Grate` (steel) flush on top. Water runs down the outside of the vertical walls and off their sloping lower edge, so each drain has one arm under each wall. Arms are 200 mm wide outside, reach at least 1500 mm from the foot, and stay clear of the foot plate. At a middle foot rain also runs down the tube onto the plate, so there the channel closes round all four sides of the plate. Store `foot` on each part.

## 4b. `strength.py` and `under.py` -> supports under the skin

Rick said "Keep the rails" on 25 December 2026. `strength.py --design` chooses the sizes from the loads and writes `plan.json`. `under.py` turns that plan into solids (group `under`). `strength.py` without `--design` checks the plan again.

- **Rim groove:** the underside of every rim has a groove 8.4 mm wide, 7 mm deep behind a 3 mm wall. Supports hang on slot nuts in that groove, so no support needs a hole in a panel.
- **Rail:** round steel tube under a long seam or free edge. It hangs clear of clamps, rims and joint bars.
- **Late rail:** the rails in `late.json` go up last. Each end has a 10 mm flange, bolted with 4 M10 x 35 (`FlangeBolt`, 8.8, zinc flake, locking patch, a small washer of 18 mm that stays clear of the weld) to the same flange on the joint. The flange stands at least 6 mm outside the bar of the joint, for the weld. Between the flanges is 3 mm of play, so the rail can go up between two fixed joints. A pack of shims (`Shim`) fills it. The nut is a weld nut on the back of the joint flange, so no tool has to reach that side. The bolt goes in from the side of the rail and is turned with a 16 mm socket.
- **Each late rail is its own jig:** bolt its two joints to the rail with the shims in between, hold that in place on the frame, weld the joints to the tubes, then take the rail out and number it. So the holes always match. The bar of the joint goes through a bore in the flange and is welded on the face, which is ground flat; on the nut side there is only a 3 mm seal weld.
- **Node:** every rail end stops on a joint: a star of short round bars on a stem (1.3 times the thickest bar) with a curved foot on the canopy tube, welded with a 4 mm fillet all round, or a star between rails at a wall point. A welded cap closes each rail end. The bars are full round steel, 40 mm or as thick as the plan says (`bar`), the stem to the tube is 1.3 times the thickest bar, on a foot of 76 mm + 0.65 times that bar. Each bar of a star keeps at least half its section where it is cut free of other parts.
- **Clip / Hanger:** a wing under the rim, from the rail or from the canopy tube, with 2 mm `Rubber` between and an M6 stud with a T-nut and a flange nut (`Screw`). The stud hangs in the groove of the rim before the panel comes. It is pushed along the groove into the open notch of the wing, and a flat spanner turns the nut from the side. So nothing has to go in from below, where the rail is. `studs.json` (`studs.py`) says where each stud waits beside its notch while the panel comes in; a plastic spacer clipped round the stud and the nut run up finger tight clamp it to the rim there. Pull the spacer off when the stud is at its notch. A stud with `wait` false goes in through a slot of the rim when the panel is in place. The neck of the T-nut stands through the slot and carries the wing.
- **Crown arch:** the arch tubes over seams C001-C029, C003-C031, C005-C029 and C007-C031 float above the rain skin. A hanger there would have to go through the flashing, so it is not allowed. A thicker rail (76.1 mm) under each of these seams does that work.
- **Every clip slides along its seam:** the screw clamps the wing on the neck of the T-nut, and the nut runs loose in the channel of the rim, at least 4 mm each way. The clip holds the panel square and across.
- **Split joints:** when a rail stops far from its corner the joint is split. Every half within 330 mm of a tube stands on that tube.
- **Crossings:** beside collars S-C004 and S-C006 no hanger fits, and no clip may sit within 350 mm: a stiffer spot draws more load to the collar.
- **Collars:** all R06 collars keep their shape and steel (S355). If one ever needs more, list it in `S460` in `strength.py`.
- **Clip on the tube:** where the rail stops before a seat is reached, the seat hangs on the canopy tube there (`swapped` in `under.json`).
- **No room:** a seat that would hit something is moved up to 180 mm along. If it still has no room it is left out, written to `under.json`, and `strength.py` leaves it out of the sum too. `under.json` also lists which joint and tube hold each rail end (`ends`), and how much of its bar is left after cutting. The last sum uses those: every joint is in it as bars, hub and stem. So the order is `strength.py --design`, `under.py`, `strength.py`.
- **Order (`mount.py`, `mount.json`):** no welding and no paint work under the skin.
- **Finish of the steel:** blasted, zinc epoxy primer and two coats of paint (EN ISO 12944, C4), touched up after the site welds. No zinc bath: the tubes are welded airtight, so they need no paint inside, but without vent holes they may never go into a zinc bath.
- **No nut comes loose:** M6 nuts are all-metal lock nuts, M10 bolts and clamp bolts have a locking patch, the stud is glued in its T-nut (`make/fasteners.csv`).
- **Order in steps:** 1. Frame, collars, joints, hangers and most rails with their clips are welded and finished. 2. The panels slide in over 24 mm (C029 and C031 28 mm), from above, or from below where a canopy tube lies over the panel. Joints stay out of the way of the panels in `clear` in `late.json`. 3. The late rails go up from below with their clips. 4. Strips, flashings, covers and clamps.
- **`no_hanger`** in `late.json` lists seats that are left out on purpose: C029 and C031 on tube 15 stand in the way of the panel; the others sit so close to a second seat that no stud can wait there.
- **Mirror twins:** the same seam in the other quarters gets the same rail and the same bars.
- The supports have the same dark colour as the tubes, so that the arches lead.

## 5. `bom.py` -> `parts.csv`, `weights.csv`

One row per part: id, kind, panels, material, mass in kg, and the main size (area for sheets, length for strips, bars and flashing). `weights.csv`: number and total mass per kind. Mass = volume x `DENSITY`.

## 6. `model.py` -> `Roof-A-R08.blend`

Run in Blender 5.2 on a copy of `../R06/Roof-A-R06.blend`. It keeps the R06 steel and collars, replaces the panels and the seam clamps, adds the new groups, and keeps both scenes: assembled, and the installation order (collars and welded supports, panels in the order of `mount.json`, bolted rails, then flashing and strips, then junction covers and clamps). One object per part or per panel assembly, with its data as custom properties. One collection per kind.

Names the check relies on: scene names contain `Assembled` and `Installation`. In the assembled scene every new object has `kind` and `ids` (part ids separated by spaces; no spaces inside an id). In the installation scene each panel object has `panel`, and appears through a `hide_render` key.
