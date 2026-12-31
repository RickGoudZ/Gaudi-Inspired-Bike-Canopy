# R07 build contract

What to build, in exact terms. `check.py` measures the result. Builders may not edit this file, `ctx.py`, `check.py` or `done.json`. If a rule here cannot be met, say so in your report with numbers. Do not work around it.

`DESIGN.md` holds the reasons. Approved by Rick on 24 December 2026.

## How to work

- Python: `../R01/.venv/Scripts/python.exe`, run from `solidworks/R07`. Start every script with `from ctx import *`. Read the top of `ctx.py` first.
- Geometry is `manifold3d` (`M` = Manifold, `CS` = CrossSection), 2D is `shapely` (`s`), arrays are numpy (`np`). Millimetres, world axes.
- Each script writes one group with `save(group, parts)`. A part has `id`, `kind`, `panels`, `material`, `solid`. Every solid is valid and closed.
- Build all 180 panels in under about a minute. Use `multiprocessing` with at most 6 processes if needed.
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

- **Outline:** the R06 outline, or slightly smaller. Trim an edge inward where a clamp bolt has less room than the heat growth (see check `heat`). Trim the whole edge along that seam, never more than 5 mm. Keep every other edge. No holes.
- **Rim section**, by distance d inward from the edge: d 0 to 20 is a hollow box with 2 mm walls. d 20 to 47 is a pocket with 2 mm lips top and bottom, open to the inside. Outside height 25.
- **Sheet:** 16 mm thick, centred, edge at d = 27, so it has 7 mm to grow and 20 mm bite. The maker's load table for this sheet holds only with 20 mm (Makrolon multi UV 3/16-20 data sheet).
- **Joint bar:** a sheet piece may be at most 2060 mm wide, measured across the downhill direction. Each sheet also has to carry the wind by that load table. `strength.py bar_at` gives the number of bars. Bars are straight and run downhill: an I section 25 high and 56 wide with a 2 mm web and 2 mm flanges, with 7 mm growth room each side of the web. Under the panel hangs a fin, 3 mm web and a 40 x 4 foot, 50 mm deep, that stops 80 mm from the panel edge. Bars end against the rim pocket. Store `downhill` (local xy unit vector) and `width` on each `Sheet`.
- **Gasket** (EPDM, one part per panel, kind `Gasket`): fills the 2.5 mm between sheet and lips on both faces (heights 8 to 10.5 and -10.5 to -8), from d = 30 to d = 47 all round, and in the same way under both flanges on each side of every joint bar.
- Also write `out/outlines.json`: `{panel: outline as local xy list}`. Later scripts use it in place of `polys`.

## 2. `clamps.py` -> group `clamps`

The 388 R06 seam clamps on the R07 rims: same seam, same fraction and same bolt size as `links`. `r06seams.seam` shows how one is made. Differences: the top plate sits 3.5 mm higher (its underside is at +17.5), the bolt is 3.5 mm longer, and the top pads stay at 12.5 to 14. Below the panel nothing changes. Part ids: link key plus tag. Kinds: `Pad` (EPDM), `Bed` (EPDM, tag `Bed`, one per clamp), `Cap`, `Back`, `Bolt` (stainless). Store `link` on each part. The bed fills the whole space between the strip (its top at +16 on both panels, folded on the halfway plane) and the underside of the top plate, over the full footprint of the plate, and closes round the bolt. So water cannot reach the bolt hole in the strip.

## 3. `covers.py` -> group `covers`

- **`Strip`:** one folded strip on each of the 194 `direct` seams and on the two seams C021-C030 and C023-C032, which have no clamps. 2 mm thick at height 14 to 16, reaching 36 mm onto each panel from the R06 panel edge. The two halves meet on the plane halfway between the panels. Fold over 45 degrees: aluminium. Otherwise: polycarbonate 2. Bolt holes have 2 mm room all round for sliding.
- **`Tape`** (EPDM): height 12.5 to 14, 10 mm wide, 24 to 34 mm in from the panel edge, along both sides of every strip and under every flashing. Leave it out where a pad or collar is in the way. Also a 10 mm wide tape under every butt joint between two pieces of strip, flashing, slit cover or boot, from the lip to the panel edge.
- **`Lip`** (EPDM, one or more per panel, id `Lip-<panel>-<number>`): a wedge along the inner edge of every strip, flashing, boot and slit cover, closed round the corners. Section by distance d from the panel edge: it touches the edge of the strip at d = 36 from height 12.5 to 16, lies on the rim to d = 47 and on the sheet (height 8) from d = 47 to 69, and its top slopes from height 16 at d = 36 to 8.5 at d = 69. So water rolls over the strip edge and also stays off the gasket joint between rim and sheet. Cut round joint bars, clamps and collars. Leave it out along open perimeter edges.
- **`Flashing`** (EPDM): along every panel edge that runs beside a tube, height 14 to 16. It starts 36 mm onto the panel and runs on in the plane of the panel until it touches the tube. Cut around collars.
- **`Slit`** (polycarbonate 2): the crown light slit between y = -150 and y = 150, on both ends of the roof, gets a clear folded cover that rests on the panels on both sides like a strip and carries water down to the tube at the lower end. The slit stays a line of light.
- **`Cover`** (aluminium): one at every point where three or more panels meet and strips or flashings end. Height 17.5 to 19.5 on a `Bed` (EPDM, height 16 to 17.5, same outline, id `Bed-<cover id>`), about 70 mm radius, smaller where a clamp is in the way. It follows the folds, so it lies on all panels that meet there, and it is trimmed against tubes and collars.
- **Plug** (EPDM, kind `Cover`): where a tube slips past a corner and leaves a gap open to slanting rain, a soft plug fills the gap below the panel top (height -12.5 to 12.5), so it cannot dam water.
- Perimeter edges beside the open facade stay open.

## 4. `drains.py` -> group `drains`

Six drains, one per foot: `Channel` (concrete) set in the ground with its rim at z = 0, and `Grate` (steel) flush on top. Water runs down the outside of the vertical walls and off their sloping lower edge, so each drain has one arm under each wall. Arms are 200 mm wide outside, reach at least 1500 mm from the foot, and stay clear of the foot plate. At a middle foot rain also runs down the tube onto the plate, so there the channel closes round all four sides of the plate. Store `foot` on each part.

## 4b. `strength.py` and `under.py` -> supports under the skin

Rick said "Keep the rails" on 25 December 2026. `strength.py --design` chooses the sizes from the loads and writes `plan.json`. `under.py` turns that plan into solids (group `under`). `strength.py` without `--design` checks the plan again.

- **Rim groove:** the underside of every rim has a groove 8.4 mm wide, 7 mm deep behind a 3 mm wall. Supports hang on slot nuts in that groove, so no support needs a hole in a panel.
- **Rail:** round steel tube under a long seam or free edge. It hangs clear of clamps, rims and joint bars.
- **Node:** every rail end stops on a joint: a star of short round bars on a curved foot on the canopy tube, or a star between rails at a wall point. A welded cap closes each rail end. The bars are full round steel, 40 mm or as thick as the plan says (`bar`), the stem to the tube is 1.2 times the thickest bar. Each bar of a star keeps at least half its section where it is cut free of other parts.
- **Clip / Hanger:** a wing under the rim, from the rail or from the canopy tube, with 2 mm `Rubber` between and an M8 slot bolt (`Screw`).
- **Crown arch:** the arch tubes over seams C001-C029, C003-C031, C005-C029 and C007-C031 float above the rain skin. A hanger there would have to go through the flashing, so it is not allowed. A thicker rail (76.1 mm) under each of these seams does that work.
- **Every clip slides along its seam:** the screw is tightened on a sleeve and runs in the channel of the rim, about 4 mm each way. The clip holds the panel square and across. The sleeve is not drawn.
- **Split joints:** when a rail stops far from its corner the joint is split. Every half within 330 mm of a tube stands on that tube.
- **Crossings:** beside collars S-C004 and S-C006 no hanger fits, and no clip may sit within 350 mm: a stiffer spot draws more load to the collar.
- **Collars:** all R06 collars keep their shape and steel (S355). If one ever needs more, list it in `S460` in `strength.py`.
- **Clip on the tube:** where the rail stops before a seat is reached, the seat hangs on the canopy tube there (`swapped` in `under.json`).
- **No room:** a seat that would hit something is moved up to 180 mm along. If it still has no room it is left out, written to `under.json`, and `strength.py` leaves it out of the sum too. `under.json` also lists which joint and tube hold each rail end (`ends`), and how much of its bar is left after cutting. The last sum uses those: every joint is in it as bars, hub and stem. So the order is `strength.py --design`, `under.py`, `strength.py`.
- Everything goes on from below, after the panels.
- **Mirror twins:** the same seam in the other quarters gets the same rail and the same bars.
- The supports have the same dark colour as the tubes, so that the arches lead.

## 5. `bom.py` -> `parts.csv`, `weights.csv`

One row per part: id, kind, panels, material, mass in kg, and the main size (area for sheets, length for strips, bars and flashing). `weights.csv`: number and total mass per kind. Mass = volume x `DENSITY`.

## 6. `model.py` -> `Roof-A-R07.blend`

Run in Blender 5.2 on a copy of `../R06/Roof-A-R06.blend`. It keeps the R06 steel and collars, replaces the panels and the seam clamps, adds the new groups, and keeps both scenes: assembled, and the installation order (collars, panels in the R06 order, then flashing and strips, then junction covers and clamps). One object per part or per panel assembly, with its data as custom properties. One collection per kind.

Names the check relies on: scene names contain `Assembled` and `Installation`. In the assembled scene every new object has `kind` and `ids` (part ids separated by spaces; no spaces inside an id). In the installation scene each panel object has `panel`, and appears through a `hide_render` key.
