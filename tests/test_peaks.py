import numpy as np

from conftest import chain, pillar
from solver.peaks import peaks, solve_to_peaks, tolerance


def test_single_chain_reaches_its_peak(single):
    single["chains"][0]["peak_height"] = 1.5
    net, relaxer, misses = solve_to_peaks(single)
    assert not misses
    assert abs(peaks(net, relaxer.X)["C1"] - 1.5) <= tolerance(single["settings"])


def test_group_members_with_one_peak_match(model):
    """Two equal spans with the same target end with the same slack: the modular repeat."""
    model["pillars"] = [pillar("A", 0), pillar("B", 5), pillar("C", 0, 3), pillar("D", 5, 3)]
    model["chains"] = [dict(chain("C1", "A", "B"), peak_height=1.2, group="side"),
                       dict(chain("C2", "C", "D"), peak_height=1.2, group="side")]
    solve_to_peaks(model)
    assert model["chains"][0]["slack_ratio"] == model["chains"][1]["slack_ratio"]


def test_chain_between_two_chains_loads_both_hosts(model):
    """No pillar at a chain-to-chain end; the hosts sag under its weight, so their arches rise."""
    model["pillars"] = [pillar("A", 0), pillar("B", 6), pillar("C", 0, 3), pillar("D", 6, 3)]
    model["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D")]
    net, relaxer, _ = solve_to_peaks(model)
    before = peaks(net, relaxer.X)
    model["chains"].append(chain("C3", ("C1", 0.5), ("C2", 0.5), 1.3))
    net, relaxer, _ = solve_to_peaks(model)
    after = peaks(net, relaxer.X)
    assert net.fixed.sum() == 4
    assert after["C1"] > before["C1"] + 0.01 and after["C2"] > before["C2"] + 0.01


def test_graded_links_follow_min_max_and_spread(single):
    from solver.discretise import discretise

    single["settings"]["grading"] = {"min": 0.1, "max": 0.4, "spread": 0.5, "short_ends": True}
    net = discretise(single)
    rest = net.rest
    assert rest[0] < 0.12 and rest[-1] < 0.12 and abs(rest[len(rest) // 2] - 0.4) < 1e-9
    assert abs(rest.sum() - 1.15 * 5) < 0.4  # whole links: within one link of the asked length
    single["settings"]["grading"]["short_ends"] = False
    flipped = discretise(single).rest
    assert flipped[0] > 0.38 and flipped[len(flipped) // 2] < 0.1 + 1e-9
    _, relaxer, _ = solve_to_peaks(single)
    assert relaxer.status.converged


def test_node_chain_rise_is_square_to_its_chord_and_follows_its_hosts(model):
    from solver.peaks import rises

    model["pillars"] = [pillar("A", 0), pillar("B", 6), pillar("C", 0, 3, 1.0), pillar("D", 6, 3, 1.0)]
    model["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D"),
                       dict(chain("C3", ("C1", 0.5), ("C2", 0.5)), rise=1.3)]
    net, relaxer, misses = solve_to_peaks(model)
    assert not misses and abs(rises(net, relaxer.X)["C3"] - 1.3) <= tolerance(model["settings"])
    model["pillars"][3]["z"] = 2.0  # a host end moves: the node chain moves with it and keeps its rise
    net, relaxer, misses = solve_to_peaks(model)
    assert not misses and abs(rises(net, relaxer.X)["C3"] - 1.3) <= tolerance(model["settings"])


def test_weights_act_on_the_hanging_shape_before_inversion(single):
    """Loads deform the hanging chain; the roof is only its mirror image afterwards."""
    from solver.checks import inverted
    from solver.discretise import discretise
    from solver.relax import solve

    plain = solve(discretise(single), single["settings"]).X
    single["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.5, "magnitude": 20}]
    loaded = solve(discretise(single), single["settings"]).X
    mid = len(plain) // 2
    assert loaded[mid, 2] < plain[mid, 2] - 0.01  # sags further down while hanging
    assert (inverted(loaded)[:, 2] == -loaded[:, 2]).all()


def test_higher_targets_always_end_higher(model):
    model["pillars"] = [pillar("A", 0), pillar("B", 6)]
    reached = []
    for target in (2.0, 2.03, 2.06, 2.1):
        model["chains"] = [dict(chain("C1", "A", "B"), peak_height=target)]
        net, relaxer, misses = solve_to_peaks(model)
        reached.append(peaks(net, relaxer.X)["C1"])
        assert not misses and abs(reached[-1] - target) <= tolerance(model["settings"])
    assert reached == sorted(reached) and len(set(reached)) == 4


def test_group_members_of_different_span_reach_the_same_height(model):
    model["pillars"] = [pillar("A", 0), pillar("B", 6), pillar("C", 0, 4), pillar("D", 4.5, 4)]
    model["chains"] = [dict(chain("C1", "A", "B"), peak_height=2.2, group="side"),
                       dict(chain("C2", "C", "D"), peak_height=2.2, group="side")]
    net, relaxer, misses = solve_to_peaks(model)
    top = peaks(net, relaxer.X)
    assert not misses and abs(top["C1"] - 2.2) <= 0.002 and abs(top["C2"] - 2.2) <= 0.002


def _hosts(model):
    model["pillars"] = [pillar("A", 0), pillar("B", 6), pillar("C", 0, 3), pillar("D", 6, 3)]
    model["chains"] = [dict(chain("C1", "A", "B"), peak_height=2.0), dict(chain("C2", "C", "D"), peak_height=2.0)]
    return solve_to_peaks(model)


def test_post_solve_node_chain_at_rise_zero_is_straight_between_solved_nodes(model):
    from solver.discretise import discretise
    from solver.peaks import rises

    net, relaxer, _ = _hosts(model)
    model["chains"].append(dict(chain("C3", ("C1", 0.3), ("C2", 0.3), 1.0), rise=0.0))
    # It starts on the straight line between the hosts' solved nodes, not their unsolved ones (no snap-back).
    start = discretise(model, (net, relaxer.X))
    ids = start.chain_nodes["C3"]
    a = relaxer.X[net.chain_nodes["C1"][round(0.3 * (len(net.chain_nodes["C1"]) - 1))]]
    b = relaxer.X[net.chain_nodes["C2"][round(0.3 * (len(net.chain_nodes["C2"]) - 1))]]
    inner = start.X0[ids[1:-1]]
    off_line = np.linalg.norm(np.cross(inner - a, b - a), axis=1) / np.linalg.norm(b - a)
    assert off_line.max() < 1e-9 and abs(start.rest[[i for i, c in enumerate(start.link_owner) if c == "C3"]].sum() - np.linalg.norm(b - a)) < 1e-9
    net, relaxer, misses = solve_to_peaks(model, (net, relaxer))
    assert "C3" not in relaxer.status.taut and "C3" not in misses
    assert rises(net, relaxer.X)["C3"] < 0.002  # stays straight after the hosts settle under its weight


def test_small_rise_steps_each_show(model):
    from solver.peaks import rises

    net, relaxer, _ = _hosts(model)
    model["chains"].append(dict(chain("C3", ("C1", 0.5), ("C2", 0.5), 1.0), rise=0.0))
    reached = []
    for r in (0.1, 0.13, 0.16, 0.2):  # below ~0.08 m even a taut, weighted chain sags more here
        model["chains"][2]["rise"] = r
        net, relaxer, misses = solve_to_peaks(model, (net, relaxer))
        reached.append(rises(net, relaxer.X)["C3"])
        assert not misses and abs(reached[-1] - r) <= 0.002, (r, reached)
    assert reached == sorted(reached)


def test_reverting_gives_the_first_result_again(model):
    net, a_relaxer, _ = _hosts(model)
    first = peaks(net, a_relaxer.X)
    for target in (3.0, 2.0):  # configuration B, then back to A
        for c in model["chains"]:
            c["peak_height"] = target
        net, relaxer, _ = solve_to_peaks(model)
    assert all(abs(peaks(net, relaxer.X)[c] - first[c]) <= 0.002 for c in first)
    assert np.allclose(relaxer.X, a_relaxer.X, atol=0.01)
