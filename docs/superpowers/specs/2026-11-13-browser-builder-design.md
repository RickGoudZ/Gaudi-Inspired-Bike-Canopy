# Design: Browser Builder for the Gaudí Chain Model

**Status:** draft, awaiting approval
**Date:** 2026-11-13
**Lives in:** `web/` (reserved by ADR 0005)

Terms in **bold** are from [`GLOSSARY.md`](../../../GLOSSARY.md). The physics is unchanged from [`DESIGN.md`](../../../DESIGN.md) §4–5.

Calls marked *(builder's call, proposed)* were not discussed with the team; they are a sensible default the builder may change.

---

## 1. Intent

The chain solver works: arches come out right and connect well. What hurts is **building the model**. In Blender, pillars are Empties that are awkward to place, chains show as flat lines until you press *Solve*, and there is no feel for how a change to slack or position moves the arch.

The browser builder is a modelling tool for the bike canopy: place pillars and chains by drag and drop, and see the **hanging shape** / **inverted shape** update live while you drag. Form-finding stays the backbone of the project; the builder is the way to tinker with it.

Brand credibility is not a goal: the simulation was never Blender's engine anyway. What matters is that the result exports cleanly (OBJ/STL) and the physics is verifiably the same as the tested Python solver.

## 2. Goals, non-goals, anti-goals

**Goals (v1)**
- Lots of drag-and-drop: pillars, chains, anchors, stations, weights, slack — all editable by direct manipulation, with a side panel for exact numbers.
- Live solve: the shape responds while dragging, not after a button.
- Same model file (format `gaudi-chains`, version 1) in and out, so Blender and the builder stay interchangeable.
- Same physics: the TypeScript solver matches the Python solver on shared test models.
- Exports: model JSON, OBJ polylines, STL (tubes around the arch centrelines), CSV nodes/links.
- Checks panel equal to DESIGN §5.3 (residual, strain, taut, clearance, inside site, warnings).
- **Save and load**: *Save* (Ctrl+S) downloads the model JSON, *Open* (Ctrl+O, or drop a file on the page) loads one. The current model also autosaves to the browser after every change, so a refresh or crash loses nothing; *New* starts empty *(autosave: builder's call)*.
- **Force layer**: optional colour layer showing each link's tension (in link weights), off by default, with the value on hover. Groundwork for the material step.

**Non-goals (v1, but leave room)**
- **Infill** (roof panels between arches, shapes, hole patterns). Later; computed on demand from a solved shape, not live. See §8.
- **Material and thickness** checks (stress, buckling). Later; the solver already has link tensions. See §8.
- New features in the Blender add-on. Blender is frozen: it stays only as a second reader/writer of the model file.
- A site outline other than a rectangle (would need a file version bump).
- Multi-user editing, accounts, a server.

**Anti-goals (would make it a failure even if it runs)**
- A shape that differs from the Python solver's beyond 1 cm on the test models.
- "Live" that freezes the page: the UI must stay responsive while the solver runs.
- Showing a shape as final when it has not converged. Live frames are allowed to be mid-settle, but the status must say so.
- Reintroducing the cloth/**tarp** as a form-giving element. Infill later is cladding on a solved shape, never part of the form-finding.

## 3. Constraints

- Runs in a current desktop browser (Chrome, Edge, Firefox). No install for teammates.
- Model file format v1 is the contract (ADR 0005). Any new field needs a version bump and migration.
- Physics as DESIGN §5.2 incl. the ADR 0004 amendment: tension-only links, stored tension, momentum with kinetic-damping restarts, relative residual, taut rules.
- Python solver stays the reference and keeps its tests (analytic catenary, convex reference). Physics changes land in Python first, then are ported to TypeScript and the fixtures regenerated.
- Hosted publicly on GitHub Pages. Models are never uploaded; they live as JSON files on each person's machine and are shared by hand.

## 3a. Team decisions from review (2026-11-13)
- Builder becomes the main tool; Blender frozen.
- Python is the physics reference.
- Public GitHub Pages hosting.
- STL is for printed/visual scale models, in real metres (scale in the slicer). Exports should also stay CAD-friendly (see §7.6, §8).
- Deleting a pillar deletes its chains, no confirm; undo restores.
- Defaults: pillar z = 0, chain slack 1.10, grid snap 0.5 m on, split view.
- A small shape jump on drag release (junctions re-detected) is accepted.
- Force colour layer in v1.
- Site stays a rectangle.
- Undo covers every change; one drag = one undo step.

## 4. Approaches considered

| Approach | Trade-off | Verdict |
|---|---|---|
| **A. Browser tool in `web/`**: TypeScript solver port, three.js view, drag-and-drop editing | Two solvers to keep equal (covered by shared fixtures); no install, shareable link, live is natural | **Chosen** by the team |
| B. Better placement inside Blender (modal click/drag operators, live re-solve) | Least new code, but Blender's UI keeps fighting direct manipulation; Python live re-solve slows on a full roof | Rejected |
| C. Native Rust app (or Rust → WASM) | Fastest, but most setup and code; speed beyond what the roof needs; rebuilds UI Blender/browser give for free | Rejected for now; Rust → WASM stays possible if the TS solver proves too slow |

## 5. What the user sees

```
┌──────────────────────────────────────────────┬───────────────┐
│ [Plan] [3D] [Split]   ●settling  12 400 it  │ Selected: C3  │
│                                              │ slack 1.12 ▭▭ │
│    P1 ●━━━━━━━━━━━━━━━━━━━━━● P2              │ links 58      │
│        ╲        ┃ C3                         │ start P1      │
│         ╲       ┃                            │ end   C1 @0.50│
│          ● P5   ▼ W1 (20)                    │───────────────│
│                                              │ Checks        │
│   site outline 14 × 40 m (dashed)            │ residual ✓    │
│                                              │ clearance 2.7 │
└──────────────────────────────────────────────┴───────────────┘
```

- **Plan view** (orthographic, from above) is where you build. **3D view** (orbit camera) shows the inverted roof; toggle to hanging or both. **Split** shows both side by side. *(builder's call, proposed: Split as default)*
- Status pill: `settling` / `converged` / `taut chains` / `not converged`, plus iteration count.

## 6. Interaction (drag and drop)

All edits go through one undo stack (Ctrl+Z / Ctrl+Shift+Z). Delete key removes the selection (a pillar with chains asks first, or removes them with it *(builder's call)*).

| Gesture | Effect |
|---|---|
| Click empty ground (plan) | Add **pillar** at z = 0 |
| Drag pillar (plan) | Move in x, y; live re-solve |
| Shift+drag pillar, or z field | Change height |
| Drag from pillar to pillar | New **chain**, default slack 1.10 *(builder's call)* |
| Drag from pillar onto a chain | New chain **anchored** on that chain at the drop **station** |
| Drag a chain end to another pillar / chain | Re-anchor |
| Drag the crown handle up/down (3D view; no separate elevation view in v1 *(builder's call)*) | Change **slack ratio** live |
| Mouse wheel over a chain | Fine slack steps *(builder's call)* |
| Drag a weight from the toolbar onto a chain | New **point weight** at that station |
| Drag a weight along its chain | Move its station; wheel changes magnitude |
| Click a **junction** marker | Toggle opt-out for that crossing. On a merged junction it toggles every chain pair in it *(builder's call)* |
| Grid snap toggle (G), default 0.5 m | Pillar placement snapping *(builder's call)* |

Side panel shows exact values for the selection and accepts typed numbers. Settings (link length, tolerances, site, clearance) in a settings drawer.

## 7. How it works

### 7.1 Parts
```
web/
├── src/solver/      # TS port of solver/: model.ts, discretise.ts, relax.ts, checks.ts — no DOM
├── src/worker.ts    # runs the solver off the main thread
├── src/editor/      # model state, undo stack, gestures
├── src/view/        # three.js scene, plan + 3D cameras, handles
├── src/export/      # json, obj, stl, csv
├── tests/           # vitest; shared fixtures from tests/fixtures/
└── index.html
```
Stack: TypeScript, Vite, three.js, Vitest. Deployed as a static site (GitHub Pages) *(builder's call, proposed)*.

### 7.2 Solver port
- Line-for-line port of `model.py` (load/save/validate), `discretise.py`, `relax.py`, `checks.py` (~600 lines Python). Float64 typed arrays; same constants (`SOFT_STRAIN`, `CHECK_EVERY`, `FIRST_INNER_RESIDUAL`, tension limit).
- Same chunked API: `step(n) → Status`, and warm start by `(chain_id, fraction)` like `remap_positions`.

### 7.3 Dragging keeps chain length (team decision)
Like a real chain model: when a pillar or chain end is dragged, every chain keeps its **link count**, so it hangs tighter or looser and its arch drops or rises.
- During the drag, the discretisation is frozen: same links, same station nodes (weights stay on their node), same junctions. Only fixed node positions change, so the solver keeps its stored tensions and stays warm.
- A chain that would need to stretch shows as **taut** (red) during the drag; it is never lengthened.
- On release, each moved chain's `slack_ratio` is recomputed as `n · link_length / span`, so `round(slack × span / link_length)` gives back the same `n`. Then the model is re-discretised once: junctions are re-detected at the new plan crossings and stations re-snap.
- Changing slack on purpose (crown handle, wheel, typed value) does change the link count; that is the point of the control.

### 7.4 Live loop
- The editor owns the model. On every change it posts the new model to the worker (latest wins; stale ones are dropped).
- The worker re-discretises only if topology or link counts changed; otherwise it updates fixed positions / loads and keeps running. It always warm-starts from its current shape.
- The worker runs chunks of iterations, posting node positions about every 16 ms, and stops posting when converged.
- Main thread draws the latest positions; it never waits on the solver.
- **Final result is a cold solve.** Warm starts can make taut cases depend on the edit path. When the live solve converges, the worker runs one cold solve of the current model in the background; only that result is marked `converged` and used for export *(builder's call)*.
- Performance target (a goal that triggers the fallbacks, not pass/fail; on a normal team laptop, warm start with link counts unchanged): a full 14 × 40 m roof (~1 700 links) settles in under 1 s after a drag ends, and visibly follows while dragging. If not met, first fall back to a coarser *draft link length* while dragging, then consider Rust → WASM for `relax` only *(builder's call)*.

### 7.5 Parity with Python
- A script (`tests/write_fixtures.py`) writes model files plus the Python solved positions and status for: single chain, weighted chain, anchored rib, two crossing chains with junction, taut case, and the example roof.
- Vitest loads each fixture, solves in TS, and asserts positions within 1 cm, same taut list, same `converged` flag (the taut fixture is `False` in both), same snap/merge warnings.
- Fixtures are committed and regenerated when the Python solver changes.

### 7.6 Exports
- **JSON**: the model file. Float fields are always written as floats (`14.0`), so a file saved by Python loads and saves back byte-identical *(builder's call)*.
- **OBJ**: inverted shape as polylines (as the Blender export).
- **STL**: a closed tube around each link, radius setting (default 0.05 m *(builder's call)*). Purely visual/printing; no structural meaning yet.
- **CSV**: nodes and links.
- All geometry exports are in metres, Z up, so Rhino and other CAD tools open them at the right size.

## 8. Room for later (not built in v1)

- **Material and thickness**: expose per-link tension from the worker now (cheap), so a later panel can turn force into stress (force ÷ section area) and check buckling per arch. Units would need introducing — today everything is in link weights (DESIGN §2), so this needs a real weight per metre of chain and a decision on how point weights map to kN.
- **Infill**: a separate on-demand step that takes a converged inverted shape and generates panels between arches (surfaces, shapes, hole patterns), exported as STL/OBJ. Not live, never feeds back into the form. Needs its own design.
- **CAD exports**: DXF 3D polylines first; STEP or IGES with real member sections once the material step exists.
- Fit-rise helper, chain-net generator (from DESIGN §9 C).

## 8a. How it gets built
Code is written by Claude agents: an Opus orchestrator (expert effort) owns the plan, reviews every task and merges; Sonnet agents implement individual tasks. The build plan must therefore be split into small, independent tasks, each with its own tests and a clear done-check, and must order them so parallel agents never edit the same files (solver port, editor, view and export can run side by side once the model types exist).

## 9. Verification
- Vitest: parity fixtures (§7.5), model validation errors, JSON round trip, undo/redo of each gesture on the model state.
- Manual check in the browser: build the example roof by hand, drag a pillar, watch it follow, export STL and open it.

## 10. Left to the builder
- Exact visual styling, handle sizes, colours (taut chains red as in Blender).
- Worker message format.
- Draft-link-length fallback details, if needed.
