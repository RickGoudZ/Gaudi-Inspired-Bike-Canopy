# Real-chain discretisation: every link in the model has the same length

All links across all chains share one global link length, as in a real steel chain. A chain is therefore a whole number of links. Point weights, anchors on other chains and junctions can only sit on a node between links, so requested positions snap to the nearest node (by at most half a link).

**Status:** accepted; amended by ADR 0008 (optional graded link lengths) and ADR 0009 (height-targeted chains fit their links)

## Considered Options
- **Smooth rope: nearly equal links, with exact positions.** Each stretch between special positions is split as evenly as possible, so link lengths vary by a few percent. Rejected: the team wants the model to behave like a physical hanging-chain model.

## Consequences
- Chain lengths are rounded to whole links, so the achieved slack ratio differs slightly from the requested one.
- Changing the global link length re-snaps every position. Smaller links mean smaller snapping errors.
- There is no per-chain density override; it would break the equal-length rule.
- Self-weight is identical at every node.
