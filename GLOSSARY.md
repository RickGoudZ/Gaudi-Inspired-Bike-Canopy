# Gaudí Roof Form-Finding

Hanging-chain (funicular) form-finding for a Gaudí-inspired roof: tension-only links hang under gravity, and the settled shape is inverted to give arches in pure compression.

## Language

### Structure

**Pillar**:
A fixed support point at any (x, y, z). It is not a column; columns emerge from the hanging shape.
_Avoid_: column, post, pin

**Anchor**:
Either end of a chain. An anchor is a pillar or a station on another chain.
_Avoid_: endpoint, attachment

**Chain**:
An ordered run of a whole number of links between two anchors.
_Avoid_: rope, cable, arch (an arch is a chain's inverted shape)

**Node**:
A point where links meet, and the only place a chain can carry weight or connect to another chain.
_Avoid_: joint, vertex, particle, bead

**Link**:
A weightless, inextensible, tension-only connection between two nodes, with the model-wide link length. It can go slack (carrying nothing) but never lengthen.
_Avoid_: string, spring, chain segment, edge

**Link length**:
The length shared by every link in the model, unless graded links are on; a chain with a height target stretches its links slightly to fit (ADR 0009).
_Avoid_: density, resolution, segment length

**Junction**:
A node shared by two or more chains, created automatically where their anchor-to-anchor lines cross in plan, unless opted out for that crossing.
_Avoid_: intersection, crossing node, knot

### Loads and controls

**Self-weight**:
The weight of one link, lumped equally to its two nodes. Only its ratio to the point weights matters for the shape.
_Avoid_: mass, gravity strength

**Station**:
A position on a chain given as a fraction of its length (0 = start anchor, 1 = end anchor), always snapped to the nearest node.
_Avoid_: node number, offset, parameter t

**Point weight**:
An extra concentrated weight hung at a station, measured in link weights (20 = as heavy as 20 links).
_Avoid_: load, mass, weight object, kg, N

**Slack ratio**:
A chain's length divided by the straight distance between its anchors. Solve derives it from the peak height.
_Avoid_: sag, droop, tension setting

**Graded links**:
Link lengths that change along a chain between a min and a max, set by spread and by whether the ends are short or long.
_Avoid_: variable density, tapered links

**Rise**:
The height of a node-to-node chain, measured square to the chord between its two nodes, in the vertical plane through the chord.
_Avoid_: sag, perpendicular height, offset

**Peak height**:
The world Z of a chain's arch top. It is the design input; Solve sets the chain's slack ratio to reach it.
_Avoid_: rise, sag, arch height

**Flat chain**:
A chain between two pillars held in the vertical plane through them, so module edges stay planar; loads still shape its arch within that plane.
_Avoid_: straight chain, locked chain, edge beam

**Chain group**:
Chains that share one peak height, so repeated sides of a module stay identical.
_Avoid_: set, family, module

**Taut chain**:
A chain with no usable slack: it would have to stretch to reach its anchors, or its slack is about the size of the accepted stretch, shown by tension over the limit (ADR 0004). It is flagged, never silently lengthened.
_Avoid_: overstretched, failed chain

### Modular canopy

**Module**:
One square 5 × 5 m roof unit with two feet and two couplers on opposite corners, numbered 1 to 4 around the plan (1 and 3 feet, 2 and 4 couplers). It is complete on its own, with its own edge arches.
_Avoid_: canopy (for one unit), tile, cell, bay

**Foot**:
A low corner of a module (1 or 3): a pillar at ground level from which the roof springs, with no column drawn.
_Avoid_: base, low pillar, footing

**Coupler**:
The fitting on a high corner of a module (2 or 4), all at one fixed height, joining it to up to three mates. It is not a support: its weight goes through the modules to their feet (ADR 0013).
_Avoid_: high pillar, connector, node (a node is a chain point)

**Mate**:
Another module joined to a module at one of its couplers.
_Avoid_: neighbour, partner

**Configuration**:
A set of modules joined at their couplers, side by side on the square grid or at other angles in plan.
_Avoid_: canopy chain, assembly, cluster

**End prop**:
A separately sold support placed under a coupler that has no mate, so the module or configuration can stand.
_Avoid_: pillar (a pillar is a support point in the model), post, leg, end column

**Ghost foot**:
A mirrored foot beyond a coupler, used only while form-finding one module as a grid unit (ADR 0013); it and its chain half are dropped from the result.
_Avoid_: dummy pillar, virtual support

**Bike zone**:
The quarter ring 0.5 to 2.3 m around a foot, inside the module, where bikes park with their front wheel toward the foot; the roof must clear 1.2 m there.
_Avoid_: parking area, low zone

**Walking zone**:
The rest of a module's floor, where the roof must clear 2.1 m.
_Avoid_: clearance area, aisle

### Shapes

**Hanging shape**:
The equilibrium geometry of the links under gravity, with every link in tension.
_Avoid_: settled cloth, simulation result, frame

**Inverted shape**:
The hanging shape mirrored vertically. It is the roof form, with every member in compression.
_Avoid_: dome, vault envelope, lift shape

**Model file**:
The versioned JSON file holding every input of a design. It is the shared contract between Blender and future tools.
_Avoid_: scene, save file, project

**Equilibrium residual**:
The largest out-of-balance force at any free node, as a fraction of the largest link tension in its connected group. A shape counts as found only when this is below tolerance.
_Avoid_: settle frame, convergence frame

**Infill**:
Roof cladding generated later on a solved inverted shape: panels, shapes, hole patterns. Never part of form-finding.
_Avoid_: tarp, skin, membrane

**Draft link length**:
A coarser link length used only while dragging, for speed; the exact shape is solved on release.
_Avoid_: preview resolution

**Tarp**:
The fabric surface of the old cloth-based model. Dropped; it must not reappear in the new design.
