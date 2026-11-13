"""model -> Network: real-chain nodes and links (DESIGN 4.3). Inputs stay z-up; X0 is the hanging frame."""
from dataclasses import dataclass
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
    rest: np.ndarray          # (M,) all equal to link_length
    node_owner: list          # per node, its (chain_id, index) pairs
    link_owner: list          # per link, its chain_id
    chain_nodes: dict         # chain_id -> (n+1,) node indices in chain order
    report: list              # dicts with a "kind": chain, weight, anchor, junction or warning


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


def discretise(model):
    settings = model["settings"]
    L = float(settings["link_length"])
    pillars = {p["id"]: np.array([p["x"], p["y"], -p["z"]], float) for p in model["pillars"]}
    report = []
    warn = lambda message: report.append({"kind": "warning", "message": message})

    nodes = _Nodes()
    raw = {}          # chain_id -> raw node ids
    ends = {}         # chain_id -> (start, end) positions of the straight line
    counts = {}
    pillar_nodes = {}

    for chain in chain_order(model):
        cid = chain["id"]

        def anchor_position(anchor):
            if "pillar" in anchor:
                return pillars[anchor["pillar"]]
            host = raw[anchor["chain"]]
            node = snap(anchor["at"], counts[anchor["chain"]])
            return nodes.pos[nodes.find(host[node])].copy()

        a, b = anchor_position(chain["start"]), anchor_position(chain["end"])
        span = float(np.linalg.norm(b - a))
        if span < 1e-9:
            raise ModelError(f"Chain {cid!r} has coinciding anchors after snapping to nodes")
        n = max(1, snap(chain["slack_ratio"] * span / L, 1))
        counts[cid], ends[cid] = n, (a, b)
        raw[cid] = [nodes.add(a + (b - a) * k / n, cid, k) for k in range(n + 1)]
        report.append({"kind": "chain", "chain": cid, "links": n,
                       "requested_slack": chain["slack_ratio"], "actual_slack": n * L / span})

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
                index = snap(anchor["at"], counts[anchor["chain"]])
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

    chain_nodes, links, link_owner = {}, [], []
    for c in model["chains"]:
        cid = c["id"]
        ids = np.array([index_of[nodes.find(r)] for r in raw[cid]], int)
        chain_nodes[cid] = ids
        for k, i in enumerate(ids):
            node_owner[i].append((cid, k))
        for p, q in zip(ids[:-1], ids[1:]):
            links.append((p, q))
            link_owner.append(cid)
            load[[p, q]] += 0.5

    for w in model["point_weights"]:
        k = snap(w["at"], counts[w["chain"]])
        i = chain_nodes[w["chain"]][k]
        report.append({"kind": "weight", "id": w["id"], "chain": w["chain"], "node": k, "at": k / counts[w["chain"]]})
        if fixed[i]:
            warn(f"Weight {w['id']} snapped onto a pillar and has no effect")
        else:
            load[i] += w["magnitude"]

    links = np.array(links, int).reshape(-1, 2)
    return Network(X0=X0, fixed=fixed, load=load, links=links, rest=np.full(len(links), L),
                   node_owner=node_owner, link_owner=link_owner, chain_nodes=chain_nodes, report=report)
