# Square, self-contained modules joined only at couplers

The canopy is now built from identical **modules**: 5 × 5 m squares with **feet** on two opposite corners and **couplers** on the other two, every coupler at one fixed height (about 4 m). Each module keeps its own four edge arches and joins others only at its couplers, up to three **mates** per coupler. Side by side on the square grid the heights alternate like a checkerboard, so neighbours agree on every shared corner and their edges meet back to back. Off the grid, modules may join at other angles in plan.

**Status:** accepted

## Considered Options
- **Modules sharing whole edges and feet on a grid.** Rejected: ties every layout to the grid, and a module is no longer a complete unit.
- **Joints only at couplers, grid not intended.** Rejected: the grid is the main layout and costs nothing extra once edges are identical and planar.
- **Rectangular modules.** Rejected: a square still fits its neighbours when turned 90°.

## Consequences
- Every edge arch must be identical and planar (flat chains, ADR 0011, in one chain group), so edges line up back to back.
- Uneven ground is taken up at the feet, never by changing a coupler height.
- The 5 m size and the coupler height are measured at chain centrelines; panel thickness is added outward later.
