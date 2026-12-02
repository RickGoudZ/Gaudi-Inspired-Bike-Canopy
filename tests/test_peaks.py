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
