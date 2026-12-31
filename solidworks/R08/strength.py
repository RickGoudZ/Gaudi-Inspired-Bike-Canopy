"""Strength check of the R08 skin and the steel frame: linear 3D beam and spring model -> strength.json, strength.csv.

    python strength.py --design   choose rails and seats, write plan.json, then check it
    python strength.py            check plan.json with the sizes in SIZE
    python strength.py --quiet    only the summary

A first engineering check, not a structural approval. Units N, mm, MPa. What is in the model:
  steel   every tube as beams along its centre line, rigid where tubes touch, fixed or pinned at six feet
  skin    every rim as a closed beam loop, every joint bar as a beam hung in the rim, sheets only as load
  under   rails under the long seams, clips from rail to rim and hangers from tube to rim, bolted into the rim from below
  links   388 clamps (they press, they do not hold along the seam) and 214 collars as springs (rubber pads), so load finds its own way to the tubes
Loads: EN 1991 (see LOADS). Not in the model: fatigue, weld and joint strength of the tubes, real slip, drifted snow.
"""
from functools import lru_cache
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS', '4')
from ctx import *
import csv, hashlib
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
quiet = '--quiet' in sys.argv

# ---- sizes ---------------------------------------------------------------------------------------------
SIZE = dict(rim_box=20., rim_wall=2., lip_end=47., lip=2., height=25., bar_width=56., bar_flange=2., bar_web=2., bar_depth=50., foot=40., foot_t=4., groove=8.4, groove_wall=3., groove_deep=7.)      # as rims.py
FO = 215 / 1.1                     # EN AW-6005A T6 extrusion up to 5 mm, gamma M1 1.1
FO_WELD = 115 / 1.1                # the same bar within 30 mm of a weld (EN 1999-1-1, table 3.2b)
FY = 355.                          # S355, gamma M0 1.0
QP = .65e-3                        # peak wind pressure, N/mm2 (BASEPLATE_DESIGN.md; 0.60 by EN 1991-1-4 NL area III, open land, 6.5 m)
SNOW = .56e-3                      # 0.7 x 0.8 kN/m2 on plan
MU = .3                            # rubber on wet metal
TURN = .31                         # mm the clamp bolt travels after the cap touches its bed (M8: a quarter turn). Low on purpose: more would bend the 4 mm plates, see clamp_pull().
                                   # So a clamp only presses, it is not counted to hold a panel along or across the seam (TOUCH)
TOUCH = np.array([.05, .05, 1, .05, .05, .05])      # share of its stiffness that a clamp keeps in every direction: square to the seam all of it


def section(rects):
    """[(y0, y1, z0, z1)] -> A, Iy (out of the panel plane), Iz, extreme distances."""
    A = sum((b - a) * (d - c) for a, b, c, d in rects); yc = sum((b - a) * (d - c) * (a + b) / 2 for a, b, c, d in rects) / A; zc = sum((b - a) * (d - c) * (c + d) / 2 for a, b, c, d in rects) / A
    Iy = sum((b - a) * (d - c) ** 3 / 12 + (b - a) * (d - c) * ((c + d) / 2 - zc) ** 2 for a, b, c, d in rects)
    Iz = sum((d - c) * (b - a) ** 3 / 12 + (b - a) * (d - c) * ((a + b) / 2 - yc) ** 2 for a, b, c, d in rects)
    return A, Iy, Iz, max(max(d - zc, zc - c) for a, b, c, d in rects), max(max(b - yc, yc - a) for a, b, c, d in rects)


def sections(z):
    h, b, t = z['height'] / 2, z['rim_box'], z['rim_wall']
    w3, sl, ch = z['groove_wall'], z['groove'] / 2, z['groove_deep']      # underside: a groove with a second wall above it
    rim = section([(0, b, h - t, h), (0, b / 2 - sl, -h, -h + w3), (b / 2 + sl, b, -h, -h + w3), (t, b - t, -h + w3 + ch, -h + w3 + ch + t), (0, t, -h + w3, h - t), (b - t, b, -h + w3, h - t), (b, z['lip_end'], h - z['lip'], h), (b, z['lip_end'], -h, -h + z['lip'])])
    hi = 2 * h - w3 - ch - t; a = (b - t) * hi; Jr = 4 * a * a * t / (2 * (b - t + hi))      # only the closed part above the groove twists stiffly
    w, f, s_ = z['bar_width'] / 2, z['bar_flange'], z['bar_web'] / 2
    r = [(-w, w, h - f, h), (-w, w, -h, -h + f), (-s_, s_, -h + f, h - f)]
    if z['bar_depth']: r += [(-z['foot'] / 2, z['foot'] / 2, -h - z['bar_depth'], -h - z['bar_depth'] + z['foot_t']), (-1.5, 1.5, -h - z['bar_depth'] + z['foot_t'], -h)]    # fin under the panel with a foot flange
    bar = section(r); return dict(rim=rim + (Jr, 70000., 27000.), bar=bar + (sum(max(q[1] - q[0], q[3] - q[2]) * min(q[1] - q[0], q[3] - q[2]) ** 3 / 3 for q in r), 70000., 27000.))


def chs(d, t):
    A = np.pi / 4 * (d ** 2 - (d - 2 * t) ** 2); I = np.pi / 64 * (d ** 4 - (d - 2 * t) ** 4); return A, I, I, d / 2, d / 2, 2 * I, 210000., 81000.


# ---- model -----------------------------------------------------------------------------------------------
class Model:
    def __init__(self): self.x = []; self.el = []; self.sp = []; self.fix = []
    def node(self, p): self.x.append(np.asarray(p, float)); return len(self.x) - 1
    def beam(self, i, j, sec, z, tag):
        if norm(self.x[i] - self.x[j]) > .5: self.el.append((i, j, sec, z, tag))
    def spring(self, i, j, p, axes, k, tag): self.sp.append((i, j, np.asarray(p, float), np.asarray(axes, float), np.asarray(k, float), tag))


solid = lambda d: 'CHS%.3fx%.3f' % (d, d / 2)               # a full round bar
across = lambda v: np.eye(3)[abs(v).argmin()]                # any direction that is not along v
BARS = {}                                                    # {(k, l): mm}, thickness of the joint bars at both ends of a rail, where design() chose more than the standard one
BAR_CAT = [40., 45., 50., 55., 60., 70.]
bar_of = lambda q, sec: max(BARS.get(q, BAR_CAT[0]), next((b for b in BAR_CAT if b >= float(sec[3:].split('x')[0]) - 6), BAR_CAT[-1]))
STEM = 1.3                                                   # the stem from hub to tube, against the thickest bar of the joint


def skew(r): return np.array([[0, r[2], -r[1]], [-r[2], 0, r[0]], [r[1], -r[0], 0]])       # u(p) = u + skew(r) @ theta


def beam_k(L, q):
    A, Iy, Iz, _, _, J, E, G = q; k = np.zeros((12, 12)); a = E * A / L; g = G * J / L
    k[0, 0] = k[6, 6] = a; k[0, 6] = k[6, 0] = -a; k[3, 3] = k[9, 9] = g; k[3, 9] = k[9, 3] = -g
    for I, v, r, sg in ((Iz, 1, 5, 1), (Iy, 2, 4, -1)):
        b = E * I / L ** 3; d = [v, r, v + 6, r + 6]; m = b * np.array([[12, sg * 6 * L, -12, sg * 6 * L], [sg * 6 * L, 4 * L * L, -sg * 6 * L, 2 * L * L], [-12, -sg * 6 * L, 12, -sg * 6 * L], [sg * 6 * L, 2 * L * L, -sg * 6 * L, 4 * L * L]])
        for i in range(4):
            for j in range(4): k[d[i], d[j]] += m[i, j]
    return k


def assemble(m, secs):
    n = len(m.x); I, J, V = [], [], []; store = []
    def add(d, k): I.append(np.repeat(d, len(d))); J.append(np.tile(d, len(d))); V.append(k.ravel())
    for i, j, sec, z, tag in m.el:
        e = m.x[j] - m.x[i]; L = norm(e); e = e / L; y = np.cross(z, e); y = y / norm(y); T = np.kron(np.eye(4), np.array([e, y, np.cross(e, y)]))
        k = beam_k(L, secs[sec]); d = np.r_[6 * i:6 * i + 6, 6 * j:6 * j + 6]; add(d, T.T @ k @ T); store.append((d, k @ T, L))
    links_ = []
    for i, j, p, ax, k, tag in m.sp:
        B = np.zeros((6, 12)); B[:3, :3] = -ax; B[:3, 3:6] = -ax @ skew(p - m.x[i]); B[:3, 6:9] = ax; B[:3, 9:] = ax @ skew(p - m.x[j]); B[3:, 3:6] = -ax; B[3:, 9:] = ax
        d = np.r_[6 * i:6 * i + 6, 6 * j:6 * j + 6]; add(d, B.T @ (k[:, None] * B)); links_.append((d, k[:, None] * B))
    K = coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), shape=(6 * n, 6 * n)).tocsc()
    free = np.setdiff1d(np.arange(6 * n), m.fix); return K, splu(K[free][:, free]), free, store, links_


def on_loop(c, p):
    """Nearest point of the closed polyline c (n, 2) to p: index of the segment and fraction."""
    a, b = c, np.roll(c, -1, 0); d = b - a; f = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1); q = norm(a + d * f[:, None] - p, axis=1); i = int(q.argmin()); return i, float(f[i])


def extra_collars(outline, stations, gap, reach=55.):
    """More seats: along every rim that runs beside a tube, so that no stretch between two seats is longer than gap."""
    have = defaultdict(list); out = []
    for r in stations:
        for a in r['Panels'].split(): have[a].append(r['at'])
    trees = [cKDTree(l) for l in lines]
    for k in ks:
        ring = outline[k].exterior; n = int(ring.length / 25); xy = np.array([ring.interpolate(i / n, normalized=True).coords[0] for i in range(n)]); w = world(k, xy)
        for i, l in enumerate(lines):
            d, q = trees[i].query(w); on = d < rads[i] + reach; e = np.roll(w, -1, 0) - np.roll(w, 1, 0); tg = l[np.minimum(q + 2, len(l) - 1)] - l[np.maximum(q - 2, 0)]
            on &= abs((e * tg).sum(1)) > .94 * norm(e, axis=1) * norm(tg, axis=1)
            if on.all() or not on.any(): continue
            st = int(np.flatnonzero(~on)[0]); idx = (np.arange(n) + st) % n; f = on[idx]; c = np.flatnonzero(np.diff(np.r_[0, f.astype(int), 0]))
            for a, b in zip(c[::2], c[1::2]):
                run = idx[a:b]; L = len(run) * 25.
                if L < 150: continue
                at = sorted(j for h in have[k] for j in [int(norm(w[run] - h, axis=1).argmin())] if norm(w[run[j]] - h) < rads[i] + 80)
                stops = [None] + at + [None]
                for x, y in zip(stops[:-1], stops[1:]):              # free ends keep at most gap / 4 beyond the last seat
                    lo = 0 if x is None else x; hi = len(run) - 1 if y is None else y; span = (hi - lo) * 25.
                    if x is None and y is None: m_ = max(1, int(np.ceil(span / gap))); new = [lo + (hi - lo) * (z + .5) / m_ for z in range(m_)]
                    elif x is None or y is None:
                        m_ = int(np.ceil((span - gap / 4) / gap)) if span > gap / 4 else 0; step = (span - gap / 4) / max(m_, 1) / 25.
                        new = [hi - step * (z + 1) if x is None else lo + step * (z + 1) for z in range(m_)]
                    else: m_ = int(np.ceil(span / gap)) - 1; new = [lo + (hi - lo) * (z + 1) / (m_ + 1) for z in range(m_)]
                    for z in new:
                        p = run[int(round(np.clip(z, 0, len(run) - 1)))]; out.append(dict(Group='N-%s-%d' % (k, len(out)), Kind='New', Beam=str(i + 1), Panels=k, at=l[q[p]], ix=int(q[p]), seat=w[p]))
    return out


def clip_plan(rails, LINE, gap, at_bars, clear=75.):
    """[(id, k, l, fraction)] seats on the rails: at joint bars, near both ends and never more than gap apart, clear of the R06 clamps."""
    out = []
    for (k, l) in rails:
        L = norm(LINE[k, l][1] - LINE[k, l][0]); taken = [x[3] * L for x in links if (x[1], x[2]) == (k, l)]
        def free(x):                                             # nearest place that is clear of a clamp
            for d in range(0, 200, 5):
                for y in (x - d, x + d):
                    if 120 < y < L - 120 and all(abs(y - z) >= clear for z in taken): return y
        at = []
        for x in at_bars.get((k, l), []):
            y = free(x)
            if y is not None and all(abs(y - z) > 90 for z in at): at.append(y)
        stops = sorted([-gap / 2 + 120] + at + [L + gap / 2 - 120])
        for x, y in zip(stops[:-1], stops[1:]):
            m_ = int(np.ceil((y - x) / gap)) - 1
            for z in range(m_):
                w = free(x + (y - x) * (z + 1) / (m_ + 1))
                if w is not None and all(abs(w - v) > 60 for v in at): at.append(w)
        out += [('Clip-%s-%s-%d' % (k, l, i + 1), k, l, x / L) for i, x in enumerate(sorted(at))]
    return out


EXTRA = extra      # crown seams without clamps in R06


def bar_plan(k, g):
    """Joint bars of panel k: [2 points] each, from bar_at."""
    at, c, d = bar_at(k, g); out = []; inside = g.buffer(-20, join_style=2)
    for x in at:
        for p in s.get_parts(inside & s.LineString([c * x - d * 2e4, c * x + d * 2e4])):
            if p.length > 100: out.append([np.array(p.coords[0]), np.array(p.coords[-1])])
    return out


def bar_at(k, g):
    """Where the joint bars go, across the downhill direction: as many as the sheet width (2060) and the maker's load table ask for."""
    d = np.array([0, 0, -1.]) + R[k][2] * R[k][2][2]; d = R[k][:2] @ d; d = unit(d) if norm(d) > 1e-6 else np.array([0., 1.]); c = np.array([-d[1], d[0]])
    q = g.buffer(-27, join_style=2); v = np.vstack([p.exterior.coords for p in s.get_parts(q)]); a0, a1 = (v @ c).min(), (v @ c).max(); need = 1.5 * QP * 1000 * max(map(abs, zones(N[k].mean(0))))
    strip = lambda a, b: s.Polygon([c * u + d * w for u, w in ((a, -2e4), (b, -2e4), (b, 2e4), (a, 2e4))])
    for n in range(6):
        at = [a0 + (a1 - a0) * (i + 1) / (n + 1) for i in range(n)]; cuts = [a0 - 8] + at + [a1 + 8]; ok = True
        for x, y in zip(cuts[:-1], cuts[1:]):
            p = q & strip(x + 8, y - 8)
            if p.area > 1: h = np.vstack([z.exterior.coords for z in s.get_parts(p) if z.geom_type == 'Polygon']); w = np.ptp(h @ c); ok &= w <= 2060 and sheet_load(w, np.ptp(h @ d)) * 1.1 >= need
        if ok: break
    return at, c, d


def free_edges():
    """{(k, 'edge n'): line} panel edges on no seam, whose middle is more than 60 mm from the tube beside them."""
    out = {}; T = cKDTree(np.vstack(lines)); rr = np.concatenate([[r] * len(l) for l, r in zip(lines, rads)])
    for k in ks:
        for n, (a, b) in enumerate(combinations(range(3), 2)):
            e = np.array([N[k][a], N[k][b]])
            if any(k in q and max(min(norm(e[0] - d[0]), norm(e[0] - d[1])), min(norm(e[1] - d[0]), norm(e[1] - d[1]))) < 200 for q, d in list(direct.items()) + list(EXTRA.items())): continue
            d, i = T.query(e.mean(0))
            if d - rr[i] > 60 and e[:, 2].max() > 600: out[k, 'edge%d' % n] = e
    return out


def tube_above(k, i, p):
    """How far tube i stays above the plane of panel k at p, in mm. More than 5: the rain cover runs under the tube, so nothing can reach the tube from below without a hole."""
    l = lines[i]; return float((l[norm(l - p, axis=1).argmin()] - p) @ (up[k] * R[k][2]) - rads[i])


def arch_seams():
    """{(k, l): line} two panel edges under an arch that floats above the rain cover between them: line halfway between the two edges."""
    E = [(k, np.array([N[k][a], N[k][b]])) for k in ks for a, b in combinations(range(3), 2)]; T = cKDTree(np.array([e.mean(0) for _, e in E])); out = {}; known = {frozenset(q) for q in list(direct) + list(EXTRA)}
    for x, y in T.query_pairs(260):
        (k, e), (l, f) = sorted((E[x], E[y]), key=lambda q: q[0]); f = f if norm(f[0] - e[0]) + norm(f[1] - e[1]) < norm(f[1] - e[0]) + norm(f[0] - e[1]) else f[::-1]
        if k == l or frozenset((k, l)) in known or abs(unit(e[1] - e[0]) @ unit(f[1] - f[0])) < .98: continue
        c = e.mean(0); i = min(range(len(lines)), key=lambda j: norm(lines[j] - c, axis=1).min() - rads[j])
        if tube_above(k, i, c) > 5: out[k, l] = (e + f) / 2
    return out


def seam_lines(): return {**direct, **EXTRA, **arch_seams(), **free_edges()}


def seam_frame(k, l):
    """Start, direction, outward normal and length of a seam; the normal halves the fold."""
    e = seam_lines_()[k, l]; t = unit(e[1] - e[0]); nk = up[k] * R[k][2]; nl = up[l] * R[l][2] if l in N else nk; n = unit(nk + nl); return e[0], t, unit(n - t * (t @ n)), norm(e[1] - e[0])


@lru_cache(None)
def seam_lines_(): return seam_lines()


@lru_cache(None)
def under_shape():
    """{seam: cross section seen along the seam of all that hangs under it: clamps, and the rim with a clip bolt}; x across, y outward."""
    outline = {k: s.Polygon(v) for k, v in json.load(open(os.path.join(OUT, 'outlines.json'))).items()}; by = defaultdict(list); out = {}
    for p in load_parts('clamps'): by[tuple(p['link'].split('-')[:2])].append(p['solid'])
    fins = defaultdict(list)
    for p in load_parts('rims'):
        if p['kind'] == 'Bar': fins[p['panels'][0]].append(vv(p['solid']))
    for q in seam_lines_():
        o, t, n, L = seam_frame(*q); y = np.cross(n, t); shapes = []
        for m in by[q]: v = vv(m) - o; shapes.append(s.MultiPoint(np.c_[v @ y, v @ n]).convex_hull)
        for k in q:
            if k not in N: continue
            for v in fins[k]:                                   # a joint bar that ends at this seam
                v = v - o; v = v[(v @ t > 0) & (v @ t < L) & (abs(v @ y) < 160)]
                if len(v) > 3: shapes.append(s.MultiPoint(np.c_[v @ y, v @ n]).convex_hull)
            nk = up[k] * R[k][2]; ring = outline[k].exterior; w = world(k, np.array([ring.interpolate(i / 400, normalized=True).coords[0] for i in range(400)])) - o
            a = w @ t; c = np.array([outline[k].centroid.coords[0]]); side = np.sign((world(k, c)[0] - o) @ y); near = (a > 60) & (a < L - 60) & (abs(w @ y) < 130); e = side * (w @ y)[near]; e = e[e < e.min() + 25] if len(e) else np.array([0.])
            inw = unit(np.cross(nk, t)); inw = inw * np.sign(inw @ y * side) if abs(inw @ y) > 1e-6 else inw; p2 = lambda d, h: (inw * d + nk * h); d0 = e.min() / max(.2, abs(inw @ y)); d1 = e.max() / max(.2, abs(inw @ y))
            for (a0, a1, h0, h1) in ((d0, d0 + 120, -13.5, 12.5), (d0 + 1, d1 + 22, -28, 0)):
                v = np.array([p2(a0, h0), p2(a1, h0), p2(a1, h1), p2(a0, h1)]); shapes.append(s.MultiPoint(np.c_[v @ y, v @ n]).convex_hull)
        out[q] = s.union_all(shapes)
    return out


def drop(q, sec):
    """How far the rail axis hangs under the seam line, so that the rail clears clamps, rims and clip bolts by 3 mm."""
    r = float(sec[3:].split('x')[0]) / 2; g = under_shape()[q]; h = r + 14.
    while g.distance(s.Point(0, -h)) < r + 3: h += 1
    return h + (25 if q in arch_seams_() else 0)      # these two edges are up to 150 mm apart, so the bolts reach further down beside the line


@lru_cache(None)
def arch_seams_(): return arch_seams()


def build(pinned=True, gap=None, rails={}, plan_bars=False, loose=(), twins=()):
    """rails: {(k, l): CHS name}, a tube under that seam from arch to arch."""
    m = Model(); normal = {k: up[k] * R[k][2] for k in ks}
    outline = {k: s.Polygon(v) for k, v in json.load(open(os.path.join(OUT, 'outlines.json'))).items()}
    # steel
    tn = []; tree = []
    crossing = []
    for i, j in combinations(range(len(lines)), 2):
        d, q = cKDTree(lines[j]).query(lines[i]); touch = d < rads[i] + rads[j] + 5
        # one link per separate crossing: local minima of the distance
        a = np.flatnonzero(touch)
        for run in np.split(a, np.flatnonzero(np.diff(a) > 5) + 1) if len(a) else []:
            u = run[d[run].argmin()]; crossing.append((i, int(u), j, int(q[u])))
    LINE = seam_lines()
    stations = [r for r in csv.DictReader(open(os.path.join(HERE, '..', 'R06', 'connections.csv'))) if r['Kind'] != 'Seam']
    need = defaultdict(set)
    for r in stations: r['at'] = np.array(json.loads(r['Station XYZ mm or fraction']))
    new = extra_collars(outline, stations, gap) if gap else []
    ends_of = [(k, e) for k in ks for e in bar_plan(k, outline[k])] if plan_bars else []
    at_bars = defaultdict(list)                                 # a seat where a joint bar meets the rim: on the rail, else on the tube
    for k, ends in ends_of:
        for e in ends if gap else []:
            w = world(k, e[None])[0]; best = None
            for q in rails:
                if k not in q: continue
                l = LINE[q]; L = norm(l[1] - l[0]); x = float((w - l[0]) @ (l[1] - l[0]) / L); d = norm(w - l[0] - (l[1] - l[0]) * x / L)
                if 0 < x < L and d < 90 and (best is None or d < best[0]): best = (d, q, x)
            if best: at_bars[best[1]].append(best[2]); continue
            i, d = min(((i, norm(l - w, axis=1).min()) for i, l in enumerate(lines)), key=lambda x: x[1] - rads[x[0]])
            near = [norm(r.get('seat', r['at']) - w) - (0 if 'seat' in r else rads[int(r['Beam']) - 1]) for r in stations + new if k in r['Panels'].split()]
            if d < rads[i] + 90 and min(near + [1e9]) > 120: ix = int(norm(lines[i] - w, axis=1).argmin()); new.append(dict(Group='N-%s-%d' % (k, len(new)), Kind='New', Beam=str(i + 1), Panels=k, at=lines[i][ix], ix=ix, seat=w))
    for r in stations:                                          # an overloaded R06 collar gets a hanger on each side
        if r['Group'] not in twins: continue
        for k in r['Panels'].split():
            ring = outline[k].exterior; a0 = ring.project(s.Point(local(k, r['at'][None])[0][:2])); i = int(r['Beam']) - 1
            for sg in (-1, 1) if r['Group'] not in CROSS else () if r['Group'] in TIGHT else (ONE,):
                for a in range(110, 300, 10):
                    w = world(k, np.array([ring.interpolate((a0 + sg * a) % ring.length).coords[0]]))[0]; dist = norm(lines[i] - w, axis=1)
                    if dist.min() > rads[i] + 90: break
                    if min([norm(x['seat'] - w) for x in new if x['Panels'] == k] + [1e9]) < 70: break      # there is one already
                    ix = int(dist.argmin()); new.append(dict(Group='N-%s-%d' % (k, len(new)), Kind='New', Beam=str(i + 1), Panels=k, at=lines[i][ix], ix=ix, seat=w)); break
    new = [r for r in new if tube_above(r['Panels'], int(r['Beam']) - 1, r['seat']) <= 5]      # elsewhere the rail under the seam does the work
    for i, r in enumerate(new): r['Group'] = 'N-%s-%d' % (r['Panels'], i)
    m.seat_of = {r['Group']: r['seat'] for r in new}      # as planned
    for r in new:
        v = BUILT.get('Hanger-' + r['Group'][2:])
        if v: r['seat'] = np.array(v[0]); r['ix'] = int(norm(lines[int(r['Beam']) - 1] - np.array(v[1]), axis=1).argmin()); r['at'] = lines[int(r['Beam']) - 1][r['ix']]
    clips = clip_plan(rails, LINE, gap, at_bars) if gap else []; tight = [r['at'] for r in stations if r['Group'] in TIGHT]
    clips = [c for c in clips if min(norm(LINE[c[1], c[2]][0] + c[3] * (LINE[c[1], c[2]][1] - LINE[c[1], c[2]][0]) - p) for p in tight) > 350]
    clips = [(i, k, l, float((np.array(BUILT[i][0]) - LINE[k, l][0]) @ (LINE[k, l][1] - LINE[k, l][0]) / norm(LINE[k, l][1] - LINE[k, l][0]) ** 2) if i in BUILT else f) for i, k, l, f in clips]
    for r in new: need[int(r['Beam']) - 1].add(r['ix'])
    swap = {q: (i - 1, int(norm(lines[i - 1] - np.array(p), axis=1).argmin())) for q, (i, p) in SWAP.items()}
    for i, u in swap.values(): need[i].add(u)
    hub = {q: (v[2] - 1, int(norm(lines[v[2] - 1] - np.array(v[3]), axis=1).argmin())) for q, v in ENDS.items() if v[2]}
    for i, u in hub.values(): need[i].add(u)
    for i, u, j, v in crossing: need[i].add(u); need[j].add(v)
    for r in stations: i = int(r['Beam']) - 1; r['at'] = np.array(json.loads(r['Station XYZ mm or fraction'])); r['ix'] = int(norm(lines[i] - r['at'], axis=1).argmin()); need[i].add(r['ix'])
    stations = stations + new; m.new = new; m.newclamps = m.clips = clips; m.bars = ends_of; m.LINE = LINE
    where = {}
    for i, l in enumerate(lines):
        arc = np.r_[0, np.cumsum(norm(np.diff(l, axis=0), axis=1))]; ix = set(np.searchsorted(arc, np.arange(0, arc[-1], 150)).tolist()) | {len(l) - 1}
        ix = sorted(ix | need[i]); prev = None; plane = unit(np.cross(l[-1] - l[0], [0, 0, 1.]))
        for u in ix:
            where[i, u] = m.node(l[u])
            if prev is not None: m.beam(prev, where[i, u], 'CHS193.7x8' if rads[i] > 90 else 'CHS114.3x5', plane, ('tube', i + 1))
            prev = where[i, u]
        for u in (0, len(l) - 1):
            if rads[i] > 90: m.fix += [6 * where[i, u] + d for d in range(3 if pinned else 6)]
    for i, u, j, v in crossing: m.spring(where[i, u], where[j, v], (lines[i][u] + lines[j][v]) / 2, np.eye(3), [1e6] * 3 + [1e10] * 3, ('weld', i + 1, j + 1))
    # rims and bars
    def inset(g):                                   # rim centre line; less inset where a narrow neck would close
        for d in (12, 8, 5, 3, 1, 0):
            q = g.buffer(-d, join_style=2).simplify(1.5)
            if q.geom_type == 'Polygon' and q.area > .7 * g.area: return np.array(s.orient_polygons(q).exterior.coords)[:-1]
    loop = {k: inset(outline[k]) for k in ks}
    want = defaultdict(list); con = []
    for key, k, l, frac, size in links:
        e = LINE[k, l]; p = e[0] + frac * (e[1] - e[0]); con.append(('clamp', key, k, l, p, unit(e[1] - e[0])))
        for a in (k, l): want[a].append((on_loop(loop[a], local(a, p)[:2]), ('clamp', key)))
    for key, k, l, frac in clips:
        p = LINE[k, l][0] + frac * (LINE[k, l][1] - LINE[k, l][0])
        for a in (k, l)[:1 if l not in N else 2]: want[a].append((on_loop(loop[a], local(a, np.array(BUILT['%s %s' % (key, a)][0]) if '%s %s' % (key, a) in BUILT else p)[:2]), ('clip', key)))
    for r in stations:
        for a in r['Panels'].split(): want[a].append((on_loop(loop[a], local(a, r.get('seat', r['at']))[:2]), ('collar', r['Group'])))
    bars = defaultdict(list)
    if not plan_bars:
        for p in load_parts('rims'):
            if p['kind'] == 'Bar': k = p['panels'][0]; q = local(k, vv(p['solid']))[:, :2]; c = q.mean(0); a = np.linalg.svd(q - c, full_matrices=False)[2][0]; h = (q - c) @ a; ends_of.append((k, [c + a * h.min(), c + a * h.max()]))
    for k, ends in ends_of:
            bars[k].append(ends)
            for i, x in enumerate(ends): want[k].append((on_loop(loop[k], x), ('bar', len(bars[k]) - 1, i)))
    seat = {}; rn = {}; rimnodes = defaultdict(list); span = {}
    for k in ks:
        c = loop[k]; todo = defaultdict(list)
        for (i, f), tag in want[k]: todo[i].append((f, tag))
        seq = []
        for i in range(len(c)):
            a, b = c[i], c[(i + 1) % len(c)]; L = norm(b - a); f = sorted({0.} | {round(x, 6) for x, _ in todo[i]} | set(np.linspace(0, 1, int(L / 120) + 1, endpoint=False).round(6)))
            f = [x for x in f if x < 1]; f = [x for n, x in enumerate(f) if n == 0 or x - f[n - 1] > 1e-5]
            for x in f:
                q = a + (b - a) * x
                if rimnodes[k] and min(norm(rimnodes[k][-1][0] - q), norm(rimnodes[k][0][0] - q)) < 1: continue      # same spot: one node, or the loop is cut
                n = m.node(world(k, q[None])[0]); seq.append(n); rimnodes[k].append((q, n))
        for i in range(len(seq)): m.beam(seq[i], seq[(i + 1) % len(seq)], 'rim', normal[k], ('rim', k))
        P2 = np.array([q for q, _ in rimnodes[k]])
        for (i, f), tag in want[k]:
            q = c[i] + (c[(i + 1) % len(c)] - c[i]) * f; rn[k, tag] = rimnodes[k][int(norm(P2 - q, axis=1).argmin())][1]
    barnodes = defaultdict(list)
    for k, bs in bars.items():
        for b, (p, q) in enumerate(bs):
            prev = None; n_ = max(4, int(norm(q - p) / 150)); pp = [p + (q - p) * i / n_ for i in range(n_ + 1)]
            for x in pp:
                n = m.node(world(k, x[None])[0]); barnodes[k].append((x, n))
                if prev is not None: m.beam(prev, n, 'bar', normal[k], ('bar', '%s-%d' % (k, b + 1)))
                prev = n
            for i, x in ((0, barnodes[k][-n_ - 1][1]), (1, prev)): m.spring(rn[k, ('bar', b, i)], x, m.x[x], np.array([R[k][0], R[k][1], normal[k]]), [3e3, 3e3, 2e4, 1e4, 1e4, 1e4], ('barend', '%s-%d' % (k, b + 1)))
    # clamps and collars
    corner = []; joint = []; met = {}
    for (k, l), sec in rails.items():
        e = LINE[k, l]; t = unit(e[1] - e[0]); n = unit(normal[k] + normal.get(l, normal[k])); n = unit(n - t * (t @ n)); d = float(sec[3:].split('x')[0]); low = n * drop((k, l), sec); L = norm(e[1] - e[0])
        at = {0.: None, 1.: None}
        for key, a, b, frac in clips:
            if (a, b) == (k, l): at[frac] = key
        stop = {}
        for w in (0, 1):
            v = ENDS.get(('Rail-%s-%s' % (k, l), w))
            if v: x = float(1 - v[0] / L if w else v[0] / L); y = min((y for y in at if y not in (0., 1.)), key=lambda y: abs(y - x), default=9.); stop[y if abs(x - y) * L < 25 else x] = w
        for x in stop: at.setdefault(x, None)
        for x in np.linspace(0, 1, max(3, int(L / 250)))[1:-1]:
            if min(abs(x - y) for y in at) * L > 60: at[float(x)] = None
        prev = None
        for x in sorted(at):
            q = m.node(e[0] + (e[1] - e[0]) * x - low)
            if at[x]: seat[at[x]] = q
            if prev is not None: m.beam(prev, q, sec, n, ('rail', '%s-%s' % (k, l)))
            prev = q
            if x in stop: joint.append((('Rail-%s-%s' % (k, l), stop[x]), q))
            if x in (0., 1.) and ('Rail-%s-%s' % (k, l), int(x)) not in ENDS: corner.append((e[0] + (e[1] - e[0]) * x, q, '%s-%s' % (k, l)))
    groups = defaultdict(list)
    for name, q in joint: groups[ENDS[name][1]].append((name, q))
    for g in groups.values():                                  # as built by under.py: a solid bar from every rail end to one hub, and a stem from the hub to the tube
        of = lambda name: tuple(name[0].split('-', 2)[1:]); dia = {name: bar_of(of(name), rails[of(name)]) for name, _ in g}; hubp = np.mean([ENDS[name][3] for name, _ in g], 0); h = m.node(hubp)
        for name, q in g: m.beam(q, h, solid(dia[name]), across(hubp - m.x[q]), ('joint', '%s %s' % (name[0][5:], 'last' if name[1] else 'first'), of(name), (ENDS[name][4:5] or [.8])[0]))
        if g[0][0] in hub:
            i, u = hub[g[0][0]]; o = hubp - lines[i][u]; o = lines[i][u] + unit(o) * rads[i]; f = m.node(o); m.beam(h, f, solid(max(dia.values()) * STEM), across(o - hubp), ('joint', 'stem %s' % ENDS[g[0][0]][1], of(max(dia, key=dia.get)), (ENDS[g[0][0]][5:6] or [.8])[0]))
            m.spring(where[i, u], f, o, np.eye(3), [2e5] * 3 + [1e9] * 3, ('railend', ENDS[g[0][0]][1]))
    TT = cKDTree(np.array([m.x[q] for q in where.values()])); wn = list(where.values()); wr = [rads[i] for i, _ in where]; ends = []
    for p, q, name in corner:
        d, i = TT.query(p)
        if d < wr[i] + 90: m.spring(wn[i], q, m.x[q], np.eye(3), [2e4] * 3 + [1e5] * 3, ('railend', name))
        else: ends.append((p, q, name))
    for a in range(len(ends)):                                 # wall points where only rails meet: tied to each other
        for b in range(a):
            if norm(ends[a][0] - ends[b][0]) < 30: m.spring(ends[a][1], ends[b][1], (m.x[ends[a][1]] + m.x[ends[b][1]]) / 2, np.eye(3), [2e4] * 3 + [1e8] * 3, ('railend', ends[a][2])); break
    for _, key, k, l, p, t in con:
        n = unit(normal[k] + normal.get(l, normal[k])); t = unit(t - n * (t @ n)); y = np.cross(n, t)
        m.spring(rn[k, ('clamp', key)], rn[l, ('clamp', key)], p, [t, y, n], np.array([1100, 1100, 3400, 5.7e5, 5e5, 1.6e5]) * TOUCH, ('clamp', key))
    for key, k, l, frac in clips:                               # bolted into the hollow rim from below, slotted for heat
        e = LINE[k, l]; t = unit(e[1] - e[0]); p = e[0] + frac * (e[1] - e[0])
        for a in (k, l)[:1 if l not in N else 2]:
            if (key, a) in NO_ROOM: continue
            n = unit(normal[a] - t * (normal[a] @ t)); j = rn[a, ('clip', key)]; m.spring(where[swap[key, a]] if (key, a) in swap else seat[key], j, m.x[j] - 12.5 * n, [t, np.cross(n, t), n], [PAD * SLIDE, PAD, SEAT, 1e4 * SLIDE, 1e4 * SLIDE, 1e4 * SLIDE], ('clip', key, a))
    for r in stations:
        i = int(r['Beam']) - 1; t = unit(lines[i][min(r['ix'] + 2, len(lines[i]) - 1)] - lines[i][max(r['ix'] - 2, 0)])
        for a in r['Panels'].split():
            if r['Kind'] == 'New' and ('Hanger-%s-%d' % (a, int(r['Group'].split('-')[-1])), a) in NO_ROOM: continue
            j = rn[a, ('collar', r['Group'])]; n = unit(normal[a] - t * (normal[a] @ t)); y = np.cross(n, t)
            m.spring(where[i, r['ix']], j, m.x[j], [t, y, n], np.array([PAD, PAD, SEAT, 1e4, 1e4, 1e4]) if r['Kind'] == 'New' else np.array([500, 1000, 2000, 1e4, 1e4, 1e4]) * ([.05, .05, 1, .05, .05, .05] if r['Group'] in twins or r['Group'] in loose else 1), ('collar', r['Group'], a))      # beside twins the R06 collar only presses
    # load points: every 60 mm of sheet goes to the nearest rim or bar node
    lp = []
    for k in ks:
        nodes = rimnodes[k] + barnodes[k]; T = cKDTree(np.array([q for q, _ in nodes])); g = outline[k]; x0, y0, x1, y1 = g.bounds
        X = np.stack(np.meshgrid(np.arange(x0 + 20, x1, 40), np.arange(y0 + 20, y1, 40)), -1).reshape(-1, 2); X = X[s.contains_xy(g, X[:, 0], X[:, 1])]; c = np.bincount(T.query(X)[1], minlength=len(nodes)); f = g.area / max(1, c.sum())
        lp += [(nodes[i][1], k, c[i] * f) for i in np.flatnonzero(c)]
    return m, lp, normal, outline


# ---- loads -----------------------------------------------------------------------------------------------
def zones(c):
    """cp,net up and down for one panel, EN 1991-1-4 table 7.7 (duopitch canopy, 25 to 30 degrees)."""
    if abs(c[1]) > 8000: return -2.0, 1.9          # B, the two ends
    if abs(c[0]) < 1000: return -2.0, .7           # D, the ridge
    if abs(c[0]) > 4000: return -1.5, 1.6          # C, along the sides
    return -1.4, 1.3                               # A, the field


SKIN = 12. * 9.81e-6                                # N/mm2 on the panel: rims, sheets, strips, rubber and clamps, rounded up


def forces(m, lp, normal, steel):
    n = 6 * len(m.x); out = {}; C = {k: N[k].mean(0) for k in ks}
    G = np.zeros(n)
    for i, j, sec, z, tag in m.el:
        if sec.startswith('CHS'):
            w = steel[sec][0] * 7.85e-6 * 9.81 * norm(m.x[i] - m.x[j]) / 2; G[6 * i + 2] -= w; G[6 * j + 2] -= w
    P = {}
    def pressure(fn):
        f = np.zeros(n)
        for i, k, a in lp: f[6 * i:6 * i + 3] += fn(k) * a
        return f
    G += pressure(lambda k: np.array([0, 0, -SKIN])); out['G'] = G
    flat_ = lambda k: abs(normal[k][2])
    snow = lambda k: np.array([0, 0, -SNOW * flat_(k) * np.clip((60 - np.degrees(np.arccos(min(1, flat_(k))))) / 30, 0, 1)])
    out['S'] = pressure(snow); out['S half'] = pressure(lambda k: snow(k) * (C[k][0] > 0)); out['S other half'] = pressure(lambda k: snow(k) * (C[k][0] < 0))
    w = lambda cp, k: -normal[k] * QP * cp           # cp > 0 pushes inward
    out['W down'] = pressure(lambda k: w(.9, k)); out['W up'] = pressure(lambda k: w(-1.3, k))
    out['W down half'] = pressure(lambda k: w(.9 * (C[k][0] > 0), k)); out['W up half'] = pressure(lambda k: w(-1.3 * (C[k][0] > 0), k))
    out['W down other half'] = pressure(lambda k: w(.9 * (C[k][0] < 0), k)); out['W up other half'] = pressure(lambda k: w(-1.3 * (C[k][0] < 0), k))
    for name, d in (('W from x', np.array([1., 0, 0])), ('W from y', np.array([0, 1., 0])), ('W from -x', np.array([-1., 0, 0])), ('W from -y', np.array([0, -1., 0]))):
        out[name] = pressure(lambda k: w(.8 if normal[k] @ d < -.5 else -.5 if normal[k] @ d > .5 else -.9, k))
    out['W zones up'] = pressure(lambda k: w(zones(C[k])[0], k)); out['W zones down'] = pressure(lambda k: w(zones(C[k])[1], k))
    return out


COMBO = {'1.35 G': {'G': 1.35}, '1.2 G + 1.5 S': {'G': 1.2, 'S': 1.5}, '1.2 G + 1.5 S half': {'G': 1.2, 'S half': 1.5}, '1.2 G + 1.5 W down': {'G': 1.2, 'W down': 1.5}, '0.9 G + 1.5 W up': {'G': .9, 'W up': 1.5},
         '1.2 G + 1.5 W down half': {'G': 1.2, 'W down half': 1.5}, '0.9 G + 1.5 W up half': {'G': .9, 'W up half': 1.5}, '0.9 G + 1.5 W from x': {'G': .9, 'W from x': 1.5}, '0.9 G + 1.5 W from y': {'G': .9, 'W from y': 1.5},
         '0.9 G + 1.5 W zones up': {'G': .9, 'W zones up': 1.5}, '1.2 G + 1.5 W zones down': {'G': 1.2, 'W zones down': 1.5}}
COMBO.update({c.replace(a, b): {q.replace(a, b): f for q, f in v.items()} for a, b in (('S half', 'S other half'), ('down half', 'down other half'), ('up half', 'up other half'), ('from x', 'from -x'), ('from y', 'from -y')) for c, v in list(COMBO.items()) if a in c})      # the roof is not quite the same on both sides
STEEL = {'CHS193.7x8': chs(193.7, 8.), 'CHS114.3x5': chs(114.3, 5.)}


def solve(m, lp, normal, size):
    secs = {**STEEL, **{e[2]: chs(*map(float, e[2][3:].split('x'))) for e in m.el if e[2].startswith('CHS')}, **sections(size)}; K, lu, free, store, ln = assemble(m, secs); F = forces(m, lp, normal, secs); res = {}
    for c, q in COMBO.items():
        f = sum(F[a] * b for a, b in q.items()); u = np.zeros(len(f)); u[free] = lu.solve(f[free])
        inner = np.array([k @ u[d] for d, k, L in store]); react = (K @ u - f)[m.fix]
        res[c] = dict(u=u, beam=inner, link=np.array([k @ u[d] for d, k in ln]), react=react, load=f)
    return secs, res


def geometric(m, inner, secs):
    """Second-order stiffness from the axial forces (beam-column terms)."""
    n = len(m.x); I, J, V = [], [], []
    for (i, j, sec, z, tag), f in zip(m.el, inner):
        e = m.x[j] - m.x[i]; L = norm(e); e = e / L; y = np.cross(z, e); y = y / norm(y); T = np.kron(np.eye(4), np.array([e, y, np.cross(e, y)])); P_ = f[6]
        k = np.zeros((12, 12)); c = P_ / 30 / L
        for v, r, sg in ((1, 5, 1), (2, 4, -1)):
            d = [v, r, v + 6, r + 6]; q = c * np.array([[36, sg * 3 * L, -36, sg * 3 * L], [sg * 3 * L, 4 * L * L, -sg * 3 * L, -L * L], [-36, -sg * 3 * L, 36, -sg * 3 * L], [sg * 3 * L, -L * L, -sg * 3 * L, 4 * L * L]]); k[np.ix_(d, d)] += q
        d = np.r_[6 * i:6 * i + 6, 6 * j:6 * j + 6]; I.append(np.repeat(d, 12)); J.append(np.tile(d, 12)); V.append((T.T @ k @ T).ravel())
    return coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), shape=(6 * n, 6 * n)).tocsc()


def buckling(m, secs, res, cases):
    """Load factor at which the whole model buckles (linear). Above 10 second-order effects may be left out (EN 1993-1-1, 5.2.1)."""
    from scipy.sparse.linalg import eigsh, LinearOperator
    K, lu, free, _, _ = assemble(m, secs); out = {}; Kf = K[free][:, free]
    for c in cases:
        Kg = geometric(m, res[c]['beam'], secs)[free][:, free]; op = LinearOperator(Kf.shape, matvec=lu.solve)
        w, v = eigsh(-Kg, k=2, M=Kf, Minv=op, which='LA', tol=1e-4); u = np.zeros(K.shape[0]); u[free] = v[:, -1]; a = norm(u.reshape(-1, 6)[:, :3], axis=1); out[c] = (1 / w[-1], m.x[int(a.argmax())].round())
    return out


def stress(m, secs, inner):
    out = np.zeros(len(m.el))
    for e, (i, j, sec, z, tag) in enumerate(m.el):
        A, Iy, Iz, cz, cy_, J, E, G = secs[sec]; f = inner[e]; best = 0
        for o in (0, 6):
            if sec.startswith('CHS'): b = np.hypot(f[o + 4], f[o + 5]) / Iy * cz
            else: b = abs(f[o + 4]) / Iy * cz + abs(f[o + 5]) / Iz * cy_
            best = max(best, abs(f[o]) / A + b)
        out[e] = best
    return out


# ---- sheets: maker's table for 16 mm triple wall held on 4 sides with 20 mm grip, safety factor 1.3 included ----
TABLE_Q = np.array([.75, 1., 1.25, 1.5, 2.])                       # kN/m2
TABLE_L = {980: [5.3, 4., 3.5, 3., 2.5], 1200: [5., 3.7, 3.2, 2.7, 2.2], 2100: [5.25, 4., 3.5, 3., 2.5]}


def sheet_load(width, length, power=1.5):
    """Allowed load in kN/m2 on the rectangle round the sheet. Below 980 wide the table stops; a narrower sheet is stronger, taken as
    (980 / width) ** 1.5 (another maker's breaking loads for 700 to 1000 wide rise faster than that). Power 1 is the least it can be: the grip of the edges carries the same load per metre."""
    row = TABLE_L[980] if width <= 980 else np.minimum(TABLE_L[1200], TABLE_L[2100])
    return float(np.interp(-length / 1000, -np.array(row), TABLE_Q)) * max(1., 980 / width) ** power


def sheets(power=1.5, wind=QP):
    r = []
    for p in load_parts('rims'):
        if p['kind'] != 'Sheet': continue
        k = p['panels'][0]; q = local(k, vv(p['solid']))[:, :2]; d = np.array(p['downhill']); c = np.array([-d[1], d[0]]); a, b = zones(N[k].mean(0))
        # wind alone may be 1.1 higher (maker). A sheet with width and length swapped is not allowed: ribs run along the length.
        L, w = np.ptp(q @ d), np.ptp(q @ c); have = sheet_load(w, L, power) * 1.1; want = 1.5 * wind * 1000 * max(-a, b); r.append((want / have, p['id'], round(w), round(L), round(want, 2), round(have, 2)))
    return sorted(r, reverse=True)


CAT = ['CHS33.7x3.2', 'CHS42.4x3.2', 'CHS48.3x3.2', 'CHS60.3x3.2', 'CHS76.1x3.2', 'CHS88.9x4', 'CHS101.6x4', 'CHS114.3x5']
PAD = 285.                         # N/mm in the panel plane: 2 mm EPDM of 18 x 44 under a wing, less the notch for the bolt
SEAT = 2100.                       # N/mm square to the panel: that rubber (3200) in series with the bending of the 4 mm wing (6300)
GAP = 900.                         # largest distance between two seats of a rim, mm
RAIL_FROM = 1600.                  # a longer seam or free edge gets a rail
SAG = 1 / 150                      # rail against its own chord, everyday load
# limits in N, each with its safety factor. Concept level: the connector maker's test values must replace them.
INSERT = dict(square=3900., grip=3500., across=2200., stud=10100.)      # M6 A4-70 with a 22 mm T-nut in the groove of the rim. square: half the bending limit of the two 3 mm groove lips (7.7 kN). grip: bolt preload at 6 Nm, of which
                                                   # the lock nut eats a part; holds along the seam. across: the neck of the T-nut (8 in a slot of 8.4) and the stud in its notch (6 in 6.8) hold by shape: bending of the stud over 4 mm (plastic, 450 / 1.1 MPa). stud: pull in the thread
SHOE = dict(square=1570., along=1200.)            # R06 collar shoe: 18 mm wide jaw, S355 (see S460); friction on wet rubber
def clamp_pull(lever, rubber=60.):
    """N, pull in a clamp bolt after TURN: both plates bend (48 x 4 mm, load `lever` mm from the bolt) and three layers of 1.5 mm rubber give way.
    rubber: MPa for a thin layer that is held by friction, 8 (soft, slipping) to 60 (hard, stuck). The stiffest gives the most pull."""
    return TURN / (2 * lever ** 3 / 2 / (3 * 70000. * 256) + 3 * 1.5 / (rubber * 2 * 19 * 42))


CAP_M = 48 * 16 / 6 * 250 / 1.1                   # N mm, bending of the 4 mm top plate, EN AW-6082 T6 (the bolt hole takes a fifth of it, but the bolt head also shortens the lever by a fifth)


def rail_use(m, secs, res, amp=None):
    """{rail: (use, sag / length, case)}: bending with column buckling (EN 1993-1-1 curve c, second order added), and sag."""
    parts = defaultdict(list); out = {}
    for e, x in enumerate(m.el):
        if x[4][0] == 'rail': parts[x[4][1]].append(e)
    for name, es in parts.items():
        A, I, _, r, _, _, E, _ = secs[m.el[es[0]][2]]; nodes = [m.el[es[0]][0]] + [m.el[e][1] for e in es]; x = np.array([m.x[n] for n in nodes]); L = norm(x[-1] - x[0]); f = norm(x - x[0], axis=1) / L
        ncr = np.pi ** 2 * E * I / L ** 2; lam = np.sqrt(A * FY / ncr); phi = .5 * (1 + .49 * (lam - .2) + lam ** 2); chi = min(1, 1 / (phi + np.sqrt(phi ** 2 - lam ** 2))); best = (0, 0, '')
        for c, q in res.items():
            n = max(0, max(q['beam'][e][0] for e in es)); pull = max(abs(q['beam'][e][0]) for e in es); mo = max(np.hypot(q['beam'][e][o + 4], q['beam'][e][o + 5]) for e in es for o in (0, 6))
            use = max(n / (chi * A * FY) + mo / (I / r * FY) / max(.05, 1 - n / ncr), pull / A / FY + mo / (I / r * FY)); u = q['u'].reshape(-1, 6)[nodes, :3]; sag = norm(u - u[0] - (u[-1] - u[0]) * f[:, None], axis=1).max() / 1.5 / L
            best = (max(best[0], use), max(best[1], sag), c if use > best[0] else best[2])
        out[name] = best
    return out


ONE = 1
SLIDE = .05                        # every clip holds its panel square and across, but lets it slide along the seam: the screw is tightened on a sleeve and runs in the channel of the rim. Stiff clips near a corner bend the rim
TIGHT = ('S-C004', 'S-C006')       # no hanger fits beside the tube crossing here; and a clip close by makes the spot stiffer, so the collar gets more load, not less
S460 = ()                          # collars that need stronger steel than S355, same shape: none since the clips slide
SWAP = {}      # (clip id, panel): (tube, point); under.py hung this seat on the tube, as the rail stops before it
ENDS = {}      # (rail id, 0 or 1): (how far before the corner the rail stops, joint, tube or 0, point); the joints as under.py built them
BUILT = {}      # {clip or hanger id: [point of the seam or rim, point on the tube]}: where under.py really put it
NO_ROOM = set()      # (seat id, panel): under.py found no room for it, so it carries nothing
CROSS = ('S-C004', 'S-C006', 'S-C030', 'S-C032')      # beside a tube crossing: a hanger on both sides overloads the rim of C002, C004, C006 or C008, so one side only
shoe = lambda g: SHOE['square'] * (460 / 355 if g in S460 else 1)      # bending of the jaw
AMP = lambda c: 1.38 if 'up half' in c or 'up other' in c else 1.27 if 'down half' in c or 'down other' in c else 1.24 if 'x' in c.split()[-1] else 1.      # second-order factors used while designing; main() uses the real ones


def joint_use(m, secs, res, amp=None):
    """{bar or stem of a joint: (use, case, rail)}. Full round steel bars, so bending counts with the plastic section (EN 1993-1-1, 6.2.9), less where the bar is cut free of other parts."""
    out = {}
    for e, x in enumerate(m.el):
        if x[4][0] != 'joint': continue
        _, name, q, part = x[4]; d = 2 * secs[x[2]][3]; Np, Mp = np.pi * d * d / 4 * FY * part, d ** 3 / 6 * FY * part ** 1.5; best = (0, '', q)
        for c, r in res.items():
            f = r['beam'][e] * (amp or AMP)(c); use = max(np.hypot(f[o + 4], f[o + 5]) / Mp + (f[o] / Np) ** 2 for o in (0, 6))
            if use > best[0]: best = (float(use), c, q)
        out[name] = best
    return out


# Flange of a late rail: 4 bolts M10 8.8 at 0, 180, -60 and -120 degrees of a circle, 10 mm plate S355. Pull per bolt: 25 kN, by the plate that bends between
# bolt and tube (T-stub, 11 mm arm, 31 mm wide) and by the bolt (33 kN) with 1.3 for prying. Shear per bolt 22 kN (EN 1993-1-8, 3.6 and 6.2.4).
FLANGE = dict(pull=25000., shear=22000.)


def flange_pull(d, bar):
    """1 / mm: pull in the worst bolt for a moment of 1 N mm in the worst direction. The plate tips over its edge (circle round the tube, circles of 12 mm round the bolts), the pull grows with the distance from there."""
    r = max(d / 2 + 14, bar / 2 + 12.5); c = r * np.array([[np.cos(a), np.sin(a)] for a in np.radians([0, 180, -60, -120])]); best = 0
    for a in np.radians(np.arange(0, 360, 3)):
        g = np.array([np.cos(a), np.sin(a)]); z = c @ g + max(max(d / 2 + 1, bar / 2 + 6), (-c @ g).max() + 12); best = max(best, z.max() / (z * z).sum())
    return best


def flange_use(m, res, amp):
    """{'rail end': (use, case)} of the bolted ends of the rails in late.json."""
    late = set(json.load(open(os.path.join(HERE, 'late.json')))['rails']); size = {r['id']: r for r in json.load(open(os.path.join(HERE, 'plan.json')))['rails']}; out = {}
    for e, x in enumerate(m.el):
        if x[4][0] != 'joint' or 'Rail-%s-%s' % tuple(x[4][2]) not in late or x[4][1].startswith('stem'): continue
        q = size['Rail-%s-%s' % tuple(x[4][2])]; d = float(q['size'][3:].split('x')[0]); r = max(d / 2 + 14, q['bar'] / 2 + 12.5); best = (0, '')
        for c, w in res.items():
            f = w['beam'][e][:6] * amp(c); F = norm(f[:3]); M_ = norm(f[3:]); T = F / 4 + M_ * flange_pull(d, q['bar']); V = F / 4 + M_ / (4 * r)      # each worst case at once: safe side
            best = max(best, (float(max(T / FLANGE['pull'], V / FLANGE['shear'] + T / (1.4 * 33400))), c))
        out[x[4][1]] = best
    return out


def links_use(m, res, double=(), amp=AMP):
    """[(use, kind, id, along N, square N, case)] of every clamp, collar, clip and hanger."""
    arm = {}
    for p in load_parts('clamps'):
        if p['kind'] == 'Bolt': arm.setdefault(p['link'], {})['b'] = p['solid']
        if p['kind'] == 'Pad' and 'Top' in p['id']: arm.setdefault(p['link'], {}).setdefault('p', []).append(bounds(p['solid']).mean(0))
    out = []
    for e, (_, _, _, ax, _, tag) in enumerate(m.sp):
        if tag[0] not in ('clamp', 'collar', 'clip'): continue
        name = ' '.join(tag[1:]); best = None
        for c, q in res.items():
            f = q['link'][e] * amp(c); along = np.hypot(f[0], f[1]); sq = abs(f[2]); kind = tag[0]
            if kind == 'clamp':
                w = vv(arm[tag[1]]['b']); lever = norm(np.cross(np.array(arm[tag[1]]['p']) - w.mean(0), ax[2]), axis=1).max(); use = max(clamp_pull(lever) / 2 + sq / 2, sq) * lever / CAP_M      # a preloaded clamp: half of the load goes on top of the pad force, until the pad on the other side is free
            else:
                lim = INSERT if kind == 'clip' or tag[1].startswith('N-') else dict(SHOE, square=shoe(tag[1])); use = max(abs(f[0]) / (.3 * max(1, INSERT['grip'] - sq) / 1.25), abs(f[1]) / lim['across'] + sq / lim['stud'], sq / lim['square']) if lim is INSERT else max(along / lim['along'], sq / lim['square'])
                if tag[1].startswith('N-') and tuple(np.round(m.seat_of[tag[1]])) in double: use /= 2          # two screws
                if tag[1].startswith('N-'): kind = 'hanger'
            if best is None or use > best[0]: best = (use, kind, name, along, sq, c)
        out.append(best)
    return sorted(out, key=lambda x: -x[0])


# Joint of the two rim halves: solid L block 15.6 x 22.8 in EN AW-6082 T6 in a pocket milled from below, two 6 mm spring pins per leg through both 2 mm walls.
# N: bearing of two pins in two walls. My: the block. Mz: the 2 mm walls beside the block over half a leg. T: the block.
CLEAT = dict(N=2 * 2 * 2.5 * .9 * 270 * 6 * 2 / 1.25, My=15.6 * 22.8 ** 2 / 6 * 250 / 1.1, Mz=16 * (2 ** 2 / 4 * 215 / 1.1) / 23 * 30 * 40, T=.23 * 22.8 * 15.6 ** 2 * 250 / 1.1 / 3 ** .5)


def corner_use(m, secs, res, amp):
    """{panel: [(use as weld, use as bolted joint, case of the bolted joint)]} for every joint of the rim in out/make.json, in that order."""
    mk = json.load(open(os.path.join(OUT, 'make.json'))); els = defaultdict(list); out = {}
    for e, x in enumerate(m.el):
        if x[4][0] == 'rim': els[x[4][1]].append(e)
    A, Iy, Iz, cz, cy_, J, _, _ = secs['rim']
    for k, es in els.items():
        ends = [(e, o, m.x[m.el[e][o // 6]]) for e in es for o in (0, 6)]; X = local(k, np.array([p for _, _, p in ends]))[:, :2]; out[k] = []
        for q in mk[k]['joints']:
            d = norm(X - np.array(q['at']), axis=1); near = np.flatnonzero(d < max(40., d.min() + 5)); weld = bolt = 0.; case = ''
            for c, r in res.items():
                for i in near:
                    e, o, _ = ends[i]; f = abs(r['beam'][e][o:o + 6]) * amp(c); weld = max(weld, (f[0] / A + f[4] / Iy * cz + f[5] / Iz * cy_) / FO_WELD)
                    b = f[0] / CLEAT['N'] + f[4] / CLEAT['My'] + f[5] / CLEAT['Mz'] + f[3] / CLEAT['T']
                    if b > bolt: bolt = b; case = c
            out[k].append((float(weld), float(bolt), case))
    return out


def design():
    """Choose rails and helped collars, write plan.json: everything that under.py has to build.
    With an under.json of an earlier run the joints and seats in it are used, so run design and under.py twice for a new roof."""
    global NO_ROOM, SWAP, ENDS, BARS
    f = os.path.join(HERE, 'under.json'); built = json.load(open(f)) if os.path.exists(f) else dict(no_room=[], swapped=[], ends=[]); BARS = {}
    NO_ROOM = {tuple(q) for q in built['no_room']}; SWAP = {(a, k): (i, p) for a, k, i, p in built['swapped']}; ENDS = {(r, w): v for r, w, *v in built['ends']}; print('joints of an earlier build:', len(ENDS))
    LINE = seam_lines(); high = arch_seams(); rails = {q: 'CHS76.1x3.2' if q in high else 'CHS33.7x3.2' for q, e in LINE.items() if norm(e[1] - e[0]) > RAIL_FROM}; twins = set(); loose = set(); seen = set(); double = set()      # under an arch the rail also keeps the rims of the top panels stiff
    mid = {q: abs((e[0] + e[1]) / 2 * [1, 1, 0]) + (e[0] + e[1]) / 2 * [0, 0, 1] for q, e in LINE.items()}; long_ = {q: norm(e[1] - e[0]) for q, e in LINE.items()}
    twin = {q: [p for p in LINE if norm(mid[p] - mid[q]) < 40 and abs(long_[p] - long_[q]) < 40] for q in LINE}      # the same seam in the other quarters of the roof
    for it in range(12):
        m, lp, normal, outline = build(gap=GAP, rails=rails, plan_bars=True, loose=loose, twins=twins); secs, res = solve(m, lp, normal, SIZE); ch = []; later = []
        ru = rail_use(m, secs, res); stiff = {}
        for use, c, q in joint_use(m, secs, res).values(): stiff[q] = max(use, stiff.get(q, 0))
        for q, use in stiff.items():
            b = bar_of(q, rails[q])
            if use > .9 and b < BAR_CAT[-1]: BARS[q] = BAR_CAT[BAR_CAT.index(b) + 1]; ch.append((q, 'bar'))
        for q in list(rails):
            use, sag, c = ru['%s-%s' % q]; i = CAT.index(rails[q])
            if (use > .9 or sag > SAG) and i < len(CAT) - 1: ch.append((q, CAT[i + 1]))
        for use, kind, name, along, sq, c in links_use(m, res, double):
            if use <= 1: continue
            if kind == 'clamp':
                q = tuple(name.split('-')[:2])
                if q not in rails: ch.append((q, 'CHS33.7x3.2'))
            elif kind == 'collar':
                g = name.split()[0]
                if along > SHOE['along'] and g not in loose: loose.add(g); ch.append((name, 'loose'))      # first let it slide: a stiff seat fights the sway of the frame
                elif sq > shoe(g) and g in seen and g not in twins: later.append(g)
                elif sq > shoe(g) and g not in seen: ch.append((name, 'loose'))
                seen.add(g)
            elif kind == 'hanger' and tuple(np.round(m.seat_of[name.split()[0]])) not in double: double.add(tuple(np.round(m.seat_of[name.split()[0]]))); ch.append((name, 'twin'))
        al_ = np.max([stress(m, secs, r['beam']) * AMP(c) for c, r in res.items()], 0); over = {m.el[e][4][1] for e in np.flatnonzero(al_ > .99 * FO) if m.el[e][4][0] == 'rim'}
        for q, e in LINE.items():                                # a rim that bends too far gets rails under its shorter seams too
            if set(q) & over and q not in rails and norm(e[1] - e[0]) > 900: ch.append((q, 'CHS33.7x3.2'))
        if not ch and later: twins |= set(later); ch = [(g, 'twin') for g in later]      # helpers only once the rails have settled
        for q, v in ch:
            if v not in ('twin', 'loose', 'bar'): rails[q] = v
        for q in list(rails):                                    # mirror twins get the same rail and the same joint bars
            for p in twin[q]: rails[p] = max(rails[q], rails.get(p, CAT[0]), key=CAT.index); BARS[p] = max(BARS.get(q, 0), BARS.get(p, 0))
        BARS = {q: b for q, b in BARS.items() if b}
        al = min(a for a, _ in buckling(m, secs, res, ['1.2 G + 1.5 W down half', '1.2 G + 1.5 W zones down']).values()) if not ch else 0
        print('round', it, 'changes', len(ch), dict(Counter(rails.values())), 'twinned collars', len(twins), 'sliding', len(loose), 'thicker bars', dict(Counter(BARS.values())), 'buckling %.1f' % al, flush=True)
        if not ch: break
    un = lambda v: np.asarray(v).round(4).tolist()
    json.dump(dict(gap=GAP, rails=[dict(id='Rail-%s-%s' % q, k=q[0], l=q[1], size=v, line=un(LINE[q]), drop=drop(q, v), bar=bar_of(q, v)) for q, v in sorted(rails.items())],
                   clips=[dict(id=i, rail='Rail-%s-%s' % (k, l), panels=[k] + [l] * (l in N), at=un(LINE[k, l][0] + f * (LINE[k, l][1] - LINE[k, l][0]))) for i, k, l, f in m.clips],
                   hangers=[dict(id='Hanger-%s-%d' % (r['Panels'], int(r['Group'].split('-')[-1])), group=r['Group'], panel=r['Panels'], tube=int(r['Beam']), axis=un(r['at']), edge=un(r['seat']), screws=2 if tuple(np.round(r['seat'])) in double else 1) for r in m.new],
                   twins=sorted(twins), loose=sorted(loose), s460=list(S460)), open(os.path.join(HERE, 'plan.json'), 'w'), indent=1)


def pick_splits(cu):
    """split.json: for each panel the pair of joints that bends least and has no clip of the plan beside it. rims.py then opens the halves there."""
    from barwork import make
    O = json.load(open(os.path.join(OUT, 'outlines.json'))); plan = json.load(open(os.path.join(HERE, 'plan.json'))); out = {}; seats = defaultdict(list); crowd = 0
    for c in plan['clips']:
        for k in c['panels']:
            if k in N: seats[k].append(c['at'])
    for h in plan['hangers']: seats[h['panel']].append(h['edge'])
    twin = defaultdict(list); opt = {}; at = {}
    for k, v in cu.items():
        p, z = make(s.Polygon(O[k])); S_ = local(k, np.array(seats[k]))[:, :2] if seats[k] else np.zeros((0, 2)); near = [max(0., 1 - norm(S_ - q[3], axis=1).min() / 120) if len(S_) else 0. for q in p['joints']]
        cost = lambda x: max(max(v[x[1]][1], v[x[2]][1]), .35) + .5 * max(0, .15 - x[0]) + 1.5 * (near[x[1]] + near[x[2]]); P = np.abs(world(k, np.array([q[3] for q in p['joints']])) * [1, 1, 0]) + world(k, np.array([q[3] for q in p['joints']])) * [0, 0, 1]
        opt[k] = [(cost(x), int(x[1]), int(x[2]), P[[x[1], x[2]]]) for x in z]; at[k] = near; twin[tuple(np.round(np.r_[np.abs(N[k].mean(0)[:2]), N[k].mean(0)[2]] / 25).astype(int))].append(k)
    for q in twin.values():                                         # mirror twins are opened at the same corners: fewer different frames
        same = lambda a, k: min(opt[k], key=lambda b: (min(norm(a[3] - b[3]).max(), norm(a[3] - b[3][::-1]).max()) > 6, b[0])); far = lambda a, b: min(norm(a[3] - b[3]).max(), norm(a[3] - b[3][::-1]).max()) > 6
        best = min(opt[q[0]], key=lambda a: max(same(a, k)[0] for k in q) + .3 * sum(far(a, same(a, k)) for k in q))
        for k in q: b = same(best, k); out[k] = [b[1], b[2]]; crowd += at[k][b[1]] > 0 or at[k][b[2]] > 0
    json.dump(out, open(os.path.join(HERE, 'split.json'), 'w')); print('split.json: highest use of a pinned joint %.2f, panels with a clip within 120 mm of it %d, %d different sets of twins' % (max(max(v[a][1], v[b][1]) for k, (a, b) in out.items() for v in [cu[k]]), crowd, len(twin)))


def main():
    """Check the plan. Returns the parts that are used for more than 100 percent."""
    global NO_ROOM, SWAP, ENDS, BARS, BUILT
    text = open(os.path.join(HERE, 'plan.json'), 'rb').read(); plan = json.loads(text); f = os.path.join(HERE, 'under.json'); built = json.load(open(f)) if os.path.exists(f) else {}
    if built.get('plan') == hashlib.sha256(text).hexdigest()[:16]: NO_ROOM = {tuple(q) for q in built['no_room']}; SWAP = {(a, k): (i, p) for a, k, i, p in built['swapped']}; ENDS = {(r, w): v for r, w, *v in built['ends']}; BUILT = built['places']
    BARS = {(r['k'], r['l']): r['bar'] for r in plan['rails']}
    m, lp, normal, outline = build(gap=plan['gap'], rails={(r['k'], r['l']): r['size'] for r in plan['rails']}, plan_bars=True, loose=plan['loose'], twins=plan['twins']); secs, res = solve(m, lp, normal, SIZE)
    assert len(m.clips) == len(plan['clips']) and len(m.new) == len(plan['hangers']), 'plan.json is older than the sizes in strength.py: run --design'
    kind = np.array([t[4][0] for t in m.el]); cs = list(COMBO); all_ = np.array([stress(m, secs, r['beam']) for r in res.values()]); rows = []
    buck = buckling(m, secs, res, [c for c in COMBO if c != '1.35 G']); worst = min(buck.values(), key=lambda x: x[0])[0]
    second = {c: 1 / (1 - 1 / buck[c][0]) if c in buck and buck[c][0] < 10 else 1. for c in COMBO}      # second-order factor of each load case (EN 1993-1-1, 5.2.2)
    all_ = all_ * np.array([second[c] for c in cs])[:, None]
    for c, r in res.items():
        f = r['load'].reshape(-1, 6)[:, :3].sum(0) / 1000; u = norm(r['u'].reshape(-1, 6)[:, :3], axis=1); tn = sorted({n for e in m.el if e[4][0] == 'tube' for n in e[:2]})
        if not quiet: print('%-26s load kN %s | steel moves %5.1f mm, skin %6.1f mm%s' % (c, f.round(1), u[tn].max(), u.max(), ' | buckles at %.1f x' % buck[c][0] if c in buck else ''))
    for q, lim in (('rim', FO), ('bar', FO), ('tube', FY)):
        best = {}
        for e in np.flatnonzero(kind == q):
            v = all_[:, e].max() / lim; t = str(m.el[e][4][1])
            if v > best.get(t, (0,))[0]: best[t] = (v, cs[int(all_[:, e].argmax())] + ', near %s' % m.x[m.el[e][0]].round().astype(int).tolist())
        rows += [(q, a, v[0], '%.0f MPa of %.0f' % (v[0] * lim, lim), v[1]) for a, v in best.items()]
    cu = corner_use(m, secs, res, second.get); mk = json.load(open(os.path.join(OUT, 'make.json')))
    for k, v in cu.items(): rows += [('split' if i in mk[k]['split'] else 'weld', '%s-%d' % (k, i), b if i in mk[k]['split'] else w, 'pinned joint of the two halves' if i in mk[k]['split'] else 'welded corner', c) for i, (w, b, c) in enumerate(v)]
    if '--splits' in sys.argv: pick_splits(cu)
    rows += [('rail', a, max(v[0], v[1] / SAG), 'strength %.2f, sag 1/%.0f of the length' % (v[0], 1 / max(v[1], 1e-6)), v[2]) for a, v in rail_use(m, secs, res).items()]
    rows += [('joint', a, v[0], 'bending and pull in the joint bar', v[1]) for a, v in joint_use(m, secs, res, second.get).items()]
    rows += [('flange', a, v[0], 'bolts and plate of a rail that goes up last', v[1]) for a, v in flange_use(m, res, second.get).items()]
    rows += [(k, n, u, '%.0f N along the panel, %.0f N square to it' % (a, q), c) for u, k, n, a, q, c in links_use(m, res, {tuple(np.round(h['edge'])) for h in plan['hangers'] if h['screws'] == 2}, second.get)]
    rows += [('sheet', x[1], x[0], '%.2f of %.2f kN/m2, %d wide %d long' % (x[4], x[5], x[2], x[3]), 'wind zones') for x in sheets()]
    rows.sort(key=lambda r: (r[0], -r[2])); summary = {}
    for q in dict.fromkeys(r[0] for r in rows): v = [r[2] for r in rows if r[0] == q]; summary[q] = dict(number=len(v), highest_use=round(float(max(v)), 2), over=sum(x > 1 for x in v))
    feet = [r['react'].reshape(-1, 3) / 1000 for r in res.values()]; summary['foot'] = dict(pull_up_kN=round(float(-min(f[:, 2].min() for f in feet)), 1), press_down_kN=round(float(max(f[:, 2].max() for f in feet)), 1), sideways_kN=round(float(max(np.hypot(f[:, 0], f[:, 1]).max() for f in feet)), 1))
    ends_ = [norm(r['link'][e][:3]) for r in res.values() for e, x in enumerate(m.sp) if x[5][0] == 'railend']; summary['rail_end'] = dict(most_force_N=round(float(max(ends_))))
    summary['buckling'] = dict(lowest_load_factor=round(float(worst), 1), second_order=round(float(max(second.values())), 2)); tn = sorted({n for e in m.el if e[4][0] == 'tube' for n in e[:2]})
    summary['movement_mm'] = dict(steel=round(float(max(norm(r['u'].reshape(-1, 6)[tn, :3], axis=1).max() for r in res.values()) / 1.5)), skin=round(float(max(norm(r['u'].reshape(-1, 6)[:, :3], axis=1).max() for r in res.values()) / 1.5)))
    with open(os.path.join(HERE, 'strength.csv'), 'w', newline='', encoding='utf-8') as f: w = csv.writer(f); w.writerow(['part', 'id', 'use (1 = full)', 'what', 'load case']); w.writerows([(a, b, '%.3f' % c, d, e) for a, b, c, d, e in rows])
    q1, q2 = sheets(1.), sheets(1., .60e-3); summary['sheet_if_only_the_edge_grip_counts'] = dict(highest_use=round(float(q1[0][0]), 2), over=sum(x[0] > 1 for x in q1), highest_use_at_wind_060=round(float(q2[0][0]), 2))      # the extra strength of a sheet narrower than the maker's table is not proven
    json.dump(dict(size=SIZE, no_room=sorted(NO_ROOM), swapped=len(SWAP), ends=len(ENDS), summary=summary), open(os.path.join(HERE, 'strength.json'), 'w'), indent=1, default=lambda x: x.item())
    for a, b in summary.items(): print(a, b)
    return ['%s %s used %.0f%%: %s, %s' % (a, b, 100 * c, d, e) for a, b, c, d, e in rows if c > 1]


if __name__ == '__main__':
    if '--design' in sys.argv: design()
    for x in main(): print('OVER', x)
