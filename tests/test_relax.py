import math

import numpy as np
import pytest
from scipy.optimize import brentq

from conftest import chain, pillar
from example_roof import example_roof
from solver import discretise, inverted, remap_positions, run_checks, solve
from solver.relax import Relaxer, tension_limit


def catenary_sag(span, length):
    """Mid-span sag of a continuous inextensible catenary: length = 2a sinh(span / 2a)."""
    a = brentq(lambda a: 2 * a * math.sinh(span / (2 * a)) - length, span / 20, 1e6)
    return a * (math.cosh(span / (2 * a)) - 1)


def solved(model, **kwargs):
    net = discretise(model)
    return net, solve(net, model["settings"], **kwargs)


def assert_found(relaxer, settings):
    s = relaxer.status
    assert s.converged and not s.taut, s
    assert s.residual < settings["residual_tolerance"]
    assert s.max_strain <= settings["strain_tolerance"]


def test_single_chain_matches_catenary(single):
    single["pillars"][1]["x"] = 10.0
    net, r = solved(single)
    assert_found(r, single["settings"])
    length = len(net.links) * 0.25
    assert -r.X[:, 2].min() == pytest.approx(catenary_sag(10.0, length), rel=0.005)


def test_sag_error_shrinks_with_link_length(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 10)]
    model["chains"] = [chain("C1", "P1", "P2", 1.2)]
    errors = []
    for L in (1.0, 0.25):
        model["settings"]["link_length"] = L
        net, r = solved(model)
        assert_found(r, model["settings"])
        errors.append(abs(-r.X[:, 2].min() - catenary_sag(10.0, len(net.links) * L)))
    assert errors[1] < errors[0]


def test_long_chain_converges_within_default_budget(model):
    """The original stiff-link scheme needed 235 000 iterations here (ADR 0004)."""
    model["pillars"] = [pillar("P1", 0), pillar("P2", 40)]
    model["chains"] = [chain("C1", "P1", "P2")]
    net, r = solved(model)
    assert_found(r, model["settings"])
    assert r.status.iterations < 50_000


def test_full_roof_converges_within_default_budget():
    model = example_roof(8)
    net, r = solved(model)
    assert_found(r, model["settings"])
    assert len(net.links) > 1500
    assert r.status.iterations < 100_000


def test_symmetric_layout_gives_symmetric_shape(single):
    single["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.5, "magnitude": 0.0}]
    single["chains"][0]["slack_ratio"] = 1.2  # 24 links: an exact middle node
    net, r = solved(single)
    ids = net.chain_nodes["C1"]
    assert_found(r, single["settings"])
    np.testing.assert_allclose(r.X[ids, 2], r.X[ids[::-1], 2], atol=2e-3)
    np.testing.assert_allclose(r.X[ids, 0], 5.0 - r.X[ids[::-1], 0], atol=2e-3)


def test_heavy_point_weight_pulls_a_vee(single):
    single["chains"][0]["slack_ratio"] = 1.2
    single["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.5, "magnitude": 500}]
    net, r = solved(single)
    assert_found(r, single["settings"])
    # Nearly two straight 3 m legs over a 5 m span: sag approaches sqrt(3^2 - 2.5^2).
    assert -r.X[:, 2].min() == pytest.approx(math.sqrt(3 ** 2 - 2.5 ** 2), rel=0.01)


def test_chain_anchored_on_chain(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 2.5, 4)]
    model["chains"] = [chain("C1", "P1", "P2"), chain("C2", ("C1", 0.5), "P3", 1.1)]
    net, r = solved(model)
    assert_found(r, model["settings"])
    # The rib pulls the host sideways, towards its pillar.
    assert r.X[net.chain_nodes["C1"][12], 1] > 0.05


def test_crossing_chains_with_junction(crossing):
    net, r = solved(crossing)
    assert_found(r, crossing["settings"])
    assert not run_checks(crossing, net, r)["warnings"]


def test_slack_ratio_one_is_taut_even_when_it_reaches_its_anchors(model):
    """Exactly whole links: strain alone would pass once stiff enough, so tension must flag it."""
    model["pillars"] = [pillar("P1", 0), pillar("P2", 10)]
    model["chains"] = [chain("C1", "P1", "P2", 1.0)]
    _, r = solved(model)
    assert r.status.done and r.status.taut == ["C1"]


def test_chain_too_short_after_rounding_is_taut(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 10.1)]  # 40.4 links -> 40 links = 10.0 m
    model["chains"] = [chain("C1", "P1", "P2", 1.0)]
    _, r = solved(model)
    assert r.status.done and not r.status.converged and r.status.taut == ["C1"]


def test_junction_over_constrained_chain_is_taut(model):
    # C1 is straight (slack 1.0) yet C2 hangs its slack and load from it.
    model["pillars"] = [pillar("A", 0, 2.5), pillar("B", 5, 2.5), pillar("C", 2.5, 0), pillar("D", 2.5, 5)]
    model["chains"] = [chain("C1", "A", "B", 1.0), chain("C2", "C", "D", 1.2)]
    _, r = solved(model)
    assert r.status.done and "C1" in r.status.taut and "C2" not in r.status.taut


def test_no_slack_chain_inside_a_heavy_net_is_taut_and_the_solve_finishes(model):
    """The net's load dilutes the tension limit, so this needs the geometric rule. Found in Blender."""
    model["pillars"] = [pillar("P1", 1, 2), pillar("P2", 13, 2), pillar("P3", 7, 0), pillar("P4", 7, 12),
                        pillar("P5", 1, 8), pillar("P6", 13, 8)]
    model["chains"] = [chain("C1", "P1", "P2", 1.15), chain("C2", "P3", "P4", 1.2), chain("C3", "P5", "P6", 1.0)]
    net, r = solved(model)
    assert r.status.taut == ["C3"]
    assert not r.status.out_of_iterations
    others = np.isin(net.link_owner, ["C1", "C2"])
    d = r.X[net.links[others, 1]] - r.X[net.links[others, 0]]
    assert np.abs(np.linalg.norm(d, axis=1) / 0.25 - 1).max() <= model["settings"]["strain_tolerance"]


def test_taut_chain_does_not_stop_other_chains_converging(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 10), pillar("P3", 0, 5), pillar("P4", 10, 5)]
    model["chains"] = [chain("C1", "P1", "P2", 1.0), chain("C2", "P3", "P4", 1.2)]
    net, r = solved(model)
    assert r.status.taut == ["C1"]
    ids = net.chain_nodes["C2"]
    assert -r.X[ids, 2].min() == pytest.approx(catenary_sag(10.0, len(ids[1:]) * 0.25), rel=0.005)


def test_iteration_budget_reports_not_converged(single):
    single["settings"]["max_iterations"] = 100
    _, r = solved(single)
    assert r.status.done and r.status.out_of_iterations and not r.status.converged


def test_two_independent_chains_each_get_their_own_stiffness(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 5, 3)]
    model["chains"] = [chain("C1", "P1", "P2"), chain("C2", "P1", "P3")]
    net, r = solved(model)
    assert_found(r, model["settings"])
    assert len(r.carried) == 2  # a shared pillar does not couple them


def test_warm_start_after_adding_a_weight_is_much_faster(model):
    model["settings"]["link_length"] = 0.25
    model["pillars"] = [pillar("P1", 0), pillar("P2", 20)]
    model["chains"] = [chain("C1", "P1", "P2")]
    net, cold = solved(model)
    model["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.5, "magnitude": 1}]
    net2 = discretise(model)
    fresh = solve(net2, model["settings"])
    warm = solve(net2, model["settings"], X=remap_positions(net2, net, cold.X), tension=cold.tension)
    assert_found(warm, model["settings"])
    assert warm.status.iterations < fresh.status.iterations / 2
    np.testing.assert_allclose(warm.X, fresh.X, atol=0.02)


def test_warm_start_remaps_when_link_count_changes(single):
    net, r = solved(single)
    single["chains"][0]["slack_ratio"] = 1.2
    net2 = discretise(single)
    warm = solve(net2, single["settings"], X=remap_positions(net2, net, r.X), tension=r.tension)
    assert_found(warm, single["settings"])


def test_step_runs_in_chunks_and_can_be_abandoned(single):
    net = discretise(single)
    r = Relaxer(net, single["settings"])
    assert r.step(10).iterations == 10
    assert not r.status.done


def test_tension_limit_matches_shallow_catenary():
    assert tension_limit(1e-4) == pytest.approx(10.2, abs=0.1)


def test_inversion_keeps_raised_pillars_in_place(model):
    model["pillars"] = [pillar("P1", 0, 0, 3), pillar("P2", 5, 0, 1)]
    model["chains"] = [chain("C1", "P1", "P2")]
    net, r = solved(model)
    roof = inverted(r.X)
    np.testing.assert_allclose(sorted(roof[net.fixed][:, 2]), [1.0, 3.0])
    assert roof[:, 2].max() > 3.0  # arches rise above their supports


def test_checks_summary(single):
    single["pillars"][0]["x"] = -1.0  # a pillar outside the 14 x 40 site
    net, r = solved(single)
    c = run_checks(single, net, r)
    assert c["converged"] and c["taut_chains"] == []
    assert c["outside_site_nodes"] >= 1
    assert c["min_clearance"] is not None and c["min_clearance"] > 0
    assert c["clearance_ok"] is False  # the arch is shorter than 2.5 m near the exclusion radius
    assert c["solved_slack"]["C1"] == pytest.approx(len(net.links) * 0.25 / 6.0, rel=1e-3)


def test_clearance_ignores_nodes_near_pillars(single):
    single["settings"]["clearance"]["pillar_exclusion_radius"] = 100.0
    net, r = solved(single)
    assert run_checks(single, net, r)["min_clearance"] is None


def test_solved_slack_reports_the_host_moving(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 2.5, 4)]
    model["chains"] = [chain("C1", "P1", "P2", 1.3), chain("C2", ("C1", 0.5), "P3", 1.1)]
    net, r = solved(model)
    c = run_checks(model, net, r)
    planned = next(e for e in net.report if e["kind"] == "chain" and e["chain"] == "C2")["actual_slack"]
    assert c["solved_slack"]["C2"] != pytest.approx(planned, abs=0.01)
