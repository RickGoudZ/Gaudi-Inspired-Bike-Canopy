"""Extract Roof_A's secondary framing network from Barca_Roof_Variations.blend.

    blender -b "<blend>" --disable-autoexec --python extract_roof_a.py -- arches.json roof_a_frame.json

Reads the embedded 'build_roof_variants.py' script, evaluates Roof_A_CalmCrown
without panel inset, removes straight chords that lie along the primary Gaudi
arches (carried directly by the curved CHS114.3x5.0 arches), snaps on-arch nodes
to the exact fitted arcs in arches.json at constant horizontal height, and exports
the 208 secondary members in SolidWorks coordinates (Y up, metres) grouped by
structural role, tier size, and joint-precedence rank.
"""
import json
import math
import sys

import bpy
import numpy as np


CHS_OD = {
    "CHS114.3x5.0": 0.1143,
    "CHS60.3x3.2": 0.0603,
    "CHS48.3x3.2": 0.0483,
}


def to_sw(p):
    """Blender (x, y, z) -> SolidWorks (x, y up, z)."""
    return np.array([float(p[0]), float(p[2]), float(-p[1])], float)


def pt_seg_dist(p, a, b):
    v = b - a
    t = np.clip(np.dot(p - a, v) / (np.dot(v, v) + 1e-12), 0.0, 1.0)
    return float(np.linalg.norm(p - (a + t * v)))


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
    return A, u, v, C2, C3, r, thA, dB


def sample_arc_3d(arc, n=2000):
    A, u, v, C2, C3, r, thA, dB = arc_basis(arc)
    ths = np.linspace(thA, thA + dB, n)
    pts = [C3 + r * math.cos(t) * u + r * math.sin(t) * v for t in ths]
    return np.array(pts)


def dist_to_arc_3d(p, arc):
    """Exact 3D distance from point p to the circular arc."""
    A, u, v, C2, C3, r, thA, dB = arc_basis(arc)
    n_plane = np.cross(u, v)
    dp = p - C3
    d_plane = float(np.dot(dp, n_plane))
    in_plane = dp - d_plane * n_plane
    x, y = float(np.dot(in_plane, u)), float(np.dot(in_plane, v))
    th = math.atan2(y, x)
    # Check if th lies within [thA, thA + dB]
    dt = (th - thA) % (2 * math.pi)
    if dB < 0:
        dt = dt - 2 * math.pi if dt > 0 else dt
        in_span = dB - 1e-9 <= dt <= 1e-9
    else:
        in_span = -1e-9 <= dt <= dB + 1e-9
    if in_span:
        radial = abs(math.hypot(x, y) - r)
        return math.hypot(d_plane, radial)
    return min(float(np.linalg.norm(p - np.array(arc["start"]))), float(np.linalg.norm(p - np.array(arc["end"]))))


def dist_to_sw_arches(p, sw_arches):
    return min(dist_to_arc_3d(p, arc) for arch in sw_arches for arc in arch["arcs"])


def point_on_arch_at_xz(arch_pts, xz):
    """Interpolate point on densely sampled SW arch at plan coordinates (x, z)."""
    d2 = (arch_pts[:, 0] - xz[0]) ** 2 + (arch_pts[:, 2] - xz[1]) ** 2
    i = int(np.argmin(d2))
    return arch_pts[i].copy()


def point_on_arch_at_y(arch_pts, y_target, ref_xz):
    """Interpolate point on densely sampled SW arch at height y_target closest to ref_xz."""
    cands = []
    for i in range(len(arch_pts) - 1):
        y0, y1 = arch_pts[i][1], arch_pts[i + 1][1]
        if (y0 - y_target) * (y1 - y_target) <= 0:
            if abs(y1 - y0) < 1e-12:
                cands.append(arch_pts[i])
            else:
                t = (y_target - y0) / (y1 - y0)
                cands.append(arch_pts[i] + t * (arch_pts[i + 1] - arch_pts[i]))
    if not cands:
        idx = int(np.argmin(np.linalg.norm(arch_pts - np.array([ref_xz[0], y_target, ref_xz[1]]), axis=1)))
        return arch_pts[idx].copy()
    return min(cands, key=lambda p: (p[0] - ref_xz[0]) ** 2 + (p[2] - ref_xz[1]) ** 2).copy()


def snap_point_to_fitted_arch(p_sw, sw_arches, arch_polylines, key_pts, k_nodes):
    """Snap an on-arch SW point to the exact fitted SW arcs."""
    # 1. Check exact key points (feet, side nodes, center apex)
    for kp in key_pts:
        if np.linalg.norm(p_sw - kp) < 0.05:
            return kp.copy()
    # 2. Check K_hi / K_lo crossing nodes so Step Posts stay vertical
    for kn in k_nodes:
        if np.linalg.norm(p_sw - kn) < 0.05:
            return kn.copy()
    # 3. Find closest fitted arch and interpolate at exact same Y height
    best_ai = min(
        range(len(sw_arches)),
        key=lambda ai: min(dist_to_arc_3d(p_sw, arc) for arc in sw_arches[ai]["arcs"]),
    )
    best_d = min(dist_to_arc_3d(p_sw, arc) for arc in sw_arches[best_ai]["arcs"])
    assert best_d < 0.06, f"Node {p_sw} too far from any fitted arch ({best_d:.4f} m)"
    return point_on_arch_at_y(arch_polylines[best_ai], p_sw[1], (p_sw[0], p_sw[2]))


def make_samples(p0, p1, radius, fracs=(0.35, 0.65)):
    """Compute surface points away from joints by offsetting perpendicularly by tube radius."""
    v = p1 - p0
    L = float(np.linalg.norm(v))
    u = v / L
    # Choose deterministic perpendicular normal
    ref = np.array([0.0, 1.0, 0.0]) if abs(u[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    n = np.cross(u, ref)
    n = n / np.linalg.norm(n)
    return [[round(float(c), 7) for c in (p0 + f * v + n * radius)] for f in fracs]


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    arches_path, out_path = args[0], args[1]

    with open(arches_path, "r") as fh:
        sw_arches = json.load(fh)

    arch_polylines = [np.vstack([sample_arc_3d(a, 2000) for a in arch["arcs"]]) for arch in sw_arches]

    # Collect exact endpoints and center apex from arches.json
    key_pts = []
    for arch in sw_arches:
        key_pts.append(np.array(arch["a"], float))
        key_pts.append(np.array(arch["b"], float))
        if len(arch["arcs"]) == 3:
            key_pts.append(np.array(arch["arcs"][1]["mid"], float))

    # Compute exact K_hi / K_lo crossing nodes where the 22.36m diagonals cross the 7.18m half arches in plan
    diag_indices = [i for i, a in enumerate(sw_arches) if a["type"].startswith("Arch 22.36")]
    short_indices = [i for i, a in enumerate(sw_arches) if a["type"].startswith("Half arch 7.18")]
    k_nodes = []
    for di in diag_indices:
        p = np.array([sw_arches[di]["a"][0], sw_arches[di]["a"][2]])
        q = np.array([sw_arches[di]["b"][0], sw_arches[di]["b"][2]])
        d = q - p
        for si in short_indices:
            r = np.array([sw_arches[si]["a"][0], sw_arches[si]["a"][2]])
            s = np.array([sw_arches[si]["b"][0], sw_arches[si]["b"][2]])
            e = s - r
            denom = d[0] * e[1] - d[1] * e[0]
            if abs(denom) < 1e-9:
                continue
            t = ((r[0] - p[0]) * e[1] - (r[1] - p[1]) * e[0]) / denom
            u = ((r[0] - p[0]) * d[1] - (r[1] - p[1]) * d[0]) / denom
            if 0.05 < t < 0.95 and 0.05 < u < 0.95:
                xz = p + t * d
                k_nodes.append(point_on_arch_at_xz(arch_polylines[di], xz))
                k_nodes.append(point_on_arch_at_xz(arch_polylines[si], xz))

    # Find C13 cross arch (z_sw ~ 0, y_max ~ 6.5)
    c13_idx = next(
        i for i, arch in enumerate(sw_arches)
        if abs(arch["a"][2]) < 0.01 and abs(arch["b"][2]) < 0.01 and arch["type"].startswith("Arch 10.00 m span, 6.50")
    )
    c13_poly = arch_polylines[c13_idx]

    # Run embedded Roof_A generator in isolated namespace
    ns = {}
    exec(bpy.data.texts["build_roof_variants.py"].as_string(), ns)
    segs = ns["skeleton_segments"]()
    full = ns["build_variant"](ns["VARIANTS"][0], segs)

    # Deduplicate nodes and edges
    node_map = {}
    node_blend = []

    def get_node(v):
        k = tuple(np.round(v, 4))
        if k not in node_map:
            node_map[k] = len(node_blend)
            node_blend.append(np.array(v, float))
        return node_map[k]

    edges = {}
    for g in full:
        for p, r in zip(g["polys"], g["roles"]):
            for q in ns["enforce_planar"]([np.array(v) for v in p]):
                ids = [get_node(v) for v in q]
                for i in range(len(ids)):
                    a, b = ids[i], ids[(i + 1) % len(ids)]
                    if a == b:
                        continue
                    k = (a, b) if a < b else (b, a)
                    edges.setdefault(k, set()).add((g["name"], r))

    def on_any_arch_blend(p):
        return min(min(pt_seg_dist(p, s[i], s[i + 1]) for i in range(len(s) - 1)) for s in segs) < 0.01

    def on_same_arch_blend(p0, p1):
        for si, s in enumerate(segs):
            d0 = min(pt_seg_dist(p0, s[i], s[i + 1]) for i in range(len(s) - 1))
            d1 = min(pt_seg_dist(p1, s[i], s[i + 1]) for i in range(len(s) - 1))
            if d0 < 0.01 and d1 < 0.01:
                return si
        return None

    # Snap nodes to SW coordinates
    node_sw = []
    snapped_arch_devs = []
    for p in node_blend:
        psw = to_sw(p)
        if on_any_arch_blend(p):
            snapped = snap_point_to_fitted_arch(psw, sw_arches, arch_polylines, key_pts, k_nodes)
            d = dist_to_sw_arches(snapped, sw_arches)
            snapped_arch_devs.append(d * 1000.0)
            node_sw.append(snapped)
        elif abs(abs(p[1]) - 0.15) < 0.01:
            # Spine slit node: snap (x, y_sw) onto C13 at same y_sw, preserve z_sw = +/- 0.15
            c13_pt = point_on_arch_at_y(c13_poly, psw[1], (psw[0], 0.0))
            node_sw.append(np.array([c13_pt[0], psw[1], psw[2]], float))
        else:
            # Wall post top (exact coordinates +/-5, 2.2/2.4, 0/+-10)
            node_sw.append(psw)

    assert len(snapped_arch_devs) == 105, f"Expected 105 on-arch nodes, got {len(snapped_arch_devs)}"
    max_snap_err = max(snapped_arch_devs)
    assert max_snap_err < 0.1, f"Snapped arch deviation too high: {max_snap_err:.3f} mm"

    # Extract and classify the 208 secondary edges
    slit_edges = []
    single_bars = []

    for (u, v), tags in sorted(edges.items()):
        p0b, p1b = node_blend[u], node_blend[v]
        if on_same_arch_blend(p0b, p1b) is not None:
            continue

        roles = {r for _, r in tags}
        bay_names = sorted({gn.split("_")[0] + "_" + gn.split("_")[1] for gn, _ in tags if gn.startswith("Bay_")})
        dz_b = abs(p0b[2] - p1b[2])
        dxy_b = np.linalg.norm(p0b[:2] - p1b[:2])
        is_slit_u = abs(abs(p0b[1]) - 0.15) < 0.01
        is_slit_v = abs(abs(p1b[1]) - 0.15) < 0.01
        is_slit_end = (is_slit_u and abs(p1b[1]) < 0.01 and abs(p1b[2] - 3.0) < 0.02) or \
                      (is_slit_v and abs(p0b[1]) < 0.01 and abs(p0b[2] - 3.0) < 0.02)

        if (is_slit_u and is_slit_v) or is_slit_end:
            slit_edges.append((u, v))
            continue

        if dxy_b < 0.01 and "wall" in roles:
            group, rank, size = "Wall Posts", 8, "CHS60.3x3.2"
        elif dxy_b < 0.01:
            group, rank, size = "Step Posts", 8, "CHS60.3x3.2"
        elif "crown" in roles:
            if dz_b < 0.02:
                group, rank, size = "Crown Ridge Ties", 9, "CHS60.3x3.2"
            else:
                group, rank, size = "Crown Hip Beams", 10, "CHS60.3x3.2"
        elif dz_b < 0.02 and "wall" in roles:
            group, rank, size = "Wall Top Rails", 9, "CHS60.3x3.2"
        elif dz_b < 0.02:
            z_lbl = f"{round(p0b[2], 1):.1f}"
            group, rank, size = f"Purlins z{z_lbl}", 10, "CHS60.3x3.2"
        elif "cap" in roles:
            group, rank, size = "Cap Braces", 11, "CHS48.3x3.2"
        else:
            bay = bay_names[0].replace("_", " ") if bay_names else "General"
            group, rank, size = f"Diag Infill - {bay}", 12, "CHS48.3x3.2"

        single_bars.append((u, v, group, rank, size))

    assert len(slit_edges) == 12, f"Expected 12 slit edges, got {len(slit_edges)}"
    assert len(slit_edges) + len(single_bars) == 208, "Expected 208 secondary edges total"

    # Verify every secondary node is covered by a primary arch, wall post, or slit rail
    slit_node_set = {n for u, v in slit_edges for n in (u, v)}
    wall_post_nodes = {n for u, v, g, _, _ in single_bars if g == "Wall Posts" for n in (u, v)}
    sec_nodes = slit_node_set | {n for u, v, *_ in single_bars for n in (u, v)}
    uncovered = [n for n in sec_nodes if not (on_any_arch_blend(node_blend[n]) or n in slit_node_set or n in wall_post_nodes)]
    assert len(uncovered) == 0, f"Uncovered secondary nodes: {uncovered}"

    # Assemble Spine Slit Rails as two continuous 6-segment polylines (North z_sw<0, South z_sw>0)
    members = []
    idx = 0
    for side_label, z_sign in (("North", -1), ("South", 1)):
        side_edges = [
            (u, v) for u, v in slit_edges
            if (node_sw[u][2] * z_sign > 0.01) or (node_sw[v][2] * z_sign > 0.01)
        ]
        assert len(side_edges) == 6, f"Expected 6 slit edges on {side_label}, got {len(side_edges)}"
        adj = {}
        for u, v in side_edges:
            adj.setdefault(u, []).append(v)
            adj.setdefault(v, []).append(u)
        endpoints = sorted([n for n, nbrs in adj.items() if len(nbrs) == 1], key=lambda n: node_sw[n][0])
        assert len(endpoints) == 2, f"Slit rail {side_label} is not a single path"
        chain = [endpoints[0]]
        prev = None
        while len(chain) < len(adj):
            cur = chain[-1]
            nxt = [x for x in adj[cur] if x != prev][0]
            prev = cur
            chain.append(nxt)
        pts = [node_sw[n] for n in chain]
        r_tube = CHS_OD["CHS60.3x3.2"] / 2.0
        samples = []
        for a, b in zip(pts, pts[1:]):
            samples.extend(make_samples(a, b, r_tube, fracs=(0.5,)))
        idx += 1
        members.append({
            "index": idx,
            "name": f"Spine Slit Rail - {side_label}",
            "group": "Spine Slit Rails",
            "rank": 8,
            "size": "CHS60.3x3.2",
            "continuous": True,
            "points": [[round(float(c), 7) for c in p] for p in pts],
            "nodes": [[round(float(c), 7) for c in p] for p in pts],
            "samples": samples,
            "length": round(sum(float(np.linalg.norm(b - a)) for a, b in zip(pts, pts[1:])), 3),
        })

    # Add straight bar members
    group_order = [
        "Wall Posts",
        "Step Posts",
        "Crown Ridge Ties",
        "Wall Top Rails",
        "Crown Hip Beams",
        "Purlins z2.8",
        "Purlins z3.0",
        "Purlins z3.6",
        "Purlins z4.6",
        "Cap Braces",
        "Diag Infill - Bay Center",
        "Diag Infill - Bay Side",
        "Diag Infill - Bay Sliver",
        "Diag Infill - Bay End",
    ]
    order_map = {g: i for i, g in enumerate(group_order)}
    single_bars.sort(key=lambda item: (
        item[3],
        order_map.get(item[2], 99),
        round(node_sw[item[0]][0] + node_sw[item[1]][0], 3),
        round(node_sw[item[0]][2] + node_sw[item[1]][2], 3),
    ))

    group_counts = {}
    for u, v, group, rank, size in single_bars:
        p0 = node_sw[u].copy()
        p1 = node_sw[v].copy()
        # Keep Wall Posts bottom->top and extend top by +0.032 m for clean rail/brace coping
        if group == "Wall Posts":
            if p0[1] > p1[1]:
                p0, p1 = p1, p0
            node_pts = [p0.copy(), p1.copy()]
            p1[1] += 0.032
            fracs = (0.55, 0.75)
        else:
            node_pts = [p0.copy(), p1.copy()]
            fracs = (0.35, 0.65)
        r_tube = CHS_OD[size] / 2.0
        group_counts[group] = group_counts.get(group, 0) + 1
        idx += 1
        members.append({
            "index": idx,
            "name": f"{group} - {group_counts[group]}",
            "group": group,
            "rank": rank,
            "size": size,
            "continuous": False,
            "points": [[round(float(c), 7) for c in p] for p in (p0, p1)],
            "nodes": [[round(float(c), 7) for c in p] for p in node_pts],
            "samples": make_samples(p0, p1, r_tube, fracs=fracs),
            "length": round(float(np.linalg.norm(p1 - p0)), 3),
        })

    payload = {
        "variant": "Roof_A_CalmCrown",
        "primary_size": "CHS114.3x5.0",
        "secondary_members": members,
    }
    with open(out_path, "w") as fh:
        json.dump(payload, fh, indent=1)

    # Summary
    by_grp = {}
    for m in members:
        by_grp.setdefault((m["rank"], m["size"], m["group"]), []).append(m)
    seg_total = sum(len(m["points"]) - 1 for m in members)
    print(f"ROOF_A EXTRACTED: {len(members)} members ({seg_total} segments), max_arch_snap_err={max_snap_err:.3f} mm")
    for (rk, sz, grp), ms in sorted(by_grp.items()):
        print(f"  Rank {rk:2d} | {sz:12s} | {grp:25s} | members={len(ms):2d} | segs={sum(len(x['points'])-1 for x in ms):2d} | len={sum(x['length'] for x in ms):6.2f} m")


if __name__ == "__main__":
    main()
