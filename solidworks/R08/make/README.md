# make: the work papers of Roof A R08

The strength check of this roof is a concept check. **An engineer must repeat it before anyone builds this.**

## Axes and units

All sizes are in mm. Axes of the roof: x across, y along, z up, 0 at the middle of the roof on the ground.

- `drains/` and `plugs/` STEP files: roof axes, each part at its place.
- `collars/` STEP files: own axes; `collars.csv` gives, in roof axes, where their zero and their x, y and z axes go.
- The canopy tubes themselves: `tubes.csv` for the ends, `bends.csv` for the bends, the SolidWorks part `cad/asm/Frame.SLDPRT` for the cuts and copes, and `BASEPLATE_DESIGN.md` (a copy is here) for the feet.
- `joints/` STEP files: at their place, but in SolidWorks axes (y up): file x = roof x, file y = roof z, file z = minus roof y.
- `step/` (clips and hangers): own axes. z is the axis of the tube, zero lies on that axis.

## Files

| File | What it is for |
|---|---|
| sections.dxf | Cross-sections: rim bar (for the die), joint bar, gasket, lip, tape, clamp pads |
| bars.csv, stock.csv | Saw list of the rim bars, and how to cut them from 6 m lengths. Bar numbers R1, R2 ... and their start and end are also marked in `panels.dxf` |
| panels.dxf | Per panel: rim, pockets, slots, drain holes, sheets and cell direction |
| blocks.dxf | Corner blocks and joint blocks |
| joint-bars.csv | Bars between two sheets |
| tape.csv | Tape on the open cell ends of each sheet |
| rubber.csv | Gasket, tape and lip: what to cut from the roll |
| strips.dxf | Flat patterns of strips and slit covers |
| flashings.dxf | Flat patterns of the flashings (rubber beside the tubes) |
| covers.dxf | Flat patterns of the junction covers |
| beds/ | STEP of the 1.5 mm rubber under each junction cover; cut it to the outline of that cover in covers.dxf |
| boots.csv | Rubber boots round the tubes, moulded on site |
| plugs/ | STEP of each soft plug |
| clamps.csv, clamps.dxf | The seam clamps: place, pieces, bolt; the profile of every piece |
| collars.csv, collars/ | The collars round the canopy tubes: place of every piece, and a STEP of every type |
| tubes.csv, bends.csv | Canopy tubes: number, size, first and last end; radius, length and place of every arc |
| rails.csv | Rails under the roof: tube, length, ends, first and last end |
| flanges.dxf | Flanges and shims of the bolted rails |
| joints.csv | Joints: middle, stem, arms |
| joint-feet.csv | Stem diameter, angle, foot and weld; bent arms |
| joints/ | STEP of each joint |
| clips.csv, hangers.csv | Where each clip and hanger sits and how it is turned |
| clips.dxf, step/ | Flat plates and STEP of clips and hangers |
| rubber-pad.dxf, rubber-pads.csv | The 2 mm rubber between a clip or hanger and the rim |
| tnut.dxf | The T-nut |
| fasteners.csv | Bolts, nuts, studs, pins, spacers: number and torque |
| mount.csv | Panels step by step: from which side, which way, where the studs wait |
| drains.dxf, drains/ | Channels and grates |
| kinds.csv | For each kind of part: which file makes or buys it |
| unique.csv | How many different parts there are: about, by size and volume, and exact, by shape (a mirror twin counts as another type) |

## Turns

A turn is clockwise when you look from the first end to the last end; 0 is up, and round an upright tube 0 is the x axis of the roof.

Zero points and signs:

- `bars.csv`: every length and place counts from the start of the bar, along its outer edge (the edge of the panel). A saw angle is the angle between the outer edge and the cut: 90 is square, less than 90 makes the inner edge shorter.
- `joint-bars.csv`: the first number is the uphill end, the second the downhill end. 0 is square. Plus means longer on the left side, seen from outside the roof with downhill ahead.
- `joints.csv`: lengths run between middle points. Arms with "from the side" in their note have a curved cut where they meet the cap: take that cut from the STEP file.
- `tubes.csv`, `bends.csv`: places on the middle line of a canopy tube, from its first end. Each tube is made of 2 or 3 arcs in one plane. The feet of the arches are not in these lengths, see `BASEPLATE_DESIGN.md`.
- `rails.csv`, `clips.csv`: from the first end of the rail. `hangers.csv`: along the middle line of the canopy tube from its first end.
- `clamps.csv`: along the bar from its start, as in `bars.csv`.

A tube counts as upright when it is nearly vertical: the z part of its direction is more than 0.97 (within about 14 degrees of vertical).

The first end and the last end of a canopy tube are in `tubes.csv`. Those of a rail are in `rails.csv`.

## Folding

In the fold drawings (strips.dxf, flashings.dxf, covers.dxf) you look at the outside of the roof. FOLD_UP folds towards you, FOLD_DOWN folds away from you. The number is the fold angle in degrees (0 is flat).

The inner bend radius is equal to the sheet thickness (2 mm sheet: radius 2). **The drawings have no bend allowance:** `fabricate.py` measures each face on the middle of the sheet up to a sharp corner. With radius 2 a part comes out a little long: 0.1 mm per fold at 45 degrees, 1.3 mm at 90 degrees, more at sharper folds (largest fold here: 107 degrees). The workshop must apply its own bend deduction.

## Work platform and lifting

- Panels hang up to 6.5 m above the ground. The frame goes to 6.5 m.
- Heaviest panel: 32 kg (C025, without its rubber and clips). Longest panel: 4.8 m (C025). Two people, or a vacuum lifter.
- 168 panels come from above and 12 from below. From above needs a boom lift (cherry picker) or a small crane that reaches over the roof. From below a scissor lift with about 7 m working height is enough.
- Heaviest other parts: rail 40 kg, joint 20 kg, grate 79 kg, concrete channel 144 kg. The drains need two or three people or a lifting machine.
- No panel work in strong wind. Protect the area under the roof. Use fall protection.

## Done by hand on site

- Set the drain channels in the ground, top level with the ground.
- Weld the joints and hangers to the tubes. Bolted rail: bolt its two joints to it with the shims, hold it on the frame, weld the joints, take the rail out and number it.
- No welding and no paint work under the skin once panels are in. Touch up the paint after welding. Never zinc bath the tubes.
- Fit studs and spacers into the rim grooves, push the studs into their notches and tighten.
- Choose the shims at each bolted rail end.
- Mould the boots from uncured EPDM (`boots.csv`).
- Cut gasket, tape and lip to length. Trim flanges marked TRIM_AFTER_FOLDING.

## Workshop, before the site

Saw and mill the rims; weld them in two halves; tape the cell ends of the sheets (`tape.csv`); slide the halves round the sheets; close them with the joint blocks and spring pins; push in the gasket. Put T-nuts in the grooves (where the only opening is a joint pocket: before that joint is closed). Drill nothing in a sheet.

## Mounting order

1. Steel frame and collars.
2. Joints (124), welded to the tubes. Bolted rails are used here as a jig and then taken out.
3. Hangers and welded rails (97 rails) with their clips. Stick the rubber pads on the wings of the clips and hangers. Weld and finish the paint.
4. Studs with plastic spacers in the rim grooves, at the waiting place in `mount.csv`, nut finger tight. On the ground.
5. Panels in the order of `mount.csv`. Before each panel, look in `clamps.csv` for back plates that must be laid in first. Each slides 24 mm into its collars (C029 and C031: 28 mm).
6. Bolted rails (37) from below. First tape the back plates of that seam in place (`clamps.csv`). Then lift the rail, with clips, shims and 4 M10 bolts per end.
7. Push each stud into its notch, take the spacer off, tighten the nut (6 Nm). Studs marked "through the slot" in `mount.csv` go in now.
8. Rubber on the skin: the soft plugs in the gaps beside the tubes, tape along the seams and tube edges, and the top clamp pads (they lie under the strip).
9. Strips and slit covers. Bolt holes have room to slide.
10. Flashings, then the lip along the edges of strips and flashings, and the boots.
11. Junction covers on their beds.
12. Clamps. The back plate has its press nut and its pads glued on. Most plates come in from the side, between rim and rail; 108 must be there earlier: the column 'back plate' of `clamps.csv` says when and where. Hold those with strong cloth tape, and take it off when the bolt has gripped. One person below holds the plate against the rims with a flat hook. One person above puts on bed, cap and bolt and turns the bolt until the cap just rests on its bed from end to end (the gap to the strip is then 1.5 mm, the thickness of the bed). Then turn the bolt further: M8 a quarter turn, M6 a third, M5 three eighths, M3 five eighths. That is 0.3 mm and presses with 0.5 to 2 kN, by the hardness of the rubber (60 Shore A) and the width of the seam. Not more: a tighter bolt bends the 4 mm cap in a storm. Do not use a torque wrench, the locking patch hides the low torque. Try this on a test piece first. Check the bolts after one month: rubber sets, so turn each one back until the cap is loose and set it again.

   The profiles in `clamps.dxf` are not all symmetric. The columns '+x of ...' in `clamps.csv` say which panel the +x side of the profile looks to. The last four columns say where each pad sits, mostly 1 mm in: a top pad from the edge of the rim, a bottom pad from the end of the back plate.
13. Drain grates.

Check every step with the 3D model (`Roof-A-R08.blend`, installation scene).
