"""R08 rain covers -> group `covers`: Strip, Tape, Flashing, Slit, Cover, Bed, Lip.

    python covers.py          whole roof
    python covers.py --bay    panels of the first bay only

Every panel gets a flat cover layer in its own plane, 14 to 16 outward: the facet triangle (its edges are the
seam and tube lines) minus the panel outline shrunk by 36. At a shared edge the layer is cut by the plane halfway
between the two panels, so two neighbours meet exactly along the fold. Beside a tube the layer runs on in the
panel plane until it goes into the tube, which is then subtracted. Junction covers are the same at 17.5 to 19.5,
on a rubber bed at 16 to 17.5. The lip is a rubber wedge along the inner edge of that layer (8 to 16).
"""
from ctx import *
from scipy.spatial import cKDTree

BAY = {'C008', 'C015', 'C016', 'F010', 'F029', 'F030'}
bay = '--bay' in sys.argv
here = lambda *a: os.path.join(HERE, *a)

outline = dict(polys)
if os.path.exists(here('out', 'outlines.json')):
    outline = {k: s.Polygon(v) for k, v in json.load(open(here('out', 'outlines.json'))).items()}
normal = {k: up[k] * R[k][2] for k in ks}


def poly_cs(g):
    """shapely -> CrossSection (holes included)."""
    rings = []
    for p in s.get_parts(g):
        if p.geom_type != 'Polygon' or p.area < 1e-3: continue
        p = s.orient_polygons(p)
        rings += [np.array(p.exterior.coords)[:-1]] + [np.array(r.coords)[:-1] for r in p.interiors]
    return CS(rings)


def frame(k):
    x, y, z = R[k]
    if up[k] < 0: x, y, z = y, x, -z
    return np.array([x, y, z]), N[k][0]


def layer(k, g, z0, z1):
    """Plate over the 2D region g (panel coords of to_local) between heights z0 and z1, in world coords."""
    A, o = frame(k)
    return poly_cs(g).extrude(z1 - z0).translate([0, 0, z0]).transform(np.c_[A.T, o])


def to2(k, p):
    A, o = frame(k)
    return (np.asarray(p) - o) @ A[:2].T


# ---- edges: who is on the other side, and where is the tube ----------------------------------------
def dense(l):
    out = []
    for a, b in zip(l[:-1], l[1:]):
        n = max(1, int(norm(b - a) / 3)); out += [a + (b - a) * i / n for i in range(n)]
    return np.array(out + [l[-1]])


P3 = np.vstack([dense(l) for l in lines])
Rr = np.concatenate([[r + .35] * len(dense(l)) for l, r in zip(lines, rads)])
TREE = cKDTree(P3)


def tube_hit(p, t, o, n):
    """How far outward (along o, in the panel plane) from p the cover layer first meets a tube, else None."""
    best = None
    ix = np.array(TREE.query_ball_point(p, 450), int)
    if not len(ix): return
    V = P3[ix] - p; keep = np.abs(V @ t) < 6; V, r = V[keep], Rr[ix][keep]
    h = np.clip(V @ n, 14, 16) - V @ n
    ok = np.abs(h) < r - 1
    w = V[ok] @ o - np.sqrt(r[ok] ** 2 - h[ok] ** 2)
    w = w[(w > -350) & (w < 300)]
    return w.min() if len(w) else None


EDGES = {}            # (k, j) -> dict(P, Q, t, inward, partner, e0, hit samples)
for k in ks:
    for j, (a, b) in enumerate(combinations(range(3), 2)):
        P, Q, C = N[k][a], N[k][b], N[k][3 - a - b]
        t = unit(Q - P); inward = unit((C - P) - t * (t @ (C - P)))
        EDGES[k, j] = dict(a=a, b=b, P=P, Q=Q, t=t, inward=inward, partner=None, slit=False,
                           length=norm(Q - P))
for (k, j), e in EDGES.items():
    for (l, i), f in EDGES.items():
        if l != k and (max(norm(e['P'] - f['P']), norm(e['Q'] - f['Q'])) < 160 or max(norm(e['P'] - f['Q']), norm(e['Q'] - f['P'])) < 160):
            e['partner'] = (l, i); e['e0'] = (e['P'] + e['Q'] + f['P'] + f['Q']) / 4
for (k, j), e in EDGES.items():
    ss = np.linspace(0, e['length'], max(2, int(e['length'] / 40) + 1))
    e['s'] = ss
    e['w'] = [tube_hit(e['P'] + e['t'] * x, e['t'], -e['inward'], normal[k]) for x in ss]
# The crown light slit: two edges on y = +150 and y = -150 that mirror each other and have no tube along the middle.
for (k, j), e in EDGES.items():
    if e['partner'] or abs(abs(e['P'][1]) - 150) > 1 or abs(e['P'][1] - e['Q'][1]) > 1: continue
    if e['w'][len(e['w']) // 2] is not None: continue       # a tube fills the slit here: flashing
    m = np.array([1, -1, 1.])
    for (l, i), f in EDGES.items():
        if l != k and (max(norm(e['P'] * m - f['P']), norm(e['Q'] * m - f['Q'])) < 10 or max(norm(e['P'] * m - f['Q']), norm(e['Q'] * m - f['P'])) < 10):
            e.update(partner=(l, i), slit=True, e0=(e['P'] + e['Q'] + f['P'] + f['Q']) / 4)


def kind_of(k, j):
    """'strip', 'slit', 'flash' or None (open perimeter)."""
    e = EDGES[k, j]
    if e['slit']: return 'slit'
    if e['partner']:
        l = e['partner'][0]
        key = tuple(sorted((k, l)))
        if key in closed or key[::-1] in closed: return 'flash'
        return 'strip'
    return 'flash' if any(w is not None for w in e['w']) else None


def planes(k, ridges=False):
    """Halfway planes (normal, offset) of the shared edges of panel k; the kept side is normal.p >= offset."""
    out = []
    for j in range(3):
        e = EDGES[k, j]
        if not e['partner']: continue
        if ridges and normal[k] @ EDGES[e['partner']]['inward'] > 0: continue      # inward fold: skipped on request
        l = e['partner'][0]; f = EDGES[e['partner']]
        p0, a, b = e['e0'], e['inward'], f['inward']
        t = np.cross(normal[k], normal[l])
        if norm(t) > .1:                    # go through the line where the two mid-planes really cross
            t = unit(t)
            A = np.array([normal[k], normal[l], t]); p0 = np.linalg.solve(A, [normal[k] @ N[k][0], normal[l] @ N[l][0], t @ p0])
            a = unit(a - t * (t @ a)); b = unit(b - t * (t @ b))
        m = unit(a - b)
        out.append((m, m @ p0 - .01))       # 0.01 overlap, so that two halves unite into one body
    return out


# ---- 2D regions of one panel ------------------------------------------------------------------------
def quad(k, e, s0, s1, w0, w1, deep=0.):
    """Region along edge e from s0 to s1, from `deep` inward of the edge to w0..w1 outward."""
    P = e['P']; t = e['t']; o = -e['inward']
    return s.Polygon(to2(k, [P + t * s0 - o * deep, P + t * s1 - o * deep, P + t * s1 + o * w1, P + t * s0 + o * w0])).buffer(0)


def intervals(k, j):
    """(s0, s1, w0, w1) pieces where the tube is reached from edge j; the ends are stretched past the corners."""
    e = EDGES[k, j]; ss, ws = e['s'], e['w']
    for i in range(len(ss) - 1):
        a, b = ws[i], ws[i + 1]
        if a is None and b is None: continue
        a = b if a is None else a; b = ws[i + 1] if ws[i + 1] is not None else a
        # 40 extra where the tube leaves the panel plane, so that no sliver stays open between it and the panel
        yield ss[i] - (60 if i == 0 else 40 if ws[i] is None else 0), ss[i + 1] + (60 if i == len(ss) - 2 else 40 if ws[i + 1] is None else 0), a + 14, b + 14


def domain(k):
    """The facet triangle, run on past each edge: to the halfway plane, or into the tube."""
    parts = [s.Polygon(to2(k, N[k]))]
    for j in range(3):
        e = EDGES[k, j]
        if e['partner']:
            f = EDGES[e['partner']]
            offset = min(max(norm(e['P'] - f['P']), norm(e['Q'] - f['Q'])), max(norm(e['P'] - f['Q']), norm(e['Q'] - f['P'])))
            w = 200 if offset > 10 else 80        # slit edges and crown edges beside the slit lie further apart
            parts.append(quad(k, e, -30, e['length'] + 30, w, w, 1))
        else:
            parts += [quad(k, e, s0, s1, max(a, 0), max(b, 0), 1) for s0, s1, a, b in intervals(k, j)]
    return s.union_all([p for p in parts if p.area > 1e-3])


def sector(k, j):
    """The part of the plane that belongs to edge j: between the two corner bisectors."""
    q = to2(k, N[k]); e = EDGES[k, j]
    side = np.array([norm(q[1] - q[2]), norm(q[0] - q[2]), norm(q[0] - q[1])])
    I = side @ q / side.sum()
    return s.Polygon([I, I + 20 * (q[e['a']] - I), I + 20 * (q[e['b']] - I)])


def edge_region(k, j):
    # past the edge itself the region runs a little beyond both corners; what a neighbour already covers is cut away
    e = EDGES[k, j]
    g = sector(k, j) | quad(k, e, -40, e['length'] + 40, 90, 90)
    if kind_of(k, j) == 'flash' and not e['partner']:
        g = g & s.union_all([quad(k, e, s0, s1, a, b, 900) for s0, s1, a, b in intervals(k, j)])
    return g


def half(k, region, z0=14., z1=16.):
    m = layer(k, region, z0, z1)
    for n, off in planes(k): m = m.trim_by_plane(n.tolist(), float(off))
    return m


inner = {k: s.Polygon(flat(k, outline[k].exterior.coords)) for k in ks}
dom = {k: domain(k) for k in ks}
band = {k: dom[k] - inner[k].buffer(-36, join_style=2) for k in ks}


# ---- things that the covers must keep clear of ------------------------------------------------------
obst, holes = [], []
rim = {}
if os.path.exists(here('out', 'rims.z')):
    for p in load_parts('rims'):
        if p['kind'] in ('Cleat', 'Pin'): continue                   # inside the rim
        if p['kind'] == 'Rim':                                       # the rim counts as solid: nothing may creep into its chamber or its pockets
            k = p['panels'][0]; A, o = frame(k); ring = s.Polygon(flat(k, outline[k].exterior.coords)); rim[k] = p['solid'] + poly_cs(ring.difference(ring.buffer(-20, join_style=2))).extrude(25).translate([0, 0, -12.5]).transform(np.c_[A.T, o]); obst.append(rim[k])
        else: obst.append(p['solid'])
else:
    obst += [panels[k] for k in ks]; rim = dict(panels)
clamp_beds = []
if os.path.exists(here('out', 'clamps.z')):
    clamps = load_parts('clamps')
    obst += [p['solid'] for p in clamps if p['kind'] != 'Bed']          # the beds lie on the strips: they do not cut them
    clamp_beds = [p['solid'] for p in clamps if p['kind'] == 'Bed']
    bolts = [p['solid'] for p in clamps if p['kind'] == 'Bolt']
else:                                                       # R06 clamps with the top plate 2 mm higher
    bolts = []
    for key, ps in loadm_r06('seams').items():
        k, l = key.split('-')[:2]
        lift = unit(normal[k] + normal[l]) * 2
        for tag, m in ps:
            if tag[0] == 'M': bolts.append(m)
            else: obst.append(m.translate(lift.tolist()) if tag == 'Cap' else m)
for b in bolts:                                             # 2 mm room all round each bolt for sliding
    v = vv(b); c = v.mean(0); w = np.linalg.svd(v - c, full_matrices=False)[2]; a = w[0]
    h = (v - c) @ a; L = np.ptp(h)
    A = np.array([w[1], w[2], a]); q = b.transform(np.c_[A, -A @ c])
    zz = bounds(q)[:, 2]; r = np.sqrt(q.slice(float(zz.mean())).area() / np.pi)
    holes.append(cyl(c + a * (h.max() + h.min()) / 2, a, r + 2, L, 24))


def chunks(m, size=800.):
    """A long tube mesh in blocks, so that every cut only meets the piece of tube beside it."""
    lo, hi = bounds(m)
    for axis in range(3):
        if hi[axis] - lo[axis] > size:
            n = np.eye(3)[axis]; mid = (lo[axis] + hi[axis]) / 2
            return [c for half_ in m.split_by_plane(n.tolist(), float(mid)) if not half_.is_empty() for c in chunks(half_, size)]
    return [m]


obst += [m for ps in collars.values() for t, m in ps] + [c for b in beams for c in chunks(b)] + holes
OB = np.array([bounds(m) for m in obst])


class Placed:
    """Parts already made; later parts are cut around them."""
    def __init__(self): self.m, self.b = [], np.zeros((0, 2, 3))
    def add(self, m): self.m.append(m); self.b = np.concatenate([self.b, bounds(m)[None]])
    def near(self, m): return [self.m[i] for i in candidates(bounds(m), self.b, 0)] if self.m else []


def cut(m, placed, least=150):
    if m.is_empty(): return []
    tools = [obst[i] for i in candidates(bounds(m), OB, 0)] + placed.near(m)
    for t in tools:                 # one at a time, evaluated at once: one big union of tools eats gigabytes
        m = m - t; m.num_tri()
    return [c for c in m.decompose() if c.volume() > least]


placed, taped, out = Placed(), Placed(), []
count = Counter()


def emit(ident, kind, panels_, material, m, store):
    count[ident] += 1
    if count[ident] > 1: ident += '-%d' % count[ident]
    out.append(dict(id=ident, kind=kind, panels=list(panels_), material=material, solid=m))
    store.add(m)


def rests_on(m, ks_):
    return [k for k in ks_ if m.min_gap(rim[k], 3) < 1.6]


wanted = BAY if bay else set(ks)
edges = [(k, j) for k in ks for j in range(3) if k in wanted and kind_of(k, j)]
seams = {}                                  # one entry per shared strip or slit, one per panel edge for flashing
for k, j in edges:
    kind = kind_of(k, j); e = EDGES[k, j]
    if kind == 'flash': seams[(kind, k, j)] = [(k, j)]
    else:
        pair = sorted([(k, j), e['partner']])
        seams[(kind,) + tuple(x for x, _ in pair)] = pair

# tape: 10 wide, 24 to 34 in from the panel edge, under every strip, slit cover and flashing
ring = {k: inner[k].buffer(-24, join_style=2) - inner[k].buffer(-34, join_style=2) for k in ks}
for k, j in edges:
    if k not in wanted: continue
    for c in cut(half(k, ring[k] & edge_region(k, j) & sector(k, j), 12.5, 14.), taped):
        emit('Tape-%s-%d' % (k, j), 'Tape', [k], 'EPDM', c, taped)

obst += taped.m                                   # a strip half from the other panel may dip into the tape at a fold
OB = np.array([bounds(m) for m in obst])
for key in sorted(seams, key=lambda q: ('strip', 'slit', 'flash').index(q[0])):
    kind, sides = key[0], seams[key]
    who = [k for k, j in sides]
    m = union([half(k, band[k] & edge_region(k, j)) for k, j in sides])
    fold = np.degrees(np.arccos(np.clip(normal[who[0]] @ normal[who[-1]], -1, 1)))
    for c in cut(m, placed):
        on = rests_on(c, who)
        if not on: continue                  # a scrap beyond a tube, resting on nothing
        if not any(c.min_gap(t, 1) < .02 for t in taped.near(c)):    # a corner piece beside the tape ring
            k = who[0]; A, o = frame(k)
            under = s.union_all([s.Polygon(q) for q in c.transform(np.c_[A, -A @ o]).project().to_polygons()])
            for t in cut(layer(k, under, 12.5, 14.), taped):
                emit('Tape-%s-%d' % sides[0], 'Tape', [k], 'EPDM', t, taped); placed.add(t)
        if kind == 'strip':
            emit('Strip-%s-%s' % tuple(who), 'Strip', on, 'aluminium' if fold > 45 else 'polycarbonate 2', c, placed)
        elif kind == 'slit':
            emit('Slit-%s-%s' % tuple(who), 'Slit', on, 'polycarbonate 2', c, placed)
        else:
            emit('Flashing-%s-%d' % sides[0], 'Flashing', on, 'EPDM', c, placed)

# junction covers: at every corner where three or more panels meet, 17.5 to 19.5 on a bed, radius 70 (more round a tube)
for m in clamp_beds: placed.add(m)                  # covers, their beds and the boots are cut around them
corners, bedding = [], []
for k in ks:
    for p in N[k]:
        for c in corners:
            if norm(c[0] - p) < 10: c[1].add(k); break
        else: corners.append([p, {k}])
for n, (p, who) in enumerate(sorted(corners, key=lambda c: tuple(c[0].round()))):
    who = sorted(who)
    if len(who) < 3 or not set(who) <= wanted: continue
    pieces, soft = [], []
    d, i_ = TREE.query(p)                 # a tube through the corner: reach just as far beyond it
    radius = 60 + Rr[i_] if d < Rr[i_] else 70
    for k in who:
        i = int(np.argmin(norm(N[k] - p, axis=1)))
        disk = s.Point(to2(k, N[k][i])).buffer(radius, 16)
        pieces.append(half(k, disk, 17.5, 19.5)); soft.append(half(k, disk, 15.6, 17.5))      # low: the strips cut it to shape
    covers_ = []
    for c in cut(union(pieces), placed):
        on = [k for k in who if c.min_gap(rim[k], 8) < 5.1]
        if not on: continue
        emit('Cover-%03d' % n, 'Cover', on, 'aluminium', c, placed)
        covers_.append((out[-1]['id'], on, c))
    bedding.append((union(soft), covers_))
    if radius == 70: continue
    # Beside a tube the collar notches the panel outlines, and on an inward fold each layer stops short of the
    # corner line. A soft boot in the strip layer, each panel's flat run on to its own edges, closes those slivers.
    pieces = []
    for k in who:
        i = int(np.argmin(norm(N[k] - p, axis=1)))
        m = layer(k, s.Point(to2(k, N[k][i])).buffer(radius, 16) & band[k], 14., 16.)      # not past the lip
        for nn, off in planes(k, ridges=True): m = m.trim_by_plane(nn.tolist(), float(off))   # no upstand on a ridge: it dams
        pieces.append(m)
    for c in cut(union(pieces), placed):
        on = [k for k in who if c.min_gap(rim[k], 8) < 3.6]
        foot = any(norm(q[:2] - p[:2]) < 10 and q[2] > p[2] + 100 for k in who for q in N[k])      # an upright edge starts here
        if foot and bounds(c)[0][2] < p[2]: continue     # at the foot of a step such a piece lies across the roof and holds water
        if on and c.volume() > 2500: emit('Boot-%03d' % n, 'Cover', on, 'EPDM', c, placed)

# the beds last, so that they are cut to every strip, boot and cover
for soft, covers_ in bedding:
    for b in cut(soft, placed):
        for ident, on, c in covers_:
            if b.min_gap(c, 1) < .02:
                emit('Bed-' + ident, 'Bed', on, 'EPDM', b, placed)
                break

# tape under every butt joint between two pieces in the strip layer, on each panel they lie on
def footprint(k, m, z=15.):
    r = [np.asarray(c) for c in to_local(k, m).slice(z).to_polygons() if len(c) > 2]
    ccw = [s.is_ccw(s.LinearRing(c)) for c in r]
    g = s.union_all([s.Polygon()] + [s.Polygon(c) for c, o in zip(r, ccw) if o])
    return g.difference(s.union_all([s.Polygon()] + [s.Polygon(c) for c, o in zip(r, ccw) if not o]))


skin = defaultdict(list)
for p in out:
    if p['kind'] in ('Strip', 'Flashing', 'Slit') or p['id'].startswith('Boot'):
        for k in p['panels']: skin[k].append(footprint(k, p['solid']))
for k in sorted(wanted):
    lines_ = [a.buffer(.3).boundary & b.buffer(.3) for a, b in combinations(skin[k], 2)
              if not a.is_empty and not b.is_empty and a.distance(b) < .3]
    if not lines_: continue
    tri = s.Polygon(to2(k, N[k]))
    g = s.union_all(lines_).buffer(5) & tri & s.union_all(skin[k]).buffer(.5) - inner[k].buffer(-36, join_style=2)
    for i, c in enumerate(cut(layer(k, g, 12.5, 14.), placed, 5)):        # also the short bit between ring tape and lip
        emit('Tape-%s-butt%d' % (k, i + 1), 'Tape', [k], 'EPDM', c, placed)


# ---- the lip -----------------------------------------------------------------------------------------
RIM = 47.        # the rim lip ends here, the sheet starts
def reach(z): return min(RIM + 22, 36 + (16 - z) * (RIM - 14) / 7.5)       # how far from the edge the wedge gets at height z


def wedge(g):
    """All points no further than reach(z) from the outline of g, on its inner side, 8 < z < 16, mitred."""
    hulls = []
    for p in s.get_parts(g):
        for ring in [s.orient_polygons(p).exterior]:
            v = np.array(ring.coords)[:-1]
            v = v[norm(v - np.roll(v, 1, 0), axis=1) > .05]
            t = np.roll(v, -1, 0) - v; L = norm(t, axis=1); t = t / L[:, None]
            prev = np.roll(t, 1, 0)
            turn = np.arctan2(prev[:, 0] * t[:, 1] - prev[:, 1] * t[:, 0], (prev * t).sum(1))
            ext = np.where(turn < 0, np.minimum(np.tan(-turn / 2), 2.), 0.)      # square off inward corners
            for i in range(len(v)):
                nn = np.array([-t[i, 1], t[i, 0]]); e0, e1 = ext[i], ext[(i + 1) % len(v)]
                pts = [[*(v[i] + t[i] * along + nn * d), z] for z in (8., 8.5, 16.)
                       for along, d in ((-e0 * reach(z), -1), (L[i] + e1 * reach(z), -1), (L[i] + e1 * reach(z), reach(z)), (-e0 * reach(z), reach(z)))]
                hulls.append(M.hull_points(np.array(pts)))
    return union(hulls)


def lip(k):
    """Wedge ring of panel k beside its covered edges, in world coords."""
    g = inner[k]                                    # open edges are pushed outward, so no lip runs along them
    for j in range(3):
        if not kind_of(k, j):
            e = EDGES[k, j]; g = g | quad(k, e, -20, e['length'] + 20, 150, 150, 40)
    g = max(s.get_parts(g), key=lambda q: q.area)
    core = lambda d: poly_cs(g.buffer(-d, join_style=2) & inner[k])
    # on the rim top (12.5) from 36 to RIM, down onto the sheet (8) from there inward
    body = core(36).extrude(3.5).translate([0, 0, 12.5]) + core(RIM).extrude(4.5).translate([0, 0, 8])
    A, o = frame(k)
    return (body ^ wedge(g)).transform(np.c_[A.T, o])


for k in sorted(wanted):
    if not any(kind_of(k, j) for j in range(3)): continue
    pieces = cut(lip(k), placed)
    for i, c in enumerate(pieces):
        emit('Lip-%s-%d' % (k, i + 1), 'Lip', [k], 'EPDM', c, placed)
    # a strip end that the lip does not reach: a dab of the same rubber, only more than 30 mm in from the panel edge
    have = s.union_all([s.Polygon()] + [footprint(k, c, 15.5) for c in pieces]).buffer(.4)
    g = s.union_all(skin[k]).buffer(.05).boundary & inner[k].buffer(-30, join_style=2) - have
    for i, c in enumerate(cut(layer(k, g.buffer(4), 12.5, 16.), placed, 5)):
        emit('Lip-%s-end%d' % (k, i + 1), 'Lip', [k], 'EPDM', c, placed)

# Eight places where a tube slips past a corner and leaves a gap of about 1 cm2 under the strip, open to slanting rain.
# A soft plug fills it below the panel top, so it cannot dam water. `check.py cover` finds new ones after a form change.
PLUG = dict(B015=(3830, 7661), B022=(3830, -7661), B029=(-3830, 7661), B036=(-3830, -7661), C009=(1608, 3216), C015=(-1608, -3216), C011=(1608, -3216, 5173), C013=(-1608, 3216, 5173))
for k, at in PLUG.items():
    if k not in wanted: continue
    m = half(k, (s.Point(to2(k, N[k][norm(N[k][:, :len(at)] - at, axis=1).argmin()])).buffer(260, 16) & dom[k]) - inner[k], -12.5, 12.5)
    for c in cut(m, placed):
        if c.min_gap(rim[k], 8) < .1: emit('Plug-%s' % k, 'Cover', [k], 'EPDM', c, placed)

save('covers', out)
