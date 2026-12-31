"""Independent checks of the R07 build. Reads only the saved parts in out/, never the builders' code.

    python check.py                 run every check whose input exists, update done.json, exit 1 if not all pass
    python check.py heat cover      run some checks
    python check.py --bay ...       only panels and parts of the first bay (does not touch done.json)
    python check.py --lock          store the hashes of the contract files (orchestrator only)
"""
import hashlib, re, subprocess, time, heapq, manifold3d
from multiprocessing import Pool
from ctx import *

BAY = ['C008', 'C015', 'C016', 'F010', 'F029', 'F030']
CONTRACT = ['BUILD.md', 'ctx.py', 'check.py']
path = lambda *a: os.path.join(HERE, *a)
EXTRA = {('C021', 'C030'), ('C023', 'C032')}
WEATHER = {'Rim', 'Sheet', 'Bar', 'Strip', 'Flashing', 'Slit', 'Cover', 'Cap', 'Bolt', 'Lip', 'Bed'}
bay = '--bay' in sys.argv
want = set(BAY) if bay else set(ks)
_parts = {}


def P(*groups):
    out = []
    for g in groups:
        if g not in _parts: _parts[g] = [p for p in load_parts(g) if not bay or g == 'drains' or set(p['panels']) & want]
        out += _parts[g]
    return out


def by(kind, *groups): return [p for p in P(*groups) if p['kind'] == kind]


# ---- single checks: each returns a list of faults, empty means pass --------------------------------
def complete():
    """Everything in the contract is there."""
    bad = []; rims = P('rims'); c = P('clamps'); v = P('covers')
    for kind in ('Rim', 'Sheet', 'Gasket'):
        miss = want - {p['panels'][0] for p in rims if p['kind'] == kind}
        if miss: bad.append('no %s: %s' % (kind, sorted(miss)))
    for l in links:
        if {l[1], l[2]} <= want:
            kinds = Counter(p['kind'] for p in c if p.get('link') == l[0])
            if kinds != dict(Pad=4, Bed=1, Cap=1, Back=1, Bolt=1): bad.append('clamp %s has %s' % (l[0], dict(kinds)))
    side = defaultdict(dict)
    for p in c:
        if p['kind'] in ('Cap', 'Back'): side[p['link']][p['kind']] = bounds(p['solid']).mean(0)
    turned = [l for l, d in side.items() if len(d) == 2 and (d['Cap'] - d['Back']) @ sum(up[k] * R[k][2] for k in l.split('-')[:2]) < 0]
    if turned: bad.append('clamps inside out: %s' % turned)
    have = {tuple(sorted(p['panels'])) for p in v if p['kind'] == 'Strip'}
    miss = [q for q in list(direct) + list(EXTRA) if set(q) <= want and tuple(sorted(q)) not in have]
    if miss: bad.append('%d seams without strip: %s' % (len(miss), miss[:8]))
    for kind in ('Tape', 'Lip', 'Bed', 'Flashing', 'Cover') + (() if bay else ('Slit',)):
        if not any(p['kind'] == kind for p in v): bad.append('no ' + kind)
    if not bay and len({p['foot'] for p in P('drains') if p['kind'] == 'Channel'}) != 6: bad.append('not 6 drains')
    return bad


def envelope():
    """Rims and sheets stay inside the R06 panel, so the R06 slide-in order still holds. Panels stay whole and without holes."""
    bad = []; parts = defaultdict(list)
    for p in P('rims'): parts[p['panels'][0]].append(p)
    for k, ps in parts.items():
        out = 0                                                  # the fin of a joint bar may hang under the panel, 75 mm clear of the edge and 50 deep
        for p in ps:
            q = to_local(k, p['solid']); fin = CS([np.array(g.exterior.coords)[:-1] for g in [s.orient_polygons(s.Polygon(flat(k, polys[k].exterior.coords)).buffer(-75, join_style=2))]]).extrude(50.1).translate([0, 0, -62.6]) if p['kind'] == 'Bar' else M()
            out += (q - to_local(k, panels[k]) - fin).volume()
        if out > 5: bad.append('%s sticks out %.0f mm3' % (k, out))
        rim = next((p for p in ps if p['kind'] == 'Rim'), None)
        if rim is None: continue
        q = to_local(k, rim['solid']).project().to_polygons(); a = sorted((abs(s.Polygon(c).area) for c in q), reverse=True)
        cov = to_local(k, union([p['solid'] for p in ps])).project()
        if len(cov.to_polygons()) != 1: bad.append('%s has a hole or loose piece (%d contours)' % (k, len(cov.to_polygons())))
        edge0 = s.Polygon(flat(k, polys[k].exterior.coords)); new = s.Polygon(max(cov.to_polygons(), key=lambda c: abs(s.Polygon(c).area)))
        lost = edge0.difference(new.buffer(5.05, join_style=2)).area
        if lost > 1: bad.append('%s trimmed more than 5 mm (%.0f mm2)' % (k, lost))
    return bad


def sheet():
    """Sheets fit on stock 2100 mm wide with cells downhill, have room to grow 40 degrees, and have 20 mm grip in the rim."""
    bad = []
    for p in P('rims'):
        if p['kind'] != 'Sheet': continue
        k = p['panels'][0]; m = to_local(k, p["solid"]); b = bounds(m).T
        if abs(b[2] - [-8, 8]).max() > .05: bad.append('%s is not 16 mm centred: %s' % (p['id'], b[2].round(2)))
        d = np.array([0, 0, -1.]) - R[k][2] * -R[k][2][2]; d = unit(R[k][:2] @ d); c = np.array([-d[1], d[0]])
        q = np.vstack([np.asarray(a) for a in p['solid'].transform(np.c_[np.array([*R[k]]), -np.array([*R[k]]) @ N[k][0]]).project().to_polygons()])
        w = np.ptp(q @ c); L = max(w, np.ptp(q @ d))
        if w > 2060.5: bad.append('%s is %.0f wide' % (p['id'], w))
        if abs(abs(np.array(p['downhill']) @ d) - 1) > 1e-3: bad.append('%s cells do not run downhill' % p['id'])
        # room: grow the outline by the free expansion and see whether it hits metal
        grow = .065 * 40 / 1000 * L / 2; cs = m.project().offset(grow, manifold3d.JoinType.Miter)
        big = cs.extrude(15.9).translate([0, 0, -7.95])
        hit = sum((big ^ to_local(k, r['solid'])).volume() for r in P('rims') if r['panels'][0] == k and r['kind'] in ('Rim', 'Bar'))
        if hit > 1: bad.append('%s has less than %.1f mm room to grow (%.0f mm3)' % (p['id'], grow, hit))
        # bite: a sheet moved to one side must still be under the lips everywhere
        rim = union([r['solid'] for r in P('rims') if r['panels'][0] == k and r['kind'] in ('Rim', 'Bar')])
        metal = to_local(k, rim).trim_by_plane([0, 0, 1], 8.5).project()
        ring = m.project() - m.project().offset(-19.5, manifold3d.JoinType.Miter)
        free = (ring - metal).offset(-.1).area()
        if free > 5: bad.append('%s edge is not held (%.0f mm2)' % (p['id'], free))
        rub = union([M()] + [r['solid'] for r in P('rims') if r['panels'][0] == k and r['kind'] == 'Gasket']); rub = to_local(k, rub)
        band = m.project().offset(-5, manifold3d.JoinType.Miter) - m.project().offset(-18, manifold3d.JoinType.Miter)
        for z in (8.05, 10.45, -8.05, -10.45):
            dry = (band - rub.slice(z)).offset(-.1).area()
            if dry > 5: bad.append('%s has no gasket at height %.2f over %.0f mm2' % (p['id'], z, dry))
    return bad


SOFT = {'EPDM'}


def _pairs(job):
    out = []
    for i, j in job:
        a, b = _S[i], _S[j]; v = (a[1] ^ b[1]).volume()
        if v > .5: out.append((round(v, 1), a[0], b[0]))
    return out


def _init(*groups):
    global _S
    _S = [(p['id'], p['solid']) for p in P(*groups)]
    _S += [(g + ' ' + t, m) for g, ps in collars.items() for t, m in ps]
    _S += [('tube %d' % (i + 1), m) for i, m in enumerate(beams)] + [('foot plate %d' % i, m) for i, m in enumerate(plates)]


def collide():
    """No two parts share more than 0.5 mm3, steel and collars included."""
    g = [x for x in ('rims', 'clamps', 'covers', 'drains', 'under') if os.path.exists(path('out', x + '.z'))]
    _init(*g); n = len(P(*g)); B = np.array([bounds(m) for _, m in _S]); jobs = []
    for i in range(n):
        jobs += [(i, int(j)) for j in candidates(B[i], B, -.01) if j > i]
    with Pool(6, _init, g) as pool: r = sum(pool.map(_pairs, [jobs[i::60] for i in range(60)], 1), [])
    r.sort(reverse=True); fam = Counter(tuple(sorted((re_kind(a), re_kind(b)))) for _, a, b in r)
    return ([] if not r else ['%d colliding pairs %s' % (len(r), dict(fam))]) + ['%s mm3: %s / %s' % x for x in r[:12]]


def re_kind(i):
    if i.startswith('tube') or i.startswith('foot'): return i.split()[0]
    return next((p['kind'] for g in _parts for p in _parts[g] if p['id'] == i), 'collar')


def heat():
    """Both rims can grow 40 degrees without touching the bolt or each other."""
    bad = []; rim = {p['panels'][0]: p['solid'] for p in P('rims') if p['kind'] == 'Rim'}
    dia = {}
    for k, m in rim.items():
        c = np.vstack([np.asarray(q) for q in to_local(k, m).project().to_polygons()]); dia[k] = norm(c[:, None] - c[None], axis=2).max()
    grow = {k: .023 * 40 / 1000 * d / 2 for k, d in dia.items()}
    size = {l[0]: float(l[4][1:]) for l in links}
    for p in by('Bolt', 'clamps'):
        ln = p['link']; vol = p['solid'].volume()
        for k in ln.split('-')[:2]:
            if k not in rim: continue
            g = p['solid'].min_gap(rim[k], 20)
            if g < grow[k]: bad.append('%s bolt to %s %.2f mm, needs %.2f' % (ln, k, g, grow[k]))
        b = to_axis(p['solid']); 
        if abs(b - size[ln]) > .6: bad.append('%s bolt is %.1f mm, R06 has %.0f' % (ln, b, size[ln]))
    for k, l in list(direct) + list(EXTRA) + [q for q in closed if panels[q[0]].min_gap(panels[q[1]], 60) < 59]:
        if k in rim and l in rim:
            g = rim[k].min_gap(rim[l], 60); n = grow[k] + grow[l]
            if g < n + .5: bad.append('seam %s-%s %.1f mm, needs %.1f' % (k, l, g, n + .5))
    return bad


def to_axis(m):
    """Shank diameter: middle slice across the longest axis."""
    v = vv(m); u, sv, w = np.linalg.svd(v - v.mean(0), full_matrices=False); A = np.array([w[1], w[2], np.cross(w[1], w[2])])
    q = m.transform(np.c_[A, -A @ v.mean(0)]); b = bounds(q).T[2]; return 2 * np.sqrt(q.slice(b.mean()).area() / np.pi)


# ---- water -----------------------------------------------------------------------------------------
def _weather_init():
    global _W, _B
    _W = [p['solid'] for p in P('rims', 'clamps', 'covers') if p['kind'] in WEATHER] + [m for ps in collars.values() for t, m in ps] + beams
    _B = np.array([bounds(m) for m in _W])


TILT = [(0, 0)] + [(np.tan(np.radians(35)) * np.cos(a), np.tan(np.radians(35)) * np.sin(a)) for a in np.arange(4) * np.pi / 2 + .4]


def _facet(k):
    """Every line through the facet of panel k must hit something, straight on and 35 degrees tilted in 4 directions."""
    tri = s.Polygon(flat(k, local(k, N[k])[:, :2])); free = []
    for a, b in combinations(range(3), 2):
        e = tuple(sorted([endpoints(k)[a], endpoints(k)[b]]))
        shared = len(edge[e]) > 1 or any(k in q and norm(np.array(w).mean(0) - (N[k][a] + N[k][b]) / 2) < 250 for q, w in list(direct.items()) + list(closed.items()))
        shared |= any(k in q for q in EXTRA) and norm((N[k][a] + N[k][b])[:2] / 2 * [1, 0] - [-805, 0]) < 12
        if not shared or (bay and not all(j in want for j in edge[e])): free.append(s.LineString(flat(k, local(k, np.array([N[k][a], N[k][b]]))[:, :2])))
    pan = s.Polygon(flat(k, polys[k].exterior.coords)); air = s.union_all(free) if free else None
    near = np.array(bounds(M.hull_points(np.vstack([N[k] + 220, N[k] - 220])))); out = []
    loc = [to_local(k, _W[i]) for i in candidates(near, _B, 0)]
    loc = [m.trim_by_plane([0, 0, 1], -90).trim_by_plane([0, 0, -1], -90) for m in loc]; loc = [m for m in loc if not m.is_empty()]
    # at a sharp fold also look along the direction halfway between the two panels, close to that edge
    looks = [(tx, ty, None) for tx, ty in TILT]
    for q, e in list(direct.items()) + list(extra.items()):
        if k in q and set(q) <= want:
            l = q[q[0] == k]; n = R[k] @ (up[k] * R[k][2] + up[l] * R[l][2])
            if up[k] < 0: n = np.array([n[1], n[0], -n[2]])
            if n[2] > .1 and np.hypot(n[0], n[1]) > .45 * n[2]: looks.append((-n[0] / n[2], -n[1] / n[2], s.LineString(flat(k, local(k, e)[:, :2])).buffer(50)))
    for tx, ty, part in looks:
        T = np.array([[1, 0, tx, 0], [0, 1, ty, 0], [0, 0, 1, 0.]])
        dom = tri.difference(s.union_all([f.buffer(14 if tx == ty == 0 else 14 + 75) for f in free])) if free else tri
        if part is not None: dom = dom & part if tx == ty == 0 else tri.difference(s.union_all([f.buffer(200) for f in free])) & part
        if bay: dom = dom.buffer(-60)
        cov = CS.batch_boolean([m.transform(T).project() for m in loc], OpType.Add)
        cs = CS([np.array(g.exterior.coords)[:-1] for g in s.get_parts(s.orient_polygons(dom)) if g.area > 1]) - cov
        for c in cs.offset(-.3).decompose():
            if c.area() > 4:
                # beyond the perimeter tube is open facade: such a piece touches the free edge line and stays clear of the panel
                g = s.union_all([s.Polygon(z).buffer(0) for z in c.to_polygons()])
                if air is not None and g.distance(air) < (16 if tx == ty == 0 else 91) and g.distance(pan) > 20: continue
                q = np.vstack([np.asarray(z) for z in c.to_polygons()]).mean(0); xyz = N[k][0] + (q[::-1] if up[k] < 0 else q) @ R[k][:2]
                out.append((round(c.area()), k, 'straight' if tx == ty == 0 else 'at the fold' if part is not None else 'tilted', xyz.round().tolist()))
    return out


def cover():
    """No open gap in the skin: every facet is closed against straight and driving rain."""
    with Pool(6, _weather_init) as pool: r = sum(pool.map(_facet, sorted(want), 3), [])
    r.sort(reverse=True)
    return ([] if not r else ['%d openings on %d panels, straight %d, tilted or at a fold %d, total %.0f mm2' % (len(r), len({x[1] for x in r}), sum(x[2] == 'straight' for x in r), sum(x[2] != 'straight' for x in r), sum(x[0] for x in r))]) + ['%d mm2 %s %s near %s' % x for x in r[:15]]


def plan():
    """Seen from above the roof has no opening, the crown slit included."""
    _weather_init(); wall = lambda k: abs(R[k][2][2]) < .09
    tris = s.union_all([s.Polygon(N[k][:, :2]).buffer(.01) for k in ks if not wall(k)])
    dom = tris.buffer(160, join_style=2).buffer(-160 - 14, join_style=2)
    cs = CS([np.array(g.exterior.coords)[:-1] for g in s.get_parts(s.orient_polygons(dom))])
    for i in range(0, len(_W), 400): cs -= CS.batch_boolean([m.project() for m in _W[i:i + 400]], OpType.Add)
    r = sorted([(c.area(), np.vstack([np.asarray(z) for z in c.to_polygons()]).mean(0).round().tolist()) for c in cs.offset(-.3).decompose() if c.area() > 4], reverse=True)
    return ([] if not r else ['%d openings, %.0f mm2' % (len(r), sum(a for a, _ in r))]) + ['%.0f mm2 at %s' % x for x in r[:12]]


def surface(G):
    """Height of the highest real surface on a grid of G mm. Tubes far above the skin are left out: water passes under them."""
    xs = np.arange(-5160, 5161, G); ys = np.arange(-10120, 10121, G); Z = np.full((len(xs), len(ys)), -1e9)
    def raster(ms, Z):
        for m in ms:
            v = vv(m); f = m.to_mesh64().tri_verts; t = v[f]; n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            for q in t[n[:, 2] > 1e-6 * norm(n, axis=1)]:
                i0, i1 = np.searchsorted(xs, [q[:, 0].min(), q[:, 0].max()]); j0, j1 = np.searchsorted(ys, [q[:, 1].min(), q[:, 1].max()])
                if i0 >= i1 or j0 >= j1: continue
                X = xs[i0:i1, None]; Y = ys[None, j0:j1]; a, b, c = q; d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(d) < 1e-9: continue
                u = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / d; w = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / d
                ok = (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9); z = u * a[2] + w * b[2] + (1 - u - w) * c[2]
                Z[i0:i1, j0:j1] = np.where(ok & (z > Z[i0:i1, j0:j1]), z, Z[i0:i1, j0:j1])
        return Z
    raster([p['solid'] for p in P('rims', 'clamps', 'covers') if p['kind'] in WEATHER], Z)
    store = path('loop', 'tubes_%g.npz' % G)          # the R06 tubes never change, so keep their two height maps
    if os.path.exists(store): z = np.load(store); top, low = z['top'], z['low']
    else:
        top = raster(beams, np.full(Z.shape, -1e9)); low = -raster([m.transform([[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0]]) for m in beams], np.full(Z.shape, -1e9))[:, ::-1]
        np.savez_compressed(store, top=top, low=low)
    low[low > 9e8] = 1e9
    return xs, ys, np.where((top > -1e8) & (low < Z + 5) & (Z > -1e8), np.maximum(Z, top), np.where((Z < -1e8), top, Z))


_flow = {}


def flow(G=20.):
    if _flow: return _flow
    xs, ys, Z = surface(G); ins = Z > -1e8; nx, ny = Z.shape
    pad = np.pad(ins, 1); rim = ins & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    F = np.full(Z.shape, np.inf); done = ~ins; H = []; order_ = []; rec = np.full((nx, ny), -1)
    for a, c in np.argwhere(rim): F[a, c] = Z[a, c]; done[a, c] = True; heapq.heappush(H, (Z[a, c], a, c))
    nb = [(a, c) for a in (-1, 0, 1) for c in (-1, 0, 1) if a or c]
    while H:
        z, a, c = heapq.heappop(H); order_.append((a, c))
        for p, q in nb:
            u, v = a + p, c + q
            if not done[u, v]: done[u, v] = True; F[u, v] = max(Z[u, v], z + 1e-4); rec[u, v] = a * ny + c; heapq.heappush(H, (F[u, v], u, v))
    acc = np.where(ins, G * G / 1e6, 0.); outs = []
    for a, c in reversed(order_):
        if rec[a, c] < 0: outs.append((xs[a], ys[c], Z[a, c], acc[a, c])); continue
        best = 0; to = divmod(rec[a, c], ny)
        for p, q in nb:
            u, v = a + p, c + q
            g = (F[a, c] - F[u, v]) / np.hypot(p, q) if ins[u, v] else 0
            if g > best: best = g; to = (u, v)
        acc[to] += acc[a, c]
    _flow.update(xs=xs, ys=ys, dep=np.where(ins, F - Z, 0), outs=np.array(outs), G=G, total=ins.sum() * G * G / 1e6)
    return _flow


def pond():
    """No puddle deeper than 8 mm that holds more than 0.3 litre."""
    from scipy import ndimage as nd
    f = flow(); lab, n = nd.label(f['dep'] > 8); bad = []
    for i in range(1, n + 1):
        w = lab == i; vol = f['dep'][w].sum() * f['G'] ** 2 / 1e6
        if vol > .3: a, c = np.argwhere(w).mean(0).astype(int); bad.append((round(vol, 1), 'litre, depth %.0f mm near' % f['dep'][w].max(), [int(f['xs'][a]), int(f['ys'][c])]))
    bad.sort(key=lambda b: -b[0]); return [' '.join(map(str, b)) for b in bad[:12]]


def drain():
    """At least 90 percent of the rain lands on a drain (100 mm splash margin). Drains stay clear of the foot plates."""
    f = flow(); o = f['outs']
    zone = s.union_all([s.union_all([s.Polygon(c) for c in p['solid'].project().to_polygons() if len(c) > 2 and s.is_ccw(s.LinearRing(c))]).buffer(100) for p in P('drains') if p['kind'] == 'Channel'])   # inside a closed ring all water has to cross the grate
    hit = o[s.contains_xy(zone, o[:, 0], o[:, 1]), 3].sum() / o[:, 3].sum()
    bad = [] if hit >= .9 else ['only %.0f%% lands on a drain' % (100 * hit)]
    if bad:
        m = o[~s.contains_xy(zone, o[:, 0], o[:, 1])]; m = m[np.argsort(-m[:, 3])][:8]; bad += ['missed %.1f m2 at x %.0f y %.0f z %.0f' % (a, x, y, z) for x, y, z, a in m]
    top = max(bounds(p["solid"])[1][2] for p in P('drains'))
    if abs(top) > 1: bad.append('drain top is at z %.0f, not 0' % top)
    print('   rain on drains %.1f%% of %.0f m2' % (100 * hit, f['total'])); return bad


def seal():
    """Strips lie flat on both rims and flashings touch their tube."""
    bad = []; rim = {p['panels'][0]: p['solid'] for p in P('rims') if p['kind'] == 'Rim'}; tape = by('Tape', 'covers'); tb = np.array([bounds(t['solid']) for t in tape]) if tape else np.zeros((0, 2, 3))
    for p in by('Strip', 'covers') + by('Flashing', 'covers') + by('Slit', 'covers'):
        for k in p['panels']:
            if k in rim and (g := p['solid'].min_gap(rim[k], 50)) > 1.6: bad.append('%s floats %.1f mm above %s' % (p['id'], g, k))
        if not any(p['solid'].min_gap(tape[i]['solid'], 1) < .02 for i in candidates(bounds(p['solid']), tb, .1)): bad.append('%s has no tape under it' % p['id'])
        if p['kind'] == 'Flashing' and min(p['solid'].min_gap(b, 60) for b in beams) > .5: bad.append('%s does not reach a tube' % p['id'])
    return bad[:25] + (['... %d in total' % len(bad)] if len(bad) > 25 else [])


# ---- two lines of rubber ---------------------------------------------------------------------------
def _polys(cs): 
    """CrossSection -> shapely, holes kept."""
    r = [np.asarray(c) for c in cs.to_polygons() if len(c) > 2]
    out = s.union_all([s.Polygon(c) for c in r if s.is_ccw(s.LinearRing(c))] or [s.Polygon()])
    return out.difference(s.union_all([s.Polygon(c) for c in r if not s.is_ccw(s.LinearRing(c))])) if any(not s.is_ccw(s.LinearRing(c)) for c in r) else out


def _lap_init():
    global _L
    _L = defaultdict(list)
    for p in P('rims', 'clamps', 'covers'):
        for k in p['panels']: _L[k].append(p)


def _near(k, z, *kinds):
    """Slice of these kinds at height z over panel k, parts of its neighbours included."""
    b = np.array([N[k].min(0) - 40, N[k].max(0) + 40]); seen = {}
    for l in {j for e in list(edge.values()) + [q for q in list(direct) + list(closed) + list(EXTRA)] if k in e for j in e} | {k}:
        for p in _L[l]:
            if p['kind'] in kinds: seen[p['id']] = p['solid']
    return s.union_all([s.Polygon()] + [_polys(to_local(k, m).slice(z)) for m in seen.values()])


def _lap(k):
    out = []; loc = [(p['kind'], p['id'], p['material'], to_local(k, p['solid'])) for p in _L[k]]
    cut = lambda z, *kinds: s.union_all([s.Polygon()] + [_polys(m.slice(z)) for q, _, _, m in loc if q in kinds])
    skin = [(i, _polys(m.slice(15.))) for q, i, mat_, m in loc if q in ('Strip', 'Flashing', 'Slit') or q == 'Cover' and i.startswith('Boot')]
    T = s.Polygon(max((c.exterior.coords for c in s.get_parts(_polys(next(m for q, _, _, m in loc if q == 'Rim').project()))), key=len))
    top = s.union_all([g for _, g in skin]).buffer(.05); edge = T.exterior.difference(top.buffer(8)); near = edge.buffer(50) if edge.length > 60 else s.Polygon()
    wet = T.buffer(-70); wet = wet if not wet.is_empty else T.buffer(-62)
    dry = ((T - T.buffer(-20)) & top) - near
    def leaks(free, what, dry=dry):
        for g in s.get_parts(free.buffer(-.1)):
            if not g.is_empty and g.intersects(wet) and (g & dry).area > 1:
                q = (g & dry).representative_point(); w = world(k, np.array([[q.y, q.x] if up[k] < 0 else [q.x, q.y]]))[0]
                out.append('%s: water can pass the %s, near %s' % (k, what, w.round().tolist()))
    tape, lip = cut(13.25, 'Tape', 'Pad'), cut(13.25, 'Lip')
    leaks(T - tape - near, 'tape'); leaks(T - lip - near, 'lip')
    inner = T.buffer(-47.3, join_style=2)
    leaks(inner - cut(8.2, 'Lip', 'Bar', 'Gasket') - near, 'lip on the sheet', ((inner - inner.buffer(-2)) & top.buffer(12)) - near)
    bare = ((top.boundary & T.buffer(-30)) - near.buffer(5)) - cut(15.5, 'Lip').buffer(.4)
    if bare.length > 5: out.append('%s: %.0f mm of strip edge without lip' % (k, bare.length))
    # butt joints between two pieces of skin: rubber above or below
    tri = s.Polygon(flat(k, local(k, N[k])[:, :2])); bed = s.union_all([_near(k, z, 'Bed') for z in (16.2, 16.75, 17.2, 17.45)]); rub = _near(k, 13.25, 'Tape', 'Pad', 'Lip').buffer(.4) | bed.buffer(.4); line = []
    for (i, a), (j, b) in combinations(skin, 2):
        if not a.is_empty and not b.is_empty and a.distance(b) < .3: line.append(a.buffer(.3).boundary & b.buffer(.3))
    if line:
        bare = ((s.union_all(line) & tri) - near) - rub
        if bare.length > 12: out.append('%s: %.0f mm of open joint between strips' % (k, bare.length / 2))
    # what lies on the strips lies on rubber
    post = s.union_all([s.Polygon()] + [_polys(to_local(k, m).slice(17.4)) for ps in collars.values() if np.all(np.min([bounds(m)[0] for _, m in ps], 0) < N[k].max(0) + 60) and np.all(np.max([bounds(m)[1] for _, m in ps], 0) > N[k].min(0) - 60) for _, m in ps]).buffer(1)      # a collar jaw may come up through the bed; the tape ring round it is tested above
    for q, i, mat_, m in loc:
        if q == 'Cap' or q == 'Cover' and mat_ == 'aluminium':
            a = (_polys(m.slice(18.5)) & tri).buffer(-1.5) - bed - post - s.union_all([s.Polygon()] + [_polys(b.slice(18.5)).buffer(3) for r, _, _, b in loc if r == 'Bolt'])
            if a.buffer(-.5).area > 20: out.append('%s: %.0f mm2 of %s is not on rubber' % (k, a.area, i))
    return out


def lap():
    """Two closed lines of rubber (lip and tape) keep water off every covered seam; clamps, covers and butt joints lie on rubber."""
    with Pool(6, _lap_init) as pool: r = sum(pool.map(_lap, sorted(want), 3), [])
    fam = Counter(re.sub(r'[\d.]+ mm2? ', '', x.split(': ', 1)[1].split(', near')[0].split(' of C')[0] if 'rubber' not in x else 'metal not on rubber') for x in r)
    return ([] if not r else ['%d faults on %d panels: %s' % (len(r), len({x[:4] for x in r}), dict(fam))]) + sorted(r)[:18]


def under(full=False):
    """Every support of plan.json is built: rails end on joints that sit on tubes, wings lie under the rims, screws go up into the rims, and all hangs inside the roof."""
    text = open(path('plan.json'), 'rb').read(); plan = json.loads(text); have = {p['id']: p for p in P('under')}; bad = []; rim = {p['panels'][0]: p['solid'] for p in P('rims') if p['kind'] == 'Rim'}
    gap = lambda a, b: a.min_gap(b, 60); built = json.load(open(path('under.json'))); no_room = {tuple(q) for q in built['no_room']}; swapped = {(a, k): i for a, k, i, _ in built['swapped']}
    if built['plan'] != hashlib.sha256(text).hexdigest()[:16]: bad.append('supports were built from an older plan.json')
    st = json.load(open(path('strength.json')))
    if {tuple(q) for q in st.get('no_room', [])} != no_room or (st.get('swapped'), st.get('ends')) != (len(swapped), 2 * len(plan['rails'])): bad.append('strength.py did not use the seats as they are built')
    joints = defaultdict(list)
    for p in have.values():
        if p['kind'] != 'Node': continue
        if len(p['solid'].decompose()) > 1: bad.append(p['id'] + ' is in pieces')
        if 'tube' in p and gap(p['solid'], beams[p['tube'] - 1]) > .1: bad.append(p['id'] + ' does not touch its tube')
        if 'tube' not in p and len(p['rails']) < 2: bad.append(p['id'] + ' hangs on nothing')
        for i in p['rails']: joints[i].append(p['solid'])
    for r in plan['rails']:
        if r['id'] not in have: bad.append('no ' + r['id']); continue
        m = have[r['id']]['solid']; e = np.array(r['line'], float); t = unit(e[1] - e[0]); v = np.asarray(m.to_mesh().vert_properties)[:, :3] @ t
        for w, name in ((v.min(), 'first'), (v.max(), 'last')):       # each end of the tube has its own joint, which touches it
            piece = m.trim_by_plane((t if name == 'last' else -t).tolist(), float(w - 40 if name == 'last' else -w - 40))
            if not any(gap(q, piece) < .1 for q in joints[r['id']]): bad.append('%s has a free %s end' % (r['id'], name))
        if len(m.decompose()) > 1: bad.append(r['id'] + ' is in pieces')
    for r, who in [(r, [k for k in r['panels'] if (r['id'], k) not in swapped]) for r in plan['clips']] + [(r, [r['panel']]) for r in plan['hangers']] + [(dict(id='Hanger-%s-%s' % (a[5:], k), tube=i), [k]) for (a, k), i in swapped.items()]:
        who = [k for k in who if (r['id'], k) not in no_room]
        if not who: continue
        body = [p['solid'] for i, p in have.items() if p['kind'] in ('Clip', 'Hanger') and (i == r['id'] or i.rsplit('-', 1)[0] == r['id'] and p['kind'] == 'Clip')]
        if not body: bad.append('no ' + r['id']); continue
        if 'rail' in r and r['rail'] not in have: bad.append(r['id'] + ' has no rail'); continue
        base = have[r['rail']]['solid'] if 'rail' in r else beams[r['tube'] - 1]
        if max(gap(b, base) for b in body) > .1: bad.append(r['id'] + ' does not touch its rail or tube')
        for k in who:
            pad, sc = have.get('%s-Rubber-%s' % (r['id'], k)), have.get('%s-Screw-%s' % (r['id'], k))
            if not pad or not sc: bad.append('%s has no rubber or screw at %s' % (r['id'], k)); continue
            if gap(pad['solid'], rim[k]) > .2: bad.append('%s rubber is not against rim %s' % (r['id'], k))
            if min(gap(pad['solid'], b) for b in body) > .1: bad.append('%s rubber is not on a wing at %s' % (r['id'], k))
            z = bounds(to_local(k, sc['solid']))[1][2]; g = T_[k] if k in T_ else T_.setdefault(k, s.Polygon(max((c.exterior.coords for c in s.get_parts(_polys(to_local(k, rim[k]).project()))), key=len)))
            c = bounds(to_local(k, sc['solid'])).mean(0)[:2]; d = g.exterior.distance(s.Point(c)) if g.contains(s.Point(c)) else -1
            if not (5.5 < d < 14.5): bad.append('%s screw is %.1f mm from the edge of %s, the hollow runs from 2 to 18' % (r['id'], d, k))
            if z > 0: bad.append('%s screw comes too high in %s' % (r['id'], k))
    return ([] if not bad else ['%d faults' % len(bad)]) + bad[:None if full else 18]


T_ = {}


def strength():
    """No part of the load model is used for more than 100 percent (EN 1991 loads, concept level)."""
    import strength as model; model.quiet = True; return model.main()


def bom():
    """The parts list agrees with the solids, line by line."""
    bad = []; rows = {r['id']: r for r in csv.DictReader(open(path('parts.csv'), encoding='utf-8'))}
    ps = P('rims', 'clamps', 'covers', 'drains', 'under'); ids = {p['id'] for p in ps}
    if ids != set(rows): bad.append('%d parts missing, %d extra' % (len(ids - set(rows)), len(set(rows) - ids)))
    for p in ps:
        if p['id'] in rows:
            m = p['solid'].volume() / 1e9 * DENSITY[p['material']]; g = float(rows[p['id']]['mass in kg'])
            if abs(m - g) > max(.002, .01 * m): bad.append('%s %.3f kg, solid says %.3f' % (p['id'], g, m))
    return bad[:12]


def blend():
    """The Blender file opens and holds the same parts at the same places."""
    exe = 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'
    ps = P('rims', 'clamps', 'covers', 'drains', 'under'); w = defaultdict(lambda: [1e9] * 3 + [-1e9] * 3)
    for p in ps:
        b = bounds(p["solid"]).T; q = w[p['kind']]; w[p['kind']] = [min(a, x) for a, x in zip(q, b[:, 0])] + [max(a, x) for a, x in zip(q[3:], b[:, 1])]
    json.dump(dict(ids=[p['id'] for p in ps], panels=ks, steps={k: order[k]['step'] for k in ks}, box=w), open(path('loop', 'expect.json'), 'w'))
    r = subprocess.run([exe, '-b', path('Roof-A-R07.blend'), '--python-exit-code', '3', '--python', path('loop', 'open_blend.py')], capture_output=True, text=True, timeout=300)
    bad = [l[6:] for l in r.stdout.splitlines() if l.startswith('FAULT ')]
    return bad if 'CHECKED' in r.stdout else bad + ['file did not check: ' + (r.stdout + r.stderr)[-300:]]


def look():
    """A separate reviewer looked at the renders and found nothing wrong. The verdict must be about this very file."""
    v = json.load(open(path('loop', 'look.json'))); h = hashlib.sha256(open(path('Roof-A-R07.blend'), 'rb').read()).hexdigest()[:16]
    return (['verdict is about an older file'] if v['blend'] != h else []) + v['faults']


NEEDS = dict(complete='rims clamps covers drains', envelope='rims', sheet='rims', heat='rims clamps', collide='rims clamps covers drains under', seal='rims covers', lap='rims clamps covers', cover='rims clamps covers',
             plan='rims clamps covers', pond='rims clamps covers', drain='rims clamps covers drains', under='rims under', strength='rims clamps', bom='rims clamps covers drains under', blend='rims clamps covers drains under', look='')
FILES = dict(under='plan.json', strength='plan.json', bom='parts.csv', blend='Roof-A-R07.blend', look='loop/look.json')


def contract(): return {f: hashlib.sha256(open(path(f), 'rb').read().replace(b'\r\n', b'\n')).hexdigest()[:16] for f in CONTRACT}


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--lock' in sys.argv: json.dump(contract(), open(path('loop', 'lock.json'), 'w')); print('locked'); sys.exit()
    if json.load(open(path('loop', 'lock.json'))) != contract(): sys.exit('CONTRACT CHANGED: BUILD.md, ctx.py or check.py is not the locked version')
    state = json.load(open(path('done.json'), encoding='utf-8')) if os.path.exists(path('done.json')) else {}
    for name in args or NEEDS:
        if bay and name in ('plan', 'pond', 'drain', 'bom', 'blend', 'look'): continue
        gone = [g for g in NEEDS[name].split() if not os.path.exists(path('out', g + '.z')) and not (bay and g == 'drains')] + [f for f in [FILES.get(name)] if f and not os.path.exists(path(f))]
        t = time.time()
        try: bad = ['not built yet: ' + ' '.join(gone)] if gone else globals()[name]()
        except Exception as e: import traceback; bad = ['check crashed: %r at %s' % (e, traceback.format_exc().splitlines()[-3].strip())]
        print('%s %s (%.0f s)' % ('PASS' if not bad else 'FAIL', name, time.time() - t), flush=True)
        for b in bad: print('   ', b)
        state[name] = dict(what=globals()[name].__doc__.strip().split('\n')[0], passes=not bad, faults=bad[:20])
    if not bay: json.dump(state, open(path('done.json'), 'w', encoding='utf-8'), indent=1)
    n = sum(state[k]['passes'] for k in state); print('%d of %d checks pass' % (n, len(NEEDS))) if not bay else None
    sys.exit(any(not state[k]['passes'] for k in (args or state)) if state else 1)
