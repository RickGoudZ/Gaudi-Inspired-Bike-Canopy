# Design: Hanging-Chain Form-Finding for the Gaudí Roof

**Status:** approved by the team and implemented. §5.2 follows the 2026-11-09 amendment to ADR 0004.
**Date:** 2026-11-09
**Target:** Blender 5.2.3 (Python bundled with Blender, NumPy only)

Terms in **bold** are defined in [`GLOSSARY.md`](GLOSSARY.md). Decisions are recorded in [`docs/adr/`](docs/adr/).

---

## 1. Goal and scope

Find the form of a Gaudí-inspired roof the way Gaudí did: hang **chains** from **pillars**, let them settle under gravity into the **hanging shape** (pure tension), then flip it into the **inverted shape** (pure compression). The tool shapes the form; it does not report member forces. The form must still come from true physics: a static equilibrium, proven by a small **equilibrium residual**.

**In scope (v1):**
- Pillars placed freely at any (x, y, z).
- Chains between two **anchors** (a pillar or a **station** on another chain).
- **Point weights** at stations.
- **Junctions** where chains cross in plan, with per-crossing opt-out.
- Arch height controlled per chain by **slack ratio**.
- Outputs: inverted shape, hanging shape, exports, report images, check summary.

**Out of scope (v1):**
- Force reporting. Forces are computed internally but not presented.
- Roof surfaces or skins. Arch centrelines only.
- Supports other than pillars (no edge beams or walls).
- Collision between independent chains.
- The browser tool (space is reserved, see §8).

---

## 2. Chosen approach and why

| Decision | Choice | Why | ADR |
|---|---|---|---|
| Engine | Own NumPy solver run inside Blender; Blender is UI and viewer only | True tension-only physics, an equilibrium check, full control, no extra installs | [0001](docs/adr/0001-own-solver-inside-blender.md) |
| Meaning of pillar | Fixed support point at any (x, y, z); columns emerge from the chains and may lean | The authentic funicular idea; given vertical columns would carry bending | [0002](docs/adr/0002-pillars-are-ground-supports.md) |
| Discretisation | Real chain: one global **link length**; chains are whole numbers of links; stations snap to nodes | Behaves like a physical chain model | [0003](docs/adr/0003-real-chain-equal-links.md) |
| Solver | Dynamic relaxation (kinetic damping) with stiff, tension-only, near-inextensible links; convex optimisation as test reference | NumPy only, robust, portable to JavaScript; exactness verified independently | [0004](docs/adr/0004-dynamic-relaxation-with-convex-reference.md) |
| Interchange | Versioned JSON **model file** as the contract between tools | Leaves room for a browser tool later | [0005](docs/adr/0005-json-model-file-as-contract.md) |

Smaller decisions made in the interview:
- **Self-weight:** every link weighs the same, lumped half to each of its nodes.
- **Point weights:** entered in *link weights*. No physical units appear anywhere in the UI.
- **Slack ratio:** the stored control. The link count is `round(slack × span / link_length)`, and the panel shows the resulting count and the actual ratio. Minimum slack ratio is 1.0.
- **Stations:** stored as fractions (0–1), snapped to the nearest node, with the snapped node shown. A node picked in the viewport is converted to its fraction.
- **Junctions:** automatic at plan crossings, with per-crossing opt-out. Crossings that snap to the same node are merged into one junction, with a warning.
- **Taut chains:** the solver finishes, flags them (red, listed in checks), and never silently lengthens them.
- **Solving:** a manual *Solve* button with progress and cancel. Adding a weight via node selection re-solves automatically, starting from the previous shape (warm start).

---

## 3. Rejected alternatives

| Alternative | Why rejected |
|---|---|
| Keep the Blender cloth sim (current code) | Shape is mostly set by a hand-written shape-key ramp. Fabric resists compression and bending. Load scales with grid density. "Settled" is a frame number, not an equilibrium. |
| Blender rigid-body chains | Jitter, never truly static, no equilibrium check, slow. |
| Geometry Nodes simulation zone | Correct physics is possible, but node graphs are hard to debug, review and version-control. |
| Standalone Python only | Loses interactive pillar placement. The solver stays `bpy`-free, so this remains possible. |
| Convex optimisation (SOCP) as the main solver | Exact, but every teammate would need `cvxpy` installed into Blender's Python. Kept as a test reference instead. |
| Constraint projection (position-based) | Slow on long chains and easy to stop too early. |
| Given vertical columns of fixed height | They carry bending wherever arches don't balance, so the structure isn't funicular. |
| Smooth rope (near-equal links, exact positions) | The team prefers real-chain behaviour. |
| Target rise as primary control | Rises of connected chains are coupled. A fit-rise helper comes later instead. |
| Node numbers as stored positions | They break when a chain's link count changes. |

### What survives from the current code
- Pillars as Empties placed at the 3D cursor.
- Collection management.
- PropertyGroup / Operator / Panel registration boilerplate.

Everything else is removed: the grid, the shape-key envelope, the cloth modifier, pinning, frame stepping, and the `roof_height`, `clearance_height`, `taper_spread`, `elasticity`, `settle_frame` and `resolution` parameters.

---

## 4. Data model

### 4.1 Model file (inputs only, stored)

```jsonc
{
  "format": "gaudi-chains",
  "version": 1,
  "settings": {
    "link_length": 0.25,          // m, global (ADR 0003)
    "strain_tolerance": 1e-4,     // max allowed link strain
    "residual_tolerance": 1e-6,   // fraction of the largest tension
    "max_iterations": 200000,
    "site": { "x": 14.0, "y": 40.0 },   // reference outline only
    "clearance": { "min_height": 2.5, "pillar_exclusion_radius": 1.0 }
  },
  "pillars": [
    { "id": "P1", "x": 0.0, "y": 0.0, "z": 0.0 }
  ],
  "chains": [
    { "id": "C1",
      "start": { "pillar": "P1" },
      "end":   { "pillar": "P2" },
      "slack_ratio": 1.15 },
    { "id": "C2",
      "start": { "chain": "C1", "at": 0.5 },   // anchor on another chain
      "end":   { "pillar": "P5" },
      "slack_ratio": 1.10 }
  ],
  "point_weights": [
    { "id": "W1", "chain": "C1", "at": 0.25, "magnitude": 20 }  // link weights
  ],
  "junction_optouts": [
    { "chains": ["C1", "C3"] }
  ]
}
```

**Validation rules** (rejected with a clear message):
- Unknown references, or duplicate IDs.
- `slack_ratio < 1.0`, or `at` outside [0, 1].
- Cyclic anchoring (C2 anchored on C3 and C3 on C2, directly or indirectly), because the start positions would be undefined.
- A chain whose two anchors coincide.

### 4.2 Derived network (computed, never stored)

Built by `discretise(model) → Network`:

| Array | Shape | Meaning |
|---|---|---|
| `X0` | (N, 3) | Initial node positions |
| `fixed` | (N,) bool | True for pillar nodes |
| `load` | (N,) | Self-weight share plus point weights, in link weights |
| `links` | (M, 2) int | Node index pairs |
| `rest` | (M,) | All equal to `link_length` |
| `node_owner` | list | Each node's `(chain_id, index)` pairs; a junction node has several |
| `link_owner` | (M,) | Owning chain of each link |
| `report` | list | Snap results, merged junctions, warnings |

### 4.3 Discretisation steps
1. **Order chains** so a chain anchored on another comes after its host (topological sort; cycles are rejected).
2. **Initial anchor positions.** A pillar gives its (x, y, z). A station on a host chain gives the matching point on the host's straight anchor-to-anchor line.
3. **Link count** `n = max(1, round(slack × span / link_length))`. Store the actual slack ratio for the report.
4. **Nodes** are evenly spaced on the straight line, so links start slack. Node *k* sits at fraction *k/n*.
5. **Stations** (weights, anchors of other chains) snap to node `round(at × n)`. Report the node and its actual fraction. A weight that snaps onto a pillar node has no effect and gives a warning.
6. **Junctions.** Intersect the plan projections of every chain pair's straight lines, skipping pairs that share an anchor at the crossing point and pairs in `junction_optouts`. Snap each crossing to the nearest node on both chains, then merge those nodes, starting at their average position. If several crossings snap to the same node, merge them all into one junction and warn. A crossing that would join two nodes of one chain (folding and shortening it) or two pillars is skipped with a warning.
7. **Loads.** Each node gets ½ link weight per attached link, plus its point weights.

---

## 5. Solver method

### 5.1 Hanging and inverted
The solver finds the **hanging shape**, with gravity in −z and every pillar placed at (x, y, −z). The **inverted shape** mirrors z back (z → −z), so every pillar ends up at its own (x, y, z) and the arches rise above the supports. Both shapes are kept: the inverted one is the roof, the hanging one illustrates the method in reports.

### 5.2 Dynamic relaxation with kinetic damping
State: positions `X`, velocities `V`, with fictitious node masses chosen for stability.

Each iteration:
1. Link vectors `d = X[j] − X[i]`, lengths `ℓ = |d|`.
2. Tension-only force `T = max(0, stored + k · (ℓ − L))`: a slack link carries nothing.
3. Out-of-balance force per node `R = Σ T·d/ℓ (from links) − load·ẑ`, accumulated with `np.add.at`. Pillar nodes get `R = 0`.
4. Momentum step: evaluate forces at `Y = X + (t−1)/(t+2) · V`, then `X_new = Y + R / m`, `V = X_new − X`.
5. **Kinetic damping:** when `R · V < 0`, just past the kinetic energy peak, set `V = 0` and `t = 0`. This needs no damping coefficient to tune.

**Stiffness and stored tension (ADR 0004 amendment).** `k = (load carried by the connected group) / (L · 0.03)`, with `m = 2 · Σk` at each node. Pillars separate groups, and each group has its own k. When the residual falls below an inner tolerance, starting at 1e-2 and tightening tenfold to `residual_tolerance`, groups with any link off length set `stored = T` and relax again.

**Taut.** A chain is **taut** if its length is at most `1 + 4 · strain_tolerance` times the distance between its solved anchors, or if its tension exceeds `1 / (8 · √(3 · 4 · strain_tolerance / 8))` times the load carried by its group (the tension of a uniform chain with that same slack; about 10 at the default tolerance). A taut chain stops storing tension, so the solve finishes and the rest of the net still converges to its true lengths.

**Converged** when **both**:
- `max |R_i|`, as a fraction of the largest tension in that node's group, is below `residual_tolerance` at free nodes, and
- `max strain ≤ strain_tolerance`, where strain is the length error of a loaded link in either direction.

The solve is **never** declared done by an iteration count. Reaching `max_iterations` is reported as *not converged*.

**Warm start.** On re-solve, nodes are matched by `(chain_id, fraction)` to the previous result. Positions are interpolated where link counts changed. Stored tensions are reused when the link count is unchanged. New or changed weights then settle from the old shape.

**Implementation constraints** (for JavaScript portability, ADR 0005):
- Pure NumPy arrays, one plain loop.
- No SciPy, no solver libraries.
- Runs in chunks (`step(n_iterations) → status`) so Blender can show progress and cancel.

### 5.3 Checks (computed after every solve)
| Check | Rule |
|---|---|
| Equilibrium residual | Max \|R\| at free nodes, as a fraction of the group's largest tension (also shown in link weights) |
| Maximum link strain | Must be ≤ tolerance; offending chains are listed as taut, as are chains over the tension limit |
| Solved slack | Each chain's length over its solved anchor distance. On an anchored chain this differs from the panel's ratio, which uses the host's straight line, because the host moves |
| Minimum clearance | Lowest roof node height, ignoring nodes within `pillar_exclusion_radius` (plan distance) of any pillar, compared with `min_height` |
| Inside site | Every node's (x, y) is within the site outline, the rectangle from (0, 0) to (site.x, site.y) |
| Snapping/merge warnings | From the discretisation report |

### 5.4 Verification (tests)
- **Single chain vs. analytic catenary.** Equal-height supports, inextensible catenary of known length; mid-span sag within 0.5% at link length 0.25 m, and converging as link length shrinks.
- **Convex reference.** For small networks (one chain; two crossing chains with a junction and weights), compare node positions with the exact SOCP solution: minimise Σ loadᵢ·zᵢ subject to |Xᵢ − Xⱼ| ≤ L, with pillars fixed. Tests only, needs `cvxpy`.
- **Symmetry.** A symmetric layout gives a symmetric shape.
- **Equilibrium.** Residual below tolerance on every test model.
- **Taut detection.** Slack ratio 1.0, and a chain over-constrained through a junction.
- **Round trip.** Model JSON → load → save gives an identical file.

---

## 6. Blender add-on (front end)

**Source of truth:** Blender objects plus scene settings. They are serialised to the model dict on *Solve* and *Save model*.

| Concept | Blender representation |
|---|---|
| Pillar | Empty in collection `Gaudi_Pillars`; custom property `gaudi_id`; location gives (x, y, z) |
| Chain | Straight-line curve object in `Gaudi_Chains` (preview between anchors); properties: start/end anchor, `slack_ratio` |
| Point weight | Empty (arrow display) in `Gaudi_Weights`; properties: `chain`, `at`, `magnitude`; moved to its node after each solve |
| Result | Meshes `Gaudi_Inverted` and `Gaudi_Hanging`: one vertex per node, one edge per link; integer vertex attributes `chain_id`, `node_index`; taut chains coloured via an attribute |
| Settings | Scene PropertyGroup: link length, tolerances, site outline, clearance |

**Panel sections and operators:**
1. **Model:** link length, site outline; *Save model* / *Load model* (JSON).
2. **Pillars:** *Add pillar at cursor* (any z).
3. **Chains:** *Connect* (two selected pillars); *Connect to chain* (pillar plus chain, with station fraction); list showing slack ratio, link count and actual ratio.
4. **Weights:** list with chain, fraction, snapped node and magnitude; **Add weight at selected node(s)**, which works in Edit Mode on either result mesh, converts each node to its fraction, asks for the magnitude, and re-solves (warm start).
5. **Junctions:** auto-detected list with opt-out checkboxes and merge warnings.
6. **Solve:** *Solve* (modal, runs the solver in chunks on a timer, progress and cancel); display toggle for hanging / inverted / both.
7. **Checks:** the §5.3 summary, with problems highlighted.
8. **Export:** inverted shape as OBJ (polylines); nodes and links as CSV/JSON.
9. **Report images:** *Render report views*, preset cameras (plan, two elevations, perspective), output to a chosen folder.

The add-on is packaged as a **Blender extension** (with `blender_manifest.toml`) that bundles the `solver` package. Exact API calls are checked against Blender 5.2.3 during implementation.

---

## 7. Outputs (v1)

1. Inverted shape as a mesh in Blender.
2. Hanging shape, toggleable or ghosted, for explaining the method.
3. Export: OBJ polylines; nodes and links as CSV/JSON.
4. Report images from preset views.
5. Check summary: residual, maximum strain and taut chains, minimum clearance, inside site, warnings.

---

## 8. Repository layout

```
gaudi_chains/
├── solver/            # pure Python + NumPy, NO bpy
│   ├── model.py       #   dataclasses, JSON load/save, validation
│   ├── discretise.py  #   model → Network (§4.3)
│   ├── relax.py       #   dynamic relaxation (§5.2)
│   └── checks.py      #   §5.3
├── blender_addon/     # UI, operators, objects ⇄ model, result meshes, export, renders
├── tests/             # pytest; convex reference uses cvxpy (tests only)
├── web/               # reserved for the future browser tool (empty)
├── docs/adr/
├── GLOSSARY.md
└── DESIGN.md
```

The old single-file cloth add-on is removed from the working tree and kept in git history.

---

## 9. Implementation plan

Each step is small, ends with passing tests or a visible result, and can be reviewed on its own.

**A. Solver core (no Blender)**
1. Repository skeleton, pytest, `model.py` with dataclasses, JSON load/save and validation. *Test:* round trip, validation errors.
2. Discretise a single chain between two pillars: link count, initial nodes, loads. *Test:* counts and actual slack ratio.
3. `relax.py` for a single chain. *Test:* matches the analytic catenary; residual and strain within tolerance.
4. Convex reference test harness (cvxpy) for a single chain.
5. Point weights: station snapping, warnings for weights on a pillar node. *Test:* symmetric weight gives a symmetric shape; matches the convex reference.
6. Chains anchored on chains: topological order, cycle rejection. *Test:* rib from mid-arch to a third pillar.
7. Junctions: plan-crossing detection, snapping, node merge, opt-outs, merge warnings. *Test:* two crossing chains; three-way merge; opt-out. Convex reference on a small net.
8. Stored tension and taut detection. *Test:* slack ratio 1.0; over-constrained junction.
9. Inversion and checks (clearance, inside site).
10. Chunked `step()` API and warm start remapped by fraction. *Test:* re-solve after adding a weight converges in far fewer iterations.

**B. Blender front end**

11. Extension skeleton for Blender 5.2.3, scene settings, pillars as Empties, scene → model dict, *Save/Load model*.
12. Chain operators (*Connect*, *Connect to chain*), chain preview curves, chain list UI.
13. Modal *Solve* operator: progress and cancel; result meshes with `chain_id`/`node_index` attributes; hanging/inverted toggle; taut chains coloured.
14. Weights: list UI and weight Empties; **Add weight at selected node(s)** with auto re-solve.
15. Junction panel with opt-outs and warnings.
16. Check summary panel.
17. Exports: OBJ, CSV/JSON.
18. *Render report views* operator.
19. Remove the old cloth add-on from the tree; write a short README.

**C. Later (not part of v1)**
- Fit-rise helper: set one chain's slack ratio to hit a target rise.
- Live re-solve while dragging pillars.
- Chain-net generator (dense nets approximating a surface).
- DXF export.
- Browser tool in `web/`, sharing the model file.

---

## 10. Defaults set without discussion (please confirm or change)

These came up while writing the doc and weren't asked explicitly:
1. **Cyclic anchoring is rejected** with an error, rather than solved.
2. **Chains sharing a pillar are not junctions.** They already meet at the pillar.
3. **Clearance check definition:** lowest roof node outside a 1.0 m plan radius around any pillar, against a 2.5 m minimum. Both values are adjustable.
4. **Tolerances:** strain 1e-4, residual 1e-6 link weights, link length 0.25 m.
5. **Junction start position** is the average of the merged nodes' initial positions. This only affects the starting guess, not the result.
