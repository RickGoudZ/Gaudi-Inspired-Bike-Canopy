---
name: roof-a-rebuild
description: Use when the Roof A canopy changes or is rebuilt - a new roof form, height, span, feet, arches, panels, clamps, collars, tubes, material or rain detail, a new R-revision (R08, R09), making or mounting files, the SolidWorks port, any edit under solidworks/, or errors such as "no arch", "assert len(raw)==180" or "NoneType object is not iterable" from its scripts.
---

# Roof A rebuild

Roof A is built in stages, from a hanging-chain form to panels, collars and clamps. The scripts were written for one form. Values and panel names from that form are typed into the code, so a new form either stops a script or, worse, passes with old data.

`design.json` is the record of the current design: `facts` (read from the files by the tool), `decisions` (decided, proposed or parked) and `log`. Read it first. Take numbers from there.

## Every task

1. **Start:** `python .claude/skills/roof-a-rebuild/roof.py check`. If it reports differences, someone changed the design after the last update. Find out what changed and update the skill before building on it.
2. Do the work.
3. **End:** the design change is finished when all of these are true:
   - `decisions` in `design.json` shows what Rick decided, with the date. An idea of yours is `proposed` until Rick says yes.
   - `sources` in `design.json` points to the newest accepted revision.
   - The tables below match the scripts.
   - `roof.py accept "what changed and why"` has run and `check` is clean.

`accept` stores the current state. It does not judge whether the state is right, so read the differences first.

A Stop hook in `.claude/settings.json` runs `roof.py hook` after every turn. It is silent when clean and reports each new set of differences once. It only reports: updating the skill and running `accept` is still your work.

## When the form changes

Get the new form as `skeleton.json`: a list of `[x, y, z]` in metres, z up, one continuous line through all arches. `R04/original.py` exports it from Blender, but only from a **poly curve** named `Gaudi_Inverted`. The add-on makes a **mesh** with that same name, so convert it to one ordered curve first.

```
python .claude/skills/roof-a-rebuild/roof.py form  new/skeleton.json
python .claude/skills/roof-a-rebuild/roof.py trial new/skeleton.json <empty folder outside solidworks>
```

| Class | Meaning | Work needed |
|---|---|---|
| 0 | Same feet, hubs, spans and tops | Run the stages in a new revision folder |
| 1 | Heights changed | Update the fixed heights, then expect other panel counts and names |
| 2 | Plan changed | Class 1, plus the fixed plan points |
| 3 | Different arch network | `build_variant` in `topology.py` must be redesigned. Agree the panel layout with Rick first |

`form` compares feet, hubs, spans and tops to 1 cm. A curve that changes between those points still shows as class 0, so run `trial` as well.

Measured on 24 December 2026: 5% taller stops at "lift secondary arches", and its panel network gives 188 panels instead of 180. 5% wider stops at the same stage, and `net.py` then has no arch from (5, 0) to (5, 10).

### Fixed values to update

| Where | Typed in | Class |
|---|---|---|
| `fit_declustered_arches.py` | names `Arch 22.36`, `6.50 m high`, `Half arch 7.18`; height `4.50`; lifts 0.350 and 0.600 | 1, 2 |
| `R04/straight.py` | arch numbers, crossing `H` from 4.8423, 9.5792 and 4.7896, start angle 1.09 | 1, 2 |
| `topology.py` (R04, R05) | feet at (±5, ±10) and (±5, 0), panel `levels`, wall heights `hw_corner` and `hw_center`, slit, `CROWN_Z`, `BORDER_Z` | 1, 2, 3 |
| `layout.py` (R04, R05) | arch numbers, 4879.37, 9758.74, 4911.65, 1608.21, 3216.42, 5157 mm | 1, 2, 3 |
| `net.py`, `verify.py`, `study.py`, `reopen.py` | expected counts 180, 181, 28, 602 | 1, 2, 3 |
| `R05/redistribute.py` | node numbers in `ids`, and nodes 24 and 33 | 1, 2, 3 |
| `panels.py`, `assign.py`, `frame.py` | arches 6, 12 and 14 are the thick tubes; radii 96.85 and 57.15 mm | tubes, 3 |
| `mirror.py`, `frame.py`, `tune.py`, `route.py`, `assemble.py`, `patch.py`, `verify.py`, `finish.py` | panel names such as C003 or W009-W010-1 with hand-made fixes | 1, 2, 3 |
| `R08/covers.py`, `clamps.py` | layer heights of the seam stack. Another strip thickness also moves the junction cover, the clamp top plate and the bolt length | thickness |
| `R08/covers.py` | corner plugs `PLUG`, crown slit at y = ±150, first bay `BAY` | 1, 2, 3 |
| `R08/check.py` | seams without clamps `EXTRA` (C021-C030, C023-C032) and their place in `_facet`, first bay `BAY` | 1, 2, 3 |
| `R08/drains.py` | wall panels W001 to W012, two per foot, six feet | 2, 3 |
| `R08/strength.py` | crown arch seams in `arch_seams`, collars in `CROSS`, `ONE`, `TIGHT` and `S460` (empty now), clip slide `SLIDE`, flange limits `FLANGE`, joint bars `BAR_CAT` and `STEM`, wind and snow values, second-order factors `AMP` | 1, 2, 3 |
| `R08/late.json` | panel, rail and stud names that need another way in | 1, 2, 3 |
| `R08/loop/tubes_20.npz` | stored height map of the tubes. Delete it when a tube moves | all |

Panel names are only counters per group. After a form change `C001` can be another panel. Match old and new panels by position before you reuse a fix, a review note or a clamp name.

## Stages

Work in a **new** revision folder (R08, R09). Copy in the scripts, not old results. Stop at the first error: a later script can read an older file and still finish without an error.

| Stage | Scripts, in order | Result |
|---|---|---|
| Arcs | `fit_arches.py`, `fit_declustered_arches.py`, `R04/straight.py` | `arches_declustered.json` |
| Steel | `R04/build.ps1`, `R04/export4.ps1` (SolidWorks) | frame part, `frame.STL` |
| Panels | `net`, `layout`, `panels`, `choose`, `mirror`, `resolve` | `fit.json` |
| Even out panels | `redistribute`, `trial`, `validate`, `assign`, `groups` | `R05.json` |
| Collars | `cross`, `rings`, `access`, `tune`, `route`, `assemble`, `patch`, `verify` | `mounted.json`, `order.json` |
| Clamps | `seams`, `finish`, `fasten` | `links.json`, `connections.csv` |
| Model and checks | `blender`, `envelopes`, `steelcheck`, `labels`, `reopen` | `.blend` |
| Rain skin (R08) | `cutline`, `rims`, `clamps`, `covers`, `drains` | `out/*.z`, `out/make.json` |
| Supports (R08) | `strength.py --design`, `under` | `plan.json`, `under.json`, `out/joints.z` |
| Rest of the chain (R08) | `bash loop/chain.sh`: `mount`, splits, `rims`, `covers`, `studs`, `strength`, `bom`, `fabricate`, `cad_rest`, `clampway`, `supports`, `papers`, `model`, `renders` | `mount.json`, `studs.json`, `split.json`, `make/`, `parts.csv`, `Roof-A-R08.blend` |
| Checks (R08) | `check.py`, and `loop/selftest*.py` after a new check | `done.json`, 18 checks |
| SolidWorks (R08) | see "SolidWorks port" | `cad/asm/*.SLDASM` |

Only Arcs and the first three panel scripts have been re-run as a chain. The rest of the order comes from reading which file each script needs. Confirm it as you go and correct this table.

- Python: `solidworks/R01/.venv`. Scripts with `bpy` run in Blender 5.2: `blender.exe -b file.blend --python script.py`.
- The whole R08 chain takes about an hour, all checks 70 to 100 minutes more, most of it `mount`. `under.py` uses joints again that did not change (`--fresh` builds all, `--seats` only clips and hangers). It reads R05 and R06 by relative path (top of `R08/ctx.py`), so point those at the new folders in a new revision.
- `R06/base.py` changes folder to `../R05` and back to `../R06`. Change both in a new revision.
- `redistribute.py` gives another answer when `fit.json` differs, for example without the `choose`, `mirror` and `resolve` steps. Keep `change.json` with its revision.
- `reconcile.py` is a one-time text fix for R06. Leave it out.
- SolidWorks has Y up: Blender `(x, y, z)` becomes `(x, z, -y)`.

## Changing the rain skin: the build loop

`R08/BUILD.md` is the contract with exact dimensions. `R08/check.py` measures the saved parts and never uses the builders' code. `R08/done.json` holds 18 checks, and only `check.py` writes it.

Run from `solidworks/R08`:

```
../R01/.venv/Scripts/python.exe rims.py        # then clamps.py, covers.py, drains.py, strength.py --design, under.py
bash loop/chain.sh                             # all the rest; loop/chain.sh strength starts at that step
../R01/.venv/Scripts/python.exe check.py       # all 18, or name some; --bay for the first bay; --lock after a contract change
```

1. Change `BUILD.md` first, and `check.py` if something new must be measured. Break a part on purpose and see that the check fails. `loop/selftest.py` does this for the water checks and `loop/selftest_under.py` for the supports. Then run `check.py --lock`.
2. Builders, which may be cheaper agents, change only their own script. They follow `loop/WORKER.md` and read `loop/lessons.md`. A `--bay` run tests six panels in seconds. Finish with a full run.
3. Run the whole chain and all checks yourself. `clamps` before `covers`, because strips are cut around the clamps, and `bom`, `model` and `renders` again after any change.
4. A fresh agent that built nothing views every render and writes `loop/look.json` for this exact `.blend`.
5. The reviewer's empty fault list is not Rick's approval of the look. Show Rick the pictures.
6. Add each new mistake to `loop/lessons.md`. Stop when all 18 pass, or go to Rick after two rounds without progress.

`under` leaves out seats that have no room and says so in `under.json`. Only the `strength` run after it tells the truth: the sizing run still counts every seat. The sizing uses the joints and seats of the last `under.json`, so for a new form run `strength.py --design` and `under` twice. If the last run is over the limit, change the design (another rail, another place, stronger steel) and run all three again. More supports are not always better: a stiffer spot draws more load.

`strength.py` rules that were wrong once, so keep them:

- It uses the place where `under.py` really put each clip and hanger (`places` in `under.json`), not the planned one. They differ by up to 165 mm.
- A seam clamp only presses. Its bolt pull bends the 4 mm plates, so it stays low (0.3 mm of thread travel after touch) and its grip along the seam is not counted. Bolts are set by turns, not by torque.
- A clip within about 100 mm of a welded rim corner twists that corner. Move it with `shift` in `late.json`.
- `loop/sensitivity.py` runs the sum with softer and stiffer rubber and with fixed feet (`loop/sensitivity.txt`). Run it again after a change.
- After a change of only clips or hangers: `under.py --seats`, `strength.py --quiet`, then `bash loop/again.sh`. That keeps rails, joints and rims.

Read a builder's report as a claim. In the first run, one builder called four real gaps a check error, one asked for gutters that were not needed, and one left out a failing check.

## Made and mounted (R08)

These hold for every form, and checks `make` and `mount` test them with the real solids:

- Rims are sawn from one bar profile in two halves that slide round the finished sheet. No bar under 90 mm, no saw cut under 20 degrees (`barwork.py`, `flats.py`).
- `mount.py` finds an order and a way in for each panel. Where the supports block every way: put the rail in `late.json` `rails` (it is bolted on last), keep joints out of the way with `clear`, or leave a hanger out with `no_hanger`. Then run `under`, `strength` and the chain again.
- A bolted rail needs play (3 mm, filled with shims) or it can not go up between two fixed joints.
- `studs.py` finds a waiting place for every stud. A stud that can not get into its notch goes in `late.json` `turn`: its notch then looks the other way. If a joint block or a corner is still in the way, move the clip with `shift` (mm along the seam). `python studs.py <panels>` tests only those panels in a minute.
- A test must hold every part and every helper: joint blocks, the plastic spacer that holds a waiting stud, the socket and the spanner. 20 studs were wrong only because the joint blocks were not in the obstacle list.
- Places in `make/` are measured from things a workshop can touch: the end of a tube, its axis, the foot of a hanger. "Up" is no reference on an upright tube.
- `clampway.py` finds how the back plate of every seam clamp gets under the skin: from the side, or it waits on the rail before the panels come, or it is taped to the rims before a bolted rail goes up. Run `--late` or `--failed` for only those clamps. Clamp nuts are pressed into the back plate and M10 nuts are welded to the joint flange, so every bolt turns from the open side.
- `papers.py` writes the rest of `make/` (sections, rubber, drains, joints, collars, `README.md`) and reads every file back against the solids. `make/kinds.csv` shows that no part kind is left without a file.
- No closed tube goes into a zinc bath. The steel is painted.
- Ask a cheap agent that built nothing to try to break the making and the mounting, with numbers. In R08 that found the missing play, the missing joint drawings and the zinc bath, after all checks had passed.

## SolidWorks port (`R08/cad`)

- **All of it with one command:** `bash cad/port.sh` from `solidworks/R08`. It goes on where it stopped, writes `cad/log/<step>.log`, stops at the first failed step, and uses only a SolidWorks of its own. A part that SolidWorks reads as an open skin is written again, flatter and with tiny gaps closed, up to five times (`cad/tight.json`). `from=<step>` runs from a step on.
- **Check it:** `bash cad/check.sh` (background, 30 minutes for all sets, 2 to 10 when few changed; result in `cad/log/check.txt`; exit code 0 only when all groups pass). It reads every body set by set with `Dump.cs`, because the whole roof at once takes over 11 GB, and `cad_check.py` compares each with the design solids: count, volume, place, shape, material. `loop/selftest_cad.py` shows that it sees mistakes. The frame is not in it.
- The CAM add-in stops every opening of an assembly with a message box. `Sw.cs` unloads it, only in our own SolidWorks. If a script hangs, list the windows of its process first.
- **Materials fail without a word.** A steel name is only in "SolidWorks DIN Materials"; a body takes a material only when it is selected and gets the name of the configuration; concrete is in no library a part can use. `Sw.SetMaterial` and `Sw.BodyMaterials` set and read back: use those.
- Layers of a panel part that lie 0.01 mm apart make two bodies. `layers` in `cad_export.py` closes such gaps.
- A rim slot in SolidWorks runs straight to the saw cut, in the design it follows the corner: up to 3.8 mm apart, SolidWorks is the real one. At some corners that is 1 to 1.7 cm3 less metal, which shifts the centre of the rim by up to 1.3 mm; `cad_check.py` allows exactly that case and nothing wider.
- The middle of a cut tube is its centre of mass, never the mean of its mesh points: that put 20 rails up to 1.1 mm beside their line. Only the compare with the design showed it.
- After a change of `cad_check.py`: `loop/selftest_cad.py rims` and `clamps` must say all is as it should be.
- Rounding leaves hairs on design solids (up to 30 mm long, under 2.5 mm3). SolidWorks drops them; `firm` in `cad_rest.py` and `HAIR` in `cad_check.py` allow just that. When SolidWorks makes a corner longer than the design, give the part a level in `cad/tight.json`.
- One script alone: `powershell -ExecutionPolicy Bypass -File cad/run.ps1 X.cs args`. `SWPID=<number>` picks a SolidWorks. Without `cad/sw.pid` it takes the one that is open, which is Rick's: so start our own first. Never close Rick's.
- Panels are native parts (`cad_export.py`, `cad/panels.sh`, about 40 s each). Rails are native weldments (`cad_rails.py`, `Rails.cs`). The frame is a copy of the R04 part with clear names (`FrameNames.cs`). All other parts come in as STEP solids (`cad_rest.py`, `Import.cs`).
- Memory is the brake on this PC. SolidWorks keeps graphics memory until it is closed, so restart it for each batch. Watch the free memory when checks run beside it.

## Design rules

These are Rick's. They hold for every form.

- Arches stay the main thing you see. Large calm panels at the crown, narrow triangles near the feet, light slits on purpose, and vertical corner walls nobody can climb.
- Every panel is flat, touches the frame and its neighbours, and slides in. Panels are cut away around a tube and have no holes.
- Panel edges line up with tube centres, so clamps need no extension arms. Short removable seam clamps are the connector.
- One tube runs on at each joint and the others join it. Use SolidWorks' own weldment tools.

## Before you call a new form done

- Collisions, slide-in order and clamp access: rerun the R06 checks (`verify`, `fasten`, `steelcheck`, `reopen`).
- Water: no puddles, no open gaps, at least 90% of the rain on the drains (`R08/check.py`).
- Headroom: at least 2.5 m outside a 1 m circle around each foot.
- Heat: every clamp has room for a 40 degree rise.
- Strength: a new form makes any earlier strength result out of date. Run `strength.py --design`, `under.py`, `strength.py`. It is a concept check (EN 1991 loads, assumed connector limits). An engineer must check the roof before anything is made.
- Rick has seen it. Older revision folders are unchanged.
