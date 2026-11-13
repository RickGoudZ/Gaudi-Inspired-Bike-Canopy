# Dynamic relaxation in Blender, convex optimisation as test reference

Links must not stretch. The in-Blender solver is dynamic relaxation with kinetic damping and very stiff tension-only links, needing only NumPy, which ships with Blender. A shape counts as found when the equilibrium residual is below tolerance and every link's strain is at most 1e-4. An exact convex formulation (minimise potential energy subject to each link's length staying at most L) runs only in the standalone test suite, as an independent check.

**Status:** accepted

## Considered Options
- **Convex optimisation (SOCP) as the main solver.** Exact and unique, but it needs `cvxpy`/`clarabel` installed into Blender's Python for every teammate.
- **Constraint projection (position-based).** NumPy-only and exact once converged, but it converges slowly on long chains and is easy to stop too early.

## Consequences
- A chain that can't reach its anchors without stretching is reported as taut, not silently lengthened.
- Tests may depend on `cvxpy`; the add-on must not.

## Amendment, 2026-11-09: stored tension and momentum replace very stiff links

Measured during implementation, with a 40 m span at 0.25 m links (184 links): very stiff links with energy-peak resets needed 235 000 iterations, more than the default budget of 200 000, and a 460-link chain had not converged after 60 s. Very stiff links make the shape's slow modes tiny next to the axial modes, and each energy peak reset also stopped the slow motion.

The method is still NumPy-only dynamic relaxation with tension-only links and kinetic damping, with no coefficient to tune, but with two changes:
- **Stored tension (augmented Lagrangian).** Link tension is `T = max(0, stored + k * (length - L))`, with a soft `k` (0.03 strain under the carried load). When the shape has settled, `stored = T` and the links relax again. Strain reaches tolerance without very stiff links, so no stiffness ramp or ceiling is needed.
- **Momentum between restarts.** `V` carries over with factor `t / (t + 3)` and restarts when `R . V < 0`, which is the kinetic energy peak.

Results: the same chain takes about 8 000 iterations (0.5 s), and a full 14 x 40 m roof of 1 700 links takes about 25 000 iterations (7 s). Positions match the convex reference to within 1 cm.

Consequences of the amendment:
- Stored tension can also hold a link too short, so strain now counts length error in both directions for loaded links.
- **Residual tolerance is relative:** max |R| as a fraction of the largest tension in the node's connected group. An absolute 1e-6 link weights sits below rounding noise on large models.
- **Taut is decided by slack and tension, not strain:** a chain is taut when its length is within 4 x the strain tolerance of the distance between its solved anchors, or when its tension exceeds the value for a uniform chain with that slack (about 10 x the carried load at the default tolerance). Strain alone misses a chain of exactly whole links, which passes once it sags within tolerance. The tension rule catches a chain over-constrained through a junction; the slack rule catches a straight chain in a heavy net, where the net's load dilutes the tension limit.
