# Infill is a best-fit surface over the whole net, kept out of the model file

DESIGN §1 left roof surfaces out of v1. We now add infill in Blender: one smooth tiled mesh over the net's plan outline, built from the converged inverted shape. Its heights are a best fit to the chain nodes, so tiles neither follow chain edges nor pass exactly through them. Infill settings live in the .blend only.

**Status:** superseded by ADR 0007 (infill removed)

## Considered Options
- **Ruled bands between consecutive arches.** Rejected: ribs and diagonals inside the net would be ignored.
- **Tiles constrained to chain edges, heights through every node.** Rejected: the mesh ripples where chains are close, and the team wants a smooth mesh, with chains only as a guide.
- **A form-found surface (membrane or shell).** Rejected: infill is cladding and never part of form-finding.

## Consequences
- The panel reports the largest gap between the tiles and the chains, because the fit is not exact.
- The browser builder does not know about infill, and the model file stays at version 1.
