"""Independent check against the exact convex problem (ADR 0004). Tests only; the add-on must not need cvxpy."""
import numpy as np
import pytest

cp = pytest.importorskip("cvxpy")

from conftest import chain, pillar
from solver import discretise, solve


def convex_reference(net):
    """Minimise potential energy (hanging frame: z up, load pulls down) with every link no longer than L."""
    X = cp.Variable(net.X0.shape)
    constraints = [X[net.fixed] == net.X0[net.fixed]]
    constraints += [cp.SOC(cp.Constant(float(L)), X[j] - X[i]) for (i, j), L in zip(net.links, net.rest)]
    problem = cp.Problem(cp.Minimize(net.load @ X[:, 2]), constraints)
    problem.solve(solver=cp.CLARABEL)
    assert problem.status == cp.OPTIMAL
    return X.value


def compare(model, atol):
    net = discretise(model)
    r = solve(net, model["settings"])
    assert r.status.converged and not r.status.taut
    np.testing.assert_allclose(r.X, convex_reference(net), atol=atol)


def test_single_chain(single):
    compare(single, atol=0.01)


def test_single_chain_with_uneven_supports_and_weight(model):
    model["pillars"] = [pillar("P1", 0, 0, 2), pillar("P2", 5, 1, 0)]
    model["chains"] = [chain("C1", "P1", "P2", 1.2)]
    model["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.25, "magnitude": 20}]
    compare(model, atol=0.01)


def test_two_crossing_chains_with_junction_and_weights(crossing):
    crossing["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.25, "magnitude": 5},
                                 {"id": "W2", "chain": "C2", "at": 0.5, "magnitude": 10}]
    compare(crossing, atol=0.01)


def test_rib_anchored_on_a_chain(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 2.5, 4)]
    model["chains"] = [chain("C1", "P1", "P2"), chain("C2", ("C1", 0.5), "P3", 1.1)]
    compare(model, atol=0.01)
