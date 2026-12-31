# Roof A R06 | Short clamps and assembly sequence

**Design review model. Fabrication release is on hold.** Open [Roof-A-R06.blend](Roof-A-R06.blend) in Blender 5.2.3. R06 retains the R05 planar panel shapes, centered 25 mm trial thickness and the R04 frame. No panel holes, extension arms or changes to steel were added. Hardware dimensions are concepts.

![Southwest bay](R06-1.png)

## Review the Blender model

Scene 01 shows the assembled canopy. Use frame 1 for the overview, 11 for the southwest bay, 21 for a seam, 31 for the green shared collar and 41 for a corner shoe. The orange parts are pressure plates and shoes. Each hardware object is a grouped assembly of mesh solids. Select it to read its connected IDs. The hidden R05 station wires are historical references. Use the actual hardware and [connections.csv](connections.csv) for R06 placements.

Scene 02 shows the installation order. All collars start on the steel. Each panel occupies five frames. Step n begins at frame 5n minus 4, reaches its slide entry two frames later, and seats at 5n. Frame 900 has all panels seated. Frame 901 shows the seam hardware as a group. The last frame does not animate individual screws. Keep the seam plates off during the panel passes.

## What connects to what

|Assembly|Count|Function|
|---|---:|---|
|Single collar|166|One direct panel seat on the tube|
|Shared collar|6|Two assigned panel edges at one tube station|
|Crown keeper collar|2|One primary panel plus an opposite upper keeper|
|Additional twin collar|40|Joins panels on opposite sides of a beam|
|Short seam clamp|388|Two removable clamps on each of 194 open seams|

There are **214 physical collars**. The 174 original stations comprise 166 singles, six shared positions and two stations with added crown keepers. Two of the six shared positions, the two extra keepers and 40 new twin collars cover 44 beam-separated interfaces. Every one of the 180 panels is listed for both a frame attachment and at least one open seam. Neighbor relations use shared R05 seam lines, including the two mirrored crown seams and four near-coincident crown-to-diagonal interfaces. Perimeter edges and the intentional vent are excluded.

|Shared station|Panel IDs|
|---|---|
|S-C001|C001, C029|
|S-C030|C002, C030|
|S-C007|C007, C031|
|S-C032|C008, C032|
|S-B082|B082, B084|
|S-B086|B086, B088|

S-C003 and S-C005 also have secondary upper keepers for C031 and C029 respectively. The underside is relieved for entry. They do not replace the six listed shared seats. The connection register groups the two keeper assemblies with the six shared collars, so filtering for Shared returns eight rows.

## Assembly checks

1. Fit split collars first. Orient their ears as modeled and provide temporary support. Collar clamp-up, installation around completed welds and tool clearance still need review.
2. Follow [assembly.csv](assembly.csv) in ascending step order. Vectors are Blender world XYZ in mm. Start at seated position plus the slide vector plus the approach vector. Move against the approach vector for 500 mm, then against the slide vector for 24 mm. C010, C012, C016 and C014 go first to clear later panels. C017, C019, C021 and C023 use angled paths. C006 and C031 required collar changes.
3. Add pressure plates and liners from both faces after seating. Fasteners run through the seam. W009/W010 and W011/W012 first clamps moved to fraction 0.41 for access. The fitted seam fastener mix is 368 M8, 8 M6, 8 M5 and 4 M3. These are geometric envelopes. Confirm capacity before standardizing any size.

The approach and slide checks used swept solids against frame proxies, mounted hardware and seated predecessors. Blender also screened the sweeps and rigid hardware against the exported steel mesh. There were no remaining hard steel surface crossings. Both halves of each collar liner meet the tube by design. [verify.log](verify.log) records precedence and seat checks. [steel.log](steel.log) records steel checks. [fasten.log](fasten.log) records 388 clear seam positions for the modeled plate and fastener paths. The screen used 55 mm plate travel, a 100 mm shaft approach and separate head and nut clearance volumes. [reopen.log](reopen.log) records scene counts and sampled animation checks.

## Before fabrication

- Mock up the crown first. The angled approach is tight, particularly C021. There is no certified tolerance margin. Full delivery paths beyond the staged 500 mm, handling equipment, wrench envelopes and temporary restraints were not tested.
- Confirm stock, edge bearing, anti-slip and withdrawal retention, fasteners, liner compression, tube ovality, thermal movement, drainage, weld access and loads. Pay particular attention to the four M3 locations and upper keepers. No structural or rain performance approval is implied.
- The model does not resolve threads, weld beads or manufacturing tolerances. The frame mesh came from a nominal 0.20 mm deviation SOLIDWORKS export. There is no native R06 SOLIDWORKS hardware assembly or new cutting release.

## Files for the next designer

[order.json](order.json), [mounted.json](mounted.json), [seams.json](seams.json), [finalspec.json](finalspec.json) and the two CSV files describe the delivered model. The JSON geometry uses world millimetres. Run blender.py from this directory against a copy of ../R05/Roof-A-R05.blend for a rebuild. The script writes Roof-A-R06.blend and renders, so work in a separate directory to preserve this revision. Earlier intermediate JSON files are trial states. Use mounted.json for the final keeper relief and use connections.csv for the adjusted seam fractions. The local Python environment is ../R01/.venv. The validation scripts depend on the sibling R04 and R05 folders.
