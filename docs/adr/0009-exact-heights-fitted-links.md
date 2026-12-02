# Height-targeted chains fit their links exactly; rise chains start from solved nodes

Peak and rise targets were met only to half a link, because a chain changed length in whole links: nearby targets landed on the same height or swapped order, small rise changes did nothing, and the result depended on the previous solve. A chain with a peak height or rise now scales its links so its total length is exactly what Solve asks for (still a whole number of links). Solve holds each chain's link count while it tunes lengths, then re-fits the count to the final length; if a weight or anchor moving to another node makes a chain flip between two counts, it keeps the smaller, so every path ends the same way. Targets are met within 2 mm. A rise chain spans its hosts' **solved** nodes, so a chain joined after a solve starts where those nodes are now. A rise of 0 is a straight line: its self-weight goes to its two end nodes and it is never flagged taut.

**Status:** accepted; amends ADR 0003 and ADR 0007

## Consequences
- Loads already act only on the hanging shape; the roof is its mirror image (checked by a test, unchanged).
- Links of a targeted chain differ from link_length (or the graded shape) by up to about half a link spread over the chain. Chains with no target keep exact link_length links, so the browser builder's parity fixtures are unchanged.
- Between a rise of 0 and the smallest sag a taut, weighted chain can have, no rise is reachable; Checks lists such targets as missed.
- Solve may run several warm rounds, so it takes longer than one plain solve.
