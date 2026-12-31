"""Compute structurally critical points on the 17 primary arches from arches.json.

    python generate_critical_points.py arches.json critical_points.json

Uses the same unified center apex O as BuildPrimaryArches.cs so every point lies
on the exact SolidWorks arc geometry (< 0.01 mm). Outputs critical_points.json
with SW coordinates (Y up) and Blender coordinates (Z up), host arch indices,
tier, color, and structural rationale.
"""
import json
import math
import sys
import numpy as np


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
    pB = np.array([np.dot(B - A, u), 0.0])
    pM = np.array([np.dot(M - A, u), np.dot(M - A, v)])
    ax, ay = pA
    bx, by = pB
    mx, my = pM
    d = 2.0 * (ax * (by - my) + bx * (my - ay) + mx * (ay - by))
    ux = ((ax**2 + ay**2) * (by - my) + (bx**2 + by**2) * (my - ay) + (mx**2 + my**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (mx - bx) + (bx**2 + by**2) * (ax - mx) + (mx**2 + my**2) * (bx - ax)) / d
    C2 = np.array([ux, uy])
    r = float(np.linalg.norm(pA - C2))
    C3 = A + ux * u + uy * v
    thA = math.atan2(pA[1] - uy, pA[0] - ux)
    thM = math.atan2(pM[1] - uy, pM[0] - ux)
    thB = math.atan2(pB[1] - uy, pB[0] - ux)

    def wrap_diff(t1, t0):
        return (t1 - t0 + math.pi) % (2 * math.pi) - math.pi

    dM = wrap_diff(thM, thA)
    dB = wrap_diff(thB, thA)
    if dM * dB < 0 or abs(dM) > abs(dB):
        dB = dB - 2 * math.pi if dB > 0 else dB + 2 * math.pi
    return A, u, v, C3, r, thA, dB


def sample_arc_3d(arc, n=2500):
    _, u, v, C3, r, thA, dB = arc_basis(arc)
    ths = np.linspace(thA, thA + dB, n)
    return np.array([C3 + r * math.cos(t) * u + r * math.sin(t) * v for t in ths])


def dist_to_arc_3d(p, arc):
    _, u, v, C3, r, thA, dB = arc_basis(arc)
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


def point_on_arch_at_y(poly, y_target, sign_x=None, sign_z=None):
    cands = []
    for i in range(len(poly) - 1):
        y0, y1 = poly[i][1], poly[i + 1][1]
        if (y0 - y_target) * (y1 - y_target) <= 0:
            t = 0.0 if abs(y1 - y0) < 1e-12 else (y_target - y0) / (y1 - y0)
            p = poly[i] + t * (poly[i + 1] - poly[i])
            if sign_x is not None and p[0] * sign_x < 0:
                continue
            if sign_z is not None and p[2] * sign_z < 0:
                continue
            cands.append(p)
    assert len(cands) > 0, f"No intersection at y={y_target}"
    return cands[0]


def point_on_arch_at_xz(poly, xz):
    d2 = (poly[:, 0] - xz[0]) ** 2 + (poly[:, 2] - xz[1]) ** 2
    return poly[int(np.argmin(d2))].copy()


def sw_to_blend(p):
    return [round(float(p[0]), 6), round(float(-p[2]), 6), round(float(p[1]), 6)]


def main():
    arches_path, out_path = sys.argv[1], sys.argv[2]
    with open(arches_path, "r") as fh:
        arches = json.load(fh)

    # Unify center apex O across Rank 1, Rank 2, Rank 3 (same as BuildPrimaryArches.cs)
    apexO = None
    for a in arches:
        if a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] < 0:
            apexO = list(a["arcs"][1]["mid"])
            break
    for a in arches:
        is_r2 = a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] > 0
        is_r3 = "6.50 m high" in a["type"] and not a["type"].startswith("Arch 22.36")
        if is_r2 or is_r3:
            a["arcs"][1]["mid"] = list(apexO)

    polys = [np.vstack([sample_arc_3d(arc, 2500) for arc in a["arcs"]]) for a in arches]

    # Identify arch indices
    r1_idx = next(i for i, a in enumerate(arches) if a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] < 0)
    r2_idx = next(i for i, a in enumerate(arches) if a["type"].startswith("Arch 22.36") and a["a"][0] * a["a"][2] > 0)
    c13_idx = next(i for i, a in enumerate(arches) if "6.50 m high" in a["type"] and not a["type"].startswith("Arch 22.36"))
    short_indices = [i for i, a in enumerate(arches) if a["type"].startswith("Half arch 7.18")]
    perim_indices = [i for i, a in enumerate(arches) if "4.50 m high" in a["type"]]

    points = []

    def add_pt(pid, tier, color, p_sw, host_arches, reason):
        # Verify exact distance to every listed host arch
        errs = []
        for ai in host_arches:
            d = min(dist_to_arc_3d(p_sw, arc) for arc in arches[ai]["arcs"])
            errs.append(d * 1000.0)
        assert max(errs) < 0.05, f"{pid} off host arch by {max(errs):.3f} mm"
        points.append({
            "id": pid,
            "tier": tier,
            "color": color,
            "sw_xyz": [round(float(c), 6) for c in p_sw],
            "blender_xyz": sw_to_blend(p_sw),
            "arch_indices": host_arches,
            "max_err_mm": round(max(errs), 4),
            "reason": reason,
        })

    # ---- TIER 1 (Red): Primary Multi-Arch Hubs / Apexes ----
    O = np.array(apexO, float)
    add_pt("T1-1", 1, "Red", O, [r1_idx, r2_idx, c13_idx],
           "Center crown apex O: 3 primary cross-beams (two 22.36 m diagonals + C13) intersect at peak 6.50 m")

    # Side nodes H_N (z_sw < 0) and H_S (z_sw > 0)
    h_north_arches = [i for i, a in enumerate(arches) if "node at 5.50" in a["type"] and a["b"][2] < 0]
    h_south_arches = [i for i, a in enumerate(arches) if "node at 5.50" in a["type"] and a["b"][2] > 0]
    H_N = np.array(arches[h_north_arches[0]]["b"], float)
    H_S = np.array(arches[h_south_arches[0]]["b"], float)
    add_pt("T1-2", 1, "Red", H_N, h_north_arches,
           "North 4-arch hub H_N: all four north half-arches (62.98 + 45.63 m2 total half-arch canopy) converge at 5.50 m")
    add_pt("T1-3", 1, "Red", H_S, h_south_arches,
           "South 4-arch hub H_S: all four south half-arches converge at 5.50 m")

    # ---- TIER 2 (Orange): Long-Span Haunches & Heavy-Tributary Crossings ----
    # K_hi (on 22.36m diagonals) and K_lo (on 7.18m half-arches) where they cross in plan
    t2_k_hi = []
    t2_k_lo = []
    for di in (r1_idx, r2_idx):
        p = np.array([arches[di]["a"][0], arches[di]["a"][2]])
        q = np.array([arches[di]["b"][0], arches[di]["b"][2]])
        d = q - p
        for si in short_indices:
            r = np.array([arches[si]["a"][0], arches[si]["a"][2]])
            s = np.array([arches[si]["b"][0], arches[si]["b"][2]])
            e = s - r
            denom = d[0] * e[1] - d[1] * e[0]
            if abs(denom) < 1e-9:
                continue
            t = ((r[0] - p[0]) * e[1] - (r[1] - p[1]) * e[0]) / denom
            u = ((r[0] - p[0]) * d[1] - (r[1] - p[1]) * d[0]) / denom
            if 0.05 < t < 0.95 and 0.05 < u < 0.95:
                xz = p + t * d
                pk_hi = point_on_arch_at_xz(polys[di], xz)
                pk_lo = point_on_arch_at_xz(polys[si], xz)
                t2_k_hi.append((di, pk_hi))
                t2_k_lo.append((si, pk_lo))

    t2_k_hi.sort(key=lambda item: (item[1][2], item[1][0]))
    for idx, (di, pk) in enumerate(t2_k_hi, 1):
        add_pt(f"T2-{idx}", 2, "Orange", pk, [di],
               "Long-diagonal K_hi step crossing (35.63 m2 tributary area, 26.80 m span; upper post connection to K_lo)")

    # Lower haunches at y=3.6m on the 4 legs of the 22.36 m diagonals
    haunch_specs = [
        (r2_idx, -1, -1), (r1_idx, 1, -1),
        (r1_idx, -1, 1), (r2_idx, 1, 1),
    ]
    for idx, (di, sx, sz) in enumerate(haunch_specs, 5):
        ph = point_on_arch_at_y(polys[di], 3.60, sign_x=sx, sign_z=sz)
        add_pt(f"T2-{idx}", 2, "Orange", ph, [di],
               "Long-diagonal lower haunch (Y=3.60 m): braces ~9.5 m lower diagonal leg & major purlin ring")

    t2_k_lo.sort(key=lambda item: (item[1][2], item[1][0]))
    for idx, (si, pk) in enumerate(t2_k_lo, 9):
        add_pt(f"T2-{idx}", 2, "Orange", pk, [si],
               "7.18 m half-arch K_lo step crossing (15.75 m2 tributary area; lower post connection from K_hi)")

    # Cross arch C13 haunches at y=4.6m (slit ends / mid-haunch)
    for idx, sx in enumerate((-1, 1), 13):
        pc = point_on_arch_at_y(polys[c13_idx], 4.60, sign_x=sx)
        add_pt(f"T2-{idx}", 2, "Orange", pc, [c13_idx],
               "Cross arch C13 haunch (Y=4.60 m): braces 17.47 m central spine arch & upper purlin transfer")

    # ---- TIER 3 (Magenta): Long Perimeter Arch Peaks ----
    # Order: North end (z=-10), South end (z=+10), then 4 side arches (x=+/-5, z=+/-5)
    end_arches = sorted([i for i in perim_indices if abs(arches[i]["a"][2] - arches[i]["b"][2]) < 0.01],
                        key=lambda i: arches[i]["a"][2])
    side_arches = sorted([i for i in perim_indices if abs(arches[i]["a"][0] - arches[i]["b"][0]) < 0.01],
                         key=lambda i: (0.5 * (arches[i]["a"][2] + arches[i]["b"][2]), arches[i]["a"][0]))

    for idx, ai in enumerate(end_arches + side_arches, 1):
        pk = np.array(arches[ai]["arcs"][1]["mid"], float)
        kind = "end" if ai in end_arches else "side"
        add_pt(f"T3-{idx}", 3, "Magenta", pk, [ai],
               f"Perimeter {kind} arch crown peak (10.00 m span / 14.20 m arc, 10.4–10.8 m2 tributary edge panel load)")

    arches_sampled = []
    for i, a in enumerate(arches):
        is_cross = (i in (r1_idx, r2_idx, c13_idx))
        pts_list = []
        for arc in a["arcs"]:
            arr = sample_arc_3d(arc, 24)
            for p in arr:
                pts_list.append([round(float(p[0]), 4), round(float(p[1]), 4), round(float(p[2]), 4)])
        arches_sampled.append({
            "index": i,
            "type": a["type"],
            "is_cross_beam": is_cross,
            "sw_points": pts_list,
        })

    payload = {
        "arches_count": len(arches),
        "apexO_sw": [round(float(c), 6) for c in O],
        "points": points,
        "arches_sampled": arches_sampled,
    }
    with open(out_path, "w") as fh:
        json.dump(payload, fh, indent=1)

    print(f"Generated {len(points)} critical points -> {out_path}")
    for p in points:
        x, y, z = p["sw_xyz"]
        print(f"  {p['id']:5s} | Tier {p['tier']} ({p['color']:7s}) | SW=({x:+7.3f}, {y:6.3f}, {z:+7.3f}) | arches={p['arch_indices']} | err={p['max_err_mm']:.4f}mm")


if __name__ == "__main__":
    main()
