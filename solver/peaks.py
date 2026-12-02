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


def adjust_slack(model, net, X, tolerance, history=None):
    """Move every targeted chain's slack_ratio towards its peak_height or rise, in place.

    Returns (changed, misses): changed is True if another solve is needed;
    misses maps chain id -> reached height for targets that are off by more than tolerance.
    The first step uses the shallow-arch rule (length ~ 1 + 8/3 (rise/span)^2). With `history`
    (a dict kept across rounds) later steps are secant steps on (chain length, reached height),
    which also learn how much the hosts give way, so coupled chains converge in a few rounds.
    """
    roof, top, height = inverted(X), peaks(net, X), rises(net, X)
    names = list(net.chain_nodes)
    lengths = np.bincount([names.index(c) for c in net.link_owner], net.rest, len(names))
    history = {} if history is None else history
    changed, misses = False, {}
    for c in model["chains"]:
        cid, ids, slack = c["id"], net.chain_nodes[c["id"]], c["slack_ratio"]
        length = float(lengths[names.index(cid)])
        if "rise" in c:  # node-to-node: height square to the chord between its hosts' solved nodes
            target, reached = c["rise"], height[cid]
            chord = float(np.linalg.norm(roof[ids[-1]] - roof[ids[0]]))
            arc = lambda r: 1.0 + 8.0 / 3.0 * (r / chord) ** 2  # length / chord of a shallow arch
            rule = chord if target == 0 else length * arc(target) / arc(max(reached, 1e-6))
            to_slack = lambda n: n / chord  # discretise spans the hosts' solved nodes next round
            if target == 0 and slack != 1.0:
                reached = float("inf")  # not yet set straight
        elif "peak_height" in c:
            target, reached = c["peak_height"], top[cid]
            base = float(roof[[ids[0], ids[-1]], 2].max())
            if target - base <= 0 and abs(reached - target) > tolerance:
                misses[cid] = reached
                continue  # below its own anchors: no slack can reach it
            rule = length * (1.0 + (slack - 1.0) * ((target - base) / max(reached - base, 1e-6)) ** 2) / slack
            to_slack = lambda n: slack * n / length
        else:
            continue
        if abs(reached - target) <= tolerance:
            history.pop(cid, None)
            continue
        misses[cid] = reached
        step = rule
        if target != 0 and cid in history:
            l0, r0 = history[cid]
            if abs(reached - r0) > 1e-9:
                secant = length + (target - reached) * (length - l0) / (reached - r0)
                if (secant - length) * (rule - length) > 0:  # same direction as the rule: trust what was measured
                    step = length + np.clip(secant - length, -3 * abs(rule - length), 3 * abs(rule - length))
        history[cid] = (length, reached)
        new = round(float(np.clip(to_slack(step), 1.0 if "rise" in c else 1.0 + 1e-4, MAX_SLACK)), 9)
        if abs(new - slack) > 1e-9:
            c["slack_ratio"] = new
            changed = True
    return changed, misses


def settle_counts(model, net, counts, recounts):
    """Heights are met: give each targeted chain the link count that fits its final length. True if any changed.

    Counts are held while Solve tunes lengths (so weights stay on their nodes); this re-fits them once
    the lengths are known. A weight or anchor moves to another node when the count changes, so a chain
    can need n + 1 links at n and n at n + 1; then it keeps the smaller count, whatever the path there.
    `recounts` maps chain id -> counts tried in this Solve.
    """
    from .discretise import link_lengths

    names = list(net.chain_nodes)
    lengths = np.bincount([names.index(c) for c in net.link_owner], net.rest, len(names))
    changed = False
    for c in model["chains"]:
        if "rise" not in c and "peak_height" not in c:
            continue
        cid = c["id"]
        now = len(net.chain_nodes[cid]) - 1
        fit = len(link_lengths(model["settings"], float(lengths[names.index(cid)])))
        tried = recounts.setdefault(cid, {now})
        counts[cid] = now
        if fit == now:
            continue
        if fit in tried:  # back and forth between two counts: settle on the smaller
            if min(now, fit) != now:
                counts[cid] = min(now, fit)
                changed = True
            continue
        tried.add(fit)
        counts[cid] = fit
        changed = True
    return changed


def first_slack(span, rise):
    """Starting slack ratio for a chain asked to rise `rise` over a plan span (shallow parabola)."""
    if span <= 0 or rise <= 0:
        return 1.15
    return round(min(MAX_SLACK, 1.0 + 8.0 / 3.0 * (rise / span) ** 2), 6)


ROUNDS = 25


def tolerance(settings):
    """How close a peak or rise must get. Targeted chains fit their length exactly (ADR 0009), so this is tight."""
    return 0.002


def solve_to_peaks(model, previous=None):
    """Blocking solve that re-solves warm until every height target is met. Changes model slack ratios in place.

    previous: (Network, Relaxer) of an earlier solve, so chains added since span their hosts' solved nodes.
    """
    from .discretise import discretise
    from .relax import remap_positions, solve

    X = tension = None
    history, counts, recounts = {}, {}, {}
    for _ in range(ROUNDS):
        net = discretise(model, None if previous is None else (previous[0], previous[1].X), counts)
        if previous is not None:
            X, tension = remap_positions(net, previous[0], previous[1].X), previous[1].tension
        relaxer = solve(net, model["settings"], X, tension)
        changed, misses = adjust_slack(model, net, relaxer.X, tolerance(model["settings"]), history)
        if not changed and not settle_counts(model, net, counts, recounts):
            break
        counts.update({c: n for c, n in ((c, len(ids) - 1) for c, ids in net.chain_nodes.items()) if c not in counts})
        previous = net, relaxer
    return net, relaxer, misses
