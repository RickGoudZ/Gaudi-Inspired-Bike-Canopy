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
