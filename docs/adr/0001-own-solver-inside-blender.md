# Own Python solver inside Blender, Blender as front end only

The model exists to find form, not to report forces, but the form must come from true physics: a static equilibrium of tension-only links under gravity. We write our own NumPy solver and run it inside Blender. Blender is used only to place pillars, define chains and show results.

**Status:** accepted

## Considered Options
- **Blender cloth or rigid-body chains.** Rejected. Cloth resists compression and bending, and its load depends on mesh density. Rigid chains jitter and never fully settle. Neither gives an equilibrium check.
- **Geometry Nodes simulation zone.** Rejected. It can be correct, but node graphs are hard to debug, review and version-control.
- **Standalone Python, no Blender.** Rejected for now because it loses interactive pillar placement. It stays possible as a fallback (see Consequences).

## Consequences
- The solver module must not import `bpy`. It takes plain data in and returns plain data, so it can be tested and run from a terminal.
- "Done" means the equilibrium residual is below a tolerance, not a frame count.
- Nearly all of the old cloth add-on is discarded. Only the Empty-based pillar placement and the add-on/UI boilerplate are reused.
