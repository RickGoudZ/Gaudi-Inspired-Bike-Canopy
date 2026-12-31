# Gaudí Chains

Hanging-chain form-finding for a Gaudí-inspired roof, in Blender 5.2. Hang chains from pillars, let them settle into pure tension, and flip the result into a pure-compression roof form. See [`DESIGN.md`](DESIGN.md), [`GLOSSARY.md`](GLOSSARY.md) and [`docs/adr/`](docs/adr/).

## Browser builder

The main modelling tool is the browser builder in [`web/`](web/README.md): place pillars, hang chains, watch the shape settle, then save the model file or export OBJ, STL and CSV. It needs no install beyond `npm install` and `npm run dev`; see [`web/README.md`](web/README.md) for gestures and details.

## Install (Blender add-on)

```bash
python build_extension.py
```

In Blender: **Edit > Preferences > Get Extensions > ⌄ > Install from Disk**, and pick `dist/gaudi_chains.zip`. The panels are in the 3D Viewport sidebar (N), under the **Gaudi** tab. Only NumPy is needed, and it ships with Blender.

## Use

1. **Pillars:** move the 3D cursor, set *Height* and click *Add pillar at cursor*: the support point sits that far above the cursor, with a column drawn up from the ground. Edit each pillar's X, Y and Z in the Pillars panel, or move the Empties freely; the columns follow.
2. **Chains:** set *Peak height* (world Z of the arch top), then select two pillars and click *Connect*. *Connect to chain* hangs a chain from a pillar or a chain to a station on another chain; *Connect selected nodes* (Edit Mode on the result mesh) hangs one between two picked nodes, set by its *Rise* (height square to the line between the nodes); it follows its host chains on every solve. Chain-to-chain ends never make pillars. *Graded links* in the Model panel varies link length between *Min* and *Max*, with *Spread* and *Short at ends*. *Group selected chains* binds chains to one shared peak height. Tick *Flat* on a pillar-to-pillar chain to keep it in the vertical plane through its pillars (a modular edge): loads still shape its arch, but nothing pulls it sideways. Solve adjusts each chain's length until its arch top or rise is within 2 mm of the target (ADR 0009); the list shows link count | slack | reached height.
3. **Solve:** click *Solve*. Press Esc to cancel; the previous result stays. Use the display buttons to switch between inverted, hanging or both.
4. **Weights:** on a result mesh in Edit Mode, select nodes and click *Add weight at selected node(s)*. It re-solves from the current shape.
5. **Checks** lists the residual, strain, taut chains (also red in the viewport), clearance, site and warnings.
6. **Export and report:** OBJ polylines, CSV or JSON, and four report images using the scene's render engine.

*Save model* and *Load model* use the versioned JSON model file, which holds inputs only. After moving pillars, *Refresh* updates the chain lines and crossings; *Solve* does this too.

## Test

```bash
pip install -r requirements-test.txt
```

```bash
python -m pytest tests
```

`tests/blender_smoke.py` (headless) and `tests/blender_ui_check.py` (opens a window) run against the installed extension in Blender; each file's docstring has its command line. Set `BLENDER_USER_RESOURCES` to an empty folder to keep them out of your own Blender profile.

## Layout

- `solver/`: pure Python and NumPy, no `bpy`. Model file, discretisation, relaxation, checks.
- `blender_addon/`: the extension's front end, used to make SolidWorks reference geometry. It reads and writes the same model file as the browser builder; peak heights and chain groups (ADR 0007) are Blender-only so far. `build_extension.py` bundles `solver/` into it.
- `tests/`: `pytest`. The convex reference uses `cvxpy`, in tests only.
- `web/`: the browser builder (Vite, TypeScript, three.js), the main modelling tool.
