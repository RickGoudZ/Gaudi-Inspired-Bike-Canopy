"""Roof massing variants over the Gaudi arch skeleton.

Run inside the skeleton file (object 'Gaudi_Inverted' = poly curve of the arch network).
Rebuilds the collections named in VARIANTS. Every roof panel is a planar triangle, or a
quad kept only when its four corners are coplanar within PLANAR_TOL.

Composition logic
  * Panels span rib to rib: every roof vertex sits on an arch (or on a wall top), so the
    arches stay the primary frame and their tubes read above the panel chords.
  * Each bay between arches is a "ladder" between its two bounding arches, sampled at
    shared height LEVELS: few levels high up (big calm crown panels), many low down
    (narrow elongated triangles toward the 6 supports).
  * The long diagonals cross 0.82 m above the shorter diagonal arches; that jump is kept
    as a stepped clerestory vent (KVENT) or closed with a small panel.
  * Slits: groups pull back from chosen arch lines by half the slit width.
  * Rings (variant B): panel bands between height thresholds step down outward from the crown.
  * Every one of the 6 feet is closed by vertical triangular walls up to WALL height;
    the roof starts above them, so the low slopes cannot be climbed.
"""
import math, json
import numpy as np

PLANAR_TOL = 0.0005   # m, max deviation for a quad to stay a quad
JOINT = 0.025         # m, joint between neighbouring panels (in-plane inset)
THICK = 0.025         # m, sheet thickness (Solidify, display only)

VARIANTS = [
    dict(name="Roof_A_CalmCrown",
         note="Few big crown panels, one spine vent along the cross arch C13, closed steps.",
         levels=[3.0, 3.6, 4.6], hw_corner=2.2, hw_center=2.4, d_in=0.6,
         slits=[("C13", 0.30)], kvent=False, band=None, rings=None),
    dict(name="Roof_B_SteppedRings",
         note="Crown sits on the ribs, each outer ring drops 0.15 m -> ring-shaped clerestory vents; open crossing vents.",
         levels=[2.9, 3.3, 3.8, 4.4, 5.0], hw_corner=2.4, hw_center=2.6, d_in=0.5,
         slits=[], kvent=True, band=None,
         rings=dict(thresholds=[3.8, 5.0], lifts=[-0.30, -0.15, 0.0])),
    dict(name="Roof_C_RibbedDiagonals",
         note="Slits along the two long diagonals (light X), dense border band of slim triangles along the perimeter arches.",
         levels=[3.0, 3.5, 4.3], hw_corner=2.6, hw_center=2.6, d_in=0.5,
         slits=[("DIAG", 0.32)], kvent=True,
         band=dict(width=0.85, levels=[2.8, 3.0, 3.25, 3.5, 3.75, 4.0, 4.3]), rings=None),
]

CROWN_Z, BORDER_Z = 4.8, 3.5

# ----------------------------------------------------------------- skeleton
def skeleton_segments():
    sp = json.load(open("skeleton.json"))
    P = np.array(sp)
    key = lambda p: (round(p[0], 2), round(p[1], 2), round(p[2], 2))
    cnt = {}
    for p in P:
        cnt[key(p)] = cnt.get(key(p), 0) + 1
    brk = [i for i, p in enumerate(P) if abs(p[2]) < 1e-4 or cnt[key(p)] > 1]
    return [P[a:b + 1] for a, b in zip(brk, brk[1:]) if b > a]

def find_arch(segs, a, b):
    a, b = np.array(a), np.array(b)
    for s in segs:
        if np.linalg.norm(s[0, :2] - a) < .05 and np.linalg.norm(s[-1, :2] - b) < .05:
            return s.copy()
        if np.linalg.norm(s[0, :2] - b) < .05 and np.linalg.norm(s[-1, :2] - a) < .05:
            return s[::-1].copy()
    raise ValueError(f"no arch {a}->{b}")

def chord_s(pts, p2):
    u = pts[-1, :2] - pts[0, :2]; u = u / np.linalg.norm(u)
    return (np.asarray(p2)[:2] - pts[0, :2]) @ u, u

def at_plan(pts, p2):
    """point on the (plan-straight) arch above plan point p2"""
    s, u = chord_s(pts, p2)
    ss = (pts[:, :2] - pts[0, :2]) @ u
    i = int(np.clip(np.searchsorted(ss, s) - 1, 0, len(pts) - 2))
    t = (s - ss[i]) / (ss[i + 1] - ss[i])
    return pts[i] + t * (pts[i + 1] - pts[i])

def split_at(pts, p2):
    s, u = chord_s(pts, p2)
    ss = (pts[:, :2] - pts[0, :2]) @ u
    q = at_plan(pts, p2)
    a = np.vstack([pts[ss < s - 1e-9], q]); b = np.vstack([q, pts[ss > s + 1e-9]])
    return a, b

def cross_point(p, q, r, s):
    p, q, r, s = (np.asarray(x)[:2] for x in (p, q, r, s))
    d = q - p; e = s - r
    t = np.linalg.det([r-p,e])/np.linalg.det([d,e])
    return p + t * d

def trim(pts, cut, end):
    """drop the part below z=cut at the foot end ('start' or 'end')"""
    if end == "end":
        return trim(pts[::-1], cut, "start")[::-1]
    for i in range(len(pts) - 1):
        if pts[i][2] <= cut <= pts[i + 1][2]:
            t = (cut - pts[i][2]) / (pts[i + 1][2] - pts[i][2])
            return np.vstack([pts[i] + t * (pts[i + 1] - pts[i]), pts[i + 1:]])
    raise ValueError("cut above arch")

def at_z(pts, z):
    return trim(pts, z, "start")[0]

def split_top(pts):
    i = int(np.argmax(pts[:, 2]))
    return pts[:i + 1], pts[i:]

def sample_piece(pts, levels):
    z0, z1 = pts[0][2], pts[-1][2]
    lo, hi = min(z0, z1), max(z0, z1)
    lv = sorted([l for l in levels if lo + 0.05 < l < hi - 0.05], reverse=z1 < z0)
    out = [pts[0]]
    for l in lv:
        for i in range(len(pts) - 1):
            a, b = pts[i][2], pts[i + 1][2]
            if (a - l) * (b - l) <= 0 and a != b:
                t = (l - a) / (b - a); out.append(pts[i] + t * (pts[i + 1] - pts[i])); break
    out.append(pts[-1])
    return out

def sample_rail(pieces, levels):
    out = []
    for pc in pieces:
        for p in sample_piece(pc, levels):
            if not out or np.linalg.norm(out[-1] - p) > 1e-6:
                out.append(p)
    return out

def zipper(A, B):
    polys = []; i = j = 0; n, m = len(A) - 1, len(B) - 1
    while i < n or j < m:
        if i == n: adv = "B"
        elif j == m: adv = "A"
        else:
            adv = "A" if np.linalg.norm(A[i + 1] - B[j]) <= np.linalg.norm(A[i] - B[j + 1]) else "B"
        if adv == "A": polys.append([A[i], A[i + 1], B[j]]); i += 1
        else: polys.append([A[i], B[j + 1], B[j]]); j += 1
    def ok(p):
        q = np.array(p)
        return area(p) > 1e-3 and min(np.linalg.norm(q[a] - q[b]) for a in range(3) for b in range(a + 1, 3)) > 1e-3
    return [p for p in polys if ok(p)]

def area(poly):
    p = np.array(poly); n = np.zeros(3)
    for k in range(1, len(p) - 1):
        n += np.cross(p[k] - p[0], p[k + 1] - p[0])
    return np.linalg.norm(n) / 2

def normal(poly):
    p = np.array(poly); n = np.zeros(3)
    for k in range(len(p)):
        n += np.cross(p[k], p[(k + 1) % len(p)])
    return n / (np.linalg.norm(n) + 1e-12)

def planarity(poly):
    p = np.array(poly)
    if len(p) == 3: return 0.0
    c = p.mean(0); _, _, vt = np.linalg.svd(p - c)
    return float(np.abs((p - c) @ vt[2]).max())

def merge_quads(polys):
    """merge consecutive zipper triangles into a quad when coplanar and convex"""
    out = []; k = 0
    while k < len(polys):
        if k + 1 < len(polys):
            a, b = polys[k], polys[k + 1]
            sh = [p for p in a if any(np.linalg.norm(p - q) < 1e-9 for q in b)]
            if len(sh) == 2:
                ua = [p for p in a if not any(np.linalg.norm(p - q) < 1e-9 for q in sh)][0]
                ub = [p for p in b if not any(np.linalg.norm(p - q) < 1e-9 for q in sh)][0]
                quad = [ua, sh[0], ub, sh[1]]
                if planarity(quad) < PLANAR_TOL and convex(quad):
                    out.append(quad); k += 2; continue
        out.append(polys[k]); k += 1
    return out

def convex(poly):
    n = normal(poly); p = np.array(poly); s = []
    for k in range(len(p)):
        s.append(np.dot(np.cross(p[(k + 1) % len(p)] - p[k], p[(k + 2) % len(p)] - p[(k + 1) % len(p)]), n))
    return all(x > 1e-9 for x in s) or all(x < -1e-9 for x in s)

def is_vent(poly):
    p = np.array(poly)
    for a in range(len(p)):
        for b in range(a + 1, len(p)):
            if np.linalg.norm(p[a, :2] - p[b, :2]) < 1e-4 and abs(p[a, 2] - p[b, 2]) > 0.1:
                return True
    return False

MX = np.array([-1, 1, 1.]); MY = np.array([1, -1, 1.])

# ----------------------------------------------------------------- variant
def build_variant(V, segs):
    hwc, hwm, din = V["hw_corner"], V["hw_center"], V["d_in"]
    lev = V["levels"]
    E2, NE2, NW2, SW2, W2 = (5, 0), (5, 10), (-5, 10), (-5, -10), (-5, 0)
    side = find_arch(segs, E2, NE2)                       # x=5, 4.5 m
    end = find_arch(segs, NE2, NW2)                       # y=10, 4.5 m
    c13 = find_arch(segs, E2, W2)                         # cross arch, 6.5 m
    diag = find_arch(segs, SW2, NE2)                      # long diagonal, 6.5 m
    Hpt = [s for s in segs if s[-1][2] > 5 and s[-1][1] > 1][0][-1]
    shortE = find_arch(segs, E2, Hpt[:2])                 # E -> H, 5.5 m
    upE = find_arch(segs, Hpt[:2], NE2)                   # H -> NE
    O = at_plan(c13, (0, 0)); H = Hpt
    c13_OE = split_at(c13, (0, 0))[0][::-1]               # O -> E
    diag_ON = split_at(diag, (0, 0))[1]                   # O -> NE
    end_NT = split_at(end, (0, 10))[0]                    # NE -> top T
    T = end_NT[-1]
    K2 = cross_point(shortE[0], shortE[-1], diag_ON[0], diag_ON[-1])
    sh_EK, _ = split_at(shortE, K2)                       # E -> K_low
    d_OK, d_KN = split_at(diag_ON, K2)                    # O -> K_high, K_high -> NE
    Klo, Khi = sh_EK[-1], d_OK[-1]
    dense = V["band"]["levels"] if V["band"] else None

    groups = []   # dict(name, polys, roles, mirror)

    def ladder(r1_pieces, r2_pieces, banded):
        A = sample_rail(r1_pieces, lev); B = sample_rail(r2_pieces, lev)
        if not banded:
            return [(p, "ladder") for p in merge_quads(zipper(A, B))]
        # border band: cut every coarse panel in its own plane at BAND width from the
        # perimeter rail; the strip is re-split into slim triangles along the arch.
        W = V["band"]["width"]
        Ad = sample_rail(r1_pieces, sorted(set(lev + V["band"]["levels"])))
        idx = lambda v: next((k for k, d in enumerate(Ad) if np.linalg.norm(d - v) < 1e-7), None)
        cut = lambda a, b: a + min(0.45, W / np.linalg.norm(b - a)) * (b - a)
        out = []
        for t in zipper(A, B):
            on = [idx(v) for v in t]
            r = [k for k in range(3) if on[k] is not None]
            if len(r) == 2:
                k0, k1 = sorted(r, key=lambda k: on[k]); kb = 3 - k0 - k1
                a0, a1, b = t[k0], t[k1], t[kb]
                D = Ad[on[k0]:on[k1] + 1]
                m0, m1 = cut(a0, b), cut(a1, b)
                L = np.concatenate([[0], np.cumsum([np.linalg.norm(D[i + 1] - D[i]) for i in range(len(D) - 1)])])
                M = [m0 + (L[i] / L[-1]) * (m1 - m0) for i in range(len(D))]
                out += [(p, "band") for p in merge_quads(zipper(list(D), M))]
                out.append(([m0, m1, b], "ladder"))
            elif len(r) == 1:
                a = t[r[0]]; b0, b1 = [t[k] for k in range(3) if k != r[0]]
                m0, m1 = cut(a, b0), cut(a, b1)
                out.append(([a, m0, m1], "band")); out.append(([m0, b0, b1, m1], "ladder"))
            else:
                out.append((t, "ladder"))
        return out

    banded = V["band"] is not None
    # G_a : between cross arch C13 and the diagonal/short-arch path, apex O, foot E
    ga = ladder([trim(c13_OE, hwm + din, "end")],
                [d_OK, trim(sh_EK[::-1], hwm + din, "end")], False)
    # G_d : side bay between perimeter side arch and inner path, feet E and NE
    s_up, s_dn = split_top(side)
    gd = ladder([trim(s_up, hwm, "start"), trim(s_dn, hwc, "end")],
                [trim(sh_EK, hwm + din, "start"), trim(d_KN, hwc + din, "end")], banded)
    # G_e : sliver between long diagonal and H->NE arch, foot NE
    ge = ladder([trim(d_KN, hwc + din, "end")], [trim(upE, hwc + din, "end")], False)
    # G_f : end bay between perimeter end arch and H arches (east half, mirrored+merged)
    gf = ladder([trim(end_NT, hwc, "start")], [trim(upE[::-1], hwc + din, "start")], banded)
    for nm, L, mir in (("Bay_Center", ga, "pair"), ("Bay_Side", gd, "pair"),
                       ("Bay_Sliver", ge, "pair"), ("Bay_End", gf, "merge")):
        polys = [p for p, r in L if not (V["kvent"] and is_vent(p))]
        roles = [r for p, r in L if not (V["kvent"] and is_vent(p))]
        groups.append(dict(name=nm, polys=polys, roles=roles, mirror=mir))
    # crown (full width, north)
    KhW = Khi * MX
    groups.append(dict(name="Crown", polys=[[O, Khi, KhW], [Khi, H, KhW]], roles=["crown"] * 2, mirror="full"))
    # caps + walls at corner NE and centre pillar E (north half)
    Cc = np.array([5, 10, hwc]); F = np.array([5, 10, 0.])
    Bp = trim(s_dn, hwc, "end")[-1]; Ap = trim(end_NT, hwc, "start")[0]
    Dp = trim(d_KN, hwc + din, "end")[-1]; Sp = trim(upE, hwc + din, "end")[-1]
    groups.append(dict(name="Cap_Corner", polys=[[Cc, Bp, Dp], [Cc, Dp, Sp], [Cc, Sp, Ap]],
                       roles=["cap"] * 3, mirror="pair"))
    M = np.array([5, 0, hwm]); Ef = np.array([5, 0, 0.])
    Pn = trim(s_up, hwm, "start")[0]; sN = trim(sh_EK, hwm + din, "start")[0]
    cE = trim(c13_OE, hwm + din, "end")[-1]
    groups.append(dict(name="Cap_Center", polys=[[M, Pn, sN], [M, sN, cE]], roles=["cap"] * 2, mirror="pair"))
    groups.append(dict(name="Wall_Corner", polys=[[F, Cc, Bp], [F, Cc, Ap]], roles=["wall"] * 2, mirror="pair"))
    groups.append(dict(name="Wall_Center", polys=[[Ef, Pn, M]], roles=["wall"], mirror="pair"))

    # ---- mirror to full plan
    full = []
    for g in groups:
        P, R = g["polys"], g["roles"]
        if g["mirror"] == "pair":
            north = [dict(name=g["name"] + "_NE", polys=P, roles=R),
                     dict(name=g["name"] + "_NW", polys=[[v * MX for v in p] for p in P], roles=R)]
        elif g["mirror"] == "merge":
            north = [dict(name=g["name"] + "_N", polys=P + [[v * MX for v in p] for p in P], roles=R + R)]
        else:
            north = [dict(name=g["name"] + "_N", polys=P, roles=R)]
        for n in north:
            full.append(n)
            full.append(dict(name=n["name"].replace("_N", "_S", 1), polys=[[v * MY for v in p] for p in n["polys"]], roles=n["roles"]))

    # ---- rings (stepped relief)
    if V["rings"]:
        th, lifts = V["rings"]["thresholds"], V["rings"]["lifts"]
        split = []
        for g in full:
            buckets = {}
            for p, r in zip(g["polys"], g["roles"]):
                zc = np.mean([v[2] for v in p])
                k = 0 if r in ("wall", "cap") else sum(zc > t for t in th)
                buckets.setdefault(k, ([], []))
                # walls keep their foot on the ground: only the top edge follows its ring
                buckets[k][0].append([v + np.array([0, 0, lifts[k] if v[2] > 0.01 else 0.0]) for v in p])
                buckets[k][1].append(r)
            for k, (P, R) in buckets.items():
                split.append(dict(name=f"{g['name']}_R{k}", polys=P, roles=R))
        full = split

    # ---- slits
    lines = []
    for kind, wdt in V["slits"]:
        if kind == "C13": lines += [((-5, 0), (5, 0), wdt)]
        if kind == "DIAG": lines += [((-5, -10), (5, 10), wdt), ((-5, 10), (5, -10), wdt)]
    if lines:
        for g in full:
            if any(r in ("wall", "cap") for r in g["roles"]): continue
            apply_slits(g, lines, zmin=max(hwc, hwm) + din + 0.01)
    return full

def apply_slits(g, lines, zmin):
    # weld
    keys = {}; verts = []; faces = []
    for p in g["polys"]:
        f = []
        for v in p:
            k = tuple(np.round(v, 6))
            if k not in keys: keys[k] = len(verts); verts.append(np.array(v, float))
            f.append(keys[k])
        faces.append(f)
    edges = set()
    for f in faces:
        for a in range(len(f)): edges.add(tuple(sorted((f[a], f[(a + 1) % len(f)]))))
    # one plan offset per (vertex, slit line), toward the group's own side
    move = [np.zeros(3) for _ in verts]
    for (a, b, wdt) in lines:
        a, b = np.array(a, float), np.array(b, float); u = (b - a) / np.linalg.norm(b - a); nrm = np.array([-u[1], u[0]])
        on = lambda v: abs((v[:2] - a) @ nrm) < 0.01 and -0.01 <= (v[:2] - a) @ u <= np.linalg.norm(b - a) + 0.01
        hit = set()
        for (i, j) in edges:
            if on(verts[i]) and on(verts[j]): hit.update((i, j))
        for vi in hit:
            if verts[vi][2] < zmin: continue
            adj = [np.mean([verts[x] for x in f], 0) for f in faces if vi in f]
            side = np.sign(np.mean([(c[:2] - a) @ nrm for c in adj]))
            move[vi][:2] += side * nrm * wdt / 2
    g["polys"] = [[verts[i] + move[i] for i in f] for f in faces]

# ----------------------------------------------------------------- blender output
COLORS = {"crown": (0.93, 0.89, 0.80, 1), "field": (0.80, 0.74, 0.64, 1),
          "border": (0.62, 0.55, 0.47, 1), "wall": (0.50, 0.50, 0.52, 1)}

def category(p, r):
    if r == "wall": return "wall"
    if r in ("band", "cap"): return "border"
    if r == "crown": return "crown"
    zc = np.mean([v[2] for v in p])
    return "crown" if zc >= CROWN_Z else ("border" if zc < BORDER_Z else "field")

def enforce_planar(poly):
    """quads that drifted out of plane (e.g. after slit offsets) become two triangles"""
    if len(poly) == 3 or (planarity(poly) < PLANAR_TOL and convex(poly)):
        return [poly]
    a, b, c, d = poly
    if np.linalg.norm(a - c) <= np.linalg.norm(b - d):
        return [[a, b, c], [a, c, d]]
    return [[a, b, d], [b, c, d]]

def inset(poly, d):
    p = np.array(poly); n = normal(poly); out = []
    for k in range(len(p)):
        e1 = p[k] - p[k - 1]; e2 = p[(k + 1) % len(p)] - p[k]
        n1 = np.cross(n, e1 / np.linalg.norm(e1)); n2 = np.cross(n, e2 / np.linalg.norm(e2))
        off = d * (n1 + n2) / (1 + n1 @ n2)
        lim = 0.3 * min(np.linalg.norm(e1), np.linalg.norm(e2))
        if np.linalg.norm(off) > lim: off *= lim / np.linalg.norm(off)   # acute corner: clamp
        out.append(p[k] + off)
    return out

def orient(poly, role):
    n = normal(poly)
    if role == "wall":
        c = np.mean(poly, 0); want = np.array([c[0], c[1], 0.])
        return poly if n @ want >= 0 else poly[::-1]
    return poly if n[2] >= 0 else poly[::-1]


