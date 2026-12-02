# Chains are set by peak height, grouped for modules; infill is removed

The team designs a modular canopy and reads arch heights against the ground in SolidWorks, so a chain is now set by its **peak height** (world Z of its arch top) instead of its slack ratio. Solve keeps the solver unchanged and re-solves warm, nudging each chain's slack ratio with the shallow-arch rule (slack - 1 ~ rise^2) until every peak is within half a link. **Chain groups** share one peak height so repeated sides stay identical. Mesh infill (ADR 0006) is removed: output is pillars, chains and links only.

**Status:** accepted

## Considered Options
- **Peak height as a solver constraint.** Rejected: a target on a free node breaks the pure hanging-chain equilibrium; adjusting slack keeps every shape a true funicular.
- **Model file version 2.** Rejected for now: `peak_height` and `group` are optional chain fields in version 1, so older files load as before (slack-driven chains). The browser builder ignores them and drops them if it re-saves a file.

## Consequences
- A peak is met only to about half a link, because chains have a whole number of links; misses are listed in Checks. (Superseded by ADR 0009: targets are now met within 2 mm.)
- A peak below a chain's own anchors cannot be reached and is reported, never forced.
- Weight hung from a chain makes the host sag, so its arch top rises; the peak loop re-balances grouped and targeted hosts together.
