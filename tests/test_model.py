import copy

import pytest

from conftest import chain, pillar
from solver.model import ModelError, dumps, load, loads, save, validate


def test_round_trip_gives_identical_file(single, tmp_path):
    single["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.25, "magnitude": 20}]
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    save(single, first)
    save(load(first), second)
    assert first.read_bytes() == second.read_bytes()
    assert load(first) == single


@pytest.mark.parametrize("change, message", [
    (lambda m: m.pop("version"), "no version"),
    (lambda m: m.update(version=2), "Unsupported model version"),
    (lambda m: m.update(format="other"), "Not a gaudi-chains"),
    (lambda m: m["pillars"].append(pillar("P1", 9)), "Duplicate id"),
    (lambda m: m["chains"][0].update(slack_ratio=0.9), "slack_ratio"),
    (lambda m: m["chains"][0].update(start={"pillar": "nope"}), "unknown pillar"),
    (lambda m: m["chains"][0].update(start={"chain": "nope", "at": 0.5}), "unknown chain"),
    (lambda m: m["chains"][0].update(end={"pillar": "P1"}), "coinciding anchors"),
    (lambda m: m["point_weights"].append({"id": "W", "chain": "C1", "at": 1.5, "magnitude": 1}), "within"),
    (lambda m: m["point_weights"].append({"id": "W", "chain": "C9", "at": 0.5, "magnitude": 1}), "unknown chain"),
    (lambda m: m["point_weights"].append({"id": "W", "chain": "C1", "at": 0.5, "magnitude": -1}), "magnitude"),
    (lambda m: m["junction_optouts"].append({"chains": ["C1", "C9"]}), "opt-out"),
    (lambda m: m["settings"].update(link_length=0), "link_length"),
    (lambda m: m["pillars"][0].update(x=float("nan")), "finite"),
])
def test_rejected_with_a_clear_message(single, change, message):
    bad = copy.deepcopy(single)
    change(bad)
    with pytest.raises(ModelError, match=message):
        validate(bad)


def test_cyclic_anchoring_is_rejected(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5)]
    model["chains"] = [chain("C1", "P1", ("C2", 0.5)), chain("C2", "P2", ("C1", 0.5))]
    with pytest.raises(ModelError, match="Cyclic"):
        validate(model)


def test_bad_json_is_rejected():
    with pytest.raises(ModelError, match="Not valid JSON"):
        loads("{nope")


def test_dumps_is_stable(single):
    assert dumps(loads(dumps(single))) == dumps(single)
