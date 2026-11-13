# Browser Builder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A browser tool in `web/` to build the Gaudí chain model by drag and drop, with a live TypeScript port of the Python solver, save/load of the model file, and OBJ/STL/CSV exports.

**Architecture:** A DOM-free TypeScript solver (port of `solver/`) runs in a Web Worker behind a `SolveSession` that handles live updates, frozen-discretisation drags and a final cold solve. An editor store owns the model, undo stack and autosave; a three.js view renders plan/3D/split and turns pointer gestures into editor commands. Parity with Python is enforced by fixtures that Python writes and Vitest checks.

**Tech Stack:** TypeScript 5, Vite 5, three.js r16x, Vitest 2, Node 20 LTS. Python 3 + NumPy (existing) for fixtures.

**Spec:** [`docs/superpowers/specs/2026-11-13-browser-builder-design.md`](../specs/2026-11-13-browser-builder-design.md). Physics: [`DESIGN.md`](../../../DESIGN.md) §4–5, ADR 0004 amendment.

**Execution:** Opus orchestrator (expert effort) dispatches one Sonnet agent per task, reviews each before merge. Tasks in the same **track** run one after another; different tracks may run in parallel once their dependencies are merged.

```
T0 (you) ─ T1 fixtures ─┐
           T2 scaffold+model ─┬─ T3 discretise ─ T4 relax+checks ─ T5 session+worker ─┐
                              ├─ T6 editor store ──────────────────────────────────────┼─ T8 view ─ T9 gestures ─ T10 panels ─ T11 perf ─ T12 deploy
                              └─ T7 exports ───────────────────────────────────────────┘
```
T3 needs T1 and T2. T8 needs T5, T6, T7.

## Global Constraints

- Model file: `"format": "gaudi-chains"`, `"version": 1`; same fields and validation messages as `solver/model.py`. No new fields without a version bump.
- Solver constants copied verbatim: `CHECK_EVERY = 50`, `SOFT_STRAIN = 0.03`, `FIRST_INNER_RESIDUAL = 1e-2`, `tensionLimit(s) = 1 / (8 * sqrt(3 * 4 * s / 8))`, `snap(at, n) = floor(at * n + 0.5)`.
- Defaults: `link_length 0.25`, `strain_tolerance 1e-4`, `residual_tolerance 1e-6`, `max_iterations 200000`, site `14.0 × 40.0`, clearance `min_height 2.5`, `pillar_exclusion_radius 1.0`.
- Editor defaults: new pillar z = 0, new chain slack 1.10, grid snap 0.5 m on, split view, STL tube radius 0.05 m.
- Parity: TS positions within 0.01 m of Python on every fixture; same taut list, same `converged`, same warnings.
- Solver code (`web/src/solver/`) imports nothing from the DOM, three.js or the editor.
- Float64Array everywhere in the solver.
- JSON save: float fields always written with a decimal point (`14.0`); a Python-saved file loads and saves back byte-identical.
- Exports in metres, Z up.
- Python is the physics reference: no physics change in TS without the same change in Python and regenerated fixtures.
- UI never blocks: the solver runs only in the worker.

## Review Focus

1. **Opening a bad file** (not JSON, wrong format, version 2, unknown reference): clear message, the current model stays. → T6 `open rejects bad file and keeps model`.
2. **Dragging a pillar onto another chain anchor / onto itself so a chain's anchors coincide**: the move is refused at release (pillar snaps back to last valid spot), no NaN in the solver. → T6 `release that makes anchors coincide is rejected`; T5 `zero-length span does not produce NaN`.
3. **Deleting a chain that other chains are anchored on or that carries weights**: the anchored chains, weights and opt-outs go too, in one undo step. → T6 `delete chain cascades to anchored chains and weights`.
4. **Autosave storage missing or corrupt** (private window, edited by hand): start with an empty model, no crash. → T6 `corrupt autosave starts empty`.
5. **Empty or one-pillar model**: no worker error, status `idle`, exports produce valid empty files. → T5 `empty model is idle`; T7 `exports of empty shape are valid`.

---

### Task 0: Install Node.js (done by the user, not an agent)

- [ ] Install Node.js 20 LTS from nodejs.org (Windows installer).
- [ ] Check: `node --version` prints `v20.x`, `npm --version` prints `10.x`.

---

### Task 1: Python parity fixtures

**Files:**
- Create: `tests/write_fixtures.py`
- Create: `tests/test_fixtures.py`
- Create (generated, committed): `web/tests/fixtures/*.json`

**Interfaces:**
- Produces: one JSON file per case, shape:
  ```jsonc
  { "name": "single",
    "model": { /* model file */ },
    "model_text": "...",   // solver.dumps(model), exact Python output, for the byte-identical round trip
    "network": { "n_nodes": 21, "links": [[0,1],...], "chain_nodes": {"C1": [0,...]},
                 "fixed": [true,...], "load": [...], "X0": [[x,y,z],...], "warnings": ["..."] },
    "result": { "X": [[x,y,z],...],  // hanging frame
                "converged": true, "taut": [], "checks": { /* run_checks output */ } } }
  ```

- [ ] **Step 1: Write the failing test** `tests/test_fixtures.py::test_fixtures_are_current`: runs `write_fixtures.build_all()` and asserts each case's JSON equals the committed file in `web/tests/fixtures/` (so a physics change without regenerated fixtures fails CI).
- [ ] **Step 2: Run** `python -m pytest tests/test_fixtures.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement** `build_all() -> dict[str, dict]` and a `__main__` that writes `web/tests/fixtures/<name>.json` with `json.dumps(indent=1)`. Cases, reusing `conftest` helpers and `example_roof`:
  - `single` (P1 (0,0,0) – P2 (5,0,0), slack 1.15)
  - `weighted` (single + weight 20 at 0.25)
  - `anchored_rib` (as `test_chain_anchored_on_chain`)
  - `crossing` (as the `crossing` fixture, junction merged)
  - `crossing_optout` (same, opted out)
  - `three_way` (as `test_three_way_crossing_merges_and_warns`)
  - `taut` (slack 1.0; `converged` is `false`)
  - `raised_pillar` (one pillar at z = 1.5)
  - `roof` (`example_roof(8)`)
- [ ] **Step 4: Run** `python tests/write_fixtures.py` then `python -m pytest tests -v` → all PASS.
- [ ] **Step 5: Commit** `test: python parity fixtures for the browser solver`.

---

### Task 2: Web scaffold and model file

**Files:**
- Create: `web/package.json`, `web/tsconfig.json`, `web/vite.config.ts`, `web/index.html`, `web/src/main.ts` (placeholder "Gaudí Builder")
- Create: `web/src/solver/model.ts`
- Create: `web/src/solver/types.ts`
- Test: `web/tests/model.test.ts`
- Modify: `.gitignore` (add `web/node_modules`, `web/dist`)

**Interfaces:**
- Produces (`types.ts`):
  ```ts
  type Anchor = { pillar: string } | { chain: string; at: number };
  interface Pillar { id: string; x: number; y: number; z: number }
  interface Chain { id: string; start: Anchor; end: Anchor; slack_ratio: number }
  interface PointWeight { id: string; chain: string; at: number; magnitude: number }
  interface Settings { link_length: number; strain_tolerance: number; residual_tolerance: number;
    max_iterations: number; site: { x: number; y: number };
    clearance: { min_height: number; pillar_exclusion_radius: number } }
  interface Model { format: "gaudi-chains"; version: 1; settings: Settings; pillars: Pillar[];
    chains: Chain[]; point_weights: PointWeight[]; junction_optouts: { chains: [string, string] }[] }
  interface Shape { X: Float64Array /* N*3, inverted (roof) frame */; links: Int32Array /* M*2 */;
    chainNodes: Record<string, Int32Array>; tension: Float64Array /* M */; taut: string[];
    junctions: { node: number; pairs: [string, string][] }[] }   // filled from the discretise report
  ```
- Produces (`model.ts`): `FORMAT`, `VERSION`, `class ModelError extends Error`, `newModel(): Model`, `defaultSettings(): Settings`, `validate(m: unknown): asserts m is Model`, `loads(text: string): Model`, `dumps(m: Model): string`, `chainOrder(m: Model): string[]`.

- [ ] **Step 1: Scaffold** with `npm create vite@5 web -- --template vanilla-ts`, add `three`, `@types/three`, `vitest`; script `"test": "vitest run"`. Run `cd web && npm test` → "no test files" exit OK.
- [ ] **Step 2: Write failing tests** in `model.test.ts`:
  - `round trip is byte-identical`: for every fixture, `dumps(loads(pythonDumps)) === pythonDumps`, where `pythonDumps` is the fixture `model` re-serialised by Python's `dumps` (add a `model_text` string field to each fixture in T1 if not present — orchestrator: T1 includes it).
  - `float fields keep a decimal point`: `dumps` of a pillar at x = 14 contains `"x": 14.0`.
  - one test per validation message in `solver/model.py` `validate()` (unknown pillar, unknown chain, duplicate id, slack < 1.0, `at` outside [0, 1], cyclic anchoring, coinciding anchors, wrong format, version 2), asserting `toThrow(ModelError)` with the same message text.
- [ ] **Step 3: Run** `npm test` → FAIL.
- [ ] **Step 4: Implement** `model.ts`. `dumps` must match Python `json.dumps(indent=2) + "\n"` exactly: 2-space indent, `", "`/`": "` separators as Python's indent mode produces, integers for `version`/`max_iterations`, floats for all other numbers (`Number.isInteger(v) ? v.toFixed(1) : repr`), with `repr` = shortest round-trip (`String(v)`, exponent form lower-case like Python: `1e-06` for 1e-6).
- [ ] **Step 5: Run** `npm test` → PASS.
- [ ] **Step 6: Commit** `feat(web): scaffold and model file`.

---

### Task 3: Discretise

**Files:**
- Create: `web/src/solver/discretise.ts`
- Test: `web/tests/discretise.test.ts`

**Interfaces:**
- Consumes: `Model`, `chainOrder`, `ModelError` (T2); fixtures (T1).
- Produces:
  ```ts
  interface Network { X0: Float64Array; fixed: Uint8Array; load: Float64Array; links: Int32Array;
    rest: Float64Array; nodeOwner: [string, number][][]; linkOwner: string[];
    chainNodes: Record<string, Int32Array>; report: ReportEntry[] }
  interface ReportEntry { kind: "chain" | "weight" | "anchor" | "junction" | "warning"; message: string; [k: string]: unknown }
  function snap(at: number, n: number): number
  function discretise(m: Model): Network
  function linkCount(slack: number, span: number, linkLength: number): number // max(1, round(slack*span/L)) with floor(x+.5)
  ```

- [ ] **Step 1: Failing tests**: for each fixture, `discretise(model)` equals `fixture.network` in node count, `links`, `chainNodes`, `fixed`, `load` (exact), `X0` (within 1e-9), warning messages (same order). Plus `snap(0.5, 3) === 2` and `snap(0.5, 5) === 3` (half up, not to even).
- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Port** `solver/discretise.py` line for line (`_Nodes` union-find with `blocked`/`merge`, `_plan_crossing`, steps 1–7 of DESIGN §4.3). Node numbering order must match Python so arrays compare directly.
- [ ] **Step 4: Run** `npm test` → PASS.
- [ ] **Step 5: Commit** `feat(web): discretise port with parity tests`.

---

### Task 4: Relax and checks

**Files:**
- Create: `web/src/solver/relax.ts`, `web/src/solver/checks.ts`, `web/src/solver/index.ts` (re-exports)
- Test: `web/tests/relax.test.ts`

**Interfaces:**
- Consumes: `Network`, `discretise` (T3), `Settings` (T2).
- Produces:
  ```ts
  interface Status { iterations: number; residual: number; residualLinkWeights: number; maxStrain: number;
    converged: boolean; done: boolean; outOfIterations: boolean; taut: string[] }
  class Relaxer {
    constructor(net: Network, settings: Settings, X?: Float64Array, tension?: Float64Array)
    X: Float64Array; tension: Float64Array; status: Status
    step(n: number): Status
    moveFixed(X0: Float64Array): void   // new pillar positions, same topology: copies fixed rows,
                                        // keeps stored tension, zeroes V, t = 0, status.done = false,
                                        // inner residual back to FIRST_INNER_RESIDUAL, iterations kept
  }
  function solve(net: Network, settings: Settings, X?: Float64Array, tension?: Float64Array, chunk?: number): Relaxer
  function remapPositions(net: Network, prev: Network, prevX: Float64Array): Float64Array
  function tensionLimit(strainTolerance: number): number
  function inverted(X: Float64Array): Float64Array
  function runChecks(m: Model, net: Network, r: Relaxer): Checks   // same keys as Python run_checks, camelCase
  ```

- [ ] **Step 1: Failing tests**:
  - `parity <fixture>` for each fixture: `solve(discretise(model), settings)` → every node within 0.01 m of `result.X`; `status.taut` equals `result.taut`; `status.converged === result.converged`; `runChecks` clearance within 0.01 m, `outsideSiteNodes` equal, warnings equal.
  - `tensionLimit(1e-4)` ≈ 10.2 (same value as Python `tension_limit(1e-4)`, to 1e-9).
  - `moveFixed then step converges to the same shape as a cold solve` on `single` with P2 moved to (5.5, 0, 0) and link count unchanged: within 0.01 m.
  - `warm start after adding a weight takes fewer than half the iterations of a cold solve` (mirrors `test_warm_start_after_adding_a_weight_is_much_faster`).
  - `roof solves in under 10 s in Node` (generous CI bound; log the time).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Port** `relax.py` and `checks.py`. Replace `np.add.at` with plain loops over links. `_components` union-find as in Python. Keep the iteration order of every reduction so results match.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(web): relax and checks port with parity tests`.

---

### Task 5: Solve session and worker

**Files:**
- Create: `web/src/solver/session.ts` (pure, testable in Node)
- Create: `web/src/worker.ts` (thin wrapper: `onmessage` → session, timer loop)
- Create: `web/src/solverClient.ts` (main-thread side: posts messages, exposes callbacks)
- Test: `web/tests/session.test.ts`

**Interfaces:**
- Consumes: `discretise`, `Relaxer`, `remapPositions`, `runChecks` (T3, T4).
- Produces:
  ```ts
  type SessionState = "idle" | "settling" | "verifying" | "converged" | "taut" | "not_converged" | "invalid"
  interface Frame { state: SessionState; shape: Shape | null; status: Status | null; checks: Checks | null; error?: string }
  class SolveSession {
    setModel(m: Model): void        // full re-discretise, warm start via remapPositions
    beginDrag(): void               // freeze network
    dragPillars(pos: Record<string, {x:number;y:number;z:number}>): void  // moveFixed on frozen net
    endDrag(m: Model): void         // = setModel(m) (editor has already recomputed slack)
    tick(budgetMs: number): Frame   // run iterations until budget used; when live solve is done,
                                    // start a cold solve of the current model ("verifying");
                                    // only its result is reported "converged"/"taut"/"not_converged"
  }
  // worker messages
  type ToWorker = { type: "model"; model: Model } | { type: "beginDrag" } |
                  { type: "drag"; pillars: Record<string, {x:number;y:number;z:number}> } | { type: "endDrag"; model: Model }
  type FromWorker = { type: "frame"; frame: Frame }   // posted at most every 16 ms, and once on each state change
  ```
  Shape positions in `Frame` are in the roof (inverted) frame. Latest message wins: the worker drains its queue and applies only the last `drag`.

- [ ] **Step 1: Failing tests** (drive `SolveSession` directly, loop `tick(50)` until state stops being `settling`/`verifying`):
  - `empty model is idle`: `setModel(newModel())` → state `idle`, shape null.
  - `single settles to converged and matches fixture` within 0.01 m.
  - `taut fixture ends taut`.
  - `drag keeps link count`: begin drag on `single`, move P2 to (6,0,0), `shape.chainNodes.C1.length` unchanged; state reaches `taut` or `converged`, never NaN in `X`.
  - `zero-length span does not produce NaN`: drag P2 onto P1 → all X finite, state `taut`.
  - `final result is cold`: after drag + settle, positions equal a fresh `solve` of the same model within 1e-6.
  - `invalid model reports invalid` with the `ModelError` message, previous shape kept.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** session, worker (`setInterval(…, 0)`-style loop calling `tick(12)`, posting frames), client.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(web): live solve session and worker`.

---

### Task 6: Editor store, undo, save/load, autosave

**Files:**
- Create: `web/src/editor/store.ts`, `web/src/editor/commands.ts`, `web/src/editor/ids.ts`, `web/src/editor/persist.ts`
- Test: `web/tests/editor.test.ts`

**Interfaces:**
- Consumes: `Model`, `validate`, `loads`, `dumps`, `newModel`, `linkCount` (T2, T3).
- Produces:
  ```ts
  class Store {
    model: Model; selection: string[]; error: string | null
    subscribe(fn: (m: Model) => void): () => void
    apply(cmd: Command): boolean     // validates the result; refuses (returns false, sets error) if invalid
    beginGesture(): void; endGesture(): void   // everything between = one undo step
    undo(): void; redo(): void
    open(text: string): boolean      // loads(); on error keeps model, sets error
    save(): string                   // dumps(model)
    newModel(): void
  }
  type Command =
    | { type: "addPillar"; x: number; y: number; z?: number }            // id P1, P2… first free
    | { type: "movePillar"; id: string; x: number; y: number; z: number }
    | { type: "addChain"; start: Anchor; end: Anchor; slack?: number }    // id C1…; slack default 1.10
    | { type: "setAnchor"; chain: string; end: "start" | "end"; anchor: Anchor }
    | { type: "setSlack"; chain: string; slack: number }
    | { type: "addWeight"; chain: string; at: number; magnitude?: number } // id W1…; magnitude default 10
    | { type: "moveWeight"; id: string; at: number } | { type: "setWeight"; id: string; magnitude: number }
    | { type: "toggleOptout"; pairs: [string, string][] }   // all pairs of one junction
    | { type: "delete"; ids: string[] }                      // cascades
    | { type: "setSettings"; settings: Partial<Settings> }
  function keepLengthOnRelease(before: Model, after: Model): Model
    // for every chain whose anchor span changed: slack = n * L / newSpan, n from `before`
    // (link count via linkCount); span 0 → refuse (caller treats as invalid)
  // persist.ts
  function autosave(m: Model): void          // localStorage key "gaudi-builder.model", try/catch
  function restore(): Model                  // invalid / missing / throwing storage → newModel()
  ```
  Spans for anchored chains use the host's straight anchor line, exactly as `discretise` step 2.

- [ ] **Step 1: Failing tests**:
  - `addPillar ids are P1, P2 and reuse no deleted id while undo can restore it`.
  - `one gesture is one undo step`: beginGesture, 10× movePillar, endGesture, undo → original position.
  - `keepLengthOnRelease keeps link count`: single, P2 x 5 → 6, then `linkCount(newSlack, 6, 0.25)` equals the old count.
  - `release that makes anchors coincide is rejected` (Review Focus 2): apply returns false, model unchanged, `error` set.
  - `delete chain cascades to anchored chains and weights` (Review Focus 3), and one undo restores all.
  - `delete pillar deletes its chains`, undo restores.
  - `open rejects bad file and keeps model` (Review Focus 1): non-JSON, `"format": "x"`, `"version": 2`.
  - `corrupt autosave starts empty` (Review Focus 4): stub storage with `"{"` and with a throwing getter.
  - `save then open round trips`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Undo stack holds whole `Model` snapshots (structuredClone), cap 200.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(web): editor store, undo, save/load, autosave`.

---

### Task 7: Exports

**Files:**
- Create: `web/src/export/obj.ts`, `web/src/export/stl.ts`, `web/src/export/csv.ts`
- Test: `web/tests/export.test.ts`

**Interfaces:**
- Consumes: `Shape` (T2).
- Produces: `toObj(s: Shape): string` (one `l` polyline per chain, in `chainNodes` order, `o <chainId>` groups), `toStl(s: Shape, radius = 0.05, sides = 8): ArrayBuffer` (binary STL, closed 8-sided tube per link with flat end caps), `toCsv(s: Shape): { nodes: string; links: string }` (`id,x,y,z` and `id,a,b,chain,tension`). All metres, Z up.

- [ ] **Step 1: Failing tests**: OBJ of `single` fixture has one `l` line with n+1 indices and vertex count n+1; STL triangle count = links × (2·sides + 2·(sides−2)) and header byte count = 84 + 50·triangles; every STL normal has length 1 ± 1e-6; CSV row counts; `exports of empty shape are valid` (Review Focus 5): empty OBJ is `""`-safe text, STL has 0 triangles and 84 bytes.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(web): obj, stl and csv exports`.

---

### Task 8: View (scene, cameras, rendering)

**Files:**
- Create: `web/src/view/scene.ts`, `web/src/view/cameras.ts`, `web/src/view/layers.ts`, `web/src/view/colors.ts`
- Modify: `web/src/main.ts`, `web/index.html`
- Test: `web/tests/colors.test.ts`

**Interfaces:**
- Consumes: `Store` (T6), solver client `Frame` (T5).
- Produces:
  ```ts
  class View {
    constructor(container: HTMLElement, store: Store)
    setLayout(l: "plan" | "3d" | "split"): void           // default "split"
    setShapeMode(m: "inverted" | "hanging" | "both"): void
    setForceLayer(on: boolean): void                       // default off
    showFrame(f: Frame): void
    pick(clientX: number, clientY: number): Hit | null
    groundPoint(clientX: number, clientY: number): { x: number; y: number } | null   // plan z = 0
  }
  type Hit = { kind: "pillar"; id: string } | { kind: "chain"; id: string; at: number }
           | { kind: "crown"; chain: string } | { kind: "weight"; id: string }
           | { kind: "junction"; pairs: [string, string][] }
  function forceColor(tension: number, max: number): [number, number, number]  // blue→red ramp, 0 → grey
  ```
  Plan view: orthographic from above, site rectangle dashed, grid 0.5 m. 3D: perspective with OrbitControls. Chains before the first frame: straight preview lines. Taut chains red. Status pill text from `Frame.state` plus iteration count. With the force layer on, links are coloured by `forceColor` and hovering a link shows its tension in link weights.

- [ ] **Step 1: Failing test** `forceColor` endpoints and monotonic ramp.
- [ ] **Step 2: Implement** View; wire `main.ts`: Store → solver client (`model` on every change) → `View.showFrame`.
- [ ] **Step 3: Run** `npm test` → PASS; `npm run dev`, open the page, load `roof` fixture's model via the console (`store.open(...)`), see roof settle in split view.
- [ ] **Step 4: Commit** `feat(web): three.js view`.

---

### Task 9: Gestures

**Files:**
- Create: `web/src/editor/gestures.ts`
- Test: `web/tests/gestures.test.ts`

**Interfaces:**
- Consumes: `View.pick`, `View.groundPoint` (T8), `Store` commands (T6), solver client `beginDrag/drag/endDrag` (T5), `keepLengthOnRelease` (T6).
- Produces: `class Gestures { constructor(view: View, store: Store, solver: SolverClient); handle(e: PointerEvent | WheelEvent | KeyboardEvent): void }` as a state machine with states `idle | draggingPillar | drawingChain | draggingChainEnd | draggingCrown | draggingWeight | panning`.

  Mapping (spec §6): click empty ground → addPillar (grid-snapped when snap on, key G toggles); drag pillar → movePillar in x,y (Shift: z, 1 px = 0.02 m); drag from pillar to pillar/chain → addChain; drag chain end → setAnchor; drag crown up/down → setSlack (1 px = 0.002, min 1.0); wheel over chain → slack ±0.005; drag weight from toolbar onto chain → addWeight; drag weight → moveWeight; wheel over weight → magnitude ±1 (min 1); click junction → toggleOptout; Delete → delete selection; Ctrl+Z / Ctrl+Shift+Z.

  Pillar drags call `solver.beginDrag()`, stream `solver.drag(...)` on pointermove, and on release apply `keepLengthOnRelease` inside the gesture, then `solver.endDrag(model)`. If the store refuses the release, the pillar returns to its start.

- [ ] **Step 1: Failing tests** with a fake `View` (scripted `pick`/`groundPoint`) and real `Store`: one test per mapping row above, asserting the resulting model and undo count; plus `refused release returns pillar to start`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS; manual: build two pillars and a chain by mouse in `npm run dev`, drag a pillar and see the arch follow.
- [ ] **Step 5: Commit** `feat(web): drag-and-drop gestures`.

---

### Task 10: Panels, toolbar, files

**Files:**
- Create: `web/src/ui/panel.ts`, `web/src/ui/checks.ts`, `web/src/ui/settings.ts`, `web/src/ui/toolbar.ts`, `web/src/ui/files.ts`, `web/src/style.css`
- Modify: `web/src/main.ts`

**Interfaces:**
- Consumes: `Store` (T6), `Frame`/`Checks` (T5), exports (T7), `View` setters (T8).
- Produces: plain DOM modules, each `mount(el: HTMLElement, store: Store, ...)`.

  Side panel: selected item's exact fields (typed edits → store commands). Checks panel: residual, max strain, taut list, min clearance vs 2.5 m, outside-site count, warnings; problems in red. Settings drawer: link length, tolerances, site, clearance. Toolbar: New, Open (Ctrl+O, file input, and drop on page), Save (Ctrl+S → download `<name>.gaudi.json`), Export ▾ (OBJ, STL, CSV zip-free as two files), layout toggle, shape mode toggle, force layer toggle, snap toggle, weight drag source. Store `error` shows as a dismissable banner. Autosave on every store change.

- [ ] **Step 1: Manual check list** (no unit tests for DOM; logic is already tested in T6/T7):
  - New → empty; Save downloads JSON that Python `solver.load` accepts (`python -c "import solver; solver.load('x.gaudi.json')"`).
  - Open the `roof` fixture model → settles, checks panel shows converged, clearance value.
  - Open a `version: 2` file → banner with the message, model unchanged.
  - Refresh page → same model restored.
  - Export STL → opens in Windows 3D Viewer at 14 × 40 m scale.
- [ ] **Step 2: Implement.**
- [ ] **Step 3: Run** `npm test` (all still PASS) and the manual list.
- [ ] **Step 4: Commit** `feat(web): panels, toolbar, save/open/export`.

---

### Task 11: Performance check and fallback switch

**Files:**
- Create: `web/tests/perf.test.ts`
- Modify: `web/src/solver/session.ts`

**Interfaces:**
- Produces: `SolveSession.draftLinkLength: number | null` (default `null`). When set, `beginDrag` solves a coarser copy of the model with that link length during the drag; `endDrag` returns to the real model.

- [ ] **Step 1: Test** `roof warm re-solve after small pillar move` logs ms; asserts < 3000 ms in Node (CI bound). Record the browser number by hand in the PR description.
- [ ] **Step 2: Measure** in the browser: drag a roof pillar; if settle after release > 1 s on a team laptop, set `draftLinkLength = 0.5` by default and note it in the README. Otherwise leave `null`.
- [ ] **Step 3: Commit** `perf(web): roof timing and draft link length switch`.

---

### Task 12: Deploy and docs

**Files:**
- Create: `.github/workflows/web.yml`
- Create: `web/README.md` (replace placeholder)
- Modify: `README.md` (Layout section: `web/` is the builder; Blender frozen), `GLOSSARY.md` (add **Infill**: cladding on a solved shape, never form-giving)

- [ ] **Step 1: Workflow**: on push to `main`, Node 20, `cd web && npm ci && npm test && npm run build`, and run `python -m pytest tests/test_fixtures.py`; deploy `web/dist` to GitHub Pages (`actions/deploy-pages`). Vite `base: "/Gaudi-Inspired-Bike-Canopy/"`.
- [ ] **Step 2: README**: how to run (`npm install`, `npm run dev`), gestures table, save/open, exports, how to regenerate fixtures.
- [ ] **Step 3: Verify** `npm run build` succeeds locally and `npm run preview` serves the built page.
- [ ] **Step 4: Commit** `ci(web): test, build and deploy to GitHub Pages`.

---

## Final check (orchestrator)

- `python -m pytest tests` and `cd web && npm test` both PASS.
- Manual: build a 3-arch canopy from scratch by mouse only, drag a pillar, save, refresh, open the saved file in Blender's *Load model*, export STL.
- Whole-branch review against the spec's goals and anti-goals.
