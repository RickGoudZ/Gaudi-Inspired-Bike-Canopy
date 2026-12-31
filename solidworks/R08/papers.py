"""The papers that make/ lacked, measured from the design solids in out/*.z   (after fabricate.py and supports.py)

    sections.dxf     true cross-sections with dimensions: rim bar, joint bar, gasket, lip, tape, clamp pads
    drains.dxf, drains/*.step, plugs/*.step, rubber-pad.dxf, beds.dxf
    rubber.csv       gasket, tape and lip, with the length to cut
    joints/*.step, joint-feet.csv, kinds.csv, README.md

Every dxf and STEP is read back and compared with its solid (0.5 %). Where the solids differ from BUILD.md the files
hold what was measured, the difference is printed and the script ends with an error.
"""
import csv, gc, re, shutil
from fabricate import *
from cad_step import write_step, SW

errors, report = [], {}          # report: file -> [count, worst relative error]
path = lambda *a: os.path.join(MAKE, *a)
for d in ('plugs', 'drains', 'joints', 'beds'): os.makedirs(path(d), exist_ok=True)


def expect(what, got, want, tol=.05):
    if abs(got - want) > tol: errors.append('%s: measured %g, BUILD.md says %g' % (what, round(float(got), 3), want))
    return float(got)


def tested(name, got, want):
    e = abs(got / want - 1); r = report.setdefault(name, [0, 0.]); r[0] += 1; r[1] = max(r[1], e)
    if e > .005: errors.append('%s: read back %g, solid %g (%.2f %%)' % (name, got, want, 100 * e))


def write(name, head, rows):
    with open(path(name), 'w', newline='', encoding='utf-8') as f: w = csv.writer(f); w.writerow(head); w.writerows(rows)


def read_csv(*name):
    with open(os.path.join(*name), encoding='utf-8') as f: return list(csv.DictReader(f))


# ---- reading back ----------------------------------------------------------------------------------
def dxf_rings(name):
    v = open(path(name)).read().split('\n'); pairs_ = list(zip(v[0::2], v[1::2])); out = []; cur = None; pt = {}; vertex = False
    for c, x in pairs_:
        c = c.strip()
        if c == '0':
            if vertex: cur.append((float(pt['10']), float(pt['20'])))
            vertex = x == 'VERTEX'; pt = {}
            if x == 'POLYLINE': cur = []; out.append(cur)
        else: pt[c] = x
    return [np.array(r) for r in out]


def even_odd(rings):
    g = s.Polygon()
    for r in rings:
        if len(r) > 2: g = g.symmetric_difference(s.make_valid(s.Polygon(r)))
    return g


def step_volume(file):
    """Volume of a STEP file written by cad_step.py: plane faces with straight edges."""
    T = dict(re.findall(r'^#(\d+)=(.*);$', open(file).read(), re.M)); refs = lambda t: re.findall(r'#(\d+)', t)
    point = lambda i: np.array(T[i][T[i].index('(', T[i].index("'',") ) + 1:T[i].rindex('))')].split(','), float)
    vert = lambda i: point(refs(T[i])[0]); V = 0.; ref = None
    for t in T.values():
        if not t.startswith(('FACE_OUTER_BOUND', 'FACE_BOUND')): continue
        loop = []
        for o in refs(T[refs(t)[0]]):
            a, b = refs(T[refs(T[o])[0]])[:2]; loop.append(vert(a if T[o].endswith('.T.)') else b))
        p = np.array(loop); ref = p[0] if ref is None else ref; p = p - ref
        V += np.sum(np.cross(p[1:-1], p[2:]) @ p[0]) / 6
    return V


def step(file, name, m, roof_axes=True):
    write_step(file, [(name, m.transform(np.c_[SW.T, np.zeros(3)]) if roof_axes else m)])


# ---- cutting ----------------------------------------------------------------------------------------
def shape(polys_):
    """Cross-section polygons of manifold (outer rings and holes) -> shapely."""
    return even_odd([np.asarray(c) for c in polys_])


def cut(m, origin, x, y, at=0.):
    """Section of solid m in the plane through origin with axes x, y (orthonormal), seen along x cross y."""
    A = np.array([x, y, np.cross(x, y)]); return shape(m.transform(np.c_[A, -A @ origin]).slice(float(at)).to_polygons())


def runs(g, axis, at):
    """Material along a scan line: [(from, to)]. axis 0: the line runs along x at y = at."""
    line = s.LineString([(-9e3, at), (9e3, at)] if axis == 0 else [(at, -9e3), (at, 9e3)])
    hit = g.intersection(line); return sorted((c.bounds[axis], c.bounds[axis + 2]) for c in s.get_parts(hit) if c.length > 1e-3)


# ---- sections.dxf -----------------------------------------------------------------------------------
SEC = Dxf(); sections = []          # (name, ring count, area of the section of the solid)


def section(name, g, lines_):
    g = g.simplify(.002); SEC.place(g.bounds, name, gap=520.)
    rings = [np.array(r.coords)[:-1] for q in s.get_parts(g) if q.geom_type == 'Polygon' for r in (q.exterior, *q.interiors)]
    for r in rings: SEC.poly(name.split()[0], r)
    x0, y0, x1, y1 = g.bounds
    for i, t in enumerate(lines_): SEC.text('DIM', (x1 + 8, y1 - 3 - 4.5 * i), 2.5, t)
    sections.append((name, len(rings), g.area))


def station(k):
    """Frame at the middle of the longest rim bar of panel k (frame of to_local): point on the outer edge, along, inward."""
    m = MK[k]; b = max(m['bars'].values(), key=lambda b: b['length']); q = flat(k, np.array(b['plan'], float))
    p = (q[0] + q[1]) / 2; t = unit(q[1] - q[0]); n = np.array([-t[1], t[0]])
    if n @ (q[3] - q[0]) < 0: n = -n
    return p, t, n


def across(k, m, p, n):
    """Section of world solid m square to an edge of panel k: x = distance inward from the edge, y = height."""
    return cut(to_local(k, m), np.r_[p, 0.], np.r_[n, 0.], np.array([0., 0, 1])) & s.box(-3, -70, 80, 30)


MK = json.load(open(os.path.join(OUT, 'make.json')))
PARTS = read_csv(HERE, 'parts.csv')
K = 'C001'; P, T, Nn = station(K)

# rim bar (before milling)
g = across(K, next(p['solid'] for p in load_parts('bare') if p['panels'][0] == K), P, Nn); gc.collect()
x0, y0, x1, y1 = g.bounds
wall, hole, chan, top = runs(g, 1, 1.), runs(g, 0, -11.), runs(g, 0, -6.), runs(g, 1, 10.)
rim = dict(width=expect('rim bar width', x1 - x0, 47), height=expect('rim bar height', y1 - y0, 25),
           box=expect('rim hollow box', runs(g, 0, 3.)[-1][1], 20), outer=expect('rim outer wall', runs(g, 0, 3.)[0][1], 2),
           inner=expect('rim inner wall', np.subtract(*runs(g, 0, 3.)[-1][::-1]), 2),
           opening=expect('rim groove opening', hole[1][0] - hole[0][1], 8.4), lipwall=expect('rim wall under the T-slot', runs(g, 1, 3.)[0][1] + 12.5, 3),
           slot=expect('rim T-slot width', chan[1][0] - chan[0][1], 16), deep=expect('rim T-slot depth', runs(g, 1, 10.)[0][0] - (y0 + runs(g, 1, 3.)[0][1] - y0), 7),
           second=expect('rim wall above the T-slot', runs(g, 1, 10.)[0][1] - runs(g, 1, 10.)[0][0], 2),
           lip=expect('rim lip', np.subtract(*runs(g, 1, 33.)[0][::-1]), 2), pocket=expect('rim pocket height', runs(g, 1, 33.)[1][0] - runs(g, 1, 33.)[0][1], 21))
section('RIM_BAR 47x25 EN AW-6005A T6, die needed', g, [
    'overall %.1f wide x %.1f high' % (rim['width'], rim['height']), 'left = outer edge of the panel, top = outside of the roof',
    'hollow box 0 to %.1f from the outer edge; walls %.1f (outer), %.1f (inner)' % (rim['box'], rim['outer'], rim['inner']),
    'groove in the underside: opening %.1f, centre 10 from the outer edge' % rim['opening'],
    'T-slot behind it: %.1f wide x %.1f deep, behind a %.1f wall' % (rim['slot'], rim['deep'], rim['lipwall']),
    'wall %.1f above the T-slot; hollow chamber above that' % rim['second'],
    'pocket for the sheet from %.1f to %.1f: two lips %.1f thick, %.1f between them' % (rim['box'], rim['width'], rim['lip'], rim['pocket']),
    'sharp corners as drawn; corner radii of the die: to be set with the extruder'])

# gasket, on the same cut
rims = load_parts('rims')
gk = across(K, next(p['solid'] for p in rims if p['kind'] == 'Gasket' and p['panels'][0] == K), P, Nn)
low, high = sorted(s.get_parts(gk), key=lambda q: q.bounds[1])
a, b, c, d = high.bounds
expect('gasket from', a, 30); expect('gasket to', c, 47); expect('gasket thickness', d - b, 2.5); GASKET = high.area
section('GASKET EPDM, drawn in place', high, ['%.1f wide x %.2f thick (2.5 gap between sheet and lip)' % (c - a, d - b),
    'from %.1f to %.1f in from the outer edge of the rim, on both faces of the sheet' % (a, c),
    'BUY as a 3 mm wedge gasket, push in after the two rim halves are closed'])

# joint bar
bar = next(p for p in rims if p['kind'] == 'Bar'); bk = bar['panels'][0]
sheet = next(p for p in rims if p['kind'] == 'Sheet' and p['panels'][0] == bk)
dn = unit(flat(bk, np.array(sheet['downhill']))); nn = np.array([-dn[1], dn[0]])
bm = to_local(bk, bar['solid']); v = vv(bm); u = v[:, :2] @ dn; w = v[:, :2] @ nn
o = np.r_[dn * (u.min() + u.max()) / 2 + nn * (w.min() + w.max()) / 2, 0.]
g = cut(bm, o, np.r_[nn, 0.], np.array([0., 0, 1]) * (1 if np.cross(np.r_[nn, 0.], [0, 0, 1.]) @ np.r_[dn, 0.] != 0 else 1))
jb = dict(height=expect('joint bar height', g.bounds[3] - (-12.5), 25), flange=expect('joint bar flange width', np.ptp(runs(g, 0, 11.5)), 56),
          web=expect('joint bar web', np.ptp(runs(g, 0, 0.)), 2), t=expect('joint bar flange thickness', runs(g, 1, 20.)[-1][1] - runs(g, 1, 20.)[-1][0], 2),
          fin=expect('joint bar fin web', np.ptp(runs(g, 0, -30.)), 3), depth=expect('joint bar fin depth', -12.5 - g.bounds[1], 50),
          foot=expect('joint bar foot width', np.ptp(runs(g, 0, -60.5)), 40), foot_t=expect('joint bar foot thickness', np.ptp(runs(g, 1, 10.)[0]), 4))
section('JOINT_BAR of a panel, I section with fin', g, [
    'I section %.1f high x %.1f wide; web %.1f, flanges %.1f' % (jb['height'], jb['flange'], jb['web'], jb['t']),
    '7 mm growth room for the sheet on each side of the web',
    'fin under the panel: web %.1f, foot %.1f x %.1f, %.1f deep' % (jb['fin'], jb['foot'], jb['foot_t'], jb['depth']),
    'the fin stops 80 mm from the panel edge; lengths and end cuts: joint-bars.csv'])
o_ = 'rims'; del rims, bm, bar, sheet; gc.collect()

# lip and tape: square to a straight stretch of a panel edge with a strip
covers = load_parts('covers')
LIPP = s.Polygon([(36, 12.5), (47, 12.5), (47, 8), (69, 8), (69, 8.5), (36, 16)])          # BUILD.md, the wedge
outline = json.load(open(os.path.join(OUT, 'outlines.json')))


def edge_cut(kind, want):
    """A section of one `kind` part whose area is the wanted one (a straight stretch, not cut round anything)."""
    best = None
    for k in ks:
        ps = [p['solid'] for p in covers if p['kind'] == kind and p['panels'] == [k]]
        v_ = flat(k, np.array(outline[k]))
        for a_, b_ in zip(v_, np.roll(v_, -1, 0)):
            if norm(b_ - a_) < 600: continue
            t = unit(b_ - a_); n = np.array([-t[1], t[0]])
            if not s.Polygon(v_).contains(s.Point((a_ + b_) / 2 + n * 5)): n = -n
            for f in (.37, .5, .63):
                p = a_ + (b_ - a_) * f
                for m in ps:
                    g_ = across(k, m, p, n)
                    for q in s.get_parts(g_):
                        if q.area > 5 and (best is None or abs(q.area - want) < abs(best.area - want)): best = q
                if best is not None and abs(best.area / want - 1) < .001: return best
    return best


g = edge_cut('Lip', LIPP.area); a, b, c, d = g.bounds
expect('lip starts', a, 36, .1); expect('lip ends', c, 69, .1); expect('lip bottom', b, 8, .05); expect('lip top', d, 16, .1)
expect('lip section area', g.area, LIPP.area, .005 * LIPP.area); LIP_A = g.area
section('LIP wedge, EPDM', g, ['from %.1f to %.1f in from the panel edge; heights %.1f to %.1f above the panel middle' % (a, c, b, d),
    'left face %.1f high (against the strip edge), right end %.1f high' % (d - 12.5, runs(g, 1, 68.99)[0][1] - 8),
    'on the rim (height 12.5) to 47, on the sheet (height 8) from 47 to 69', 'area %.1f mm2' % g.area])
g = edge_cut('Tape', 15.); a, b, c, d = g.bounds
expect('tape from', a, 24, .1); expect('tape width', c - a, 10, .1); expect('tape thickness', d - b, 1.5); TAPE_A = g.area
section('TAPE EPDM', g, ['%.1f wide x %.1f thick' % (c - a, d - b), 'from %.1f to %.1f in from the panel edge, on the rim (height %.1f to %.1f)' % (a, c, b, d)])

# clamp pads
clamps = load_parts('clamps'); pads = [p for p in clamps if p['kind'] == 'Pad']; wide = defaultdict(list)


def pad_frame(p):
    k, l = p['panels']; e = direct[k, l]; t = unit(e[1] - e[0]); u = np.cross(R[k][2], R[l][2])
    if norm(u) > 1.e-7 and abs(unit(u) @ t) > .999: t = unit(u)
    else: t = unit(t - (t @ R[k][2]) * R[k][2])
    side = k if p['id'].split(p['link'])[1].startswith('-' + k) else l
    n = up[side] * R[side][2]; n = unit(n - t * (t @ n)); return t, n, np.cross(n, t)


for p in pads:
    where = 'top' if '-Top-' in p['id'] else 'bottom'; t = pad_frame(p)[0]; L = np.ptp(vv(p['solid']) @ t)
    wide[where].append((p['solid'].volume() / L / 1.5, L))
for where in ('top', 'bottom'):
    p = next(p for p in pads if ('-Top-' in p['id']) == (where == 'top')); t, n, y = pad_frame(p); c_ = vv(p['solid']).mean(0)
    g = cut(p['solid'], c_, y, n); L = np.ptp(vv(p['solid']) @ t)
    if abs(g.area * L / p['solid'].volume() - 1) > .005: errors.append('pad %s is not a straight piece' % p['id'])
    box = np.array(g.minimum_rotated_rectangle.exterior.coords); long_ = max(norm(np.diff(box, axis=0), axis=1))
    thick = expect(where + ' pad thickness', g.bounds[3] - g.bounds[1], 1.5, .05); long_ = g.area / thick; W = np.array(wide[where])
    g = s.affinity.translate(g, -g.centroid.x, -g.centroid.y)
    section('CLAMP_PAD_%s EPDM' % where.upper(), g, ['%.2f thick; this one %.1f wide on average, %.1f long along the seam (%s)' % (thick, long_, L, p['id']),
        '%d %s pads: width %.1f to %.1f, length %.1f to %.1f' % (len(W), where, W[:, 0].min(), W[:, 0].max(), W[:, 1].min(), W[:, 1].max()), 'every pad with its own size belongs in clamps.csv'])
del clamps, pads; gc.collect()
SEC.save('sections.dxf'); rings = dxf_rings('sections.dxf'); i = 0
for name, n, area_ in sections: tested('sections.dxf', even_odd(rings[i:i + n]).area, area_); i += n

# ---- plugs and beds ---------------------------------------------------------------------------------
for p in covers:
    if not p['id'].startswith('Plug'): continue
    f = path('plugs', p['id'] + '.step'); step(f, p['id'], p['solid']); tested('plugs/*.step', step_volume(f), p['solid'].volume())

for p in covers:
    if p['kind'] != 'Bed': continue
    f = path('beds', p['id'] + '.step'); step(f, p['id'], p['solid']); tested('beds/*.step', step_volume(f), p['solid'].volume())
if os.path.exists(path('beds.dxf')): os.remove(path('beds.dxf'))          # written by an earlier version of this script

# fold direction of the flat patterns, against the solids
wrong = Counter(); total = 0; bends = []; now = defaultdict(Counter)          # part -> fold layers and angles as flats.py gives them now
for p in covers:
    if not FLAT(p) or p['id'].startswith('Boot'): continue
    F = faces(p); h = sum(layer_of(p)) / 2
    for b in blank(p):
        for l, a_, i_, j in b['folds']:
            bends.append(abs(a_)); now[p['id']]['FOLD_UP' if a_ > 0 else 'FOLD_DOWN', '%.1f' % abs(a_)] += 1
            if abs(a_) < .5: continue
            A, o = frame(j); c_ = o + A[:2].T @ np.array(F[j].centroid.coords[0]) + normal[j] * h
            d = normal[i_] @ c_ - (normal[i_] @ N[i_][0] + h); total += 1
            if (d > 0) != (a_ > 0): wrong[p['kind']] += 1
if wrong: errors.append('fold layers in strips/flashings/covers.dxf: %d of %d folds of 0.5 deg or more are labelled the other way round, seen from outside %s' % (sum(wrong.values()), total, dict(wrong)))

drawn = defaultdict(Counter)          # the same, as the drawings on disk have them
for name in ('strips.dxf', 'flashings.dxf', 'covers.dxf'):
    v_ = open(path(name)).read().split('\n'); ent = []
    for c, x in zip(v_[0::2], v_[1::2]):
        if c.strip() == '0': ent.append({'0': x})
        elif ent: ent[-1].setdefault(c.strip(), x)
    part = fold_ = None
    for e in ent:
        if e['0'] == 'TEXT' and e.get('8') == 'NAME': part = re.sub(r'(\d)[a-z]$', r'\1', e['1'].split()[0])
        elif e['0'] == 'POLYLINE' and e.get('8', '').startswith('FOLD'): fold_ = e['8']
        elif e['0'] == 'TEXT' and e.get('8') == 'ANGLE': drawn[part][fold_, e['1']] += 1
stale = [i for i in now if now[i] != drawn[i]]
if stale: errors.append('strips/flashings/covers.dxf are older than flats.py: the fold layers or angles of %d parts differ, e.g. %s. Run fabricate.py' % (len(stale), stale[:3]))

# ---- rubber.csv -------------------------------------------------------------------------------------
rows = []
rims = load_parts('rims')
for p in rims:
    if p['kind'] == 'Gasket': rows.append([p['id'], 'Gasket', p['panels'][0], '3 mm wedge gasket, in place 17 x 2.5', int(np.ceil(p['solid'].volume() / GASKET)), 'total for both faces and the joint bars; cut with spare'])
del rims; gc.collect()
for p in covers:
    if p['kind'] not in ('Tape', 'Lip'): continue
    k = p['panels'][0]; m = to_local(k, p['solid']); vol = p['solid'].volume(); where = ' '.join(p['panels']); note = ''
    if p['kind'] == 'Lip' and '-end' in p['id']:
        z = bounds(m); d = z[1] - z[0]; rows.append([p['id'], 'Lip', where, 'flat dab %.1f thick' % d[2], int(np.ceil(max(d[:2]))), 'patch %d x %d mm, cut from sheet' % tuple(np.ceil(d[:2]))]); continue
    if p['kind'] == 'Tape':
        g = shape(m.project().to_polygons()); mean = 2 * g.area / g.length
        if mean > 10.5:
            r = np.array(g.minimum_rotated_rectangle.exterior.coords); e = sorted(norm(np.diff(r, axis=0), axis=1)[:2]); note = 'patch wider than the roll: %d x %d mm, trim to shape' % (np.ceil(e[1]), np.ceil(e[0]))
        rows.append([p['id'], 'Tape', where, '10 x 1.5', int(np.ceil(vol / TAPE_A)), note])
    else: rows.append([p['id'], 'Lip', where, 'wedge, sections.dxf', int(np.ceil(vol / LIP_A)), 'cut to fit round the corners'])
write('rubber.csv', ['id', 'kind', 'panel', 'section mm', 'length mm', 'note'], rows)
totals = {k: sum(r[4] for r in rows if r[1] == k) / 1000 for k in ('Gasket', 'Tape', 'Lip')}
del covers; gc.collect()

# ---- rubber pad and joints (group under) ------------------------------------------------------------
und = load_parts('under')
screw = {p['id']: p for p in und if p['kind'] == 'Screw'}
shapes = []          # (outline, thickness, [ids], worst)
for p in und:
    if p['kind'] != 'Rubber': continue
    k = p['panels'][0]; m = to_local(k, p['solid']); b = bounds(m); th = b[1][2] - b[0][2]
    d = np.array(screw[p['id'].replace('-Rubber-', '-Screw-')]['notch'], float)
    x = -(to_local(k, M.cube([1.] * 3).translate((N[k][0] + d * 100).tolist())).bounding_box()[0:2] + np.array([.5, .5])) if False else None
    A = np.array([R[k][0], R[k][1]]); x = unit(flat(k, -(A @ d))); y = np.array([-x[1], x[0]])          # x along the edge, away from the notch side
    g = shape(m.slice(float(b[:, 2].mean())).to_polygons())
    g = s.affinity.affine_transform(g, [x[0], x[1], y[0], y[1], 0, 0]); g = s.affinity.translate(g, -g.bounds[0], -g.bounds[1])
    mid = s.box(*g.bounds).difference(g)          # the notch
    if mid.area > 1 and mid.centroid.y > (g.bounds[3]) / 2: g = s.affinity.scale(g, 1, -1, origin=(0, g.bounds[3] / 2))          # a flat pad may be turned over
    for q in shapes:
        if q[0].symmetric_difference(g).area < .004 * q[0].area: q[2].append(p['id']); q[3].append(p['solid'].volume()); break
    else: shapes.append([g, th, [p['id']], [p['solid'].volume()]])
D = Dxf()
for j, (g, th, ids, vols) in enumerate(shapes):
    expect('rubber pad thickness', th, 2, .05); g = g.simplify(.01); D.place(g.bounds, 'RUBBER PAD %d: 2 mm EPDM, %d pieces' % (j + 1, len(ids)), gap=600.)
    D.poly('CUT', np.array(g.exterior.coords)[:-1]); a, b, c, d = g.bounds
    D.text('DIM', (c + 5, d - 3), 2.5, '%.1f x %.1f, thickness 2 (modelled %.2f)' % (c - a, d - b, th))
    nb = s.box(a, b, c, d).difference(g)
    if nb.area > 1: e, f_, gg, h = max(s.get_parts(nb), key=lambda q: q.area).bounds; D.text('DIM', (c + 5, d - 8), 2.5, 'notch %.1f x %.1f, %.1f from the left end' % (gg - e, h - f_, e - a))
D.save('rubber-pad.dxf')
for (g, th, ids, vols), r in zip(shapes, dxf_rings('rubber-pad.dxf')):
    for v_ in vols: tested('rubber-pad.dxf', even_odd([r]).area * th, v_)
write('rubber-pads.csv', ['pad shape in rubber-pad.dxf', 'number', 'ids'], [[j + 1, len(q[2]), ' '.join(q[2])] for j, q in enumerate(shapes)])

plan = {r['id']: r for r in json.load(open(os.path.join(HERE, 'plan.json')))['rails']}
late = set(json.load(open(os.path.join(HERE, 'late.json')))['rails'])
J = read_csv(MAKE, 'joints.csv'); stem = {r['joint']: r for r in J if r['bar'].startswith('stem')}
nodes = {p['id']: p for p in und if p['kind'] == 'Node'}
trees_ = [cKDTree(l) for l in lines]
if set(stem) - set(nodes) or {r['joint'] for r in J} != set(nodes): errors.append('joints.csv does not hold the joints of out/under.z: run supports.py')
feet = []; ratio = Counter(); trimmed = []; angles = []


def round_at(q, h):
    """Width of the round section that holds the z axis at height h."""
    for g_ in s.get_parts(shape(q.slice(float(h)).to_polygons())):
        if g_.contains(s.Point(0, 0)): return 2 * g_.exterior.distance(s.Point(0, 0)) / np.cos(np.pi / 32)
    return 0.


USE = {r['id']: float(r['use (1 = full)']) for r in csv.DictReader(open(os.path.join(HERE, 'strength.csv'), encoding='utf-8')) if r['part'] == 'joint'}; cut_feet = []
for ident, p in sorted(nodes.items()):
    big = max(plan[r]['bar'] for r in p['rails'])
    f = path('joints', ident + '.step'); src = os.path.join(HERE, 'cad', 'step', ident + '.step')
    if not os.path.exists(src): errors.append('no STEP of %s in cad/step' % ident)
    else: shutil.copyfile(src, f); tested('joints/*.step', step_volume(f), p['solid'].volume())
    if 'tube' in p:
        j = p['tube'] - 1; hub = np.array(p['hub']); i = int(trees_[j].query(hub)[1]); o = lines[j][i]; g = unit(hub - o)
        t = unit(lines[j][min(i + 1, len(lines[j]) - 1)] - lines[j][max(i - 1, 0)]); A = unit(np.cross(g, t)); Mx = np.array([A, np.cross(g, A), g])
        q = p['solid'].transform(np.c_[Mx, -Mx @ o]); d = float(np.median([round_at(q, rads[j] + h) for h in (6.3, 8, 12)]))
        ang = float(np.degrees(np.arccos(np.clip(g @ t, -1, 1)))); angles.append(ang)
        v = vv(q); radial = np.hypot(v[:, 0], v[:, 2]); on = v[(v[:, 2] > 0) & (radial > rads[j] - .5) & (radial < rads[j] + 6.2)]
        foot_d = 76 + .65 * big; full_ = []               # as under.py makes it from the stem of 1.3 x the bar
        for r_f in (foot_d / 2 - 1.5, foot_d / 2 + 1.5):   # tested just inside and just outside its edge, all round; other bars that pass there are the few exceptions
            a_f = np.linspace(0, 2 * np.pi, 24, endpoint=False); full_.append(np.mean([(q ^ M.sphere(.5, 12).translate([x_, y_, float(np.sqrt((rads[j] + 3) ** 2 - x_ * x_))])).volume() > .2 for x_, y_ in r_f * np.c_[np.cos(a_f), np.sin(a_f)] if abs(x_) < .8 * rads[j]]))
        part_ = full_[0] < .5; use_ = USE.get('stem ' + ident, 0.)      # a foot cut free of a neighbour: only where the joint carries next to nothing
        if full_[1] > .5 or part_ and (full_[0] < .2 or use_ / full_[0] > .3): errors.append('%s: foot of %.0f mm does not match the solid (%.0f %% full inside, %.0f %% outside)' % (ident, foot_d, 100 * full_[0], 100 * full_[1]))
        if part_: cut_feet.append(ident)
        ratio[round(d / big, 2)] += 1; full = abs(d / big - 1.3) < .02
        if not full: trimmed.append(ident)
        r_ = stem[ident]
        feet.append([ident, 'stem', '', '%g' % big, '%.1f' % d, '%.1f' % (2 * rads[j]), '%.1f' % ang, '%.1f' % (norm(hub - o) - rads[j]), '%.1f' % foot_d, '6', '4',
                     '%02d' % p['tube'], re.search(r'([\d.]+) mm along', r_['end']).group(1), re.search(r'turned ([\d.]+)', r_['end']).group(1), '', '', '',
                     '; '.join(['stem trimmed beside another part: use the STEP'] * (not full) + ['foot cut free of a part beside it, %.0f %% of its edge left: use the STEP; the joint carries %.0f %% of what the bar can' % (100 * full_[0], 100 * use_)] * int(part_))])
    for r in (r for r in J if r['joint'] == ident and 'bend' in r['length from the middle mm']):
        rail, which = re.match(r'arm to (\S+), (\w+) end', r['bar']).groups(); e = np.array(r['end point x y z'].split(), float); line = np.array(plan[rail]['line'], float)
        sg = unit(line[1] - line[0]) * (1 if which == 'last' else -1); hub = np.array(r['middle x y z'].split(), float); bp = e + sg * 48; leg = hub - bp
        bend_ = float(np.degrees(np.arccos(np.clip(unit(leg) @ sg, -1, 1)))); dia = float(r['bar diameter mm'])
        left_ = 1.
        for a_, t_, L_ in ((e, sg, 48.), (bp, unit(leg), norm(leg))):
            best = max((p['solid'] ^ cyl(a_ + t_ * x, t_, dia / 2 * .98, 1., 32)).volume() / (np.pi * (dia / 2 * .98) ** 2) for x in np.linspace(min(14., L_ * .5), max(L_ * .85, min(14., L_ * .5)), 8))
            left_ = min(left_, best)
            if best < .5: errors.append('%s: arm to %s keeps %.0f %% of the bar where joints.csv puts it, BUILD.md says at least half' % (ident, rail, 100 * best))
        feet.append([ident, 'bent arm', rail, '%g' % dia, '', '', '', '', '', '', '', '', '', '', '%.1f' % bend_, '48.0', '%.1f' % norm(leg), 'leg 1 from the flange face to the bend point, leg 2 from there to the middle' + ('' if left_ > .97 else '; cut free of a part beside it, %.0f %% of the bar left: see the STEP' % (100 * left_))])
write('joint-feet.csv', ['joint', 'what', 'rail', 'thickest bar or arm bar diameter mm', 'stem diameter mm (measured)', 'tube diameter mm', 'angle stem to tube deg',
                         'stem length tube face to middle mm', 'foot diameter mm', 'foot thickness mm', 'weld fillet mm', 'canopy tube', 'mm along the tube from its first end', 'turn deg',
                         'bend angle deg', 'leg 1 mm', 'leg 2 mm', 'note'], feet)
m_ = ratio.most_common(1)[0][0]
if abs(m_ - 1.3) > .01: errors.append('joint stems: the solids are %.2f x the thickest bar (%d of %d joints), BUILD.md and joints.csv say 1.3; joint-feet.csv holds the measured %.2f x' % (m_, ratio[m_], sum(ratio.values()), m_))
n_under = Counter(p['kind'] for p in und); del und, nodes, screw; gc.collect()

# ---- drains -----------------------------------------------------------------------------------------
drains = load_parts('drains'); D = Dxf(); items = []


def same(a, b, flip):
    ca, cb = bounds(a).mean(0), bounds(b).mean(0); a = a.translate((-ca).tolist()); b = b.translate((-cb).tolist())
    if abs(a.volume() / b.volume() - 1) > .001: return False
    turns = [a.rotate([0, 0, z]) for z in (0, 90, 180, 270)]
    if flip: turns += [x.rotate([180, 0, 0]) for x in turns]          # a flat grate may be turned over
    return any((x ^ b).volume() > .998 * b.volume() for x in turns)


for kind in ('Channel', 'Grate'):
    types = []
    for p in (p for p in drains if p['kind'] == kind):
        t = next((t for t in types if same(t[0]['solid'], p['solid'], kind == 'Grate')), None)
        if t: t.append(p)
        else: types.append([p])
    for j, t in enumerate(types):
        p = t[0]; m = p['solid']; name = '%s-%d' % (kind, j + 1); ids = ' '.join(q['id'] for q in t)
        f = path('drains', name + '.step'); step(f, name, m); tested('drains/*.step', step_volume(f), m.volume())
        mass = m.volume() / 1e9 * DENSITY[p['material']]; levels = (('OUTSIDE', -135.), ('WALLS', -100.), ('REBATE', -10.)) if kind == 'Channel' else (('GRATE', -10.),)
        area_ = {}
        for layer, z in levels:
            g = shape(m.slice(z).to_polygons()).simplify(.005); area_[layer] = g
            D.place(g.bounds, '%s %s plan, %s  x%d: %s, %.0f kg each' % (name, p['material'], layer.lower(), len(t), ids, mass), gap=500.); n_ = 0
            for q in s.get_parts(g):
                for r in (q.exterior, *q.interiors): D.poly(layer, np.array(r.coords)[:-1]); n_ += 1
            a, b, c, d = g.bounds; D.text('DIM', (a, b - 70), 20, 'overall %.0f x %.0f' % (c - a, d - b)); items.append((n_, shape(m.slice(z).to_polygons()).area))
        if kind == 'Grate':
            z = bounds(m)[:, 2]; th = expect(name + ' thickness', z[1] - z[0], 20)
            D.text('DIM', (g.bounds[0], g.bounds[1] - 100), 20, 'thickness %.0f; slots 10 x 50 at pitch 20 x 60, 12 mm solid frame; lies flush, top at z 0' % th)
            continue
        g = area_['OUTSIDE']; v_ = np.array(max(s.get_parts(g), key=lambda q: q.area).exterior.coords); e = np.diff(v_, axis=0); i = int(norm(e, axis=1).argmax())
        t_ = unit(e[i]); n2 = np.array([-t_[1], t_[0]]); mid = (v_[i] + v_[i + 1]) / 2
        if not g.contains(s.Point(mid + n2 * 5)): n2 = -n2
        g = cut(m, np.r_[mid + n2 * 100, 0.], np.r_[n2, 0.], np.array([0., 0, 1])) & s.box(-110, -200, 110, 20)
        w = expect(name + ' trough width', g.bounds[2] - g.bounds[0], 200, .1); dp = expect(name + ' trough depth', g.bounds[3] - g.bounds[1], 150, .1)
        wall = expect(name + ' trough wall', np.ptp(runs(g, 0, -100.)[0]), 30, .1); floor = expect(name + ' trough floor', np.ptp(runs(g, 1, 0.)[0]), 30, .1)
        reb = expect(name + ' grate rebate width', runs(g, 0, -10.)[1][0] - runs(g, 0, -10.)[0][1], 160, .1)
        far = max(np.linalg.norm(v_ - bounds(q_).mean(0)[:2], axis=1).max() for q_ in [plates[int(p['foot'])]])
        if far < 1500: errors.append('%s reaches only %.0f mm from the foot' % (name, far))
        D.place(g.bounds, '%s cross-section of an arm' % name, gap=500.); n_ = 0
        for q in s.get_parts(g):
            for r in (q.exterior, *q.interiors): D.poly('SECTION', np.array(r.coords)[:-1]); n_ += 1
        for i_, txt in enumerate(('%.0f wide x %.0f deep; walls %.0f, floor %.0f' % (w, dp, wall, floor), 'rebate for the grate %.0f wide x 20 deep' % reb, 'top of the channel at z 0 (ground); reaches %.0f mm from the foot' % far)):
            D.text('DIM', (115, -10 - 14 * i_), 8, txt)
        items.append((n_, g.area))
D.save('drains.dxf'); rings = dxf_rings('drains.dxf'); i = 0
for n, a_ in items: tested('drains.dxf', even_odd(rings[i:i + n]).area, a_); i += n
drain_mass = {k: max(p['solid'].volume() / 1e9 * DENSITY[p['material']] for p in drains if p['kind'] == k) for k in ('Channel', 'Grate')}
del drains; gc.collect()

# ---- every kind has a paper -------------------------------------------------------------------------
text = lambda *f: ''.join(open(path(x), encoding='utf-8', errors='replace').read() for x in f if os.path.exists(path(x)))
words = lambda *f: set(re.split(r'[\s,;"]+', text(*f)))
made = [  # kind, id starts with, made or bought, files, where the ids must be found (None: counted or by file)
    ('Rim', '', 'made', 'sections.dxf bars.csv stock.csv panels.dxf blocks.dxf', None), ('Cleat', '', 'made', 'blocks.dxf', None), ('Pin', '', 'bought', 'fasteners.csv', None),
    ('Sheet', '', 'made (cut to shape)', 'panels.dxf tape.csv', ['panels.dxf']), ('Bar', '', 'made, needs an extrusion or welded strips', 'sections.dxf joint-bars.csv', ['joint-bars.csv']),
    ('Gasket', '', 'bought, cut from a roll', 'rubber.csv sections.dxf', ['rubber.csv']), ('Tape', '', 'bought, cut from a roll', 'rubber.csv sections.dxf', ['rubber.csv']), ('Lip', '', 'bought or moulded profile, cut', 'rubber.csv sections.dxf', ['rubber.csv']),
    ('Strip', '', 'made', 'strips.dxf', ['strips.dxf']), ('Slit', '', 'made', 'strips.dxf', ['strips.dxf']), ('Flashing', '', 'made', 'flashings.dxf', ['flashings.dxf']),
    ('Cover', 'Cover-', 'made', 'covers.dxf', ['covers.dxf']), ('Cover', 'Boot-', 'made on site', 'boots.csv', ['boots.csv']), ('Cover', 'Plug-', 'made (cut or moulded)', 'plugs/', 'plugs'),
    ('Bed', 'Bed-Cover', 'made: 1.5 mm EPDM cut to the outline of its cover', 'covers.dxf beds/', 'beds'), ('Bed', '', 'made', 'clamps.csv', 'clamps'),
    ('Pad', '', 'made', 'clamps.csv sections.dxf', 'clamps'), ('Cap', '', 'made', 'clamps.csv', 'clamps'), ('Back', '', 'made', 'clamps.csv', 'clamps'), ('Bolt', '', 'bought', 'clamps.csv fasteners.csv', 'clamps'),
    ('Channel', '', 'made (cast concrete)', 'drains.dxf drains/', ['drains.dxf']), ('Grate', '', 'made', 'drains.dxf drains/', ['drains.dxf']),
    ('Rail', '', 'made', 'rails.csv flanges.dxf', ['rails.csv']), ('Node', '', 'made', 'joints.csv joint-feet.csv joints/', ['joints.csv']), ('Shim', '', 'made', 'flanges.dxf', None),
    ('FlangeBolt', '', 'bought', 'fasteners.csv', None), ('Screw', '', 'made (T-nut) and bought (stud, nut)', 'tnut.dxf fasteners.csv', None),
    ('Clip', '', 'made', 'clips.csv clips.dxf step/', ['clips.csv']), ('Hanger', '', 'made', 'hangers.csv clips.dxf step/', ['hangers.csv']), ('Rubber', '', 'made', 'rubber-pad.dxf rubber-pads.csv', ['rubber-pads.csv'])]
left = list(PARTS); rows = []
for kind, start, how, files, look in made:
    mine = [r for r in left if r['kind'] == kind and r['id'].startswith(start)]; left = [r for r in left if r not in mine] if len(mine) < len(left) else []
    if not mine: continue
    note = ''
    for f in files.split():
        if f != 'clamps.csv' and not os.path.exists(path(f.rstrip('/'))): errors.append('%s: make/%s is missing' % (kind, f))
    if look == 'clamps': note = 'clamps.csv comes from another script' + ('' if os.path.exists(path('clamps.csv')) else '; NOT PRESENT YET')
    elif look in ('plugs', 'beds'):
        miss = [r['id'] for r in mine if not os.path.exists(path(look, r['id'] + '.step'))]
        if look == 'beds': miss += [r['id'] for r in mine if not {(c := re.sub(r'^Bed-(Cover-\d+).*', r'\1', r['id'])), c + 'a'} & words('covers.dxf')]
        if miss: errors.append('%s without STEP or outline: %s' % (look, miss[:5]))
    elif look:
        have = words(*look)
        if look[0].endswith('.dxf'): have |= {w[:-1] for w in have if re.search(r'\d[a-z]$', w)}
        miss = [r['id'] for r in mine if r['id'] not in have]
        if miss: errors.append('%s: %d of %d ids not in %s, e.g. %s' % (kind, len(miss), len(mine), look, miss[:3]))
    rows.append([kind, start, len(mine), how, files, note])
if left: errors.append('kinds without a paper: %s' % dict(Counter(r['kind'] for r in left)))
# ---- collars: they come from R06 and are part of the steel frame
shutil.copyfile(os.path.join(HERE, '..', 'BASEPLATE_DESIGN.md'), path('BASEPLATE_DESIGN.md')); os.makedirs(path('collars'), exist_ok=True); col = json.load(open(os.path.join(HERE, 'cad', 'place', 'Collars.json')))
for f in {q['file'] for q in col['rows']}: shutil.copyfile(os.path.join(HERE, 'cad', 'step', f + '.step'), path('collars', f + '.step'))
write('collars.csv', ['piece', 'type (collars/)', 'x mm', 'y mm', 'z mm', 'x axis of the type', 'y axis of the type', 'z axis of the type'], [[q['id'], q['file'], '%.1f' % (1000 * q['t'][0]), '%.1f' % (-1000 * q['t'][2]), '%.1f' % (1000 * q['t'][1]), *(' '.join('%.5f' % x for x in (q['R'][3 * a], -q['R'][3 * a + 2], q['R'][3 * a + 1])) for a in range(3))] for q in col['rows']])
print('collars %d pieces, %d types' % (len(col['rows']), len(col['files'])))
write('kinds.csv', ['kind in parts.csv', 'ids that start with', 'number', 'made or bought', 'files in make/', 'note'], rows)
# ---- unique.csv: beside the rough count by size, the exact number of types (the STEP files) for every kind that has them
file_of = {q['id']: q['file'] for n_ in ('Clamps', 'Clips and hangers', 'Rain skin') for q in json.load(open(os.path.join(HERE, 'cad', 'place', n_ + '.json')))['rows']}; exact = defaultdict(set)
for r in PARTS:
    if r['id'] in file_of: exact[r['kind'], r['material']].add(file_of[r['id']])
rough = [{k: v for k, v in r.items() if k != 'types by exact shape'} for r in read_csv(MAKE, 'unique.csv')]
write('unique.csv', [*rough[0], 'types by exact shape'], [[*r.values(), len(exact[r['kind'], r['material']]) or ''] for r in rough])

count = Counter(r['kind'] for r in PARTS); fast = {r['what']: int(r['number']) for r in read_csv(MAKE, 'fasteners.csv')}
for start, kind in (('spring pin', 'Pin'), ('M10 x 35', 'FlangeBolt'), ('M6 stud', 'Screw'), ('clamp bolt', 'Bolt')):
    n = sum(v for k, v in fast.items() if k.startswith(start))
    if n != count[kind]: errors.append('fasteners.csv: %d %s, parts.csv has %d' % (n, start, count[kind]))

# ---- README -----------------------------------------------------------------------------------------
weight = defaultdict(float)
for r in PARTS:
    if r['kind'] in ('Rim', 'Cleat', 'Pin', 'Sheet', 'Bar', 'Gasket'): weight[r['panels']] += float(r['mass in kg'])
heavy = max(weight, key=weight.get); heaviest = lambda k: max(float(r['mass in kg']) for r in PARTS if r['kind'] == k)
span = {k: (lambda v: norm(v[:, None] - v[None], axis=2).max())(np.array(outline[k])) for k in ks}; long_ = max(span, key=span.get)
zmax = max(float(world(k, np.array(outline[k]))[:, 2].max()) for k in ks); zmin_top = max(float(world(k, np.array(outline[k]))[:, 2].min()) for k in ks)
mount = read_csv(MAKE, 'mount.csv'); above = sum(r['comes from'] == 'above' and not r['part'].startswith('Rail') for r in mount); below = sum(r['comes from'] == 'below' and not r['part'].startswith('Rail') for r in mount)
CONVENTION = 'A turn is clockwise when you look from the first end to the last end; 0 is up, and round an upright tube 0 is the x axis of the roof.'
if CONVENTION not in open(os.path.join(HERE, 'supports.py'), encoding='utf-8').read(): errors.append('the turn convention in supports.py has changed')
folds = 'In the fold drawings (strips.dxf, flashings.dxf, covers.dxf) you look at the outside of the roof. FOLD_UP folds towards you, FOLD_DOWN folds away from you. The number is the fold angle in degrees (0 is flat).'
if stale: folds += '\n\n**STOP, do not fold yet.** The fold layers in these drawings differ from the 3D parts in %d parts. Run `fabricate.py`, then `papers.py`: this warning goes away.' % len(stale)
if wrong: folds += '\n\n**STOP, do not fold yet.** A check against the 3D parts shows that %d of %d folds are on the wrong layer (FOLD_UP really goes away from you, FOLD_DOWN towards you). `fabricate.py` must be corrected and the drawings written again. Then run `papers.py` again: this warning goes away.' % (sum(wrong.values()), total)
stem_warn = '' if abs(m_ - 1.3) <= .01 else '\n\n**Open point:** the 3D joints have a stem of %.1f x the thickest bar. `joints.csv` says 1.3 x. Use `joint-feet.csv` and the STEP files only after the engineer has chosen.' % m_
README = '''# make: the work papers of Roof A R08

The strength check of this roof is a concept check. **An engineer must repeat it before anyone builds this.**

## Axes and units

All sizes are in mm. Axes of the roof: x across, y along, z up, 0 at the middle of the roof on the ground.

- `drains/` and `plugs/` STEP files: roof axes, each part at its place.
- `collars/` STEP files: own axes; `collars.csv` gives, in roof axes, where their zero and their x, y and z axes go.
- The canopy tubes themselves: `tubes.csv` for the ends, `bends.csv` for the bends, the SolidWorks part `cad/asm/Frame.SLDPRT` for the cuts and copes, and `BASEPLATE_DESIGN.md` (a copy is here) for the feet.
- `joints/` STEP files: at their place, but in SolidWorks axes (y up): file x = roof x, file y = roof z, file z = minus roof y.
- `step/` (clips and hangers): own axes. z is the axis of the tube, zero lies on that axis.

## Files

| File | What it is for |
|---|---|
| sections.dxf | Cross-sections: rim bar (for the die), joint bar, gasket, lip, tape, clamp pads |
| bars.csv, stock.csv | Saw list of the rim bars, and how to cut them from 6 m lengths. Bar numbers R1, R2 ... and their start and end are also marked in `panels.dxf` |
| panels.dxf | Per panel: rim, pockets, slots, drain holes, sheets and cell direction |
| blocks.dxf | Corner blocks and joint blocks |
| joint-bars.csv | Bars between two sheets |
| tape.csv | Tape on the open cell ends of each sheet |
| rubber.csv | Gasket, tape and lip: what to cut from the roll |
| strips.dxf | Flat patterns of strips and slit covers |
| flashings.dxf | Flat patterns of the flashings (rubber beside the tubes) |
| covers.dxf | Flat patterns of the junction covers |
| beds/ | STEP of the 1.5 mm rubber under each junction cover; cut it to the outline of that cover in covers.dxf |
| boots.csv | Rubber boots round the tubes, moulded on site |
| plugs/ | STEP of each soft plug |
| clamps.csv, clamps.dxf | The seam clamps: place, pieces, bolt; the profile of every piece |
| collars.csv, collars/ | The collars round the canopy tubes: place of every piece, and a STEP of every type |
| tubes.csv, bends.csv | Canopy tubes: number, size, first and last end; radius, length and place of every arc |
| rails.csv | Rails under the roof: tube, length, ends, first and last end |
| flanges.dxf | Flanges and shims of the bolted rails |
| joints.csv | Joints: middle, stem, arms |
| joint-feet.csv | Stem diameter, angle, foot and weld; bent arms |
| joints/ | STEP of each joint |
| clips.csv, hangers.csv | Where each clip and hanger sits and how it is turned |
| clips.dxf, step/ | Flat plates and STEP of clips and hangers |
| rubber-pad.dxf, rubber-pads.csv | The 2 mm rubber between a clip or hanger and the rim |
| tnut.dxf | The T-nut |
| fasteners.csv | Bolts, nuts, studs, pins, spacers: number and torque |
| mount.csv | Panels step by step: from which side, which way, where the studs wait |
| drains.dxf, drains/ | Channels and grates |
| kinds.csv | For each kind of part: which file makes or buys it |
| unique.csv | How many different parts there are: about, by size and volume, and exact, by shape (a mirror twin counts as another type) |

## Turns

@CONVENTION@

Zero points and signs:

- `bars.csv`: every length and place counts from the start of the bar, along its outer edge (the edge of the panel). A saw angle is the angle between the outer edge and the cut: 90 is square, less than 90 makes the inner edge shorter.
- `joint-bars.csv`: the first number is the uphill end, the second the downhill end. 0 is square. Plus means longer on the left side, seen from outside the roof with downhill ahead.
- `joints.csv`: lengths run between middle points. Arms with "from the side" in their note have a curved cut where they meet the cap: take that cut from the STEP file.
- `tubes.csv`, `bends.csv`: places on the middle line of a canopy tube, from its first end. Each tube is made of 2 or 3 arcs in one plane. The feet of the arches are not in these lengths, see `BASEPLATE_DESIGN.md`.
- `rails.csv`, `clips.csv`: from the first end of the rail. `hangers.csv`: along the middle line of the canopy tube from its first end.
- `clamps.csv`: along the bar from its start, as in `bars.csv`.

A tube counts as upright when it is nearly vertical: the z part of its direction is more than 0.97 (within about 14 degrees of vertical).

The first end and the last end of a canopy tube are in `tubes.csv`. Those of a rail are in `rails.csv`.

## Folding

@FOLDS@

The inner bend radius is equal to the sheet thickness (2 mm sheet: radius 2). **The drawings have no bend allowance:** `fabricate.py` measures each face on the middle of the sheet up to a sharp corner. With radius 2 a part comes out a little long: 0.1 mm per fold at 45 degrees, 1.3 mm at 90 degrees, more at sharper folds (largest fold here: @BEND@ degrees). The workshop must apply its own bend deduction.

## Work platform and lifting

- Panels hang up to @ZMAX@ m above the ground. The frame goes to 6.5 m.
- Heaviest panel: @HEAVY@ kg (@HK@, without its rubber and clips). Longest panel: @SPAN@ m (@SK@). Two people, or a vacuum lifter.
- @ABOVE@ panels come from above and @BELOW@ from below. From above needs a boom lift (cherry picker) or a small crane that reaches over the roof. From below a scissor lift with about 7 m working height is enough.
- Heaviest other parts: rail @RAIL@ kg, joint @NODE@ kg, grate @GRATE@ kg, concrete channel @CHANNEL@ kg. The drains need two or three people or a lifting machine.
- No panel work in strong wind. Protect the area under the roof. Use fall protection.

## Done by hand on site

- Set the drain channels in the ground, top level with the ground.
- Weld the joints and hangers to the tubes. Bolted rail: bolt its two joints to it with the shims, hold it on the frame, weld the joints, take the rail out and number it.
- No welding and no paint work under the skin once panels are in. Touch up the paint after welding. Never zinc bath the tubes.
- Fit studs and spacers into the rim grooves, push the studs into their notches and tighten.
- Choose the shims at each bolted rail end.
- Mould the boots from uncured EPDM (`boots.csv`).
- Cut gasket, tape and lip to length. Trim flanges marked TRIM_AFTER_FOLDING.

## Workshop, before the site

Saw and mill the rims; weld them in two halves; tape the cell ends of the sheets (`tape.csv`); slide the halves round the sheets; close them with the joint blocks and spring pins; push in the gasket. Put T-nuts in the grooves (where the only opening is a joint pocket: before that joint is closed). Drill nothing in a sheet.

## Mounting order

1. Steel frame and collars.
2. Joints (@JOINTS@), welded to the tubes. Bolted rails are used here as a jig and then taken out.
3. Hangers and welded rails (@WELDED@ rails) with their clips. Stick the rubber pads on the wings of the clips and hangers. Weld and finish the paint.
4. Studs with plastic spacers in the rim grooves, at the waiting place in `mount.csv`, nut finger tight. On the ground.
5. Panels in the order of `mount.csv`. Before each panel, look in `clamps.csv` for back plates that must be laid in first. Each slides 24 mm into its collars (C029 and C031: 28 mm).
6. Bolted rails (@LATE@) from below. First tape the back plates of that seam in place (`clamps.csv`). Then lift the rail, with clips, shims and 4 M10 bolts per end.
7. Push each stud into its notch, take the spacer off, tighten the nut (6 Nm). Studs marked "through the slot" in `mount.csv` go in now.
8. Rubber on the skin: the soft plugs in the gaps beside the tubes, tape along the seams and tube edges, and the top clamp pads (they lie under the strip).
9. Strips and slit covers. Bolt holes have room to slide.
10. Flashings, then the lip along the edges of strips and flashings, and the boots.
11. Junction covers on their beds.
12. Clamps. The back plate has its press nut and its pads glued on. Most plates come in from the side, between rim and rail; @EARLY@ must be there earlier: the column 'back plate' of `clamps.csv` says when and where. Hold those with strong cloth tape, and take it off when the bolt has gripped. One person below holds the plate against the rims with a flat hook. One person above puts on bed, cap and bolt and turns the bolt until the cap just rests on its bed from end to end (the gap to the strip is then 1.5 mm, the thickness of the bed). Then turn the bolt further: M8 a quarter turn, M6 a third, M5 three eighths, M3 five eighths. That is 0.3 mm and presses with 0.5 to 2 kN, by the hardness of the rubber (60 Shore A) and the width of the seam. Not more: a tighter bolt bends the 4 mm cap in a storm. Do not use a torque wrench, the locking patch hides the low torque. Try this on a test piece first. Check the bolts after one month: rubber sets, so turn each one back until the cap is loose and set it again.

   The profiles in `clamps.dxf` are not all symmetric. The columns '+x of ...' in `clamps.csv` say which panel the +x side of the profile looks to. The last four columns say where each pad sits, mostly 1 mm in: a top pad from the edge of the rim, a bottom pad from the end of the back plate.
13. Drain grates.

Check every step with the 3D model (`Roof-A-R08.blend`, installation scene).@STEM@
'''
for key, val in dict(EARLY=sum(not r['back plate'].startswith('from the side') for r in csv.DictReader(open(path('clamps.csv'), encoding='utf-8'))), CONVENTION=CONVENTION, FOLDS=folds, BEND='%.0f' % max(bends), ZMAX='%.1f' % (zmax / 1000), HEAVY='%.0f' % weight[heavy], HK=heavy, SPAN='%.1f' % (span[long_] / 1000), SK=long_,
                     ABOVE=above, BELOW=below, RAIL='%.0f' % heaviest('Rail'), NODE='%.0f' % heaviest('Node'), GRATE='%.0f' % drain_mass['Grate'], CHANNEL='%.0f' % drain_mass['Channel'],
                     JOINTS=count['Node'], WELDED=count['Rail'] - len(late), LATE=len(late), STEM=stem_warn).items():
    README = README.replace('@%s@' % key, str(val))
open(path('README.md'), 'w', encoding='utf-8').write(README)

# ---- result -----------------------------------------------------------------------------------------
for name, (n, worst) in report.items(): print('%-20s %4d checked, worst %.3f %%' % (name, n, 100 * worst))
print('rubber.csv %d rows, m: %s' % (len(rows_ := read_csv(MAKE, 'rubber.csv')), {k: round(v) for k, v in totals.items()}))
print('joint-feet.csv %d rows (%d stems, %d bent arms), stem/bar %s, trimmed %d, angles %.1f to %.1f' % (len(feet), len(angles), len(feet) - len(angles), dict(ratio), len(trimmed), min(angles), max(angles)))
print('rubber pads: %d shapes %s; heaviest panel %s %.1f kg; top of panels %.0f mm; largest fold %.1f deg' % (len(shapes), [len(q[2]) for q in shapes], heavy, weight[heavy], zmax, max(bends)))
print('kinds.csv %d rows' % len(rows))
if errors:
    print('\nDIFFERENCES (%d):' % len(errors)); [print(' -', e) for e in errors[:40]]; sys.exit(1)
print('all agree')
