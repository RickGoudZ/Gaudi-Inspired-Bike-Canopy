# Gaudí builder (browser)

The browser builder is the main modelling tool. You place pillars, hang chains between them and watch the hanging shape settle live, then export the inverted roof form. It runs entirely in the browser: a TypeScript port of the solver runs in a Web Worker, and three.js draws a plan view and a 3D view. It reads and writes the same versioned model file as the Blender add-on (ADR 0005).

## Run it

```bash
cd web
npm install
npm run dev
```

Open the address Vite prints. Other scripts: `npm test` (Vitest; the slow roof timing test is skipped unless you run `PERF=1 npm test`), `npm run build` (type check and production build into `dist/`), `npm run preview` (serve the build).

## Gestures

| Gesture | Where | What it does |
| --- | --- | --- |
| Click | empty ground in the plan view | Adds a pillar (snapped to a 0.5 m grid while Snap is on) |
| Click | a junction | Toggles that crossing's opt-out |
| Click | a pillar, chain or weight | Selects it; clicking empty space clears the selection |
| Drag | a pillar | Moves it across the ground; the shape re-solves live |
| Shift+drag | a pillar | Raises or lowers it (height, never below 0) |
| Drag | a chain's crown handle | Changes the chain's slack ratio, arch height (never below 1.0) |
| Drag | a point weight | Slides it along its chain |
| Ctrl+drag | from a pillar to another pillar or onto a chain | Draws a new chain |
| Ctrl+drag | a chain end that hangs on another chain (or its junction) | Re-attaches that end to a pillar or chain |
| Wheel | over a chain | Nudges its slack ratio by 0.005 (never below 1.0) |
| Wheel | over a point weight | Changes its weight by 1 link weight (never below 1) |
| Wheel | elsewhere in the plan view | Zooms the plan; in the 3D view the wheel orbits and zooms the camera |
| Middle-drag | plan view | Pans the plan |
| Weight button | toolbar: press, drag, release over a chain | Drops a point weight at that station |
| Ctrl+Z / Ctrl+Shift+Z or Ctrl+Y | anywhere outside text fields | Undo / redo |
| Delete or Backspace | with a selection | Deletes the selection |
| G | anywhere outside text fields | Toggles grid snap |
| Ctrl+S / Ctrl+O | anywhere | Save / open a model file |

A refused edit (for example two pillars on one spot) shows a notice and changes nothing.

## Save, open and autosave

*Save* downloads `<name>.gaudi.json`, the model file. *Open* (or dropping a file on the page) loads one, including files written by the Blender add-on. The model is also autosaved to the browser's local storage after every edit and restored on the next visit; this is best effort and is cleared if you clear site data, so save files you care about.

The byte-identical round trip holds for files whose non-int fields are floats, as the Python tools write them.

## Exports

The Export menu gives OBJ (chain polylines), STL, and CSV for nodes and links. All are in metres with Z up, and describe the inverted shape (the roof form). Export is enabled once the solve has finished.

## Draft drag

Drags use a 0.5 m draft link length for the live preview, so the shape follows the pointer quickly. The exact shape is solved on release.

## Fixtures and the Python reference

**Python is the physics reference.** The solver in `solver/` defines what the right answer is; the TypeScript solver is a port that must match it. Parity is tested against JSON fixtures in `web/tests/fixtures/`, written by the Python solver. If you change the Python solver or the example roof, regenerate them from the repository root:

```bash
python tests/write_fixtures.py
```

then run `python -m pytest tests/test_fixtures.py` and `npm test`. Never edit a fixture by hand, and never fix a parity failure by changing the expected values; fix the port.

## Deployment

`.github/workflows/web.yml` tests and builds on every push and pull request, and deploys `web/dist` to GitHub Pages on pushes to `main`. The production build uses the base path `/Gaudi-Inspired-Bike-Canopy/`; `npm run dev` serves at `/`.

## Deploying

One-time GitHub setting: Settings → Pages → Source = GitHub Actions. After that, every push to `main` builds and deploys the site (`.github/workflows/web.yml`).

## Perf test

The slow roof timing test is skipped unless `PERF` or `CI` is set. In PowerShell: `$env:PERF=1; npm test`. In bash: `PERF=1 npm test`.
