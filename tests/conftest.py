import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from solver.model import new_model


def pillar(pid, x, y=0.0, z=0.0):
    return {"id": pid, "x": float(x), "y": float(y), "z": float(z)}


def chain(cid, start, end, slack=1.15):
    anchor = lambda a: {"pillar": a} if isinstance(a, str) else {"chain": a[0], "at": a[1]}
    return {"id": cid, "start": anchor(start), "end": anchor(end), "slack_ratio": slack}


@pytest.fixture
def model():
    return new_model()


@pytest.fixture
def single(model):
    model["pillars"] = [pillar("P1", 0), pillar("P2", 5)]
    model["chains"] = [chain("C1", "P1", "P2")]
    return model


@pytest.fixture
def crossing(model):
    """Two chains crossing in plan at their middles."""
    model["pillars"] = [pillar("A", 0, 2.5), pillar("B", 5, 2.5), pillar("C", 2.5, 0), pillar("D", 2.5, 5)]
    model["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D")]
    return model
