"""The committed TypeScript parity fixtures must match what the Python solver produces now."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import write_fixtures

TOL = 1e-9
FLOAT_PATHS = (("result", "X"), ("network", "X0"), ("network", "load"), ("result", "checks"))


def close(a, b, path=()):
    """Equal; floats under the numeric paths within TOL, everything else exact."""
    numeric = any(path[:len(p)] == p for p in FLOAT_PATHS)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], path + (k,)) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, path) for x, y in zip(a, b))
    if numeric and isinstance(a, float) and isinstance(b, float):
        return a == b or abs(a - b) <= TOL or (math.isnan(a) and math.isnan(b))
    return a == b and type(a) is type(b)


def test_fixtures_are_current():
    built = write_fixtures.build_all()
    assert set(built) == {"single", "weighted", "anchored_rib", "crossing", "crossing_optout",
                          "three_way", "taut", "raised_pillar", "roof"}
    for name, data in built.items():
        path = write_fixtures.FIXTURE_DIR / f"{name}.json"
        assert path.exists(), f"{path} missing: run python tests/write_fixtures.py"
        committed = json.loads(path.read_text())
        assert close(json.loads(json.dumps(data)), committed), f"{name} is stale: run python tests/write_fixtures.py"
