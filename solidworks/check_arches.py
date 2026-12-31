"""Check arches.json: arcs chain, meet tangentially, and the end points are exact."""
import json

import numpy as np


def centre(a, m, b):
    u, v = m - a, b - a
    n = np.cross(u, v)
    return a + (u @ u * np.cross(v, n) + v @ v * np.cross(n, u)) / (2 * n @ n)


arches = json.load(open("arches.json"))
worst_gap = worst_angle = 0.0
for arch in arches:
    arcs = [{k: np.array(v) for k, v in a.items() if k != "radius"} for a in arch["arcs"]]
    worst_gap = max(worst_gap, np.linalg.norm(arcs[0]["start"] - arch["a"]), np.linalg.norm(arcs[-1]["end"] - arch["b"]))
    for p, q in zip(arcs, arcs[1:]):
        worst_gap = max(worst_gap, np.linalg.norm(p["end"] - q["start"]))
        j = p["end"]
        r1 = j - centre(p["start"], p["mid"], p["end"])
        r2 = j - centre(q["start"], q["mid"], q["end"])
        sin = np.linalg.norm(np.cross(r1, r2)) / (np.linalg.norm(r1) * np.linalg.norm(r2))
        worst_angle = max(worst_angle, np.degrees(np.arcsin(min(1.0, sin))))
print("arches", len(arches), "worst gap mm", round(worst_gap * 1000, 4), "worst kink deg", round(float(worst_angle), 3))
assert len(arches) == 17 and worst_gap < 1e-5 and worst_angle < 0.05
