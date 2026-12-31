# Flat chains: an edge chain held in the vertical plane through its pillars

The canopy is modular: modules join along their outer chains, so those chains must be planar arches that line up with the neighbouring module. A chain between two pillars can be marked **flat** (`"flat": true`). The solver then moves its nodes only within the vertical plane through its pillars: point weights and connected chains still shape its arch inside that plane, but anything pulling sideways is taken by the plane, as if the edge were braced by the next module. A node on two flat chains moves along the vertical line where their planes meet.

**Status:** accepted

## Considered Options
- **A straight chain in plan by extra tension or stiffness.** Rejected: it would still bow under a sideways pull and changes the funicular shape along the chain.
- **Flat chains anchored on other chains.** Rejected: their ends move with the host, so there is no fixed plane.

## Consequences
- The sideways force on a flat chain is a reaction the module edge (or the next module) must carry; it is not shown yet.
- The browser builder ignores `flat` and drops it if it re-saves a file.
