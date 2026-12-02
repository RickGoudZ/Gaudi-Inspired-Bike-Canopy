"""Peak height targets (ADR 0007): adjust each chain's slack ratio until its arch top sits at the asked world Z."""
import numpy as np

from .checks import inverted

MAX_SLACK = 3.0


def rises(net, X):
    """Each chain's arch height square to its chord, in the vertical plane through the chord, pointing up."""
    roof, out = inverted(X), {}
    for cid, ids in net.chain_nodes.items():
        a, b = roof[ids[0]], roof[ids[-1]]
        c = (b - a) / max(np.linalg.norm(b - a), 1e-12)
        up = np.array([0.0, 0.0, 1.0]) - c[2] * c
        out[cid] = float(((roof[ids] - a) @ (up / max(np.linalg.norm(up), 1e-12))).max())
    return out


def peaks(net, X):
    """Highest world Z of each chain's arch (the inverted shape)."""
    roof = inverted(X)
    return {cid: float(roof[ids, 2].max()) for cid, ids in net.chain_nodes.items()}


def adjust_slack(model, net, X, tolerance):
    """Move every targeted chain's slack_ratio towards its peak_height, in place.

    Returns (changed, misses): changed is True if another solve is needed;
    misses maps chain id -> reached Z for targets that are off by more than tolerance.
    Uses the shallow-arch rule slack - 1 ~ rise^2, so a few solves converge.
    """
    roof, top, height = inverted(X), peaks(net, X), rises(net, X)
    reached = {}
    changed, misses = False, {}
    for c in model["chains"]:
        if "rise" in c:  # node-to-node: height square to the chord
            target = c["rise"]
            reached[c["id"]] = height[c["id"]]
            rise, want = height[c["id"]], target
        elif "peak_height" in c:
            target = c["peak_height"]
            reached[c["id"]] = top[c["id"]]
            ids = net.chain_nodes[c["id"]]
            base = float(roof[[ids[0], ids[-1]], 2].max())
            rise, want = top[c["id"]] - base, target - base
        else:
            continue
        if abs(reached[c["id"]] - target) <= tolerance:
            continue
        misses[c["id"]] = reached[c["id"]]
        if want <= 0:
            continue  # below its own anchors: no slack can reach it
        slack = c["slack_ratio"]
        new = 1.0 + (slack - 1.0) * (want / max(rise, 1e-6)) ** 2
        new = round(float(np.clip(new, 1.0 + 1e-4, MAX_SLACK)), 6)
        if abs(new - slack) > 1e-6:
            c["slack_ratio"] = new
            changed = True
    return changed, misses


def first_slack(span, rise):
    """Starting slack ratio for a chain asked to rise `rise` over a plan span (shallow parabola)."""
    if span <= 0 or rise <= 0:
        return 1.15
    return round(min(MAX_SLACK, 1.0 + 8.0 / 3.0 * (rise / span) ** 2), 6)


ROUNDS = 8


def tolerance(settings):
    """How close a peak must get: whole links make finer control impossible."""
    return max(0.01, 0.5 * max(settings["link_length"], (settings.get("grading") or {}).get("max", 0)))


def solve_to_peaks(model, X=None, tension=None):
    """Blocking solve that re-solves warm until every peak target is met. Changes model slack ratios in place."""
    from .discretise import discretise
    from .relax import remap_positions, solve

    previous = None
    for _ in range(ROUNDS):
        net = discretise(model)
        if previous is not None:
            X, tension = remap_positions(net, previous[0], previous[1].X), previous[1].tension
        relaxer = solve(net, model["settings"], X, tension)
        changed, misses = adjust_slack(model, net, relaxer.X, tolerance(model["settings"]))
        if not changed:
            break
        previous = net, relaxer
    return net, relaxer, misses
