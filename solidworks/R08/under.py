"""R08 supports under the skin -> group `under`. PROPOSED: Rick has not said yes to these parts.

    python under.py            everything, about 6 minutes
    python under.py --seats    only clips and hangers again, on the rails and joints of the last run

Reads plan.json (made by strength.py --design). Everything goes on from below after the panels are in, no holes in panels:
Rail      round steel tube under a long seam or free edge, straight from node to node
Node      star of short round bars, each with a cap that closes its rail, welded to a curved foot on the canopy tube; the rails end on it
Clip      steel cradle welded to the rail with a wing under each rim
Hanger    curved steel foot on the canopy tube with a wing under one rim
Late rail a rail in late.json goes up last, from below: a 10 mm flange on each end, 4 M10 bolts to the same flange on the joint (FlangeBolt), and a 3 mm pack of shims between (Shim)
Rubber    2 mm EPDM between a wing and the rim
Screw     M6 stud with a T-nut in the groove of the rim and a flange nut: it slides sideways into the open notch of the wing. The neck
          of the T-nut carries the wing, so the panel can slide along its seam
A part that would hit steel, a collar, a clamp or the rain skin is moved along; if it still hits, it is cut free of it.
Whatever can not be placed is written to under.json.
"""
from ctx import *
from scipy.spatial import cKDTree
from strength import seam_frame, SIZE, STEM, tube_above

import hashlib, time
from multiprocessing import Pool
from manifold3d import Mesh64
T0 = time.time()
PLAN = json.load(open(os.path.join(HERE, 'plan.json')))
outline = {k: s.Polygon(v) for k, v in json.load(open(os.path.join(OUT, 'outlines.json'))).items()}
normal = {k: up[k] * R[k][2] for k in ks}
WIDE_, FOOT_T = 44., 6.                 # wing width along the edge, foot thickness
trees = [cKDTree(l) for l in lines]
fixed = [('%s %s' % (g, t), m) for g, ps in collars.items() for t, m in ps] + [('foot', m) for m in plates] + [(p['id'], p['solid']) for q in ('rims', 'clamps', 'covers') for p in load_parts(q)]
def slab(k, side, low, high):
    """The outer `side` mm of panel k as a solid frame, from low to high in the outward direction."""
    g = outline[k]; g = g.buffer(max(0, -side), join_style=2) if side < 0 else g.difference(g.buffer(-side, join_style=2)); a, b = sorted((up[k] * low, up[k] * high)); x, y, z = R[k]
    c = CS([np.array(r.coords)[:-1] for p in [s.orient_polygons(g)] for r in (p.exterior, *p.interiors)]); return trans(c.extrude(b - a), N[k][0] + a * z, x, y, z)


# the rim counts as solid: nothing may use its chamber or its milled pockets. The joints stay 2 mm clear of the panels, that come in later
HOLLOW = {i: m for i, m in fixed if i.endswith('-Rim')}      # a T-nut does sit in the chamber
fixed = [(i, m + slab(i[:4], 20, -12.5, 12.5)) if i.endswith('-Rim') else (i, m) for i, m in fixed]
FAT = {k + '-Rim': slab(k, -1.5, -14.5, 12.5) for k in ks}
LATE = json.load(open(os.path.join(HERE, 'late.json')))
def swept(k, sl, v):
    """All the space the panel plate, 1.5 to 2 mm thicker, takes on its way: 24 mm slide, then 264 mm out. Exact: each triangle of the plate is stretched along the two straight moves."""
    g = outline[k].buffer(1.5, join_style=2); a, b = sorted((up[k] * -14.5, up[k] * 12.5)); x, y, z = R[k]; out_ = []
    for q in s.constrained_delaunay_triangles(g).geoms:
        p = np.array(q.exterior.coords)[:3]; w = N[k][0] + p[:, :1] * x + p[:, 1:] * y; w = np.vstack([w + a * z, w + b * z]); out_ += [M.hull_points(np.vstack([w, w + sl])), M.hull_points(np.vstack([w + sl, w + sl + v]))]
    return union(out_)


for k, (sl, v) in LATE['clear'].items():       # the way this panel comes in stays free as well
    FAT[k + '-Rim'] = swept(k, np.array(sl), np.array(v) * 264 / 500)
FAT_B = {k: bounds(m) for k, m in FAT.items()}
TUBE = []                                # the tubes in short lengths, so that a clash test stays quick
for j, l in enumerate(lines):
    def halve(m, a, b):
        if b - a < 130: return [('tube', m)] if not m.is_empty() else []
        y = (a + b) // 2; t = unit(l[y + 1] - l[y]); one, two = m.split_by_plane((-t).tolist(), float(-t @ l[y])); return halve(one, a, y) + halve(two, y, b)
    TUBE += halve(beams[j], 0, len(l) - 1)
FB = np.array([bounds(m) for _, m in fixed]); TB = np.array([bounds(b) for _, b in TUBE]); new = []; NB = np.zeros((0, 2, 3))      # new: supports already placed


def hits(m, own=(), least=.3):
    """[(volume, id, solid)] of everything that m overlaps."""
    b = bounds(m); out = []
    for B, S_ in ((FB, fixed), (TB, TUBE), (NB, new)):
        for i in candidates(b, B) if len(B) else ():
            if S_[i][0] in own: continue
            v = (m ^ S_[i][1]).volume()
            if v > least: out.append((v, S_[i][0], S_[i][1]))
    return out


def place(ident, m):
    global NB; new.append((ident, m)); NB = np.concatenate([NB, bounds(m)[None]])


def free_of(m, own=()):
    """m minus all it hits, in one piece."""
    for v, _, x in hits(m, own, .01): m = m - x
    ps = m.decompose(); return max(ps, key=lambda p: p.volume()) if ps else m


def wall_joint(c, tip):
    """A joint where only rails meet, no tube near: the place for its ball that leaves the thickest bars, clear of the ways the panels come in."""
    h0 = np.mean([way(i, e_, 0) if c[0][4] is None else p for i, e_, p in tip], 0); r = max(rail[i]['bar'] for i, *_ in tip) * .55; best = None; own = {i for i, *_ in tip}
    box = M.cube([700.] * 3, True).translate(h0.tolist()); bb = bounds(box); ob = union([h ^ box for _, n, h in hits(box, own, 1.) if n not in FAT] + [FAT[k] ^ box for k, q in FAT_B.items() if (q[0] < bb[1]).all() and (q[1] > bb[0]).all()] + [m ^ box for m in bolt_room(h0)] + [rail[i]['solid'] ^ box for i in own])
    for d in sorted(((a, b, e) for a in range(-90, 91, 30) for b in range(-90, 91, 30) for e in range(-90, 91, 30)), key=lambda d: norm(d)):
        hub = h0 + np.array(d, float); m = union([spoke(i, e_, p, hub) for i, e_, p in tip] + [M.sphere(r, 32).translate(hub.tolist())]) - ob; ps = m.decompose()
        if not ps: continue
        m = max(ps, key=lambda p: p.volume()); worst = min(0 if m.min_gap(rail[i]['solid'], 20) > near_(i) else neck(m, i, e_, p, hub) for i, e_, p in tip)
        if best is None or worst > best[0] + .02: best = (worst, m, hub)
        if best[0] > .97: break
    return best[1], best[2]


def grown(i, c, d, reach=280):
    """Tube i, d mm thicker, only near c."""
    l = lines[i]; q = np.flatnonzero(norm(l - c, axis=1) < reach); q = np.arange(max(0, q.min() - 1), min(len(l), q.max() + 2)); step = max(1, len(q) // 14); q = np.r_[q[::step], q[-1:]]; out = []
    ring = lambda p, t: (lambda x: p + (rads[i] + d) * np.stack([np.cos(a) * x + np.sin(a) * np.cross(t, x) for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)]))(unit(np.cross(t, [.123, .456, .789])))
    for a, b in zip(q[:-1], q[1:]):
        if b != a: t = unit(l[b] - l[a]); out.append(hull(np.vstack([ring(l[a], t), ring(l[b], t)])))
    return union(out)


def rod(a, b, r): return cyl((a + b) / 2, unit(b - a), r, norm(b - a), 32)


def edge_seat(k, p, t):
    """Outer edge of panel k beside point p: point, direction along, direction inward, outward normal."""
    n = normal[k]; ring = outline[k].exterior; a = ring.project(s.Point(local(k, p[None])[0][:2])); at = lambda d: world(k, np.array([ring.interpolate((a + d) % ring.length).coords[0]]))[0]
    e = at(0); tt = unit(at(6) - at(-6)); tt = -tt if tt @ t < 0 else tt; inw = np.cross(n, tt)
    return (e, tt, inw, n) if outline[k].contains(s.Point(local(k, (e + 5 * inw)[None])[0][:2])) else (e, tt, -inw, n)


def seat_ok(k, p, t):
    """The T-nut with 4 mm of sliding room lies in a straight piece of the groove: no panel corner under the clip."""
    e, tt, inw, n = edge_seat(k, p, t); ring = outline[k].exterior
    for d in (-22, -11, 0, 8, 15, 22):
        q = s.Point(local(k, (e + inw * 10 + tt * d)[None])[0][:2])
        if not outline[k].contains(q) or abs(ring.distance(q) - 10) > 1.2: return False
    return True


def wing(k, p, t, name, flip=False):
    """Wing under the rim of k with its rubber and bolt: wing solid, web start points, direction to the web, parts.

    The bolt hangs in the groove of the rim before the panel comes: a T-nut whose neck stands through the slot and carries the wing, a stud
    glued into it, and a flange nut run on loosely. It is pushed along the groove into the open notch of the wing, and the nut is
    turned from the side. So nothing has to go in from below, where the rail is. The nut still slides in the rim when the clip is tight."""
    e, tt, inw, n = edge_seat(k, p, t); tt = -tt if flip != ('%s-Screw-%s' % (name, k) in LATE['turn']) else tt; w = WIDE_ / 2; plate = lambda a, b, h0, h1: hull([e + inw * x + n * h + tt * c for x in (a, b) for h in (h0, h1) for c in (-w, w)])
    b = e + inw * 10 - tt * 7; top = -12.5 + SIZE['groove_wall']; box = lambda x0, x1, y_, h0, h1: hull([b + tt * x + inw * y + n * h for x in (x0, x1) for y in (-y_, y_) for h in (h0, h1)])
    notch = box(-20, 0, 3.4, -20, -13) + cyl(b - n * 16.5, n, 3.4, 7., 24)
    nut = box(-11, 11, 6.5, top + .05, top + 5) + box(-11, 11, 4., -14.49, top + .06); stud = cyl(b + n * (top + 2 - 24.7) / 2, n, 3., 24.7 + top + 2, 24)
    screw = nut + stud + cyl(b - n * 19.15, n, 7.1, 1.28, 24) + hull([b + tt * 5.774 * np.cos(a) + inw * 5.774 * np.sin(a) - n * h for a in np.arange(6) * np.pi / 3 for h in (19., 24.5)])
    return plate(0, 20, -18.5, -14.5) - notch, [e + inw * x + n * h for x in (1, 19) for h in (-18.5, -16.)], tt, [dict(id='%s-Rubber-%s' % (name, k), kind='Rubber', panels=[k], material='EPDM', solid=plate(1, 19, -14.49, -12.51) - box(-20, 11.3, 4.3, -20, -10)),
        dict(id='%s-Screw-%s' % (name, k), kind='Screw', panels=[k], material='stainless', solid=screw, notch=(-tt).tolist())]


def web(points, t, core, a=14, b=19):
    P_ = np.vstack([points, core]); return hull(np.vstack([P_ + t * a, P_ + t * b]))


def piece(solid, thick, t, at):
    """Flat plate cut from solid at the place `at` along t: (thickness, outline points in 3D). For the drawings in make/."""
    a = unit(np.cross(t, [0, 0, 1.] if abs(t[2]) < .9 else [1., 0, 0])); A = np.array([a, np.cross(t, a), t]); q = solid.transform(np.c_[A, np.zeros(3)]).slice(float(at)).to_polygons()
    if not q: return None
    q = max((np.asarray(c) for c in q), key=lambda c: abs(s.Polygon(c).area)); return thick, (np.c_[q, np.full(len(q), at)] @ A).round(3).tolist()


import csv
csv_rows = [r for r in csv.DictReader(open(os.path.join(HERE, '..', 'R06', 'connections.csv'))) if r['Kind'] != 'Seam']
out = []; faults = []; moved = 0; skipped = []

# ---- rails and nodes --------------------------------------------------------------------------------
rail = {}; ends = []
for r in PLAN['rails']:
    o, t, n, L = seam_frame(r['k'], r['l']); a = o - n * r['drop']; d, th = map(float, r['size'][3:].split('x')); rail[r['id']] = dict(a=a, t=t, n=n, d=d, th=th, bar=r['bar'], L=L, cut=[0., L], r=r)
    ends += [(r['id'], 0, o, n), (r['id'], 1, o + t * L, n)]
nodes = []
for q in ends:
    for c in nodes:
        if norm(c[0][2] - q[2]) < 60: c.append(q); break
    else: nodes.append([q])
def point(i, u): q = rail[i]; return q['a'] + q['t'] * u
def way(i, end, u): return point(i, u if end == 0 else rail[i]['L'] - u)           # u mm in from that end
CAP = 6.
SHIM = 3.                                # play at each bolted end of a late rail, so that it can go up between two fixed joints; filled with a pack of shims
def near_(i): return SHIM + .1 if i in LATE['rails'] else .1      # so close is the end of rail i to its joint


def star(tip, j, x, dist, avoid=()):
    """The best star for these rail ends on tube j: (rails without a good joint, clash, solid, those rails, hub).
    Tries places along, around and further off the tube: all of them by distance to the parts near by, then the best few exactly."""
    l = lines[j]; big = STEM * max(rail[i]['bar'] for i, *_ in tip); own = {i for i, *_ in tip}; box = M.cube([700.] * 3, True).translate(x.tolist()); G_ = grown(j, x, FOOT_T, 450); tube1 = beams[j] ^ box; free = [m ^ box for m in bolt_room(x)]
    bb = bounds(box); parts = free + [h ^ box for h in avoid] + [h ^ box for _, name, h in hits(box, own, 1.) if name != 'tube' and name not in FAT] + [FAT[k] ^ box for k, q in FAT_B.items() if (q[0] < bb[1]).all() and (q[1] > bb[0]).all()] + [q['solid'] ^ box for i, q in rail.items() if i not in own and near_box(q, x)]; round_ = [z for z in range(len(lines)) if z != j and dist[z] < 400]
    ob = union(parts + [beams[z] ^ box for z in round_] + [M.cube([1.] * 3).translate((x + 800).tolist())]); mine = [rail[i]['solid'] for i in own]
    cloud = cKDTree(np.vstack([skin(p) for p in parts] + [x[None] + 5000])); arc = np.r_[0, np.cumsum(norm(np.diff(l, axis=0), axis=1))]; at = arc[trees[j].query(x)[1]]; mean_tip = np.mean([p for *_, p in tip], 0); tried = []
    for off in range(-240, 241, 30):
        if not 40 < at + off < arc[-1] - 40: continue
        y = int(np.searchsorted(arc, at + off)); y = min(max(y, 1), len(l) - 2); tg = unit(l[y + 1] - l[y - 1]); g0 = mean_tip - l[y]; g0 = unit(g0 - tg * (g0 @ tg))
        for turn in np.arange(-1.6, 1.61, .32):
            g = np.cos(turn) * g0 + np.sin(turn) * np.cross(tg, g0)
            for deep in range(0, 101, 25): tried.append((y, g, l[y] + g * (rads[j] + max(16., big * .4) + deep), abs(off) / 600 + abs(turn) / 6 + deep / 400))
    H = np.array([q[2] for q in tried]); u = np.linspace(0, 1, 11)[:, None, None]; cost = np.array([q[3] for q in tried])
    for i, e_, p in tip:                              # how deep does something stick into this bar, as part of its thickness
        a = bend(i, e_, p); r = rail[i]['bar'] / 2; X = (a + u * (H - a)).reshape(-1, 3); room = cloud.query(X)[0]
        for z in round_: room = np.minimum(room, trees[z].query(X)[0] - rads[z])
        room = room.reshape(11, -1); room[:9] = np.minimum(room[:9], (trees[j].query(X)[0] - rads[j]).reshape(11, -1)[:9]); deep_ = np.clip((r - room.min(0)) / (2 * r), 0, 1); cost += deep_ + 4 * np.clip(deep_ - .3, 0, 1)
    foot = np.array([l[q[0]] + q[1] * (rads[j] + 4) for q in tried]); cost += np.clip((big * .4 - cloud.query(foot)[0]) / big, 0, 1); best = None; seen = []
    for q in np.argsort(cost):
        y, g, hub, _ = tried[q]
        if any(norm(hub - h) < 24 for h in seen): continue
        seen.append(hub); m = union([G_ ^ cyl(l[y] + g * rads[j], g, 38. + big / 4, rads[j] * 1.3, 32), rod(l[y] + g * (rads[j] - 1), hub, big * .5), M.sphere(big * .5, 32).translate(hub.tolist())] + [spoke(i, e_, p, hub) for i, e_, p in tip]) - tube1
        clash = (m ^ ob).volume(); w = m - ob
        for z in mine: w = w - z
        ps = w.decompose()
        if ps:
            w = max(ps, key=lambda p: p.volume()); miss = [i for i, e_, p in tip if w.min_gap(rail[i]['solid'], 20) > near_(i) or neck(w, i, e_, p, hub) < .5]; n_ = len(miss) + 9 * (w.min_gap(tube1, 20) > .1) + 2 * (stem_neck(dict(tube=j + 1, hub=hub, solid=w, rails=own)) < .6)
            if best is None or (n_, clash) < best[:2]: best = (n_, clash, w, miss, hub)
        if len(seen) > 13 or best and best[0] == 0 and (best[1] < 1500 or len(seen) > 4): break
    return best


def near_box(q, x): u = np.clip((x - q['a']) @ q['t'], 0, q['L']); return norm(q['a'] + q['t'] * u - x) < 420


def skin(m, step=9.):
    """Points on the surface of a solid, about 9 mm apart."""
    g = m.to_mesh64(); v = np.asarray(g.vert_properties)[:, :3]; f = v[np.asarray(g.tri_verts)]
    if not len(f): return np.zeros((0, 3))
    out_ = [v]; size = np.maximum(norm(f[:, 1] - f[:, 0], axis=1), np.maximum(norm(f[:, 2] - f[:, 1], axis=1), norm(f[:, 0] - f[:, 2], axis=1))); n = np.minimum(np.ceil(size / step), 80).astype(int)
    for k in np.unique(n):
        if k < 2: continue
        a, b = np.meshgrid(np.arange(k + 1), np.arange(k + 1)); ok = a + b <= k; w = np.stack([a[ok], b[ok], k - a[ok] - b[ok]], 1) / k; out_.append(np.einsum('pc,fcd->fpd', w, f[n == k]).reshape(-1, 3))
    return np.vstack(out_)


def flange(i, end, at, thick, grow=0.):
    """Flange of a late rail in the joint at `at`, `thick` mm away from the rail middle (negative: towards it): solid without holes, and the bolt places."""
    q = rail[i]; sg = q['t'] * (1 if end else -1); y = np.cross(q['n'], q['t']); r = max(q['d'] / 2 + 14, q['bar'] / 2 + 12.5); c = [at + r * (np.cos(a) * y + np.sin(a) * q['n']) for a in np.radians([0, 180, -60, -120])]
    ring = lambda p, ra: [p + ra * (np.cos(a) * y + np.sin(a) * q['n']) for a in np.linspace(0, 2 * np.pi, 40, endpoint=False)]
    pts_ = np.array(ring(at, max(q['d'] / 2 + 1, q['bar'] / 2 + 6) + grow) + [w for p in c for w in ring(p, 12. + grow)]); return hull(np.vstack([pts_, pts_ + sg * thick])), c


def bolt_holes(i, end, at): return union([cyl(p, rail[i]['t'], 5.5, 60., 24) for p in flange(i, end, at, 1.)[1]])


def shim(i, end, at): return flange(i, end, at, -SHIM)[0] - bolt_holes(i, end, at)


def bolts(i, end, at):
    """M10 x 35 with a small washer (18 mm, clear of the welds) under the head on the rail side, in a weld nut of 8 mm on the joint side: no tool has to reach that side."""
    sg = rail[i]['t'] * (1 if end else -1); y = np.cross(rail[i]['n'], rail[i]['t']); six = lambda p, a, b: hull([p + sg * x + 9.815 * (np.cos(w) * y + np.sin(w) * rail[i]['n']) for w in np.arange(6) * np.pi / 3 for x in (a, b)])
    return [cyl(p + sg * 2.9, sg, 5., 35., 24) + cyl(p - sg * 13.8, sg, 9., 1.6, 24) + six(p, -21., -14.5) + six(p, 10., 18.) for p in flange(i, end, at, 1.)[1]]


def recipe(ends_, cut, late, clear):
    """All that shapes a joint, as text: its rail ends, the bolted rails near by and the ways of the panels past it. Same text, same joint."""
    x = np.mean([point(i, cut[i][e]) for i, e in ends_], 0); near = [i for i in late if min(norm(point(i, w) - x) for w in cut[i]) < 560]; ways = [k for k in clear if norm(np.clip(x, *BOX[k]) - x) < 520]
    return json.dumps([['ring 6'] * any(i in late for i, _ in ends_), sorted((i, e, round(cut[i][e])) for i, e in ends_), sorted((i, *(round(w) for w in cut[i])) for i in near), sorted((k, np.round(clear[k], 1).tolist()) for k in ways)])


BOX = {k: (N[k].min(0), N[k].max(0)) for k in ks}


def bolt_room(x, reach=520.):
    """Room for the nuts and a spanner beside every bolted flange near point x, on the side of the joint."""
    res = []
    for i in LATE['rails']:
        q = rail[i]
        for e, w in enumerate(q['cut']):
            at = point(i, w)
            if norm(at - x) > reach: continue
            sg = q['t'] * (1 if e else -1)
            for p in flange(i, e, at, 1.)[1]: res += [cyl(p + sg * 28, sg, 11.5, 35.8, 24), cyl(p, sg, 5.6, 60., 24)]
    return res


STUB = 48.                              # a late rail: the bar of the joint runs straight on for this length, so that the nuts have room
def bend(i, end, p): return p + rail[i]['t'] * (1 if end else -1) * (STUB if i in LATE['rails'] else CAP / 2)


def spoke(i, end, p, hub):
    """Bar from the end of rail i to the hub, with a round cap welded on the rail end: it closes the tube against rain."""
    sg = rail[i]['t'] * (1 if end else -1); c = p + sg * CAP
    if i in LATE['rails']: b = bend(i, end, p); return (flange(i, end, p, 10.)[0] - bolt_holes(i, end, p)) + rod(p + sg * 5, b, rail[i]['bar'] / 2) + M.sphere(rail[i]['bar'] / 2, 32).translate(b.tolist()) + rod(b, hub, rail[i]['bar'] / 2)
    return rod(p, c, rail[i]['d'] / 2) + rod(p + sg * CAP / 2, hub, rail[i]['bar'] / 2)


def neck(m, i, end, p, hub):
    """Thinnest place of the bar from rail i to the hub: the part of its section that is still there."""
    a = bend(i, end, p); L = norm(hub - a); t = (hub - a) / max(L, 1e-6); r = rail[i]['bar'] / 2
    return min([(m ^ cyl(a + t * x, t, r, 1., 24)).volume() / (np.pi * r * r) for x in np.arange(CAP, max(L - 4, CAP + 1), 7.)] + [1.])


def flat(m): g = m.to_mesh64(); return np.array(g.vert_properties[:, :3]), np.array(g.tri_verts)      # a solid that can travel between workers


def tube_of(q):
    a, b = q['a'] + q['t'] * q['cut'][0], q['a'] + q['t'] * q['cut'][1]; i = q['r']['id']
    if i not in LATE['rails']: return rod(a, b, q['d'] / 2) - rod(a - q['t'], b + q['t'], q['d'] / 2 - q['th'])
    a_, b_ = a + q['t'] * (SHIM + 9.9), b - q['t'] * (SHIM + 9.9); return union([rod(a_, b_, q['d'] / 2) - rod(a_ - q['t'], b_ + q['t'], q['d'] / 2 - q['th'])] + [flange(i, e, p, -10.)[0] - bolt_holes(i, e, p) for e, p in ((0, a + q['t'] * SHIM), (1, b - q['t'] * SHIM))])


def tips(c): return np.mean([q[2] if q[4] is None else q[4] for q in c], 0), [(i, end, way(i, end, rail[i]['cut'][0] if end == 0 else rail[i]['L'] - rail[i]['cut'][1])) for i, end, *_ in c]


def _stop(c):
    """Stop each rail of a corner clear of tubes, skin, collars and the other rails: mm in from its end."""
    stop = {}
    for i, end, x, n in c:
        q = rail[i]; body = rod(way(i, end, -40), way(i, end, min(700, q['L'] / 2)), q['d'] / 2 + 2); far = 25.; sg = q['t'] * (1 if end == 0 else -1); o = way(i, end, 0)
        u = np.arange(0, min(1100., q['L'] / 2), 4.)
        for k in range(len(lines)):
            near = trees[k].query(o + sg * u[:, None])[0] < rads[k] + q['d'] / 2 + 14
            if near.any(): far = max(far, u[near].max())
        for v, name, m in hits(body): 
            w = (vv(m ^ body) - o) @ sg
            if name != 'tube' and w.min() < 330: far = max(far, min(w.max(), 330.) + 3)
        stop[i, end] = far
    for _ in range(90):
        go = False
        for (a, b) in combinations(c, 2):
            pa, pb = (way(q[0], q[1], stop[q[0], q[1]]) for q in (a, b)); need = (rail[a[0]]['d'] + rail[b[0]]['d']) / 2 + 4
            ta, tb = (rail[q[0]]['t'] * (1 if q[1] == 0 else -1) for q in (a, b)); A = pa + ta * np.arange(0, 900, 6.)[:, None]; B_ = pb + tb * np.arange(0, 900, 6.)[:, None]
            if cKDTree(B_).query(A)[0].min() < need: stop[a[0], a[1]] += 6; stop[b[0], b[1]] += 6; go = True
        if not go: break
    zone = lambda i, end, s_: hull(np.vstack([vv(flange(i, end, way(i, end, s_ - 42), 1., 2.)[0]), vv(flange(i, end, way(i, end, s_ + 32), 1., 2.)[0])]))      # flanges, bolts and a spanner
    for i, end, *_ in c:
        if i not in LATE['rails']: continue
        stop[i, end] += 50; L = rail[i]['L']
        for _ in range(40):
            z = zone(i, end, stop[i, end]); b = bounds(z)
            bad = bool(hits(z, (i,), 5.)) or any(z.min_gap(rod(way(j, e, max(stop[j, e] - STUB, 0)), way(j, e, min(700, rail[j]['L'] / 2)), rail[j]['d'] / 2 + 3) if j not in LATE['rails'] else zone(j, e, stop[j, e]) + rod(way(j, e, max(stop[j, e] - STUB, 0)), way(j, e, min(700, rail[j]['L'] / 2)), rail[j]['d'] / 2), 5) < 1 for j, e, *_ in c if j != i)
            if not bad: break
            stop[i, end] += 9
        else: print('no room for the flange of', i, end, flush=True)
    return stop


def fit(name, build, tries, kind, who, extra):
    """Try the places in order; take the first that hits nothing."""
    global moved
    for z in tries:
        r = build(z)
        if r is None: continue
        body, parts, *more = r; rims_ = {k + '-Rim' for k in who}
        sol = [p['solid'] for p in parts]
        if any((body ^ q).volume() > .3 for q in sol) or any((q ^ w).volume() > .3 for q, w in combinations(sol, 2)) or hits(body, extra['own']) or any(hits(p['solid'], tuple(k + '-Rim' for k in p['panels']) if p['kind'] == 'Screw' else ()) or p['kind'] == 'Screw' and (p['solid'] ^ HOLLOW[p['panels'][0] + '-Rim']).volume() > .3 for p in parts): continue
        moved += (z[0] if isinstance(z, tuple) else z) != 0; place(name, body); out.append(dict(id=name, kind=kind, panels=who, material='steel', solid=body, **extra['keep'], **(more[0] if more else {})))
        for p in parts: place(p['id'], p['solid']); out.append(p)
        return True
    return False


SHIFT = [0] + [s_ * d for d in range(15, 181, 15) for s_ in (1, -1)]


def hang(name, k, i, e0, t0, two, extra={}):
    """Hanger under the rim of panel k at e0, on tube i. True when it found room."""
    l = lines[i]

    def build(q):
        z, turn, bent = q
        if not all(seat_ok(k, e0 + t0 * (z + o), t0) for o in ((-24, 24) if two else (0,))): return None
        e, tt, inw, n = edge_seat(k, e0 + t0 * z, t0); j = int(trees[i].query(e)[1]); ax = l[j]; t = unit(l[min(j + 3, len(l) - 1)] - l[max(j - 3, 0)]); body = []; parts = []
        ws = [wing(k, e + tt * o, tt, name + x, o > 0) for o, x in (((-24, ''), (24, '-b')) if two else ((0, ''),))]
        mid = np.mean([np.mean(w[1], 0) for w in ws], 0) - n * rads[i] * .55 - ax; g = unit(mid - t * (mid @ t)); away = np.cross(t, g); away = away if away @ inw < 0 else -away; g = np.cos(turn) * g + np.sin(turn) * away; c = ax + g * (rads[i] + 3)
        foot = grown(i, c, FOOT_T, 190) ^ rod(c - g * 60, c + g * 40, 34. + 20 * two); core = np.array([ax + unit(g + v * np.cross(t, g)) * (rads[i] - 2) for v in (-.35, .35)])
        elbow = lambda o: np.array([e + tt * o - inw * x + n * h for x in (6, 40) for h in (-15., -44.)])      # beside the panel edge, for a tube that sits above it
        plates_ = []
        for w, o in zip(ws, (-24, 24) if two else (0,)):
            q_ = [web(w[1], w[2], elbow(o), 12, 20), web(elbow(o), w[2], core, 12, 20)] if bent else [web(w[1], w[2], core, 12, 20)]; body += [w[0]] + q_; parts += w[3]; plates_.append((union(q_) - w[0], w[2]))
        foot = foot - (beams[i] ^ M.cube([500.] * 3, True).translate(ax.tolist())); panel = hull([e + inw * x + tt * y + n * h for x in (-5., 400.) for y in (-300., 300.) for h in (-14.5, 200.)])       # the panel, 5 mm of room beside it and all above it: beside the panel the web may go up to the tube
        m = union(body + [foot]) - (beams[i] ^ M.cube([500.] * 3, True).translate(ax.tolist())) - panel; m = max(m.decompose(), key=lambda w: w.volume())
        return (m, parts, dict(at=ax.tolist(), axis=t.tolist(), foot=g.tolist(), plates=[piece((w ^ m) - foot, 8., tt_, ((vv(w) @ tt_).min() + (vv(w) @ tt_).max()) / 2) for w, tt_ in plates_])) if all((m ^ w[0]).volume() > .97 * w[0].volume() for w in ws) and m.min_gap(beams[i], 20) < .05 and (m ^ foot).volume() > .4 * foot.volume() else None

    return fit(name, build, [(z, w, b) for z in (0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180, -180) for w, b in ((0, 0), (.35, 0), (0, 1), (.35, 1), (.7, 1))], 'Hanger', [k], dict(own=(), keep=dict(tube=i + 1, **extra)))


def stem_neck(q):
    """The part of the stem from hub to tube that is still there at its thinnest place."""
    if 'tube' not in q: return 1.
    i = q['tube'] - 1; h = np.array(q['hub']); o = lines[i][int(trees[i].query(h)[1])]; g = unit(h - o); r = STEM * max(rail[z]['bar'] for z in q['rails']) / 2; L = norm(h - o) - rads[i]
    return min([float((q['solid'] ^ cyl(o + g * (rads[i] + x), g, r, 1., 24)).volume() / (np.pi * r * r)) for x in np.arange(FOOT_T, max(L, FOOT_T + 1), 7.)] + [1.])


def places(out):
    """{clip or hanger: [point of the seam or rim, point on the rail or tube]}: where each one really sits, for the sum in strength.py. fit() may have moved it."""
    res = {}
    for r in PLAN['clips']:
        p = next((p for p in out if p['id'] == r['id']), None)
        if p: q = rail[r['rail']]; z = float((np.array(p['at']) - r['at']) @ q['t']); res[r['id']] = [(np.array(r['at']) + q['t'] * z).round(1).tolist(), np.round(p['at'], 1).tolist()]
    for name, k, *_ in swapped:                                     # a clip seat that hangs on the tube: '<clip> <panel>'
        i = 'Hanger-%s-%s' % (name[5:], k); p = next(p for p in out if p['id'] == i); res[name + ' ' + k] = [np.mean([bounds(o['solid']).mean(0) for o in out if o['kind'] == 'Screw' and o['id'].startswith(i + '-Screw')], 0).round(1).tolist(), np.round(p['at'], 1).tolist()]
    for r in PLAN['hangers']:
        p = next((p for p in out if p['id'] == r['id']), None); w = [bounds(o['solid']).mean(0) for o in out if o['kind'] == 'Screw' and o['id'].startswith(r['id'] + '-Screw')]
        if p and w: res[r['id']] = [np.mean(w, 0).round(1).tolist(), np.round(p['at'], 1).tolist()]
    return res


def rail_ends(out):
    """[rail, end, mm before the corner, joint, tube or 0, point]: which joint holds each rail end, for the sum in strength.py."""
    res = []; have = {p['id']: p['solid'] for p in out if p['kind'] == 'Rail'}; nodes = [p for p in out if p['kind'] == 'Node']
    for r in PLAN['rails']:
        e = np.array(r['line'], float); t = unit(e[1] - e[0]); m = have[r['id']]; v = (vv(m) - e[0]) @ t; L = norm(e[1] - e[0])
        for w, cut in ((0, v.min()), (1, L - v.max())):
            piece = m.trim_by_plane((t if w else -t).tolist(), float((e[0] @ t + v.max() - 40) if w else -(e[0] @ t + v.min()) - 40)); q = min((n for n in nodes if r['id'] in n['rails']), key=lambda n: n['solid'].min_gap(piece, 900))
            res.append([r['id'], w, round(float(cut), 1), q['id'], q.get('tube', 0), [round(float(x), 1) for x in q['hub']], round(float(q['necks']['%s %d' % (r['id'], w)]), 2), round(stem_neck(q), 2)])
    return res


def tidy(out, swapped, skipped):
    """The four quarters are built side by side and can not see each other: take out a seat on a tube that sits in a seat of another quarter."""
    for q in sorted(swapped):
        name, k = q[:2]; new_ = 'Hanger-%s-%s' % (name[5:], k); mine = [p for p in out if p['id'].startswith(new_)]
        if any((p['solid'] ^ o['solid']).volume() > .3 for p in mine for o in out if not o['id'].startswith(new_) and p['solid'].min_gap(o['solid'], 1) < .5):
            for p in mine: out.remove(p)
            swapped.remove(q); skipped.append((name, k, np.array(q[3])))


def quarter(p): return (p[0] > 0) + 2 * (p[1] > 0)


def _begin(cuts, joints):
    _start(cuts)
    for i, q in rail.items(): place(i, q['solid'])
    for i, m in joints: place(i, M(Mesh64(*m)))


def _seats(part):
    """All clips and hangers in one quarter of the roof."""
    global moved
    late = []; swapped = []; out.clear(); skipped.clear(); moved = 0      # one worker may do two quarters
    for r in PLAN['clips']:
        if quarter(r['at']) != part: continue
        q = rail[r['rail']]; a, t, n, d = q['a'], q['t'], q['n'], q['d']; p0 = np.array(r['at']); u0 = float((p0 - a) @ t)
        def build(z, who=r['panels']):
            u = u0 + z
            e_ = 24 if r['rail'] not in LATE['rails'] else 66
            if not q['cut'][0] + e_ < u < q['cut'][1] - e_: return None
            sharp = len(who) == 2 and (up[who[0]] * R[who[0]][2]) @ (up[who[1]] * R[who[1]][2]) < .5; at = {k: p0 + t * (z + (0, -6, 6)[sharp * (1 + w)]) for w, k in enumerate(who)}      # sharp corner: the two nuts 12 mm apart along the rail, so a spanner fits on both
            if not all(seat_ok(k, at[k], t) for k in who): return None
            c = a + t * u; body = []; parts = []; y = np.cross(n, t); plates_ = []
            for k in who:
                pl, pts_, tt, x = wing(k, at[k], t, r['id']); parts += x; w_ = web(pts_, tt, np.array([c + y * 7, c - y * 7])); body += [pl, w_]; plates_.append((w_ - pl, tt))
            m = union(body) - rod(c - t * 120, c + t * 120, d / 2); ps = [w for w in m.decompose() if w.volume() > 900]; return union(ps), parts, dict(at=c.tolist(), axis=t.tolist(), plates=[piece(w ^ m, 5., tt, ((vv(w) @ tt).min() + (vv(w) @ tt).max()) / 2) for w, tt in plates_])
        s0 = LATE['shift'].get(r['id'], 0); SHIFT_ = [s0 + x for x in SHIFT]
        if fit(r['id'], build, SHIFT_, 'Clip', r['panels'], dict(own=(r['rail'],), keep=dict(rail=r['rail']))): continue
        for k in r['panels'] if len(r['panels']) > 1 else []:          # else each side on its own
            if not fit(r['id'] + '-' + k, lambda z: build(z, [k]), SHIFT_, 'Clip', [k], dict(own=(r['rail'],), keep=dict(rail=r['rail']))): late.append((r['id'], k, p0))
        if len(r['panels']) == 1: late.append((r['id'], r['panels'][0], p0))
    for r in PLAN['hangers']:
        if quarter(r['edge']) != part: continue
        if r['id'] in LATE['no_hanger']: skipped.append((r['id'], r['panel'], np.array(r['edge']))); continue
        i = r['tube'] - 1; l = lines[i]; j0 = int(trees[i].query(np.array(r['axis']))[1]); t0 = unit(l[min(j0 + 3, len(l) - 1)] - l[max(j0 - 3, 0)])
        if not hang(r['id'], r['panel'], i, np.array(r['edge']), t0, r['screws'] == 2): skipped.append((r['id'], r['panel'], np.array(r['edge'])))
    for name, k, p in late:                          # no room on the rail, mostly because it stops earlier: hang this seat on the tube that comes down there
        if name in LATE['no_hanger']: skipped.append((name, k, p)); continue      # between two other hangers: its stud can not get in
        e = edge_seat(k, p, rail[name.replace('Clip', 'Rail').rsplit('-', 1)[0]]['t'])[0]; near = [trees[j].query(e)[0] - rads[j] for j in range(len(lines))]; done = False
        if any(p_['kind'] == 'Rubber' and p_['id'].startswith('Hanger') and p_['panels'] == [k] and norm(bounds(p_['solid']).mean(0) - e) < 90 for p_ in out): skipped.append((name, k, p)); continue      # a hanger beside another one: no room for the spanner, and no need
        for i in np.argsort(near)[:2]:
            if near[i] > 110 or tube_above(k, i, e) > 5: continue
            l = lines[i]; j0 = int(trees[i].query(e)[1]); new_ = 'Hanger-%s-%s' % (name[5:], k); done = hang(new_, k, int(i), e, unit(l[min(j0 + 3, len(l) - 1)] - l[max(j0 - 3, 0)]), False, dict(instead=name))
            if done: swapped.append((name, k, int(i) + 1, bounds(next(p_ for p_ in out if p_['id'] == '%s-Rubber-%s' % (new_, k))['solid']).mean(0).tolist())); break
        if not done: skipped.append((name, k, p))
    return [dict(p, solid=flat(p['solid'])) for p in out], skipped, moved, swapped


def _start(cuts):
    for i, q in rail.items(): q['cut'] = cuts[i]; q['solid'] = tube_of(q)


def _star(c, avoid=(), reach=110., cuts=None):
    """star() for a worker: solids travel as plain meshes. avoid: joints that stand there already. reach: a joint further from every tube is a wall point."""
    for i, w in (cuts or {}).items(): rail[i]['cut'] = list(w); rail[i]['solid'] = tube_of(rail[i])
    x, tip = tips(c); dist = [trees[j].query(x)[0] - rads[j] for j in range(len(lines))]; j = int(np.argmin(dist))
    if dist[j] > (reach if c[0][4] is None else 330.): return None      # a joint that was split off from a corner keeps its tube
    n_, score, m, miss, hub = star(tip, j, x, dist, [M(Mesh64(*g)) for g in avoid]); return j, miss, score, hub, flat(m)


if __name__ == '__main__':
    print('obstacles read, time %.0f' % (time.time() - T0), flush=True)
    if '--bolts' in sys.argv:                      # only the bolts of the late rails again
        for g_ in ('joints', 'under'):
            out = load_parts(g_); cut_ = {p['id']: (vv(p['solid']) - rail[p['id']]['a']) @ rail[p['id']]['t'] for p in out if p['kind'] == 'Rail'}
            new = {'%s-Bolt-%d-%d' % (i, e_, z): m for i in LATE['rails'] for e_ in (0, 1) for z, m in enumerate(bolts(i, e_, point(i, cut_[i].max() + SHIM if e_ else cut_[i].min() - SHIM)))}
            for p in out:
                if p['kind'] == 'FlangeBolt': c_ = bounds(p['solid']).mean(0); assert norm(bounds(new[p['id']]).mean(0) - c_) < 6, p['id']; p['solid'] = new[p['id']]
            save(g_, out)
        sys.exit()
    if '--seats' in sys.argv:                      # keep the rails and joints of the last run, only place clips and hangers again
        out = [p for p in load_parts('joints') if p['kind'] in ('Rail', 'Node', 'FlangeBolt', 'Shim')]
        faults += json.load(open(os.path.join(HERE, 'loop', 'joint_faults.json')))
        for p in out:
            if p['kind'] == 'Rail': q = rail[p['id']]; w = (vv(p['solid']) - q['a']) @ q['t']; g = SHIM * (p['id'] in LATE['rails']); q['cut'] = [float(w.min()) - g, float(w.max()) + g]
        assert {p['id'] for p in out if p['kind'] == 'Rail'} == set(rail) and all(p['size'] == rail[p['id']]['r']['size'] for p in out if p['kind'] == 'Rail'), 'plan.json has other rails: run without --seats'
    else:
        with Pool(few(4)) as pool: stops = pool.map(_stop, nodes, 2)
        for (i, end), v in ((a, b) for q in stops for a, b in q.items()): rail[i]['cut'][end] = v if end == 0 else rail[i]['L'] - v
        # rails that stop far from their corner, because a tube runs beside them there, get a node where they stop
        split = []
        for c in nodes:
            groups_ = []
            for i, end, x, n in c:
                p = way(i, end, rail[i]['cut'][0] if end == 0 else rail[i]['L'] - rail[i]['cut'][1])
                for g in groups_:
                    if norm(g[0] - p) < 330: g[1].append((i, end, x, n, p)); break
                else: groups_.append((p, [(i, end, x, n, p)]))
            split += [g[1] for g in groups_] if len(groups_) > 1 or norm(groups_[0][0] - c[0][2]) > 330 else [[(i, end, x, n, None) for i, end, x, n in c]]
        nodes = split
        for i, q in rail.items():
            m = q['solid'] = tube_of(q)
            for v, name, x in hits(m): faults.append('%s passes through %s (%d mm3)' % (i, name, v))
            place(i, m); out.append(dict(id=i, kind='Rail', panels=[q['r']['k']] + [q['r']['l']] * (q['r']['l'] in N), material='steel', solid=m, size=q['r']['size'], length=round(q['cut'][1] - q['cut'][0])))


        print('rails placed, time %.0f' % (time.time() - T0), flush=True)
        old = {}; cut0 = {i: list(q['cut']) for i, q in rail.items()}
        if '--fresh' not in sys.argv and os.path.exists(os.path.join(OUT, 'joints.z')): old = {p['recipe']: p for p in load_parts('joints') if p.get('recipe')}
        for n_, p in list(old.items()):                      # not when a panel would scrape it
            b_ = bounds(p['solid'])
            if any((q[0] < b_[1]).all() and (q[1] > b_[0]).all() and (p['solid'] ^ FAT[k]).volume() > .5 for k, q in FAT_B.items()) or 'tube' not in p: del old[n_]
        same_ = lambda c: old.get(recipe([(i, e_) for i, e_, *_ in c], cut0, LATE['rails'], LATE['clear'])); fresh = [c for c in nodes if not same_(c)]; print('joints as before', len(nodes) - len(fresh), 'new', len(fresh), flush=True)
        pool = Pool(few(4), _start, ({i: q['cut'] for i, q in rail.items()},)); new_ones = iter(pool.map(_star, fresh, 1)); found = [None if same_(c) else next(new_ones) for c in nodes]; todo = list(zip(nodes, found)); count = 0; lost = []
        while todo:
            c, got = todo.pop(0); x, tip = tips(c); miss = []; tube_ = {}; was = same_(c); key = recipe([(i, e_) for i, e_, *_ in c], cut0, LATE['rails'], LATE['clear'])
            if was:
                if any(v > 1 and o != 'tube' for v, o, _ in hits(was['solid'])): was = dict(was, solid=free_of(was['solid']))      # a part of the skin changed a little
                name = '-'.join(was['id'].split('-')[:-1]) + '-%d' % count; count += 1; place(name, was['solid']); out.append(dict(was, id=name))
                for v, other, _ in hits(was['solid'], (name,)):
                    if v > 1 and other != 'tube': faults.append('%s sits in %s (%d mm3)' % (name, other, v))
                continue
            if got is None:                              # a wall point where only rails meet
                m, hub = wall_joint(c, tip)
            else:
                j, miss, score, hub, g = got; m = M(Mesh64(*g)); lost.append(score); tube_ = dict(tube=j + 1, hub=hub.tolist()); m = free_of(m)
                if stem_neck(dict(tube=j + 1, hub=hub, solid=m, rails=[i for i, *_ in tip])) < .5 or any(m.min_gap(rail[i]['solid'], 20) > near_(i) or neck(m, i, e_, p, hub) < .5 for i, e_, p in tip):      # a joint next to it was placed first: look again, around that one
                    j, miss, score, hub, g = pool.apply(_star, (c, [flat(p['solid']) for p in out if p['kind'] == 'Node' and norm(bounds(p['solid']).mean(0) - x) < 700])); tube_ = dict(tube=j + 1, hub=hub.tolist()); m = free_of(M(Mesh64(*g)))
                for more in (24, 36, 48):                    # still no good joint: a rail that goes up last stops a bit earlier
                    bad = [(i, e_) for i, e_, p in tip if i in LATE['rails'] and (i in miss or m.min_gap(rail[i]['solid'], 20) > near_(i) or neck(m, i, e_, p, hub) < .5)]
                    if not bad: break
                    for i, e_ in bad:
                        q = rail[i]; q['cut'][e_] += more if e_ == 0 else -more; q['solid'] = tube_of(q); z = next(z for z, w in enumerate(new) if w[0] == i); new[z] = (i, q['solid']); NB[z] = bounds(q['solid']); w = next(p for p in out if p['id'] == i); w['solid'] = q['solid']; w['length'] = round(q['cut'][1] - q['cut'][0])
                        for v, name_, _ in hits(q['solid'], (i,)): faults.append('%s passes through %s (%d mm3) after it was cut shorter' % (i, name_, v))
                    x, tip = tips(c); j, miss, score, hub, g = pool.apply(_star, (c, [flat(p['solid']) for p in out if p['kind'] == 'Node' and norm(bounds(p['solid']).mean(0) - x) < 700], 330., {i: rail[i]['cut'] for i in LATE['rails']})); tube_ = dict(tube=j + 1, hub=hub.tolist()); m = free_of(M(Mesh64(*g)))
                if miss and len(miss) < len(tip):            # these rails get a foot of their own beside this one, on a tube as well
                    for want in (True, False):
                        some = [(i, end, x_, n, p) for (i, end, x_, n, _), (_, _, p) in zip(c, tip) if (i in miss) == want]; todo.append((some, pool.apply(_star, (some, (), 330.))))
                    continue
            who = sorted({p for i, *_ in tip for p in i.split('-')[1:] if p in N}); name = 'Node-' + '-'.join(who)[:60] + '-%d' % count; count += 1
            for i, e_, p in tip:
                if m.min_gap(rail[i]['solid'], 20) > near_(i) or tube_ and neck(m, i, e_, p, hub) < .5: faults.append('%s: %s has no good joint, node at %s' % (name, i, x.round().tolist()))
            if tube_ and stem_neck(dict(tube=j + 1, hub=hub, solid=m, rails=[i for i, *_ in tip])) < .5: faults.append(name + ' has a thin stem')
            if tube_ and m.min_gap(beams[j], 20) > .1: faults.append(name + ' does not reach the tube')
            for v, other, _ in hits(m):
                if v > 1 and other != 'tube': faults.append('%s sits in %s (%d mm3)' % (name, other, v))
            place(name, m); out.append(dict(id=name, kind='Node', panels=who, material='steel', solid=m, recipe=key, rails=sorted(i for i, *_ in tip), necks={'%s %d' % (i, e_): neck(m, i, e_, p, hub) for i, e_, p in tip}, **dict(dict(hub=np.asarray(hub).tolist()), **tube_)))

        for i in LATE['rails']:
            for e_, w in enumerate(rail[i]['cut']):
                m = shim(i, e_, point(i, w)); place('%s-Shim-%d' % (i, e_), m); out.append(dict(id='%s-Shim-%d' % (i, e_), kind='Shim', panels=list(rail[i]['r'][w_] for w_ in 'kl' if rail[i]['r'][w_] in N), material='steel', solid=m, rail=i))
                for v, name, x in hits(m, ('%s-Shim-%d' % (i, e_),)): faults.append('shim of %s sits in %s (%d mm3)' % (i, name, v))
                for z, m in enumerate(bolts(i, e_, point(i, w))):
                    for v, name, x in hits(m): faults.append('bolt of %s sits in %s (%d mm3)' % (i, name, v))
                    place('%s-Bolt-%d-%d' % (i, e_, z), m); out.append(dict(id='%s-Bolt-%d-%d' % (i, e_, z), kind='FlangeBolt', panels=list(rail[i]['r'][w_] for w_ in 'kl' if rail[i]['r'][w_] in N), material='steel', solid=m, rail=i))
        pool.close(); print('rails', len(rail), 'nodes', count, 'most steel cut away %d mm3' % max(lost + [0]), 'faults', len(faults), 'time %.0f' % (time.time() - T0), flush=True); print('\n'.join(faults), flush=True); save('joints', out); json.dump(faults, open(os.path.join(HERE, 'loop', 'joint_faults.json'), 'w'))

    # ---- clips and hangers ------------------------------------------------------------------------------


    with Pool(few(4), _begin, ({i: q['cut'] for i, q in rail.items()}, [(p['id'], flat(p['solid'])) for p in out if p['kind'] in ('Node', 'FlangeBolt', 'Shim')])) as pool: r4 = pool.map(_seats, range(4), 1)
    swapped = []
    for ps, sk, mv, sw in r4:
        skipped += sk; moved += mv; swapped += sw
        for p in ps: p['solid'] = M(Mesh64(*p['solid'])); out.append(p)
    tidy(out, swapped, skipped)
    seats = defaultdict(list)
    for p in out:
        if p['kind'] == 'Rubber': seats[p['panels'][0]].append(bounds(p['solid']).mean(0))
    for r in csv_rows: 
        for k in r['Panels'].split(): seats[k].append(np.array(json.loads(r['Station XYZ mm or fraction'])))
    far = {'%s at %s' % (name, k): min([norm(q - p) for q in seats[k]] + [1e9]) for name, k, p in skipped}      # no room there: strength.py leaves these seats out, so its sum tells whether that is fine
    print('hung on a tube instead of the rail: %d,' % len(swapped), 'no room for %d seats, furthest from another seat %s' % (len(skipped), sorted(((round(v), a) for a, v in far.items()), reverse=True)[:3]))
    save('under', out)
    kg = Counter()
    for p in out: kg[p['kind']] += p['solid'].volume() / 1e9 * DENSITY[p['material']]
    fam = Counter(re_ for re_ in (' '.join(w for w in f.split() if not any(ch.isdigit() for ch in w)) for f in faults))
    print({a: round(b, 1) for a, b in kg.items()}, 'kg'); print('moved', moved, 'faults', len(faults), dict(fam)); print('\n'.join(faults[:25]))
    json.dump(dict(plan=hashlib.sha256(open(os.path.join(HERE, 'plan.json'), 'rb').read()).hexdigest()[:16], faults=faults, no_room=sorted([name, k] for name, k, _ in skipped), swapped=sorted(swapped), ends=rail_ends(out), places=places(out)), open(os.path.join(HERE, 'under.json'), 'w'), indent=1)
    print('time %.0f' % (time.time() - T0))
