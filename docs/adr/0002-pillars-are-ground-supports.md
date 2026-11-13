# Pillars are fixed support points; columns emerge from the form-finding

A pillar is only a fixed support point, at any (x, y, z): normally at ground level, but possibly raised (uneven ground, the top of an existing wall). This follows Gaudí's Colònia Güell hanging model. Columns are not modelled as given vertical members: they are parts of the hanging chains and may lean wherever the load path requires. Walking clearance is checked on the result, not imposed as a height.

**Status:** accepted

## Considered Options
- **Given vertical columns of height H, with only the arches form-found.** Rejected. Wherever the arches meeting at a column top don't balance horizontally, the column carries bending, so the structure is no longer pure compression. This is what the old `clearance_height` parameter was imitating.

## Consequences
- Columns may lean. This is intended, not a bug.
- `clearance_height`, `roof_height` and `taper_spread` from the old add-on have no counterpart. Clearance becomes a check on the inverted shape.
- Inversion must keep raised pillars where they are: the inverted shape has every pillar at its own (x, y, z).
