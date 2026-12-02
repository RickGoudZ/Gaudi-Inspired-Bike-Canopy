# Graded link lengths, and node-to-node chains set by rise

ADR 0003 kept one link length for the whole model. The canopy team now wants link length to vary along each chain, so settings may hold an optional `grading` {min, max, spread, short_ends}. Link lengths change smoothly (smoothstep) from one value at the ends to the other at the middle, and *spread* is how far from each end that change reaches, as a share of half the chain. Without `grading`, links are equal at `link_length` exactly as before, so existing models and pillar chains are unchanged. A chain hung between two nodes (both ends on other chains) is set by its **rise**: its height square to the chord between those nodes, in the vertical plane through the chord, pointing up. Its ends are stations on the host chains, so it follows them on every solve, and Solve re-tunes its slack to keep the rise.

**Status:** accepted; amends ADR 0003

## Consequences
- Self-weight is per length: each link weighs its length / link_length link weights, as one real chain with uniform mass.
- Stations are still fractions of a chain's link count, not of its length; with graded links a station off the middle sits slightly off its length fraction.
- A chain is still a whole number of links, so its total length and its rise or peak are met to about half a link. Spans too short for the links show the miss in Checks.
- The browser builder ignores `grading` and `rise`, and drops them if it re-saves a file.
