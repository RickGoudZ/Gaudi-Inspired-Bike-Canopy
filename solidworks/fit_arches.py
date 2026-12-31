"""Turn the arch network of a canopy .blend into tangent arcs for SolidWorks.

    blender -b "<canopy>.blend" --disable-autoexec --python fit_arches.py -- arches.json

Reads the polyline object 'Gaudi_Inverted', splits it into its arches and fits each
planar arch with tangent arcs: three for a foot-to-foot arch (symmetric), two for a
foot-to-node half arch. End points and apex height stay exact, so the nodes meet.
Output is in SolidWorks axes (Y up), metres.
"""
import json
import sys

import bpy
import numpy as np


def read_arches():
    ob = bpy.data.objects["Gaudi_Inverted"]
    M = np.array(ob.matrix_world)
    P = np.array([p.co[:3] for p in ob.data.splines[0].points]) @ M[:3, :3].T + M[:3, 3]
    key = lambda p: tuple(np.round(p, 2))
    count = {}
    for p in P:
        count[key(p)] = count.get(key(p), 0) + 1
    brk = [i for i, p in enumerate(P) if abs(p[2]) < 1e-4 or count[key(p)] > 1]
    return [P[a:b + 1] for a, b in zip(brk, brk[1:]) if b > a]


def nelder_mead(f, x0, step, iters=1500):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * step[i] for i in range(n)]
    val = [f(p) for p in pts]
    for _ in range(iters):
        order = np.argsort(val)
        pts, val = [pts[i] for i in order], [val[i] for i in order]
        if val[-1] - val[0] < 1e-9:
            break
        c = np.mean(pts[:-1], axis=0)
        r = c + (c - pts[-1])
        fr = f(r)
        if fr < val[0]:
            e = c + 2 * (c - pts[-1])
            fe = f(e)
            pts[-1], val[-1] = (e, fe) if fe < fr else (r, fr)
        elif fr < val[-2]:
            pts[-1], val[-1] = r, fr
        else:
            k = c + 0.5 * (pts[-1] - c)
            fk = f(k)
            if fk < val[-1]:
                pts[-1], val[-1] = k, fk
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (p - pts[0]) for p in pts[1:]]
                val = [val[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(val))
    return pts[i], val[i]


# an arc is (centre, radius, start point, end point), in the arch's own (s, z) plane
def arc_mid(arc):
    c, r, a, b = arc
    m = (a + b) / 2 - c
    return c + r * m / np.linalg.norm(m)


def dist_to_arc(q, arc):
    c, r, a, b = arc
    mid = arc_mid(arc) - c
    half = np.arccos(np.clip(np.dot(a - c, mid) / r ** 2, -1, 1))
    v = q - c
    ang = np.arccos(np.clip(v @ mid / (np.linalg.norm(v, axis=1) * r), -1, 1))
    radial = np.abs(np.linalg.norm(v, axis=1) - r)
    ends = np.minimum(np.linalg.norm(q - a, axis=1), np.linalg.norm(q - b, axis=1))
    return np.where(ang <= half + 1e-9, radial, ends)


def max_error(q, arcs):
    return float(np.min([dist_to_arc(q, a) for a in arcs], axis=0).max())


def symmetric_arcs(S, H, th0, th1):
    """arch (0,0)-(S,0) with apex height H, three tangent arcs mirrored about mid span.

    th0 is the tangent angle at the foot, th1 where the end arc meets the crown arc.
    Both radii follow from ending exactly at the apex with a horizontal tangent.
    """
    if not (0 < th1 < th0 - 1e-3 and th0 < np.pi * 0.6):
        return None
    D = np.array([[np.sin(th0) - np.sin(th1), np.sin(th1)],
                  [np.cos(th1) - np.cos(th0), 1 - np.cos(th1)]])
    R1, R2 = np.linalg.solve(D, [S / 2, H])
    if R1 <= 0 or R2 <= 0:
        return None
    foot = np.array([0.0, 0.0])
    c1 = R1 * np.array([np.sin(th0), -np.cos(th0)])
    T = c1 + R1 * np.array([-np.sin(th1), np.cos(th1)])
    c2 = np.array([S / 2, H - R2])
    mir = lambda p: np.array([S - p[0], p[1]])
    return [(c1, R1, foot, T), (c2, R2, T, mir(T)), (mir(c1), R1, mir(T), mir(foot))]


def fit_symmetric(q, S, H):
    def cost(x):
        arcs = symmetric_arcs(S, H, *x)
        return 1e3 if arcs is None else max_error(q, arcs)

    t = np.arctan2(q[2, 1], q[2, 0])
    starts = [(t + dt, (t + dt) * f) for dt in (-0.1, 0.0, 0.1, 0.2) for f in (0.3, 0.45, 0.6, 0.75)]
    x, err = nelder_mead(cost, min(starts, key=cost), (0.05, 0.05))
    x, err = nelder_mead(cost, x, (0.01, 0.01))
    return symmetric_arcs(S, H, *x), err


def biarc(P0, P1, th0, th1, ratio):
    t0 = np.array([np.cos(th0), np.sin(th0)])
    t1 = np.array([np.cos(th1), np.sin(th1)])
    v = P1 - P0
    a = 2 * ratio * (t0 @ t1 - 1)
    b = -2 * v @ (t0 + ratio * t1)
    c = v @ v
    if abs(a) < 1e-12:
        return None
    disc = b * b - 4 * a * c
    if disc < 0:
        return None
    roots = [r for r in ((-b + s * np.sqrt(disc)) / (2 * a) for s in (1, -1)) if r > 0]
    if not roots:
        return None
    d0 = min(roots)
    d1 = ratio * d0
    J = (d1 * (P0 + d0 * t0) + d0 * (P1 - d1 * t1)) / (d0 + d1)
    arcs = []
    for P, t, A, B in ((P0, t0, P0, J), (P1, -t1, J, P1)):
        n = np.array([-t[1], t[0]])
        w = J - P
        den = 2 * w @ n
        if abs(den) < 1e-12:
            return None
        k = w @ w / den
        arcs.append((P + n * k, abs(k), A, B))
    return arcs


def fit(q):
    """q: the arch as (s, z) points from (0, 0)"""
    S, zend = q[-1]
    if abs(zend) < 1e-3:                                    # foot to foot
        return fit_symmetric(q, S, q[:, 1].max())
    P0, P1 = q[0], q[-1]
    d0, d1 = q[2] - q[0], q[-1] - q[-3]

    def cost(x):
        arcs = biarc(P0, P1, x[0], x[1], np.exp(x[2]))
        return 1e3 if arcs is None else max_error(q, arcs)

    x0 = (np.arctan2(d0[1], d0[0]), np.arctan2(d1[1], d1[0]), 0.0)
    x, err = nelder_mead(cost, x0, (0.1, 0.1, 0.3))
    x, err = nelder_mead(cost, x, (0.02, 0.02, 0.05))
    return biarc(P0, P1, x[0], x[1], np.exp(x[2])), err


def arch_type(S, q):
    if q[-1, 1] > 1e-3:
        return "Half arch %.2f m span, node at %.2f m" % (S, q[-1, 1])
    return "Arch %.2f m span, %.2f m high" % (S, q[:, 1].max())


def main():
    out_path = sys.argv[sys.argv.index("--") + 1]
    result = []
    for s in read_arches():
        if s[0, 2] > s[-1, 2] + 1e-3:          # half arches start at their foot
            s = s[::-1]
        a, b = s[0], s[-1]
        u = b[:2] - a[:2]
        S = np.linalg.norm(u)
        u = u / S
        q = np.c_[(s[:, :2] - a[:2]) @ u, s[:, 2] - a[2]]
        off = np.abs((s[:, :2] - a[:2]) @ np.array([-u[1], u[0]])).max()
        assert off < 1e-3, "arch is not planar"
        arcs, err = fit(q)

        def world(p):                           # (s, z) -> SolidWorks (x, y up, z)
            xy = a[:2] + u * p[0]
            return [round(float(v), 7) for v in (xy[0], a[2] + p[1], -xy[1])]

        length = 0.0
        out_arcs = []
        for arc in arcs:
            c, r, p0, p1 = arc
            mid = arc_mid(arc)
            half = np.arccos(np.clip(np.dot(p0 - c, mid - c) / r ** 2, -1, 1))
            length += 2 * half * r
            out_arcs.append(dict(start=world(p0), mid=world(mid), end=world(p1), radius=round(float(r), 4)))
        result.append(dict(type=arch_type(S, q), a=world(q[0]), b=world(q[-1]),
                           length=round(float(length), 3), error_mm=round(err * 1000, 1), arcs=out_arcs))
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1)
    seen = {}
    for r in result:
        seen.setdefault(r["type"], []).append(r)
    for name, rs in seen.items():
        print("TYPE %-44s qty=%d length=%.3f m max_dev=%.1f mm radii=%s" % (
            name, len(rs), rs[0]["length"], max(r["error_mm"] for r in rs),
            [a["radius"] for a in rs[0]["arcs"]]))
    print("ARCHES", len(result), "total %.2f m" % sum(r["length"] for r in result))


main()
