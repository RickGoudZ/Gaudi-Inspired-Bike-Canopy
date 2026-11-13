"""Write the Python solver's results as JSON fixtures for the TypeScript port's parity tests."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import solver
from solver import discretise, dumps, run_checks, solve
from solver.model import new_model
from example_roof import example_roof

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "web" / "tests" / "fixtures"


def pillar(pid, x, y=0.0, z=0.0):
    return {"id": pid, "x": float(x), "y": float(y), "z": float(z)}


def chain(cid, start, end, slack=1.15):
    anchor = lambda a: {"pillar": a} if isinstance(a, str) else {"chain": a[0], "at": a[1]}
    return {"id": cid, "start": anchor(start), "end": anchor(end), "slack_ratio": slack}


def plain(v):
    """numpy -> plain Python."""
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return plain(v.tolist())
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


def _single(slack=1.15, z2=0.0):
    m = new_model()
    m["pillars"] = [pillar("P1", 0), pillar("P2", 5, 0, z2)]
    m["chains"] = [chain("C1", "P1", "P2", slack)]
    return m


def _crossing():
    m = new_model()
    m["pillars"] = [pillar("A", 0, 2.5), pillar("B", 5, 2.5), pillar("C", 2.5, 0), pillar("D", 2.5, 5)]
    m["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D")]
    return m


def _weighted():
    m = _single()
    m["point_weights"] = [{"id": "W1", "chain": "C1", "at": 0.25, "magnitude": 20.0}]
    return m


def _anchored_rib():
    m = new_model()
    m["pillars"] = [pillar("P1", 0), pillar("P2", 5), pillar("P3", 2.5, 4)]
    m["chains"] = [chain("C1", "P1", "P2"), chain("C2", ("C1", 0.5), "P3", 1.1)]
    return m


def _optout():
    m = _crossing()
    m["junction_optouts"] = [{"chains": ["C2", "C1"]}]
    return m


def _three_way():
    m = new_model()
    m["pillars"] = [pillar("A", 0, 2.5), pillar("B", 5, 2.5), pillar("C", 2.5, 0),
                    pillar("D", 2.5, 5), pillar("E", 0, 0), pillar("F", 5, 5)]
    m["chains"] = [chain("C1", "A", "B"), chain("C2", "C", "D"), chain("C3", "E", "F")]
    return m


CASES = {
    "single": _single,
    "weighted": _weighted,
    "anchored_rib": _anchored_rib,
    "crossing": _crossing,
    "crossing_optout": _optout,
    "three_way": _three_way,
    "taut": lambda: _single(slack=1.0),
    "raised_pillar": lambda: _single(z2=1.5),
    "roof": lambda: example_roof(8),
}


def build(name, model):
    net = discretise(model)
    r = solve(net, model["settings"])
    def junction_status(e):
        # discretise sets opted_out, or "blocked" when a merge was refused; "merged" only marks joining an existing junction.
        return "opted_out" if e["opted_out"] else "skipped" if "blocked" in e else "merged"

    junctions = [{"node": int(net.chain_nodes[e["chains"][0]][e["nodes"][0]]), "chains": e["chains"],
                  "status": junction_status(e)}
                 for e in net.report if e["kind"] == "junction"]
    return plain({
        "name": name,
        "model": model,
        "model_text": dumps(model),
        "network": {
            "n_nodes": len(net.X0),
            "links": net.links,
            "chain_nodes": net.chain_nodes,
            "fixed": net.fixed,
            "load": net.load,
            "X0": net.X0,
            "warnings": [e["message"] for e in net.report if e["kind"] == "warning"],
            "junctions": junctions,
        },
        "result": {
            "X": r.X,
            "converged": r.status.converged,
            "taut": r.status.taut,
            "checks": run_checks(model, net, r),
        },
    })


def build_all():
    return {name: build(name, make()) for name, make in CASES.items()}


if __name__ == "__main__":
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for name, data in build_all().items():
        (FIXTURE_DIR / f"{name}.json").write_text(json.dumps(data, indent=1) + "\n")
        print("wrote", name)
