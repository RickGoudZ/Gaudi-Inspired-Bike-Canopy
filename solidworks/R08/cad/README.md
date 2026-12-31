# Roof A R08 in SolidWorks

Open `asm/Roof A R08.SLDASM` (SolidWorks 2025). It holds ten parts of the roof, each also a file of its own, all in place and fixed:

| File in `asm/` | What | How it was made |
|---|---|---|
| `Frame.SLDPRT` | arches and feet | the weldment that was there (R04), with clear body names |
| `Rails.SLDPRT` | 134 rails | native weldment, tubes named after their rail |
| `Panels.SLDASM` | 180 panels: rim, sheet, tape, blocks, pins | native parts, one per panel (`parts/`) |
| `Joints.SLDASM` | 124 rail joints | solids from the design (STEP), each with its material |
| `Clips and hangers`, `Clamps`, `Collars` | what holds the panels and the frame | same, one file per shape (`lib/`) |
| `Rain skin`, `Seals`, `Drains` | covers, rubber, gutter | same |

- The whole roof is heavy. Open it "Lightweight" or "Large Design Review", or open one set alone. Fully resolved it takes over 11 GB of memory.
- If a box about SOLIDWORKS CAM and lightweight parts comes up: press OK. Nothing is wrong.
- Y is up. Roof (x, y, z) is SolidWorks (x, z, -y).
- A change in a STEP part does not come from a sketch. Change the design scripts, then run the port again.
- Gutter: SolidWorks has no concrete that a part can use. The file has the density 2400 kg/m3 and the property "Material = Concrete".

Make it again: `bash cad/port.sh` (goes on where it stopped). Check it against the design: `bash cad/check.sh`, result in `log/check.txt`.
