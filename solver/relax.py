"""Dynamic relaxation with kinetic damping (DESIGN 5.2, ADR 0004). One plain loop over arrays, portable to JS."""
from dataclasses import dataclass, field
import math

import numpy as np

CHECK_EVERY = 50
# Link tension is stored tension + k * stretch. k only has to be stiff enough for the stored tension
# to converge quickly; this is the strain k alone would allow under the carried load (measured, ADR 0004).
SOFT_STRAIN = 0.03
FIRST_INNER_RESIDUAL = 1e-2


def tension_limit(strain_tolerance):
    """Tension / carried load of a uniform chain whose slack is only 4 * strain_tolerance.

    From a shallow catenary: slack - 1 = 8/3 (f/S)^2 and T/W = S / 8f. Above this the slack is
    about the size of the stretch we accept, so the chain counts as taut. The factor 4 is a margin:
    a chain with no slack stops gaining tension right at slack = strain_tolerance, which would
    otherwise leave the flag to rounding.
    """
    return 1.0 / (8.0 * math.sqrt(3.0 * 4.0 * strain_tolerance / 8.0))


@dataclass
class Status:
    iterations: int = 0
    residual: float = math.inf       # max |R| / largest tension in that node's component
    residual_link_weights: float = math.inf
    max_strain: float = math.inf     # largest length error of a loaded link
    converged: bool = False          # residual and strain both within tolerance
    done: bool = False               # stopped: converged, only taut chains left, or out of iterations
    out_of_iterations: bool = False
    taut: list = field(default_factory=list)


def _components(net):
    """Group nodes that move together; pillars do not transmit anything between links."""
    N = len(net.X0)
    parent = list(range(N))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in net.links:
        if not net.fixed[a] and not net.fixed[b]:
            parent[find(a)] = find(b)
    roots = np.array([find(i) for i in range(N)])
    # A link belongs to its free end; a pillar-to-pillar link is its own group.
    link_root = np.array([roots[b] if net.fixed[a] else roots[a] for a, b in net.links], int)
    labels, link_comp = np.unique(link_root, return_inverse=True)
    node_comp = np.full(N, -1)
    free = ~net.fixed
    node_comp[free] = np.searchsorted(labels, roots[free])
    return node_comp, link_comp.reshape(-1), len(labels)


class Relaxer:
    def __init__(self, net, settings, X=None, tension=None):
        self.net, self.settings = net, settings
        self.i, self.j = net.links[:, 0], net.links[:, 1]
        self.L = net.rest
        self.tol_strain = settings["strain_tolerance"]
        self.tol_residual = settings["residual_tolerance"]
        self.max_iterations = int(settings["max_iterations"])
        self.X = net.X0.copy() if X is None else X.copy()
        self.X[net.fixed] = net.X0[net.fixed]
        # Flat chains (ADR 0011): their nodes move only within their vertical planes. A node on two
        # planes moves along their (vertical) line. Forces across a plane are the plane's reaction.
        self.flat = np.array(sorted(net.planes), int)
        self.flat_P = np.array([np.eye(3) - (A := np.array([n for _, n in net.planes[i]]).T) @ np.linalg.pinv(A)
                                for i in self.flat]).reshape(-1, 3, 3)
        for _ in range(20):  # warm starts and junction averages may sit off the plane: bring them on
            for i in self.flat:
                for point, normal in net.planes[i]:
                    self.X[i] -= np.dot(self.X[i] - point, normal) * normal
        self.V = np.zeros_like(self.X)
        self.t = 0.0
        self.status = Status()

        self.node_comp, self.link_comp, n_comp = _components(net)
        free = self.node_comp >= 0
        carried = np.zeros(n_comp)
        np.add.at(carried, self.node_comp[free], net.load[free])
        self.carried = np.maximum(carried, 1.0)
        self.limit = tension_limit(self.tol_strain)
        self.chain_names = list(net.chain_nodes)
        self.chain_start = np.array([ids[0] for ids in net.chain_nodes.values()], int)
        self.chain_end = np.array([ids[-1] for ids in net.chain_nodes.values()], int)
        self.link_chain = np.array([self.chain_names.index(c) for c in net.link_owner], int)
        self.chain_length = np.bincount(self.link_chain, self.L, len(self.chain_names))
        self.k = self.carried[self.link_comp] / (self.L * SOFT_STRAIN)
        m = np.zeros(len(self.X))
        np.add.at(m, self.i, self.k)
        np.add.at(m, self.j, self.k)
        # Fictitious masses with dt = 1: 2 * sum(k) keeps the momentum step below is stable.
        self.m = 2.0 * np.where(m > 0, m, 1.0)[:, None]
        self.stored = np.zeros(len(self.L)) if tension is None or len(tension) != len(self.L) else tension.copy()
        self.tension = self.stored.copy()
        self.inner_residual = FIRST_INNER_RESIDUAL

    def _forces(self, X):
        d = X[self.j] - X[self.i]
        length = np.sqrt((d * d).sum(axis=1))
        stretch = length - self.L
        tension = np.maximum(0.0, self.stored + self.k * stretch)
        f = (tension / np.where(length > 0, length, 1.0))[:, None] * d
        R = np.zeros_like(X)
        np.add.at(R, self.i, f)
        np.subtract.at(R, self.j, f)
        R[:, 2] -= self.net.load
        R[self.net.fixed] = 0.0
        if len(self.flat):
            R[self.flat] = np.einsum("nij,nj->ni", self.flat_P, R[self.flat])
        # A loaded link must match its length both ways: stored tension can also hold it too short.
        return R, tension, np.where(tension > 0, np.abs(stretch), 0.0) / self.L

    def step(self, n_iterations):
        """Run up to n_iterations and return the status; call until status.done."""
        s = self.status
        if s.done:
            return s
        for _ in range(n_iterations):
            s.iterations += 1
            self.t += 1.0
            Y = self.X + (self.t - 1.0) / (self.t + 2.0) * self.V
            R, tension, strain = self._forces(Y)
            if s.iterations % CHECK_EVERY == 0 and self._check(Y, R, tension, strain):
                self.X = Y
                break
            X = Y + R / self.m
            self.V = X - self.X
            self.X = X
            # Kinetic damping: power R.V turns negative just past the kinetic energy peak.
            if float((R * self.V).sum()) < 0.0:
                self._restart()
        return s

    def _restart(self):
        self.V[:] = 0.0
        self.t = 0.0

    def _check(self, Y, R, tension, strain):
        s = self.status
        peak = np.zeros(len(self.carried))
        np.maximum.at(peak, self.link_comp, tension)
        norm = np.sqrt((R * R).sum(axis=1))
        free = self.node_comp >= 0
        s.residual_link_weights = float(norm.max()) if len(norm) else 0.0
        s.residual = float((norm[free] / np.maximum(peak[self.node_comp[free]], 1.0)).max()) if free.any() else 0.0
        s.max_strain = float(strain.max()) if len(strain) else 0.0
        self.tension = tension

        if s.iterations >= self.max_iterations:
            return self._finish(Y, tension, out_of_iterations=True)
        if s.residual >= self.inner_residual:
            return False

        self.inner_residual = max(self.tol_residual, self.inner_residual * 0.1)
        # Store tension where links are still off length. Taut chains keep theirs, so the
        # solve can finish and the rest of the net still reaches its true lengths.
        free_links = ~self._taut_chains(Y, tension)[self.link_chain]
        comp_off = np.zeros(len(self.carried), bool)
        comp_off[self.link_comp[(strain > self.tol_strain) & free_links]] = True
        update = comp_off[self.link_comp] & free_links
        if update.any():
            self.stored[update] = tension[update]
            self._restart()
            return False
        if s.residual >= self.tol_residual:
            return False
        s.converged = s.max_strain <= self.tol_strain
        return self._finish(Y, tension)

    def _taut_chains(self, X, tension):
        """Per chain: no slack left between its solved anchors, or tension over the limit."""
        chord = np.sqrt(((X[self.chain_end] - X[self.chain_start]) ** 2).sum(axis=1))
        no_slack = self.chain_length <= chord * (1.0 + 4.0 * self.tol_strain)
        over_limit = np.zeros(len(self.chain_names), bool)
        over_limit[self.link_chain[tension > self.limit * self.carried[self.link_comp]]] = True
        return no_slack | over_limit

    def _finish(self, X, tension, out_of_iterations=False):
        s = self.status
        s.done = True
        s.out_of_iterations = out_of_iterations
        s.taut = [c for c, taut in zip(self.chain_names, self._taut_chains(X, tension)) if taut and c not in self.net.straight]
        return True


def solve(net, settings, X=None, tension=None, chunk=1000):
    relaxer = Relaxer(net, settings, X, tension)
    while not relaxer.status.done:
        relaxer.step(chunk)
    return relaxer


def remap_positions(net, previous_net, previous_X):
    """Warm start: match nodes by (chain_id, fraction) to a previous result, interpolating along it."""
    X = net.X0.copy()
    for chain, ids in net.chain_nodes.items():
        old = previous_net.chain_nodes.get(chain)
        if old is None:
            continue
        old_fraction = np.linspace(0.0, 1.0, len(old))
        new_fraction = np.linspace(0.0, 1.0, len(ids))
        for axis in range(3):
            X[ids, axis] = np.interp(new_fraction, old_fraction, previous_X[old, axis])
    return X
