# Anchors less than one link apart on the same host share a node

A station is a fraction of the host chain's link count. Two chains hooked to one node at different times (for example, picked in Edit Mode before and after a solve that re-counted the host) carry slightly different fractions, and as the host's count changes they snap onto neighbouring nodes: a small offset with one host link between them, which looks like a mini chain. Discretise now gives an anchor the station of an earlier anchor on the same host when the two are less than 0.9 of a link apart (model order decides which station is kept). Anchors picked on neighbouring nodes at the same count are exactly one link apart and stay separate.

**Status:** accepted

## Consequences
- Existing files with such near-duplicate stations are fixed on load without editing them.
- Two anchors deliberately placed less than one link apart cannot be kept apart; use a smaller link length if that is ever needed.
