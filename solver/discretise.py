"""model -> Network: real-chain nodes and links (DESIGN 4.3). Inputs stay z-up; X0 is the hanging frame."""
from dataclasses import dataclass, field
from itertools import combinations
import math

import numpy as np

from .model import ModelError, chain_order


@dataclass
class Network:
    X0: np.ndarray            # (N, 3) initial positions, hanging frame (pillars at x, y, -z)
    fixed: np.ndarray         # (N,) bool, pillar nodes
    load: np.ndarray          # (N,) in link weights
    links: np.ndarray         # (M, 2) node index pairs
    rest: np.ndarray          # (M,) link lengths: all link_length, or graded (ADR 0008)
    node_owner: list          # per node, its (chain_id, index) pairs
    link_owner: list          # per link, its chain_id
    chain_nodes: dict         # chain_id -> (n+1,) node indices in chain order
    report: list              # dicts with a "kind": chain, weight, anchor, junction or warning
    straight: frozenset = frozenset()  # rise-0 chains: kept straight, never flagged taut (ADR 0009)
    ends: dict = field(default_factory=dict)  # chain_id -> (start, end) of its straight line, hanging frame
    planes: dict = field(default_factory=dict)  # node -> [(point, unit normal)]: flat chains' vertical planes (ADR 0011)


def link_lengths(settings, target, exact=False, n=None):
    """Link lengths along one chain: a whole number of links whose total is closest to `target`.

    Equal links of link_length unless settings has "grading" {min, max, spread, short_ends} (ADR 0008):
    links grow from one length at the ends to the other at the middle; spread is how far, as a
    share of half the chain, the change reaches. Stations stay fractions of the link count.
    exact (ADR 0009): the links are scaled so the total is exactly `target`; `n` fixes their count.
    """
    if n is None:
        n0 = max(1, snap(target / _shape(settings, 64).mean(), 1))
        n = min((n0, n0 - 1, n0 + 1), key=lambda k: abs(_shape(settings, k).sum() - target) if k >= 1 else math.inf)
    lens = _shape(settings, n)
    return lens * (target / lens.sum()) if exact else lens


def _shape(settings, n):
    grading = settings.get("grading")
    if not grading:
        return np.full(n, float(settings["link_length"]))
    lo, hi, spread = grading["min"], grading["max"], grading["spread"]
    if not grading["short_ends"]:
        lo, hi = hi, lo
    u = (np.arange(n) + 0.5) / n
    d = np.minimum(np.minimum(u, 1 - u) * 2 / spread, 1.0)
    return lo + (hi - lo) * d * d * (3 - 2 * d)  # smoothstep: no kink where the change ends


SAME_NODE = 0.9  # in links: closer anchors on one host share a node


def snap(at, n):
    # floor(x + .5), not round(): Python's round() goes to even and would not match a JS port.
    return int(math.floor(at * n + 0.5))


class _Nodes:
    """Union-find over raw chain nodes, refusing merges the structure cannot have."""

    def __init__(self):
        self.parent, self.pos, self.pillar, self.members = [], [], [], []

    def add(self, pos, chain, index):
        self.parent.append(len(self.parent))
        self.pos.append(np.array(pos, float))
        self.pillar.append(None)
        self.members.append({chain: index})
        return len(self.parent) - 1

    def find(self, i):
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def blocked(self, a, b):
        """Why roots a and b cannot merge, or None."""
        if self.pillar[a] is not None and self.pillar[b] is not None:
            return "it would join two different pillars"
        for chain, index in self.members[a].items():
            if self.members[b].get(chain, index) != index:
                return f"it would join two nodes of chain {chain!r} and shorten it"
        return None

    def merge(self, a, b, position=None):
        self.parent[b] = a
        self.members[a].update(self.members[b])
        if self.pillar[a] is None:
            self.pillar[a] = self.pillar[b]
        if position is not None:
            self.pos[a] = position
        if self.pillar[a] is not None:
            self.pos[a] = self.pillar[a]  # a pillar never moves


def _plan_crossing(a0, a1, b0, b1):
    """Fractions (t, u) where two straight lines cross in plan, or None."""
    ax, ay = a1[0] - a0[0], a1[1] - a0[1]
    bx, by = b1[0] - b0[0], b1[1] - b0[1]
    denominator = ax * by - ay * bx
    if abs(denominator) < 1e-12:
        return None
    dx, dy = b0[0] - a0[0], b0[1] - a0[1]
    t = (dx * by - dy * bx) / denominator
    u = (dx * ay - dy * ax) / denominator
    return (t, u) if 0 <= t <= 1 and 0 <= u <= 1 else None


def discretise(model, previous=None, hold=None):
    """previous: (Network, X) of the last solve; rise chains then span their hosts' solved nodes (ADR 0009).
    hold: chain_id -> link count, so height-targeted chains keep their count while Solve tunes their length."""
    settings = model["settings"]
    L = float(settings["link_length"])
    pillars = {p["id"]: np.array([p["x"], p["y"], -p["z"]], float) for p in model["pillars"]}
    report = []
    warn = lambda message: report.append({"kind": "warning", "message": message})

    nodes = _Nodes()
    raw = {}          # chain_id -> raw node ids
    ends = {}         # chain_id -> (start, end) positions of the straight line
    counts = {}
    rests = {}        # chain_id -> link lengths
    stations = {}     # host chain_id -> anchor stations already placed on it

    def station(anchor):
        """An anchor less than one link from an earlier anchor on the same host shares its node (ADR 0010).

        Stations are fractions of the link count, so two chains picked on one node at different times
        carry slightly different fractions and would split onto neighbours as the host's count changes.
        Anchors picked on neighbouring nodes on purpose are a whole link apart and stay apart.
        """
        host, at = anchor["chain"], anchor["at"]
        for seen in stations.setdefault(host, []):
            if abs(seen - at) * counts[host] < SAME_NODE:
                return seen
        stations[host].append(at)
        return at

    pillar_nodes = {}

    for chain in chain_order(model):
        cid = chain["id"]

        def anchor_position(anchor):
            if "pillar" in anchor:
                return pillars[anchor["pillar"]]
            at = station(anchor)
            if "rise" in chain and previous is not None and anchor["chain"] in previous[0].chain_nodes:
                ids = previous[0].chain_nodes[anchor["chain"]]
                return previous[1][ids[snap(at, len(ids) - 1)]].copy()  # where the node is now, not where it began
            host = raw[anchor["chain"]]
            node = snap(at, counts[anchor["chain"]])
            return nodes.pos[nodes.find(host[node])].copy()

        a, b = anchor_position(chain["start"]), anchor_position(chain["end"])
        span = float(np.linalg.norm(b - a))
        if span < 1e-9:
            raise ModelError(f"Chain {cid!r} has coinciding anchors after snapping to nodes")
        exact = "rise" in chain or "peak_height" in chain
        lens = link_lengths(settings, chain["slack_ratio"] * span, exact, (hold or {}).get(cid) if exact else None)
        n, total = len(lens), float(lens.sum())
        counts[cid], ends[cid], rests[cid] = n, (a, b), lens
        cum = np.r_[0.0, np.cumsum(lens)] / total
        raw[cid] = [nodes.add(a + (b - a) * f, cid, k) for k, f in enumerate(cum)]
        report.append({"kind": "chain", "chain": cid, "links": n,
                       "requested_slack": chain["slack_ratio"], "actual_slack": total / span})

        for end, node in (("start", raw[cid][0]), ("end", raw[cid][-1])):
            anchor = chain[end]
            if "pillar" in anchor:
                pid = anchor["pillar"]
                if pid not in pillar_nodes:
                    pillar_nodes[pid] = node
                    nodes.pillar[node] = pillars[pid]
                else:
                    nodes.merge(nodes.find(pillar_nodes[pid]), nodes.find(node))
            else:
                index = snap(station(anchor), counts[anchor["chain"]])
                host = nodes.find(raw[anchor["chain"]][index])
                nodes.merge(host, nodes.find(node))
                report.append({"kind": "anchor", "chain": cid, "end": end, "host": anchor["chain"],
                               "node": index, "at": index / counts[anchor["chain"]]})

    # Junctions, in model order so the result does not depend on anything else.
    optouts = {frozenset(o["chains"]) for o in model["junction_optouts"]}
    junction_roots = set()
    for c1, c2 in combinations(model["chains"], 2):
        id1, id2 = c1["id"], c2["id"]
        hit = _plan_crossing(*ends[id1], *ends[id2])
        if hit is None:
            continue
        i = snap(hit[0], counts[id1])
        j = snap(hit[1], counts[id2])
        a, b = nodes.find(raw[id1][i]), nodes.find(raw[id2][j])
        if a == b:
            continue  # they already meet here: a shared pillar or an anchor
        entry = {"kind": "junction", "chains": [id1, id2], "nodes": [i, j], "opted_out": False, "merged": False}
        report.append(entry)
        if frozenset((id1, id2)) in optouts:
            entry["opted_out"] = True
            continue
        reason = nodes.blocked(a, b)
        if reason:
            warn(f"Crossing of {id1} and {id2} was not merged: {reason}")
            entry["blocked"] = reason
            continue
        if a in junction_roots or b in junction_roots:
            warn(f"Crossing of {id1} and {id2} merged into an existing junction")
            entry["merged"] = True
        if nodes.pillar[a] is not None or nodes.pillar[b] is not None:
            warn(f"Crossing of {id1} and {id2} snapped onto a pillar, so the chain is held there")
        nodes.merge(a, b, position=(nodes.pos[a] + nodes.pos[b]) / 2)
        junction_roots.discard(b)
        junction_roots.add(a)

    # Compact the union-find into final arrays.
    index_of = {}
    for ids in raw.values():
        for r in ids:
            index_of.setdefault(nodes.find(r), len(index_of))
    N = len(index_of)
    X0 = np.zeros((N, 3))
    fixed = np.zeros(N, bool)
    load = np.zeros(N)
    node_owner = [[] for _ in range(N)]
    for root, i in index_of.items():
        X0[i] = nodes.pos[root]
        fixed[i] = nodes.pillar[root] is not None

    chain_nodes, links, link_owner, rest = {}, [], [], []
    straight = frozenset(c["id"] for c in model["chains"] if c.get("rise") == 0)
    for c in model["chains"]:
        cid = c["id"]
        ids = np.array([index_of[nodes.find(r)] for r in raw[cid]], int)
        chain_nodes[cid] = ids
        for k, i in enumerate(ids):
            node_owner[i].append((cid, k))
        for p, q, length in zip(ids[:-1], ids[1:], rests[cid]):
            links.append((p, q))
            link_owner.append(cid)
            rest.append(length)
            load[[p, q]] += 0.5 * length / L  # self-weight per length, as a real chain; 1 link weight = one link_length
        if cid in straight:  # a rise-0 chain hands its weight to its two ends, so it stays a straight line
            inner = ids[1:-1]
            load[[ids[0], ids[-1]]] += load[inner].sum() / 2 if len(inner) else 0.0
            load[inner] = 0.0

    planes = {}
    for c in model["chains"]:
        if c.get("flat"):  # held in the vertical plane through its pillars; loads still shape the arch in it
            a, b = ends[c["id"]]
            d = b[:2] - a[:2]
            normal = np.array([-d[1], d[0], 0.0]) / np.linalg.norm(d)
            for i in chain_nodes[c["id"]]:
                planes.setdefault(int(i), []).append((a.copy(), normal))

    for w in model["point_weights"]:
        k = snap(w["at"], counts[w["chain"]])
        i = chain_nodes[w["chain"]][k]
        report.append({"kind": "weight", "id": w["id"], "chain": w["chain"], "node": k, "at": k / counts[w["chain"]]})
        if fixed[i]:
            warn(f"Weight {w['id']} snapped onto a pillar and has no effect")
        else:
            load[i] += w["magnitude"]

    links = np.array(links, int).reshape(-1, 2)
    return Network(X0=X0, fixed=fixed, load=load, links=links, rest=np.array(rest, float), straight=straight, ends=ends, planes=planes,
                   node_owner=node_owner, link_owner=link_owner, chain_nodes=chain_nodes, report=report)
