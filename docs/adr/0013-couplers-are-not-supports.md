# Couplers are not supports; one module is form-found as a grid unit

A coupler has nothing beneath it, so its weight has to go through the modules to their feet. A single module cannot stand on its own; a coupler without a mate needs an **end prop**, a separately sold product. Configurations, and a configurator to lay them out, come later. For now only the module itself is designed, so it must be form-found without its mates. Two stand-ins were tried side by side and **B was chosen** on looks (2026-12-09):

- **A, raised pillars:** each coupler is modelled as a pillar at the coupler height. Edges are flat arches from foot to coupler with a free rise (0.5 m to start). Simple, but it assumes a support the real module does not have, and edges may not continue smoothly into a mate's edges.
- **B, grid unit:** the module is solved as it would sit inside a large grid. Each edge is half of a flat foot-to-foot grid-line arch, continued past the coupler to a mirrored **ghost foot**; the two grid lines cross at the coupler, which can then only move vertically, with its arch top at the coupler height. The ghost halves are dropped from the result. Edges arrive level at the coupler, so a mate's edges continue them.

**Status:** accepted (option B)

## Considered Options
- **Option A, raised pillars.** Rejected: a dome with sharp corners at the couplers, whose edges would kink into a mate's edges instead of continuing them.
- **Form-find only whole configurations.** Deferred: needs the configurator; the module must be designed first.
- **Unmated couplers cantilevered by a stiff shell.** Rejected: outside pure compression, and the tool cannot check it.

## Consequences
- The forces at the couplers stand for what mates or end props will supply; they are not shown yet.
- Option B needs flat chains (ADR 0011); the extension installed in Blender must be rebuilt from this branch to re-solve it.
