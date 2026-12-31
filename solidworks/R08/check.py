"""Independent checks of the R08 build. Reads only the saved parts in out/, never the builders' code.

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
    """Rims and sheets stay inside the R06 panel, so they fit the R06 collars. Panels stay whole and without holes."""
    bad = []; parts = defaultdict(list)
    for p in P('rims'): parts[p['panels'][0]].append(p)
    for k, ps in parts.items():
        out = 0                                                  # the fin of a joint bar may hang under the panel, 75 mm clear of the edge and 50 deep
        for p in ps:
            q = to_local(k, p['solid']); fin = CS([np.array(g.exterior.coords)[:-1] for g in [s.orient_polygons(s.Polygon(flat(k, polys[k].exterior.coords)).buffer(-75, join_style=2))]]).extrude(50.1).translate([0, 0, -62.6]) if p['kind'] == 'Bar' else M()
            out += (q - to_local(k, panels[k]) - fin).volume()
        if out > 100: bad.append('%s sticks out %.0f mm3' % (k, out))      # a cut line may lie 0.02 mm outside
        rim = next((p for p in ps if p['kind'] == 'Rim'), None)
        if rim is None: continue
        q = to_local(k, rim['solid']).project().to_polygons(); a = sorted((abs(s.Polygon(c).area) for c in q), reverse=True)
        cov = to_local(k, union([p['solid'] for p in ps])).project()
        if sum(abs(s.Polygon(x).area) > .5 for x in cov.to_polygons()) != 1: bad.append('%s has a hole or loose piece (%d contours)' % (k, len(cov.to_polygons())))
        edge0 = s.Polygon(flat(k, polys[k].exterior.coords)); new = s.Polygon(max(cov.to_polygons(), key=lambda c: abs(s.Polygon(c).area)))
        if new.area < .97 * edge0.area: bad.append('%s lost %.1f percent of its area' % (k, 100 - 100 * new.area / edge0.area))
        for q, e in list(direct.items()) + [(q, extra[q]) for q in EXTRA]:                # the middle of an open seam moves in 5 mm at most; the ends, where a bar is cut at a slant, 65 mm at most
            if k not in q: continue
            l = s.LineString(flat(k, local(k, e)[:, :2])); at = lambda *f: s.LineString([l.interpolate(x, normalized=True) for x in f])
            for zone, most in ((at(.35, .5, .65), 5.05), (at(.05, .5, .95), 65)):
                lost = (edge0 & zone.buffer(30 if most < 9 else 90, cap_style=2)).difference(new.buffer(most, join_style=2)).area
                if lost > 1: bad.append('%s trimmed more than %.0f mm along %s-%s (%.0f mm2)' % (k, most, *q, lost))
        c = np.array(new.simplify(.05).exterior.coords); c = norm(np.diff(c, axis=0), axis=1)
        if len(c) > 12 or c.min() < 24: bad.append('%s has %d edges, shortest %.0f mm: not a frame of straight bars' % (k, len(c), c.min()))
    return bad


# the drawn section of the extrusion: x = distance from the outer edge, y = height
def _nominal():
    o = [(0, -12.5), (5.8, -12.5), (5.8, -9.5), (2, -9.5), (2, -2.5), (18, -2.5), (18, -9.5), (14.2, -9.5), (14.2, -12.5), (47, -12.5), (47, -10.5), (20, -10.5), (20, 10.5), (47, 10.5), (47, 12.5), (0, 12.5)]
    return s.Polygon(o, [[(2, -.5), (18, -.5), (18, 10.5), (2, 10.5)]])


def _shape(cs):
    g = s.Polygon()
    for q in sorted((s.Polygon(np.asarray(c)).buffer(0) for c in cs.to_polygons() if len(c) > 2), key=lambda q: -q.area): g = g ^ q
    return g


def _make_init():
    global _K, _R, _BARE, _U
    _K = json.load(open(path('out', 'make.json'))); _R = defaultdict(list); _U = defaultdict(list)
    for p in load_parts('rims'): _R[p['panels'][0]].append(p)
    _BARE = {p['panels'][0]: p['solid'] for p in load_parts('bare')}
    if os.path.exists(path('out', 'under.z')):
        for p in load_parts('under'):
            if p['kind'] == 'Screw': _U[p['panels'][0]].append(bounds(p['solid']))


def _make(k):
    """One panel: can its rim be sawn from bars, closed round the sheet, and pinned?"""
    mk = _K[k]; bad = []; F = lambda a: flat(k, np.array(a, float)); hard = [to_local(k, p['solid']) for p in _R[k] if p['kind'] in ('Sheet', 'Bar')]; bare = to_local(k, _BARE[k]); rim = to_local(k, next(p['solid'] for p in _R[k] if p['kind'] == 'Rim'))
    cs = lambda g: CS([np.array(r.coords)[:-1] for q in s.get_parts(g) if q.geom_type == 'Polygon' and q.area > 1e-3 for q in [s.orient_polygons(q)] for r in [q.exterior, *q.interiors]]); hit = lambda a, b: (a ^ b).volume()
    # 1. every bar is a straight piece of the one extrusion, cut with a saw
    sect = _nominal(); plans = []
    for i, b in mk['bars'].items():
        q = F(b['plan']); q = q if s.is_ccw(s.LinearRing(q)) else q[[1, 0, 3, 2]]; t = unit(q[1] - q[0]); n = np.array([-t[1], t[0]]); L = norm(q[1] - q[0]); plans.append(s.Polygon(q))
        if abs((q[2] - q[1]) @ n - 47) > .1 or abs((q[3] - q[0]) @ n - 47) > .1: bad.append('%s bar %s is not 47 mm wide' % (k, i))
        if not 90 <= max(L, norm(q[2] - q[3])) <= 6000: bad.append('%s bar %s is %.0f mm long' % (k, i, L))
        for a, d in ((q[3] - q[0], t), (q[2] - q[1], -t)):
            w = abs(np.degrees(np.arctan2(a[0] * d[1] - a[1] * d[0], a @ d))); w = min(w, 180 - w)
            if w < 20: bad.append('%s bar %s has a saw cut of %.0f degrees' % (k, i, w))
        T = np.array([[n[0], n[1], 0, -n @ q[0]], [0, 0, 1., 0], [t[0], t[1], 0, -t @ q[0]]]); m = bare.transform(T); lo, hi = max(0, (q[3] - q[0]) @ t), min(L, (q[2] - q[0]) @ t)
        for f in (.2, .5, .8):
            z = lo + f * (hi - lo); g = _shape(m.slice(float(z))) & s.box(-.01, -13, 47.01, 13); d = (g ^ sect).area
            if d > 2.5: bad.append('%s bar %s: section differs %.1f mm2 at %.0f mm' % (k, i, d, z))
    for b in mk['blocks']:
        q = s.Polygon(F(b['plan'])); plans.append(q); x, y = np.array(s.minimum_rotated_rectangle(q).exterior.coords)[:3].T; w = sorted([np.hypot(x[1] - x[0], y[1] - y[0]), np.hypot(x[2] - x[1], y[2] - y[1])])
        if w[1] > 600 or w[0] > 150: bad.append('%s corner block of %.0f mm' % (k, w[1]))
    out = s.Polygon(F(mk['outline'])); ring = out.difference(out.buffer(-47, join_style=2, mitre_limit=10)); u = s.union_all([p.buffer(.03) for p in plans])
    if ring.difference(u).area > 40 or u.difference(out.buffer(.1)).area > 1100 or sum(p.area for p in plans) - u.area > 40: bad.append('%s bars and blocks do not tile the rim: open %.0f, over %.0f, double %.0f mm2' % (k, ring.difference(u).area, u.difference(out.buffer(.1)).area, sum(p.area for p in plans) - u.area))
    if (bare.project() - cs(out.buffer(.05))).area() > 5: bad.append(k + ' rim is wider than its outline')
    # 2. the two halves slide on from the side, round the finished sheets, and the second half also past the first
    names = list(mk['bars']); half = []
    for h in mk['halves']:
        g = []
        for i in h['pieces']:
            if i >= 0:
                q = s.Polygon(F(mk['bars'][str(i)]['plan'])); g.append(q.buffer(.01, join_style=2))
            else: g.append(s.Polygon(F(mk['blocks'][-1 - i]['plan'])).buffer(.01, join_style=2))
        half.append(bare ^ cs(s.union_all(g)).extrude(26).translate([0, 0, -13]))
    if sorted({i for h in mk['halves'] for i in h['pieces']}) != sorted([int(i) for i in names] + [-1 - i for i in range(len(mk['blocks']))]): bad.append(k + ' a piece is in no half')
    cut2 = []                                                   # a bar that is cut in the middle belongs to both halves: it is divided at the joint
    for h, m in zip(mk['halves'], half):
        d = -F(h['slide']); d = np.array([*unit(d), 0.])
        for x in mk['split']:
            j = mk['joints'][x]
            if j['kind'] == 'butt': q = F(mk['bars'][str(j['before'])]['plan']); t = unit(q[1] - q[0]); side = 1 if t @ d[:2] > 0 else -1; m = m.trim_by_plane([*(side * t), 0.], float(side * t @ F(j['at'])))
        cut2.append((m, d))
    for a, (m, d) in enumerate(cut2):
        for x in (.5, 2, 6, 15, 30, 48, 80, 200):
            v = max(hit(m.translate((d * x).tolist()), o) for o in hard)
            if v > 2: bad.append('%s half %d hits the sheet when it slides on (%.0f mm3 at %g mm)' % (k, a, v, x)); break
    (m, d), (o, _) = cut2[1], cut2[0]                           # the pieces are drawn 0.01 mm fat: 0.02 x 47 x 25 mm3 at a face that they slide along
    for x in (.5, 2, 6, 15, 30, 48, 80, 200):
        v = hit(m.translate((d * x).tolist()), o)
        if v > 25: bad.append('%s the second half does not pass the first (%.0f mm3 at %g mm)' % (k, v, x)); break
    # 3. the joint blocks go up from below, the pins go in from the edge, and nothing opens the top or the pocket of the sheet
    cl = [to_local(k, p['solid']) for p in _R[k] if p['kind'] == 'Cleat']; pins = [to_local(k, p['solid']) for p in _R[k] if p['kind'] == 'Pin']
    if len(cl) != 2: bad.append('%s has %d joint blocks' % (k, len(cl)))
    if len(pins) != 8: bad.append('%s has %d pins' % (k, len(pins)))
    for c in cl:
        v = max(hit(c.translate([0, 0, -x]), rim) for x in (.2, 1, 4, 10, 16, 22))
        if v > 1: bad.append('%s joint block does not go in from below (%.0f mm3)' % (k, v))
    for p in pins:
        v = vv(p); e = np.linalg.svd(v - v.mean(0), full_matrices=False)[2][0]; e = e if s.Point((v.mean(0) + e * 14)[:2]).distance(out) > 0 else -e
        if abs(np.ptp(v @ e) - 19.6) > .1: bad.append(k + ' pin has the wrong length')
        if sum(hit(p.translate((e * x).tolist()), m_) for x in (3, 9, 15) for m_ in [rim, *cl]) > 1: bad.append(k + ' a pin can not go in from the edge')
        if min(p.min_gap(to_local(k, h['solid']), 30) for h in _R[k] if h['kind'] == 'Sheet') < 5: bad.append(k + ' a pin comes near the sheet')
    if abs(rim.trim_by_plane([0, 0, 1], 10.6).volume() - bare.trim_by_plane([0, 0, 1], 10.6).volume()) > .5: bad.append(k + ' the top of the rim has a hole')
    if (bare - rim).volume() < 1000: bad.append(k + ' nothing milled')
    # 4. each clip nut can get into the groove of its bar
    door = [s.Polygon(F(x)) for x in mk['entries']] + [s.Polygon(F(c['pocket'])) for c in mk['cleats']]; low = rim.slice(-11.); low = _shape(low)
    for x in door:
        if low.intersection(x.buffer(-.2)).area > 1: bad.append(k + ' an entry slot is not open')
        if min(x.bounds[2] - x.bounds[0], 99) < 1: bad.append(k + ' empty entry')
    for x in mk['entries']:
        if not out.buffer(-2.2, join_style=2, mitre_limit=10).contains(s.Polygon(F(x))): bad.append(k + ' an entry slot breaks through the edge')
    # 4b. an 8 mm cutter can mill the pockets, and the joint block still goes in
    for q in mk['cleats']:
        po, bl = s.Polygon(F(q['pocket'])), s.Polygon(F(q['block'])); left = po - po.buffer(-3.9, 8).buffer(3.95, 8)
        if left.area > .6: bad.append('%s a joint pocket has a corner that no 8 mm cutter reaches (%.1f mm2)' % (k, left.area))
        if (bl - po).area > .5: bad.append('%s joint block is wider than its pocket' % k)
        if (bl.buffer(3.8, 8).buffer(-3.82, 8) - bl).area > 3: bad.append('%s joint block has no relief at its inner corner' % k)
    # 4c. water in the pocket finds a drain hole in every stretch between two joint bars
    ring = out.buffer(-23.5, join_style=2, mitre_limit=10).exterior; webs = [to_local(k, h['solid']).slice(0.) for h in _R[k] if h['kind'] == 'Bar']; dams = s.union_all([_shape(w).buffer(4) for w in webs]) if webs else s.Polygon()
    arcs = s.get_parts(s.line_merge(ring.difference(dams))) if webs else [ring]
    for q in arcs:
        if q.length > 60 and not any(q.distance(s.Point(F([w])[0])) < 4 for w in mk['weeps']): bad.append('%s a stretch of %.0f mm of the pocket has no drain hole' % (k, q.length))
    A, o = (np.array([R[k][0], R[k][1], R[k][2]]) if up[k] > 0 else np.array([R[k][1], R[k][0], -R[k][2]])), N[k][0]
    for b in _U[k]:
        p = s.Point((A @ (b.mean(0) - o))[:2]); i = min(mk['bars'], key=lambda i: s.Polygon(F(mk['bars'][i]['plan'])).distance(p) + abs(s.LineString(F(mk['bars'][i]['plan'][:2])).distance(p) - 10) * .01); bar = s.Polygon(F(mk['bars'][i]['plan']))
        blk = next((s.Polygon(F(x['plan'])) for x in mk['blocks'] if s.Polygon(F(x['plan'])).buffer(-1).contains(p)), None)
        if blk is not None:                                         # on a corner block: a way in on the same side, or in the bar next to it with the groove running straight on
            v = F(mk['outline']); e = min(range(len(v)), key=lambda e: s.LineString([v[e], v[(e + 1) % len(v)]]).distance(p)); band = s.LineString([v[e], v[(e + 1) % len(v)]]).buffer(20, cap_style=2)
            if not any((x & band).area > 150 and x.distance(p) < 700 for x in door): bad.append('%s a corner block carries a clip but has no opening for its nut' % k)
        if min([99] + [x.distance(p) for x in map(lambda e: s.Polygon(F(e)), mk['entries'])]) < 11 + 4: bad.append('%s a clip sits over an entry slot' % k)
        if bar.distance(p) < 2 and not any(x.intersection(bar).area > 150 for x in door): bad.append('%s bar %s carries a clip but has no opening for its nut' % (k, i))
    return bad


def _flat(job):
    import flats
    bad = []; one = 0
    for i, ps in job:
        p = ps; b = flats.blank(p); t = np.diff(flats.layer_of(p))[0]; v = sum(g.area for x in b for g in x['faces'].values()) * t; most = 2 if p['kind'] == 'Cover' else 1
        if abs(v / p['solid'].volume() - 1) > .05: bad.append('%s: its flat pattern has %.0f percent of the volume' % (p['id'], 100 * v / p['solid'].volume()))
        if len(b) > most: bad.append('%s needs %d pieces of sheet' % (p['id'], len(b)))
        for x in b:
            q = np.array(s.minimum_rotated_rectangle(s.union_all([g.buffer(.1) for g in x['faces'].values()])).exterior.coords); w = sorted([norm(q[1] - q[0]), norm(q[2] - q[1])]); stock = (1400, 20000) if p['material'] == 'EPDM' else (2050, 6050) if 'poly' in p['material'] else (1500, 4000)
            if w[0] > stock[0] or w[1] > stock[1]: bad.append('%s is %.0f x %.0f mm flat, larger than the stock sheet' % (p['id'], *w))
    return bad


def make():
    """Every panel can be made: straight saw-cut bars of one extrusion, two halves that close round the sheet, blocks and pins that go in, sheet parts that fold from flat stock."""
    ps = [p for p in P('covers') if p['kind'] in ('Strip', 'Slit', 'Flashing') or p['id'].startswith('Cover-')]
    if bay: ps = [p for p in ps if set(p['panels']) <= want]
    with Pool(few(4), _make_init) as pool: bad = sum(pool.map(_make, sorted(want), 3), [])
    bad += _flat([(p['id'], p) for p in ps])
    for p in P('rims'):
        if p['kind'] == 'Sheet':
            q = to_local(p['panels'][0], p['solid']); d = flat(p['panels'][0], np.array(p['downhill'])); L = np.ptp(np.vstack([np.asarray(c) for c in q.project().to_polygons()]) @ d)
            if L > 7000: bad.append('%s is %.0f mm long' % (p['id'], L))
    fam = Counter(' '.join(w for w in b.split()[1:] if not any(ch.isdigit() for ch in w)) for b in bad)
    return ([] if not bad else ['%d faults %s' % (len(bad), dict(fam.most_common(8)))]) + bad[:19]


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
    with Pool(few(6), _init, g) as pool: r = sum(pool.map(_pairs, [jobs[i::60] for i in range(60)], 1), [])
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
    with Pool(few(6), _weather_init) as pool: r = sum(pool.map(_facet, sorted(want), 3), [])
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
    with Pool(few(6), _lap_init) as pool: r = sum(pool.map(_lap, sorted(want), 3), [])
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
            sh = have.get('%s-Shim-%d' % (r['id'], name == 'last')); piece = piece if sh is None else sh['solid'] if gap(sh['solid'], piece) < .1 else M.cube([1, 1, 1])      # a bolted end stands on its shims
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


def _mount_init():
    global _H, _HB, _MP, _MB, _MO, _LT
    _MO = json.load(open(path('mount.json'))); late = json.load(open(path('late.json')))['rails']; _LT = set(late)
    is_late = lambda i: i in _LT or i.startswith('Clip-') and any(i.startswith('Clip-' + r[5:] + '-') for r in late)
    _H = [('tube %d' % (j + 1), b) for j, b in enumerate(beams)] + [('foot', b) for b in plates] + [('%s %s' % (g, t), m) for g, ps in collars.items() for t, m in ps if not any(w in t for w in ('Liner', 'Slip', 'Bedding'))]
    _H += [(p['id'], p['solid']) for p in P('under') if p['kind'] in ('Rail', 'Node', 'Clip', 'Hanger') and not is_late(p['id'])]; _HB = np.array([bounds(m) for _, m in _H]); parts = defaultdict(list)
    for p in P('rims'):
        if p['kind'] in ('Rim', 'Bar', 'Sheet'): parts[p['panels'][0]].append(p['solid'])
    _MP = {k: union(v) for k, v in parts.items()}; _MB = {k: bounds(m) for k, m in _MP.items()}
    global _SC, _LATE, _RIM, _FIX, _FB
    _SC = defaultdict(list); _RIM = {p['panels'][0]: p['solid'] for p in P('rims') if p['kind'] == 'Rim'}; plan = {r['id']: r for r in json.load(open(path('plan.json')))['rails']}; under_ = P('under')
    for p in under_:
        if p['kind'] == 'Screw': _SC[p['panels'][0]].append(p)
    _LATE = {}                                                 # clip of a late rail: the solids that come up, and which way
    for r in late:
        e = np.array(plan[r]['line'], float); t = unit(e[1] - e[0]); own = [p for p in under_ if p['id'] == r or p['id'].startswith('Clip-' + r[5:] + '-') and p['kind'] in ('Clip', 'Rubber')]; dn = vv(own[0]['solid']).mean(0) - e.mean(0); dn = unit(dn - t * (dn @ t)); _LATE[r[5:]] = [p['solid'] for p in own], dn
    _FIX = [(p['id'], p['solid']) for p in under_ if p['kind'] != 'Screw'] + [(p['id'], p['solid']) for p in P('rims') if p['kind'] in ('Rim', 'Bar', 'Cleat', 'Pin')] + [h for h in _H if h[0] == 'foot' or ' ' in h[0]]; _FB = np.array([bounds(m) for _, m in _FIX])


def _mount_one(k):
    """Panel k, as built, on its way in: it hits no steel and no panel that is there already."""
    q = _MO[k]; sl, v = np.array(q['slide'], float), np.array(q['vector'], float); bad = Counter(); before = [l for l in _MP if _MO[l]['step'] < q['step']]; B = np.array([_MB[l] for l in before]).reshape(-1, 2, 3)
    box = _MB[k]; lo = np.minimum(box[0], box[0] + v) - 40; hi = np.maximum(box[1], box[1] + v) + 40; zone = M.cube((hi - lo).tolist()).translate(lo.tolist()); H_ = [(_H[i][0], _H[i][1] ^ zone) for i in candidates(np.array([lo, hi]), _HB, 0)]; H_ = [(i, m) for i, m in H_ if m.num_tri()]; HB = np.array([bounds(m) for _, m in H_])      # only the steel along this way
    for a, b in [(x, 0) for x in range(3, 25, 3)] + [(24, x) for x in range(5, 501, 9)]:      # small steps: nothing slips between two places
        d = sl * a / 24 + v * b / 500; m = _MP[k].translate(d.tolist()); bb = _MB[k] + d
        for i in candidates(bb, HB, -.01): bad[H_[i][0]] = max(bad[H_[i][0]], (m ^ H_[i][1]).volume())
        for i in candidates(bb, B, -.01) if len(B) else (): bad[before[i]] = max(bad[before[i]], (m ^ _MP[before[i]]).volume())
    return k, 23.9 < np.linalg.norm(sl) < 32.1 and abs(sl @ R[k][2]) < .1, [(i, round(x)) for i, x in bad.items() if x > 12]


def _crop(k):
    """The steel, and all fixed parts, near panel k: much faster than whole tubes."""
    global _CR
    if globals().get('_CR', ('',))[0] != k:
        box = _MB[k]; lo, hi = box[0] - 330, box[1] + 330; z = M.cube((hi - lo).tolist()).translate(lo.tolist()); res = []
        for L, LB in ((_FIX, _FB), (_H, _HB)):
            c = [(L[i][0], L[i][1] ^ z) for i in candidates(np.array([lo, hi]), LB, 0)]; c = [x for x in c if x[1].num_tri()]; res += [c, np.array([bounds(m) for _, m in c])]
        _CR = (k, *res)
    return _CR[1:]


def _stud(p, d, whole=True):
    """Stud p waits in the groove of its rim, d mm beside its notch (behind the notch when d is negative), while the panel comes in; then it is pushed into the notch. What does it hit?
    whole=False: it is put in through a slot of the rim when the panel is in place, so only the push counts."""
    k = p['panels'][0]; s_ = np.array(p['notch'], float); q = _MO[k]; sl, v = np.array(q['slide'], float), np.array(q['vector'], float); m = p['solid']; b0 = bounds(m); FIX, FB_, H_, HB_ = _crop(k)
    def bad(at, FI, FB):
        w = None
        for i in candidates(b0 + at, FB, -.01):
            w = w or m.translate(at.tolist())
            if (w ^ FI[i][1]).volume() > 3: return FI[i][0]
    for x in [*np.arange(0, d, 4.), float(d)] if d >= 0 else ():  # the push along the groove
        if (m.translate((s_ * x).tolist()) ^ _RIM[k]).volume() > 3: return 'its rim, %d mm out' % x
        h = bad(s_ * x, FIX, FB_)
        if h: return '%s, %d mm out' % (h, x)
    if not whole: return None
    nn = up[k] * R[k][2]; w = vv(m); low = (w @ nn).min(); at = w[w @ nn < low + 1].mean(0); at = at + nn * (low - at @ nn)
    m = m + M.hull_points([at + nn * h + 8 * (np.cos(x) * R[k][0] + np.sin(x) * R[k][1]) for h in (6.3, 12.1) for x in np.arange(24) * np.pi / 12]); b0 = bounds(m)      # with the plastic spacer that clamps it to the rim
    h = 'its rim' if (m.translate((s_ * d).tolist()) ^ _RIM[k]).volume() > 3 else bad(s_ * d, FIX, FB_)
    if h: return '%s at the spacer' % h
    for a, b in [(0, 0)] + [(x, 0) for x in range(3, 25, 3)] + [(24, x) for x in range(5, 301, 7)]:
        h = bad(s_ * d + sl * a / 24 + v * b / 500, H_, HB_)
        if h: return '%s on the way in' % h
    r = next((r for r in _LATE if p['id'].startswith('Clip-' + r + '-')), None)
    for x in np.arange(4, 200, 6.) if r else ():               # the bolted rail comes up beside the waiting stud
        w = m.translate((s_ * d - _LATE[r][1] * x).tolist())
        if any((w ^ o).volume() > 3 for o in _LATE[r][0]): return 'its own rail coming up'


def _studs_of(k): st = json.load(open(path('studs.json'))); return [(p['id'], _stud(p, st[p['id']]['mm'], st[p['id']]['wait']) if p['id'] in st else 'no place in studs.json') for p in _SC[k]]


def _tool_init(): _init('rims', 'clamps', 'covers', 'drains', 'under'); globals()['_TB'] = np.array([bounds(m) for _, m in _S])


def _tool(job):
    """(name, solids to try, parts that may be there): is there one place for the tool, or this part, that hits nothing?"""
    name, tries, own = job; worst = None
    for m in tries:
        m = M.hull_points(np.array(m)); hit = [(_S[i][0], round((m ^ _S[i][1]).volume())) for i in candidates(bounds(m), _TB, 0) if not _S[i][0].startswith(own)]; hit = [h for h in hit if h[1] > 5]
        if not hit: return None
        if worst is None or len(hit) < len(worst): worst = hit
    return name, worst[:3]


def mount():
    """It can be put together: every panel slides in past the steel that is up already, every late rail goes up with its clips, and a spanner reaches every nut."""
    mo = json.load(open(path('mount.json'))); late = json.load(open(path('late.json')))['rails']; bad = []; have = {p['id']: p for p in P('under')}; plan = {r['id']: r for r in json.load(open(path('plan.json')))['rails']}
    if set(mo) != set(ks) or len({q['step'] for q in mo.values()}) != len(ks): bad.append('mount.json has not every panel once')
    with Pool(few(4), _mount_init) as pool: r = pool.map(_mount_one, ks, 4); st = [x for q in pool.map(_studs_of, ks, 4) for x in q if x[1]]
    if st: bad.append('%d studs hit something: %s' % (len(st), st[:8]))
    for k, ok, hit in r:
        if not ok: bad.append('%s does not slide 24 to 32 mm in its own plane' % k)
        if hit: bad.append('%s can not come in, it hits %s' % (k, hit[:3]))
    jobs = []
    for i, p in have.items():                                  # flat spanner of 10, 5.5 mm thick, on the nut of every clip and hanger: one swing of 30 degrees must fit
        if p['kind'] != 'Screw': continue
        k = p['panels'][0]; v = vv(p['solid']); n = up[k] * R[k][2]; low = (v @ n).min(); c = v[(v @ n) < low + 1].mean(0); c = c - n * (c @ n - low); s_ = np.array(p['notch']); y = np.cross(n, s_); tries = []
        for a in np.radians(np.arange(0, 360, 5)):
            w = [c + 11 * (np.cos(b) * s_ + np.sin(b) * y) + n * h for b in np.linspace(0, 2 * np.pi, 12, endpoint=False) for h in (.3, 5.2)]
            for b in (a, a + np.radians(30)): g = np.cos(b) * s_ + np.sin(b) * y; z = np.cross(n, g); w += [c + g * 105 + z * o + n * h for o in (-7, 7) for h in (.3, 5.2)]
            tries.append(np.array(w).tolist())
        jobs.append(('nut of %s' % i, tries, (i,)))
    for r_ in late:
        q = plan[r_]; e = np.array(q['line'], float); t = unit(e[1] - e[0]); mine = [p for i, p in have.items() if i == r_ or i.startswith(r_ + '-Bolt-') or i.startswith('Clip-' + r_[5:] + '-') and p['kind'] == 'Clip']; own = (r_ + '-', 'Clip-' + r_[5:] + '-', r_)
        if sum(p['kind'] == 'FlangeBolt' for p in mine) != 8: bad.append(r_ + ' has not 8 bolts')
        if any('%s-Shim-%d' % (r_, w) not in have for w in (0, 1)): bad.append(r_ + ' has no shims'); continue
        low = vv(have[r_]['solid']).mean(0); o = (e[0] + e[1]) / 2; dn = low - o; dn = unit(dn - t * (dn @ t))
        for p in mine:
            if p['kind'] == 'FlangeBolt':
                c = vv(p['solid']).mean(0); y = np.cross(t, dn); at = e[0] if (c - e.mean(0)) @ t < 0 else e[1]; sh = have['%s-Shim-%d' % (r_, (c - e.mean(0)) @ t > 0)]; g = vv(sh['solid']) @ t; sg = 1 if (c - e.mean(0)) @ t > 0 else -1; g = g.max() if sg > 0 else -g.min()      # g: face of the flange on the joint
                on = lambda x: c + t * (sg * (g + x) - c @ t); ring = lambda a, b_, ra: [on(x) + ra * (np.cos(w) * y + np.sin(w) * dn) for x in (a, b_) for w in np.linspace(0, 2 * np.pi, 16, endpoint=False)]
                jobs.append(('head of ' + p['id'], [np.array(ring(-46, -14.4, 11.)).tolist()], (p['id'],)))      # a 16 mm socket on the head turns the bolt
                jobs.append(('way of ' + p['id'], [np.array(ring(-58, -14.4, 10.2)).tolist()], (p['id'],)))      # the bolt, 35 mm long, is put in from the side of the rail; its nut is welded to the joint
    for r_ in late:                                            # the way up: the rail with its clips, from 250 mm below
        q = plan[r_]; e = np.array(q['line'], float); t = unit(e[1] - e[0]); low = vv(have[r_]['solid']).mean(0); dn = low - e.mean(0); dn = unit(dn - t * (dn @ t))
        for i, p in have.items():
            if i == r_ or i.startswith('Clip-' + r_[5:] + '-') and p['kind'] == 'Clip': jobs.append(('way up of ' + i, None, (r_, 'Clip-' + r_[5:] + '-'), p['solid'].to_mesh64(), dn, t))
    lift = [(j[0], (np.array(j[3].vert_properties)[:, :3], np.array(j[3].tri_verts)), j[2], j[4], j[5]) for j in jobs if j[1] is None]; jobs = [j for j in jobs if j[1] is not None]
    import clampway                                            # the back plate of every clamp comes in from the side, the bolt is turned from above
    with Pool(few(4), clampway.setup) as pool: cw = [(l[0], w[0]) for l, w in zip(links, pool.map(clampway.way, links, 4)) if w[0]]
    if cw: bad.append('%d clamps cannot be put on: %s' % (len(cw), cw[:8]))
    with Pool(few(4), _tool_init) as pool: r = pool.map(_tool, jobs, 20) + pool.map(_lift, lift, 4)
    r = [x for x in r if x]; fam = Counter(x[0].split()[0] for x in r); bad += ['no room for tool or part: %s' % dict(fam)] * bool(r) + ['%s: %s' % x for x in r[:30]]
    return bad


def _lift(job):
    name, g, own, dn = job[:4]; m = M(Mesh64(*g)); hit = Counter()
    ax = np.array(job[4]) if len(job) > 4 else np.zeros(3)
    for d, o in [(d, o) for d in range(4, 251, 8) for o in (-2, 0, 2)]:      # 2 mm of play along the rail, both ways
        w = m.translate((dn * d + ax * o).tolist())
        for i in candidates(bounds(w), _TB, 0):
            if not _S[i][0].startswith(own): hit[_S[i][0]] = max(hit[_S[i][0]], round((w ^ _S[i][1]).volume()))
    hit = [h for h in hit.items() if h[1] > 8]; return (name, hit[:3]) if hit else None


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
    r = subprocess.run([exe, '-b', path('Roof-A-R08.blend'), '--python-exit-code', '3', '--python', path('loop', 'open_blend.py')], capture_output=True, text=True, timeout=300)
    bad = [l[6:] for l in r.stdout.splitlines() if l.startswith('FAULT ')]
    return bad if 'CHECKED' in r.stdout else bad + ['file did not check: ' + (r.stdout + r.stderr)[-300:]]


def look():
    """A separate reviewer looked at the renders and found nothing wrong. The verdict must be about this very file."""
    v = json.load(open(path('loop', 'look.json'))); h = hashlib.sha256(open(path('Roof-A-R08.blend'), 'rb').read()).hexdigest()[:16]
    return (['verdict is about an older file'] if v['blend'] != h else []) + v['faults']


NEEDS = dict(complete='rims clamps covers drains', envelope='rims', make='rims bare covers', sheet='rims', heat='rims clamps', collide='rims clamps covers drains under', seal='rims covers', lap='rims clamps covers', cover='rims clamps covers',
             plan='rims clamps covers', pond='rims clamps covers', drain='rims clamps covers drains', under='rims under', mount='rims clamps covers drains under', strength='rims clamps', bom='rims clamps covers drains under', blend='rims clamps covers drains under', look='')
FILES = dict(under='plan.json', mount='studs.json', strength='plan.json', bom='parts.csv', blend='Roof-A-R08.blend', look='loop/look.json')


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
