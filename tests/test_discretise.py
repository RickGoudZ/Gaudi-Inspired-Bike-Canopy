import numpy as np
import pytest

from conftest import chain, pillar
from solver.discretise import discretise, snap


def warnings(net):
    return [r["message"] for r in net.report if r["kind"] == "warning"]


def test_single_chain_counts_and_actual_slack(single):
    net = discretise(single)
    # 1.15 * 5 / 0.25 = 23 links
    assert len(net.links) == 23
    assert len(net.X0) == 24
    assert net.fixed.sum() == 2
    entry = next(r for r in net.report if r["kind"] == "chain")
    assert entry["links"] == 23
    assert entry["actual_slack"] == pytest.approx(23 * 0.25 / 5)
    assert np.all(net.rest == 0.25)


def test_link_count_rounds_and_reports_actual_slack(single):
    single["chains"][0]["slack_ratio"] = 1.11  # 22.2 links -> 22
    entry = next(r for r in discretise(single).report if r["kind"] == "chain")
    assert entry["links"] == 22
    assert entry["actual_slack"] == pytest.approx(1.1)


def test_self_weight_is_half_a_link_per_attached_link(single):
    net = discretise(single)
    free = ~net.fixed
    assert np.all(net.load[free] == 1.0)
    assert np.all(net.load[net.fixed] == 0.5)


def test_hanging_frame_flips_pillar_z(model):
    model["pillars"] = [pillar("P1", 0, 0, 3), pillar("P2", 5, 0, 1)]
    model["chains"] = [chain("C1", "P1", "P2")]
    net = discretise(model)
    assert sorted(net.X0[net.fixed][:, 2]) == [-3, -1]


def test_snap_rounds_half_up_not_to_even():
    assert snap(0.5, 1) == 1
    assert snap(0.5, 5) == 3
    assert snap(0.25, 2) == 1


def test_weight_snaps_to_node_and_adds_load(single):
    single["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.25, "magnitude": 20}]
    net = discretise(single)
    entry = next(r for r in net.report if r["kind"] == "weight")
    assert entry["node"] == snap(0.25, 23)
    assert net.load[net.chain_nodes["C1"][entry["node"]]] == 21.0


def test_weight_on_pillar_warns_and_has_no_effect(single):
    single["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.0, "magnitude": 20}]
    net = discretise(single)
    assert any("no effect" in w for w in warnings(net))
    assert net.load.max() == 1.0


def test_shared_pillar_is_one_node_and_not_a_junction(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 0, 5)]
    model["chains"] = [chain("C1", "P1", "P2"), chain("C2", "P1", "P3")]
    net = discretise(model)
    assert net.fixed.sum() == 3
    assert net.chain_nodes["C1"][0] == net.chain_nodes["C2"][0]
    assert not [r for r in net.report if r["kind"] == "junction"]


def test_chain_anchored_on_chain_shares_the_host_node(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 2.5, 5)]
    model["chains"] = [chain("C2", ("C1", 0.5), "P3", 1.1), chain("C1", "P1", "P2")]  # host listed second
    net = discretise(model)
    host_node = net.chain_nodes["C1"][snap(0.5, 23)]
    assert net.chain_nodes["C2"][0] == host_node
    assert len(net.node_owner[host_node]) == 2


def test_crossing_chains_merge_into_one_junction(crossing):
    net = discretise(crossing)
    i, j = snap(0.5, 23), snap(0.5, 23)
    assert net.chain_nodes["C1"][i] == net.chain_nodes["C2"][j]
    assert net.load[net.chain_nodes["C1"][i]] == 2.0
    assert [r["chains"] for r in net.report if r["kind"] == "junction"] == [["C1", "C2"]]


def test_opt_out_keeps_chains_separate_but_lists_the_crossing(crossing):
    crossing["junction_optouts"] = [{"chains": ["C2", "C1"]}]
    net = discretise(crossing)
    assert not set(net.chain_nodes["C1"]) & set(net.chain_nodes["C2"])
    assert [r["opted_out"] for r in net.report if r["kind"] == "junction"] == [True]


def test_three_way_crossing_merges_and_warns(model):
    model["pillars"] = [pillar("A", 0, 2.5), pillar("B", 5, 2.5), pillar("C", 2.5, 0),
                        pillar("D", 2.5, 5), pillar("E", 0, 0), pillar("F", 5, 5)]
    model["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D"), chain("C3", "E", "F")]
    net = discretise(model)
    middle = net.chain_nodes["C1"][snap(0.5, 23)]
    assert middle in net.chain_nodes["C2"] and middle in net.chain_nodes["C3"]
    assert len(net.node_owner[middle]) == 3
    assert any("existing junction" in w for w in warnings(net))


def test_merge_never_joins_two_nodes_of_one_chain(model):
    """Three chains crossing close together, each pair snapping to different nodes of the third."""
    model["settings"]["link_length"] = 1.0
    model["pillars"] = [pillar("A", 0, -0.5), pillar("B", 10, 0.4), pillar("C", 0, 0.4), pillar("D", 10, -0.4),
                        pillar("E", 4.2, -5), pillar("F", 4.8, 5)]
    model["chains"] = [chain("C1", "A", "B", 1.0), chain("C2", "C", "D", 1.0), chain("C3", "E", "F", 1.0)]
    net = discretise(model)
    assert any("two nodes of chain" in w for w in warnings(net))
    for cid, ids in net.chain_nodes.items():
        assert len(set(ids)) == len(ids), f"{cid} folded onto itself"
    assert np.all(net.links[:, 0] != net.links[:, 1])


def test_crossing_that_would_join_two_pillars_is_skipped(model):
    # Both chains cross right next to their first pillars, so both snap onto pillar nodes.
    model["settings"]["link_length"] = 1.0
    model["pillars"] = [pillar("A", 0, 0), pillar("B", 10, 0), pillar("C", 0.1, -0.1), pillar("D", 0.1, 10)]
    model["chains"] = [chain("C1", "A", "B", 1.0), chain("C2", "C", "D", 1.0)]
    net = discretise(model)
    assert net.fixed.sum() == 4
    assert any("two different pillars" in w for w in warnings(net))


def test_junction_starts_at_average_of_merged_nodes(model):
    model["pillars"] = [pillar("A", 0, 2.5, 1), pillar("B", 5, 2.5, 1), pillar("C", 2.5, 0, 3), pillar("D", 2.5, 5, 3)]
    model["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D")]
    net = discretise(model)
    # Hanging frame: lines at z = -1 and z = -3, so the merged node starts between them.
    assert net.X0[net.chain_nodes["C1"][snap(0.5, 23)], 2] == pytest.approx(-2.0)


def test_anchors_picked_on_one_node_at_different_times_share_it(model):
    """Two chains hooked to the same host node, stored with slightly different stations (ADR 0010)."""
    model["pillars"] = [pillar("A", 0), pillar("B", 20), pillar("C", 10, 8), pillar("D", 10, -8)]
    model["chains"] = [chain("C1", "A", "B"),
                       chain("C2", ("C1", 0.5), "C"), chain("C3", ("C1", 0.505495), "D")]
    for slack in (1.10, 1.11, 1.12, 1.13, 1.14):  # host counts change; the two must never split
        model["chains"][0]["slack_ratio"] = slack
        net = discretise(model)
        assert net.chain_nodes["C2"][0] == net.chain_nodes["C3"][0]


def test_anchors_on_neighbouring_nodes_stay_apart(model):
    model["pillars"] = [pillar("A", 0), pillar("B", 5), pillar("C", 2.5, 4), pillar("D", 2.5, -4)]
    model["chains"] = [chain("C1", "A", "B"), chain("C2", ("C1", 11 / 23), "C"), chain("C3", ("C1", 12 / 23), "D")]
    net = discretise(model)
    assert net.chain_nodes["C2"][0] != net.chain_nodes["C3"][0]
