"""Flat chains (ADR 0011): held in the vertical plane through their pillars, but still shaped by loads."""
import numpy as np
import pytest

from conftest import chain, pillar
from solver.discretise import discretise
from solver.model import ModelError, validate
from solver.relax import solve


def _pulled(model, flat):
    """C1 along x; C2 hangs from C1's middle out to a pillar off to the side and pulls it sideways."""
    model["pillars"] = [pillar("A", 0), pillar("B", 6), pillar("C", 3, 4, 2.0)]
    model["chains"] = [dict(chain("C1", "A", "B"), flat=flat), chain("C2", ("C1", 0.5), "C", 1.05)]
    model["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.25, "magnitude": 10}]
    net = discretise(model)
    return net, solve(net, model["settings"])


def test_flat_chain_stays_in_its_plane_but_loads_still_shape_it(model):
    net, free = _pulled(model, False)
    ids = net.chain_nodes["C1"]
    assert np.abs(free.X[ids, 1]).max() > 0.05  # without the option the side chain pulls it in

    net, held = _pulled(model, True)
    ids = net.chain_nodes["C1"]
    assert held.status.converged and not held.status.taut
    assert np.abs(held.X[ids, 1]).max() < 1e-9  # never leaves the plane y = 0
    plain = solve(discretise(dict(model, chains=[dict(chain("C1", "A", "B"), flat=True)], point_weights=[])),
                  model["settings"]).X
    assert np.abs(held.X[ids, 2] - plain[ids, 2]).max() > 0.05  # weight and side chain still change its arch


def test_crossing_flat_chains_meet_on_a_vertical_line(model):
    model["pillars"] = [pillar("A", 0, 2.5), pillar("B", 5, 2.5), pillar("C", 2.5, 0), pillar("D", 2.5, 5)]
    model["chains"] = [dict(chain("C1", "A", "B"), flat=True), dict(chain("C2", "C", "D"), flat=True)]
    net = discretise(model)
    relaxer = solve(net, model["settings"])
    assert relaxer.status.converged
    assert np.abs(relaxer.X[net.chain_nodes["C1"], 1] - 2.5).max() < 1e-9
    assert np.abs(relaxer.X[net.chain_nodes["C2"], 0] - 2.5).max() < 1e-9


def test_only_pillar_to_pillar_chains_can_be_flat(model):
    model["pillars"] = [pillar("A", 0), pillar("B", 6), pillar("C", 3, 4)]
    model["chains"] = [chain("C1", "A", "B"), dict(chain("C2", ("C1", 0.5), "C"), flat=True)]
    with pytest.raises(ModelError, match="between two pillars"):
        validate(model)
