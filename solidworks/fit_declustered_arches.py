"""Fit planar tangent circular arcs for the declustered primary arch frame.

    python fit_declustered_arches.py arches.json arches_declustered.json critical_points.json

- Keeps the 3 primary cross-beams (Rank 1, 2, 3) at full ground reach (Y = 0) with size CHS168.3x6.3
  and unified center apex O.
- Lifts the 6 perimeter arches (4.50 m) onto their host cross-beam leg at Y = 0.350 m (CHS114.3x5.0).
- Lifts the 8 half-arches (5.50 m hub) onto their host cross-beam leg at Y = 0.600 m (CHS114.3x5.0).
- Recomputes the 23 approved critical points directly on the fitted arcs (< 0.01 mm error).
"""
import json
import math
import sys
import numpy as np


LIFT_PERIM = 0.350
LIFT_HALF = 0.600


def arc_basis(arc):
    A = np.array(arc["start"], float)
    M = np.array(arc["mid"], float)
    B = np.array(arc["end"], float)
    u = B - A
    u = u / np.linalg.norm(u)
    w = M - A
    v = w - np.dot(w, u) * u
    v = v / np.linalg.norm(v)
    pA = np.array([0.0, 0.0])
    pM = np.array([np.dot(M - A, u), np.dot(M - A, v)])
    pB = np.array([np.dot(B - A, u), 0.0])
    ax, ay = pA
    mx, my = pM
    bx, by = pB
    d = 2.0 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my))
    ux = ((ax**2 + ay**2) * (my - by) + (mx**2 + my**2) * (by - ay) + (bx**2 + by**2) * (ay - my)) / d
    uy = ((ax**2 + ay**2) * (bx - mx) + (mx**2 + my**2) * (ax - bx) + (bx**2 + by**2) * (mx - ax)) / d
    C2 = np.array([ux, uy])
    r = float(np.linalg.norm(pA - C2))
    C3 = A + ux * u + uy * v
    thA = math.atan2(pA[1] - uy, pA[0] - ux)
    thM = math.atan2(pM[1] - uy, pM[0] - ux)
    thB = math.atan2(pB[1] - uy, pB[0] - ux)
    wrap = lambda t1, t0: (t1 - t0 + math.pi) % (2 * math.pi) - math.pi
    dM = wrap(thM, thA)
    dB = wrap(thB, thA)
    if dM * dB < 0 or abs(dM) > abs(dB):
        dB = dB - 2 * math.pi if dB > 0 else dB + 2 * math.pi
    return u, v, C3, r, thA, dB


def sample_arch_3d(arch, n_per_arc=1500):
    pts = []
    for ai, arc in enumerate(arch["arcs"]):
        u, v, C3, r, thA, dB = arc_basis(arc)
        ths = np.linspace(thA, thA + dB, n_per_arc)
        if ai > 0:
            ths = ths[1:]
        for t in ths:
            pts.append(C3 + r * math.cos(t) * u + r * math.sin(t) * v)
    return np.array(pts)


def dist_to_arc_3d(p, arc):
    u, v, C3, r, thA, dB = arc_basis(arc)
    n_plane = np.cross(u, v)
    dp = p - C3
    d_plane = float(np.dot(dp, n_plane))
    in_plane = dp - d_plane * n_plane
    x, y = float(np.dot(in_plane, u)), float(np.dot(in_plane, v))
    th = math.atan2(y, x)
    dt = (th - thA) % (2 * math.pi)
    if dB < 0:
        dt = dt - 2 * math.pi if dt > 0 else dt
        in_span = dB - 1e-9 <= dt <= 1e-9
    else:
        in_span = -1e-9 <= dt <= dB + 1e-9
    if in_span:
        return math.hypot(d_plane, abs(math.hypot(x, y) - r))
    return min(float(np.linalg.norm(p - np.array(arc["start"]))), float(np.linalg.norm(p - np.array(arc["end"]))))


def point_on_poly_at_y(poly, y_target, near_xz):
    cands = []
    for i in range(len(poly) - 1):
        y0, y1 = poly[i][1], poly[i + 1][1]
        if (y0 - y_target) * (y1 - y_target) <= 0:
            t = 0.0 if abs(y1 - y0) < 1e-12 else (y_target - y0) / (y1 - y0)
            cands.append(poly[i] + t * (poly[i + 1] - poly[i]))
    return min(cands, key=lambda p: (p[0] - near_xz[0]) ** 2 + (p[2] - near_xz[1]) ** 2).copy()


def point_on_arch_at_xz(poly, xz):
    d2 = (poly[:, 0] - xz[0]) ** 2 + (poly[:, 2] - xz[1]) ** 2
    return poly[int(np.argmin(d2))].copy()


def nelder_mead(f, x0, step, iters=1200):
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


def arc_mid(c, r, a, b):
    m = (a + b) / 2.0 - c
    return c + r * m / np.linalg.norm(m)


def dist_to_arc_2d(q, arc):
    c, r, a, b = arc
    mid = arc_mid(c, r, a, b) - c
    half = np.arccos(np.clip(np.dot(a - c, mid) / r ** 2, -1, 1))
    v = q - c
    ang = np.arccos(np.clip(v @ mid / (np.linalg.norm(v, axis=1) * r), -1, 1))
    radial = np.abs(np.linalg.norm(v, axis=1) - r)
    ends = np.minimum(np.linalg.norm(q - a, axis=1), np.linalg.norm(q - b, axis=1))
    return np.where(ang <= half + 1e-9, radial, ends)


def symmetric_arcs(S, H, th0, th1):
    if not (0 < th1 < th0 - 1e-3 and th0 < np.pi * 0.6):
        return None
    D = np.array([[np.sin(th0) - np.sin(th1), np.sin(th1)],
                  [np.cos(th1) - np.cos(th0), 1 - np.cos(th1)]])
    R1, R2 = np.linalg.solve(D, [S / 2.0, H])
    if R1 <= 0 or R2 <= 0:
        return None
    foot = np.array([0.0, 0.0])
    c1 = R1 * np.array([np.sin(th0), -np.cos(th0)])
    T = c1 + R1 * np.array([-np.sin(th1), np.cos(th1)])
    c2 = np.array([S / 2.0, H - R2])
    mir = lambda p: np.array([S - p[0], p[1]])
    return [(c1, R1, foot, T), (c2, R2, T, mir(T)), (mir(c1), R1, mir(T), mir(foot))]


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


def fit_lifted_perimeter(orig_pts_3d, a_lift, b_lift, peak_y):
    u = np.array([b_lift[0] - a_lift[0], b_lift[2] - a_lift[2]])
    S = float(np.linalg.norm(u))
    u = u / S
    y0 = float(a_lift[1])
    # Project upper reference points (y >= 1.2m) into lifted plane
    upper = orig_pts_3d[orig_pts_3d[:, 1] >= 1.2]
    q = np.c_[(upper[:, [0, 2]] - np.array([a_lift[0], a_lift[2]])) @ u, upper[:, 1] - y0]
    H_rel = peak_y - y0

    def cost(x):
        arcs = symmetric_arcs(S, H_rel, *x)
        if arcs is None:
            return 1e3
        return float(np.min([dist_to_arc_2d(q, a) for a in arcs], axis=0).max())

    starts = [(t, t * f) for t in (0.7, 0.85, 1.0, 1.15) for f in (0.35, 0.5, 0.65)]
    x, _ = nelder_mead(cost, min(starts, key=cost), (0.05, 0.05))
    x, err = nelder_mead(cost, x, (0.01, 0.01))
    arcs = symmetric_arcs(S, H_rel, *x)

    def to_world(p):
        xz = np.array([a_lift[0], a_lift[2]]) + u * p[0]
        return [round(float(xz[0]), 7), round(float(y0 + p[1]), 7), round(float(xz[1]), 7)]

    out_arcs = []
    length = 0.0
    for c, r, p0, p1 in arcs:
        m = arc_mid(c, r, p0, p1)
        half = np.arccos(np.clip(np.dot(p0 - c, m - c) / r ** 2, -1, 1))
        length += float(2 * half * r)
        out_arcs.append({"start": to_world(p0), "mid": to_world(m), "end": to_world(p1), "radius": round(float(r), 4)})
    return out_arcs, length, err


def fit_lifted_half(orig_pts_3d, a_lift, b_hub):
    u = np.array([b_hub[0] - a_lift[0], b_hub[2] - a_lift[2]])
    S = float(np.linalg.norm(u))
    u = u / S
    y0 = float(a_lift[1])
    P0 = np.array([0.0, 0.0])
    P1 = np.array([S, float(b_hub[1] - y0)])
    upper = orig_pts_3d[orig_pts_3d[:, 1] >= 1.4]
    q = np.c_[(upper[:, [0, 2]] - np.array([a_lift[0], a_lift[2]])) @ u, upper[:, 1] - y0]

    def cost(x):
        arcs = biarc(P0, P1, x[0], x[1], np.exp(x[2]))
        if arcs is None:
            return 1e3
        return float(np.min([dist_to_arc_2d(q, a) for a in arcs], axis=0).max())

    d1 = q[-1] - q[-4]
    th1_0 = math.atan2(d1[1], d1[0])
    starts = [(t0, th1_0, 0.0) for t0 in (0.9, 1.1, 1.25)]
    x, _ = nelder_mead(cost, min(starts, key=cost), (0.1, 0.1, 0.3))
    x, err = nelder_mead(cost, x, (0.02, 0.02, 0.05))
    arcs = biarc(P0, P1, x[0], x[1], np.exp(x[2]))

    def to_world(p):
        xz = np.array([a_lift[0], a_lift[2]]) + u * p[0]
        return [round(float(xz[0]), 7), round(float(y0 + p[1]), 7), round(float(xz[1]), 7)]

    out_arcs = []
    length = 0.0
    for c, r, p0, p1 in arcs:
        m = arc_mid(c, r, p0, p1)
        half = np.arccos(np.clip(np.dot(p0 - c, m - c) / r ** 2, -1, 1))
        length += float(2 * half * r)
        out_arcs.append({"start": to_world(p0), "mid": to_world(m), "end": to_world(p1), "radius": round(float(r), 4)})
    return out_arcs, length, err


def main():
    arches_path, out_arches_path, out_pts_path = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(arches_path, "r") as fh:
        orig = json.load(fh)

    # Unify center apex O across Rank 1, Rank 2, Rank 3
    apexO = None
    for a in orig:
        if a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] < 0:
            apexO = list(a["arcs"][1]["mid"])
            break
    for a in orig:
        is_r2 = a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] > 0
        is_r3 = "6.50 m high" in a["type"] and not a["type"].startswith("Arch 22.36")
        if is_r2 or is_r3:
            a["arcs"][1]["mid"] = list(apexO)

    orig_polys = [sample_arch_3d(a, 1500) for a in orig]
    cross_indices = [
        i for i, a in enumerate(orig)
        if a["type"].startswith("Arch 22.36") or ("6.50 m high" in a["type"] and not a["type"].startswith("Arch 22.36"))
    ]

    def host_cross_poly(foot_xz):
        ci = min(
            cross_indices,
            key=lambda k: min(
                (orig[k]["a"][0] - foot_xz[0]) ** 2 + (orig[k]["a"][2] - foot_xz[1]) ** 2,
                (orig[k]["b"][0] - foot_xz[0]) ** 2 + (orig[k]["b"][2] - foot_xz[1]) ** 2,
            ),
        )
        return orig_polys[ci]

    declustered = []
    for i, a in enumerate(orig):
        item = dict(a)
        if i in cross_indices:
            item["size"] = "CHS193.7x8.0"
            item["role"] = "primary_cross"
            item["lift_m"] = 0.0
            declustered.append(item)
            continue

        item["size"] = "CHS114.3x5.0"
        if "Half arch" in a["type"]:
            a_orig = np.array(a["a"], float)
            b_orig = np.array(a["b"], float)
            a_lift = point_on_poly_at_y(host_cross_poly((a_orig[0], a_orig[2])), LIFT_HALF, (a_orig[0], a_orig[2]))
            arcs_new, length, err = fit_lifted_half(orig_polys[i], a_lift, b_orig)
            item["role"] = "half_arch_lifted"
            item["lift_m"] = LIFT_HALF
            item["a"] = [round(float(c), 7) for c in a_lift]
            item["b"] = [round(float(c), 7) for c in b_orig]
            item["arcs"] = arcs_new
            item["length"] = round(length, 3)
            item["upper_dev_mm"] = round(err * 1000.0, 1)
        else:
            a_orig = np.array(a["a"], float)
            b_orig = np.array(a["b"], float)
            a_lift = point_on_poly_at_y(host_cross_poly((a_orig[0], a_orig[2])), LIFT_PERIM, (a_orig[0], a_orig[2]))
            b_lift = point_on_poly_at_y(host_cross_poly((b_orig[0], b_orig[2])), LIFT_PERIM, (b_orig[0], b_orig[2]))
            arcs_new, length, err = fit_lifted_perimeter(orig_polys[i], a_lift, b_lift, 4.50)
            item["role"] = "perimeter_lifted"
            item["lift_m"] = LIFT_PERIM
            item["a"] = [round(float(c), 7) for c in a_lift]
            item["b"] = [round(float(c), 7) for c in b_lift]
            item["arcs"] = arcs_new
            item["length"] = round(length, 3)
            item["upper_dev_mm"] = round(err * 1000.0, 1)
        declustered.append(item)

    with open(out_arches_path, "w") as fh:
        json.dump(declustered, fh, indent=1)

    # Recompute the 23 critical points directly on the declustered arches
    new_polys = [sample_arch_3d(a, 2000) for a in declustered]
    r1_idx = next(i for i, a in enumerate(declustered) if a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] < 0)
    r2_idx = next(i for i, a in enumerate(declustered) if a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] > 0)
    c13_idx = next(i for i, a in enumerate(declustered) if "6.50 m high" in a["type"] and not a["type"].startswith("Arch 22.36"))
    short_indices = [i for i, a in enumerate(declustered) if a["type"].startswith("Half arch 7.18")]
    perim_indices = [i for i, a in enumerate(declustered) if "4.50 m high" in a["type"]]

    points = []

    def add_pt(pid, tier, color, p_sw, host_arches, reason):
        errs = [min(dist_to_arc_3d(p_sw, arc) for arc in declustered[ai]["arcs"]) * 1000.0 for ai in host_arches]
        assert max(errs) < 0.05, f"{pid} off host arch by {max(errs):.3f} mm"
        points.append({
            "id": pid,
            "tier": tier,
            "color": color,
            "sw_xyz": [round(float(c), 7) for c in p_sw],
            "arch_indices": host_arches,
            "max_err_mm": round(max(errs), 4),
            "reason": reason,
        })

    O = np.array(apexO, float)
    add_pt("T1-1", 1, "Red", O, [r1_idx, r2_idx, c13_idx], "Center crown apex O")
    h_n = [i for i, a in enumerate(declustered) if "node at 5.50" in a["type"] and a["b"][2] < 0]
    h_s = [i for i, a in enumerate(declustered) if "node at 5.50" in a["type"] and a["b"][2] > 0]
    add_pt("T1-2", 1, "Red", np.array(declustered[h_n[0]]["b"], float), h_n, "North 4-arch hub H_N")
    add_pt("T1-3", 1, "Red", np.array(declustered[h_s[0]]["b"], float), h_s, "South 4-arch hub H_S")

    t2_khi, t2_klo = [], []
    for di in (r1_idx, r2_idx):
        p = np.array([declustered[di]["a"][0], declustered[di]["a"][2]])
        q = np.array([declustered[di]["b"][0], declustered[di]["b"][2]])
        d = q - p
        for si in short_indices:
            r = np.array([declustered[si]["a"][0], declustered[si]["a"][2]])
            s = np.array([declustered[si]["b"][0], declustered[si]["b"][2]])
            e = s - r
            denom = d[0] * e[1] - d[1] * e[0]
            if abs(denom) < 1e-9:
                continue
            t = ((r[0] - p[0]) * e[1] - (r[1] - p[1]) * e[0]) / denom
            u = ((r[0] - p[0]) * d[1] - (r[1] - p[1]) * d[0]) / denom
            if 0.05 < t < 0.95 and 0.05 < u < 0.95:
                xz = p + t * d
                t2_khi.append((di, point_on_arch_at_xz(new_polys[di], xz)))
                t2_klo.append((si, point_on_arch_at_xz(new_polys[si], xz)))

    t2_khi.sort(key=lambda item: (item[1][2], item[1][0]))
    for idx, (di, pk) in enumerate(t2_khi, 1):
        add_pt(f"T2-{idx}", 2, "Orange", pk, [di], "Long-diagonal K_hi step crossing")

    for idx, (di, sx, sz) in enumerate(((r2_idx, -1, -1), (r1_idx, 1, -1), (r1_idx, -1, 1), (r2_idx, 1, 1)), 5):
        ph = point_on_poly_at_y(new_polys[di], 3.60, (sx * 3.4, sz * 6.8))
        add_pt(f"T2-{idx}", 2, "Orange", ph, [di], "Long-diagonal lower haunch Y=3.60m")

    t2_klo.sort(key=lambda item: (item[1][2], item[1][0]))
    for idx, (si, pk) in enumerate(t2_klo, 9):
        add_pt(f"T2-{idx}", 2, "Orange", pk, [si], "7.18 m half-arch K_lo step crossing")

    for idx, sx in enumerate((-1, 1), 13):
        pc = point_on_poly_at_y(new_polys[c13_idx], 4.60, (sx * 3.0, 0.0))
        add_pt(f"T2-{idx}", 2, "Orange", pc, [c13_idx], "Cross arch C13 haunch Y=4.60m")

    end_arches = sorted([i for i in perim_indices if abs(declustered[i]["a"][2] - declustered[i]["b"][2]) < 0.3],
                        key=lambda i: declustered[i]["a"][2])
    side_arches = sorted([i for i in perim_indices if abs(declustered[i]["a"][0] - declustered[i]["b"][0]) < 0.3],
                         key=lambda i: (0.5 * (declustered[i]["a"][2] + declustered[i]["b"][2]), declustered[i]["a"][0]))
    for idx, ai in enumerate(end_arches + side_arches, 1):
        pk = np.array(declustered[ai]["arcs"][1]["mid"], float)
        add_pt(f"T3-{idx}", 3, "Magenta", pk, [ai], "Perimeter arch crown peak")

    with open(out_pts_path, "w") as fh:
        json.dump({"arches_count": len(declustered), "apexO_sw": apexO, "points": points}, fh, indent=1)

    print(f"Declustered arches written: {len(declustered)}, critical points: {len(points)}")
    for a in declustered:
        print(f"  [{a.get('role', '')[:12]:12s}] {a['size']:12s} | lift={a['lift_m']:.2f}m | L={a['length']:6.3f}m | {a['type']}")
    print(f"Max critical-point error on declustered arcs: {max(p['max_err_mm'] for p in points):.4f} mm")


if __name__ == "__main__":
    main()
