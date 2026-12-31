"""Rims, 16 mm sheets, joint bars and gaskets for all panels (BUILD.md section 1) -> out/rims.z, out/outlines.json

First the outlines: the straight cut lines of cutline.py. Where a clamp bolt has too little room for heat growth, the
whole panel edge along that seam moves inward (never more than 5 mm). Then every panel is built from 2D offsets.
barwork.py says how each rim is cut into bars and corner blocks and where its two halves are bolted -> out/make.json
"""
from ctx import *
from common import s, np
from shapely.ops import orient
from clamps import seam07, use_outlines, links
from strength import bar_at, SIZE
from barwork import make, halves, way, inner_length, leg_room, CLEAT

BAY = ['C008', 'C015', 'C016', 'F010', 'F029', 'F030']
MARGIN = .1          # mm on top of what check heat asks
MAXCUT = 5.
LIP = SIZE['lip_end']; FLANGE = SIZE['bar_width']; FIN = SIZE['bar_depth']; FOOT = SIZE['foot']; FOOT_T = SIZE['foot_t']      # one place for the sizes: strength.py
EXTRA = [('C021', 'C030'), ('C023', 'C032')]


def biggest(g): return max(s.get_parts(g), key=lambda p: p.area)


# ---- outlines -----------------------------------------------------------------------------------
def dia(q):
    q = np.asarray(q); return norm(q[:, None] - q[None], axis=2).max()


class Outlines:
    def __init__(self):
        cl = json.load(open(os.path.join(OUT, 'cutlines.json'))); self.g = {k: orient(s.Polygon(cl[k]), 1.) for k in ks}; self.cut = Counter()
        self.slab = {}; self.dirty = set(ks); self.refresh()

    def refresh(self):
        for k in self.dirty: self.slab[k] = slab(k, self.g[k])
        use_outlines({k: np.array(self.g[k].exterior.coords)[:-1] for k in self.dirty}); self.dirty = set()

    def grow(self, k): return .023 * 40 / 1000 * dia(self.g[k].exterior.coords) / 2

    def trim(self, k, seamline, at, amount):
        """Move the edge of panel k that runs along seamline, near world point at, inward by amount mm."""
        t = unit(local(k, seamline)[1, :2] - local(k, seamline)[0, :2]); p = s.Point(local(k, at)[:2])
        v = np.array(self.g[k].exterior.coords)[:-1]; n_ = len(v); w = np.roll(v, -1, 0); d = (w - v) / norm(w - v, axis=1)[:, None]
        i = min((i for i in range(n_) if norm(w[i] - v[i]) > 30 and abs(d[i] @ t) > .98), key=lambda i: s.LineString([v[i], w[i]]).distance(p))
        amount = min(amount, MAXCUT - self.cut[k, i])
        if amount < .005: return False
        self.cut[k, i] += amount                                 # the edge moves inward and stays between its two neighbours
        o = v[i] + amount * np.array([-d[i][1], d[i][0]])
        def meet(j): return o + d[i] * (((v[j] - o)[0] * d[j][1] - (v[j] - o)[1] * d[j][0]) / (d[i][0] * d[j][1] - d[i][1] * d[j][0]))
        a, b = meet(i - 1), meet((i + 1) % n_); v[i] = a; v[(i + 1) % n_] = b
        self.g[k] = orient(s.Polygon(v), 1.); self.dirty.add(k)
        return True


def heat_outlines(o, pairs_):
    """Trim until every bolt and every pair of rims has its room. Returns what is still short."""
    for it in range(12):
        o.refresh(); grow = {k: o.grow(k) for k in ks}; want = {}; short = []
        def need(k, line, at, amount):
            key = (k, tuple(np.round(line[0])), tuple(np.round(line[1])))
            if amount > want.get(key, (0,))[0]: want[key] = (amount, k, line, at)
        for x in links:
            key, k, l, frac, size = x
            if k not in o.g or l not in o.g: continue
            r = seam07(k, l, direct[k, l], frac, int(size[1:]))
            if isinstance(r, str): short.append((key, r)); continue
            bolt = r[-1][1]; lack = max(grow[i] + MARGIN - bolt.min_gap(o.slab[i], 20) for i in (k, l))
            if lack > 0:
                short.append((key, 'bolt short %.2f' % lack))
                for i in (k, l): need(i, direct[k, l], direct[k, l][0] + frac * (direct[k, l][1] - direct[k, l][0]), lack + .02)
        for (k, l), e in pairs_:
            n = grow[k] + grow[l] + .5 + MARGIN; g = o.slab[k].min_gap(o.slab[l], 60)
            if g < n:
                short.append((k + '-' + l, 'rims %.2f, need %.2f' % (g, n)))
                for i in (k, l): need(i, e, e.mean(0), (n - g) / 2 + .02)
        moved = [o.trim(k, line, at, amount) for amount, k, line, at in want.values()]
        print('  heat round', it, len(short), 'short,', sum(moved), 'edges moved')
        if not any(moved): break
    return short


# ---- solids -------------------------------------------------------------------------------------
def area(g):
    rings = [np.array(r.coords)[:-1] for p in s.get_parts(g) if p.geom_type == 'Polygon' and p.area > 0
             for q in [orient(p, 1.)] for r in [q.exterior, *q.interiors]]
    return CS(rings) if rings else CS()


def prism(k, g, lo, hi):
    """2D shape g in panel k, from height lo to hi along R[k][2]."""
    x, y, z = R[k]; return trans(area(g).extrude(hi - lo), N[k][0] + lo * z, x, y, z)


def inset(g, d): return g.buffer(-d, join_style=2, mitre_limit=10) if d else g


def downhill(k):
    d = np.array([0, 0, -1.]) + R[k][2] * R[k][2][2]
    d = R[k][:2] @ d
    return unit(d) if norm(d) > 1e-6 else np.array([0., 1.])


def cleats(k, g, p, joint, lay):
    """Joint of the two halves. Both bar ends are milled open from below over the length of the leg, so the ring closes first and a
    solid L block then goes up from below. Two 6 mm spring pins per leg go in from the outer edge, through both chamber walls.
    Nothing touches the top face. Returns block, pins, and what to cut from the rim."""
    kind, i, j, P = p['joints'][joint]; t, q = p['t'], p['q']; both = Counter(e for x in p['split'] for e in set(p['joints'][x][1:3])); rects = []; pins = []
    turn_ = np.arctan2(t[i][0] * t[j][1] - t[i][1] * t[j][0], t[i] @ t[j]) if i >= 0 and j >= 0 else 0.; h = abs(np.tan(turn_ / 2)); wall = inset(g, 2)
    for e, sg in ((i, -1), (j, 1)):
        o = e if e >= 0 else (j if i < 0 else i); c = P + q[o] * 10 + t[o] * sg * 10 * np.tan(turn_ / 2)      # middle of the chamber, on the mitre
        if e >= 0: room = inner_length(p, e) if kind != 'butt' else 1e3; leg = min(CLEAT + 10 * h, room * .46 if both[e] > 1 else room - 14)
        else:                                                    # inside the solid corner block: straight on until 3 mm from its far side
            leg = min(CLEAT, leg_room(p, joint))
        rects.append((o, sg, c, leg)); first = 10 * h + 7; last = leg - 8
        depth = lambda at: (lambda m: s.LineString([m, m - q[o] * 60]).intersection(s.LinearRing(g.exterior.coords)).distance(s.Point(m)))(c + t[o] * sg * at)      # from the edge to the middle of the block
        while last > first + 16 and abs(depth(last) - 10) > 3: last -= 1              # inside a corner block the edge may bend away: stay where a 20 mm pin fits
        for at in ((first, last) if last - first > 14 else ((first + last) / 2,)): 
            m = c + t[o] * sg * at; pins.append((m + q[o] * (10 - min(depth(at + x) for x in (-3, 0, 3))), q[o]))      # both sides of the pin stay inside a slanted edge
    def region(w, gap):
        out = []
        for o, sg, c, leg in rects: a, b = c - t[o] * sg * (w * h + .01), c + t[o] * sg * (leg + gap); out.append(s.Polygon([a - q[o] * w, b - q[o] * w, b + q[o] * w, a + q[o] * w]))
        return s.union_all(out) & wall
    block2 = relieved(region(7.8, 0)); pocket = s.union_all([x.buffer(-4, 6).buffer(4, 6) for x in s.get_parts(region(8., 1.))])      # milled with an 8 mm cutter
    n = up[k] * R[k][2]; pin = lambda c, d, r, L: cyl(world(k, c[None])[0], unit(world(k, (c + d)[None])[0] - world(k, c[None])[0]), r, L, 20)
    holes = union([pin(c - d * 2.4, d, 3., 25.2) for c, d in pins]); block = prism(k, block2, *lay(-12.5, 10.3)) - holes
    MORE[k].append(dict(block=np.array(max(s.get_parts(block2), key=lambda x: x.area).exterior.coords)[:-1].round(4).tolist(), pocket=np.array(max(s.get_parts(pocket), key=lambda x: x.area).exterior.coords)[:-1].round(4).tolist(), legs=[round(float(x[3]), 1) for x in rects], pins=[[*map(float, c), *map(float, d)] for c, d in pins]))
    return [('Cleat', 'aluminium', block)] + [('Pin', 'stainless', pin(c, d, 3., 19.6)) for c, d in pins], prism(k, pocket, *lay(-13, 10.5)) + holes


def relieved(g, r=4.):
    """Outline of a joint block that fits a pocket milled with a cutter of radius r: outer corners rounder than that, inner corners cut free."""
    out = []
    for p in s.get_parts(g):
        v = np.array(orient(p, 1.).simplify(.01).exterior.coords)[:-1]; q = p.buffer(-r - .6, 6).buffer(r + .6, 6)
        for a, b, c in zip(np.roll(v, 1, 0), v, np.roll(v, -1, 0)):
            d, e = unit(a - b), unit(c - b)
            if (b - a)[0] * (c - b)[1] - (b - a)[1] * (c - b)[0] < -1e-3 * norm(b - a) * norm(c - b): q = q - s.Point(b + unit(d + e) * (r - .1)).buffer(r, 8)
        out.append(max(s.get_parts(q), key=lambda x: x.area))
    return s.union_all(out)


SEATS = defaultdict(list)
if os.path.exists(os.path.join(HERE, 'plan.json')):                 # where clips and hangers will bolt into the groove
    _p = json.load(open(os.path.join(HERE, 'plan.json')))
    for c in _p['clips']:
        for k in c['panels']:
            if k in N: SEATS[k].append(c['at'])
    for h in _p['hangers']: SEATS[h['panel']].append(h['edge'])


def built_seats():
    """Where the clips really sit: under.py may move one along the seam, past a saw joint."""
    f = os.path.join(OUT, 'under.z'); r = defaultdict(list)
    for p in (load_parts('under') if os.path.exists(f) else []):
        if p['kind'] == 'Screw': r[p['panels'][0]].append(bounds(p['solid']).mean(0))
    return r


def entries(k, p):
    """One milled opening of 24 x 14 mm in the groove wall of each bar that carries clips: here the T-nuts go in. Not needed where the bar ends at a pocket of the split joints."""
    seats = BUILT.get(k) or SEATS[k]
    if not len(seats): return []
    safe = inset(p['g'], 2.4); slot = lambda c, t, o: s.Polygon([c + t * x_ + o * y_ for x_, y_ in ((-12, -7), (12, -7), (12, 7), (-12, 7))]); S_ = local(k, np.array(seats))[:, :2]; open_ = {e for x in p['split'] for e in p['joints'][x][1:3]}; out = []
    names = list(p['bars']); home = np.array(names)[np.argmin([[s.LineString(p['bars'][i]['plan'][:2]).distance(s.Point(x)) for i in names] for x in S_], axis=1)]      # the bar each clip sits on
    for i, b in p['bars'].items():
        q = b['plan']; a, o, t = q[0], p['q'][i], p['t'][i]; lo = max(0, (q[3] - a) @ t) + 25; hi = min((q[1] - a) @ t, (q[2] - a) @ t) - 25; u = (S_ - a) @ t; on = u[home == i]
        if not len(on) or i in open_: continue
        x = np.arange(lo, hi + .1, 1.) if hi > lo else np.array([(lo + hi) / 2]); good = [safe.contains(slot(a + t * y + o * 10, t, o)) for y in x]; x = x[good] if any(good) else x; at = x[np.argmax(np.minimum(abs(x[:, None] - on[None]).min(1), 90) - .001 * abs(x - x.mean()))]      # clear of the clips, else in the middle
        out.append(slot(a + t * at + o * 10, t, o))
    pocket = s.union_all([s.Polygon(c['pocket']) for c in MORE[k]]); v = np.asarray(p['v'], float)      # a corner block with a clip: the groove is cut with a T-slot cutter, that goes in at the same opening
    for b in p['blocks']:
        for a, c in zip(v, np.roll(v, -1, 0)):
            t = unit(c - a); o = np.array([-t[1], t[0]]); o = o if s.Polygon(v).contains(s.Point((a + c) / 2 + o)) else -o; g = s.LineString([a + o * 10, c + o * 10]) & b['plan'].buffer(-.5)
            if g.is_empty or g.geom_type != 'LineString': continue
            u = np.sort((np.array(g.coords) - a) @ t); w = (S_ - a) @ t; on = w[(abs((S_ - a) @ o - 10) < 3) & (w > u[0] - 12) & (w < u[1] + 12)]
            if not len(on) or g.intersection(pocket).length > 20: continue
            x = np.arange(u[0] + 14, u[1] - 13.9, 1.)
            if not len(x): x = np.array([u.mean()])
            good = [safe.contains(slot(a + t * y + o * 10, t, o)) for y in x]; x = x[good] if any(good) else x
            side = s.LineString([a, c]).buffer(20, cap_style=2)
            if abs(x[:, None] - on[None]).min(1).max() < 28 and any((side & y).area > 150 for y in [*out, *s.get_parts(pocket)]): continue      # short block: the nut comes along the same edge
            at = x[np.argmax(np.minimum(abs(x[:, None] - on[None]).min(1), 60) - .001 * abs(x - x.mean()))]; out.append(slot(a + t * at + o * 10, t, o))
    return out


def weeps(k, g, room, webs):
    """6 mm drain holes in the bottom lip, so condensation can leave: at the lowest point of every stretch of the pocket between two joint bars, and two in the lowest stretch."""
    r = inset(g, 23.5).exterior; n = int(r.length / 4); P = np.array([r.interpolate(x, normalized=True).coords[0] for x in np.arange(n) / n]); z = world(k, P)[:, 2]
    dam = np.array([webs.distance(s.Point(p)) < 9 for p in P]) if not webs.is_empty else np.zeros(n, bool); s.prepare(room); free = np.array([room.contains(s.Point(p)) for p in P])
    i0 = int(np.argmax(dam)) if dam.any() else 0; part = np.zeros(n, int); w = 0
    for a in range(n):
        i = (i0 + a) % n
        if dam[i] and not dam[i - 1]: w += 1
        part[i] = -1 if dam[i] else w
    out = []; low = part[np.where(dam, 1e9, z).argmin()]
    for w in sorted(set(part) - {-1}):
        c = np.flatnonzero((part == w) & free)
        if not len(c): continue
        a = c[z[c].argmin()]; out.append(P[a])
        if w == low: far = c[norm(P[c] - P[a], axis=1) > 80]; out += [P[far[z[far].argmin()]]] if len(far) else []
    return s.union_all([s.Point(x).buffer(3., 6) for x in out])


SPLIT = {}
if os.path.exists(os.path.join(HERE, 'split.json')): SPLIT = json.load(open(os.path.join(HERE, 'split.json')))      # joints picked by strength.py: where the rim bends least


BUILT = built_seats()


def panel(k, g):
    d20, d40, sheet = inset(g, 20), inset(g, LIP), inset(g, 27)              # 20 mm grip on the sheet, as in the maker's load table
    cavity = inset(g, 2).difference(inset(g, 18)); o = up[k]; lay = lambda a, b: sorted((o * a, o * b))      # heights with outward as plus
    b_, w3, deep, gr = SIZE['rim_box'] / 2, -12.5 + SIZE['groove_wall'], SIZE['groove_deep'], SIZE['groove'] / 2
    groove = inset(g, b_ - gr).difference(inset(g, b_ + gr))            # open groove on the inner side for slot nuts: supports bolt on anywhere, no holes
    p, z = make(g); d20r = d20 - s.union_all([(d20 - d20.buffer(-6, 8).buffer(6, 8)) & b['plan'].buffer(.05) for b in p['blocks']])      # the core of a corner block has a 6 mm radius inside: it can be milled
    rim = prism(k, g, -12.5, 12.5) - prism(k, d40, -13, 13) - prism(k, d20r, -10.5, 10.5) - prism(k, cavity, *lay(w3 + deep + 2, 10.5)) - prism(k, cavity, *lay(w3, w3 + deep)) - prism(k, groove, *lay(-13, w3 + 1))
    pick = next((x for x in z if list(x[1:]) == SPLIT.get(k)), z[0]); p['split'] = pick[1:]; extra_ = []
    for b in p['blocks']: rim = rim + prism(k, b['plan'].buffer(.05).intersection(g).intersection(inset(g, 1)).difference(inset(g, 19)), *lay(w3 + deep + 1, 10.51))      # a milled block has no chamber
    BARE.append(dict(id=k + '-Bare', kind='Rim', panels=[k], material='aluminium', solid=rim)); MORE[k] = []
    for x in p['split']:
        more, body = cleats(k, g, p, x, lay); rim = rim - body; extra_ += more
    MAKE[k] = p; p['g'] = g; p['entries'] = entries(k, p); 
    d = downhill(k); places = bar_at(k, g)[0]; web = s.union_all([s.LineString([np.array([-d[1], d[0]]) * at - d * 2e4, np.array([-d[1], d[0]]) * at + d * 2e4]).buffer(1) for at in places])
    p['weeps'] = weeps(k, g, d20r.buffer(-3.2) - s.union_all([*p['entries'], *[s.Polygon(c['pocket']) for c in MORE[k]]]).buffer(4.5), web); rim = rim - prism(k, p['weeps'], *lay(-13, -10))
    for e in p['entries']: rim = rim - prism(k, e, *lay(-13, w3 + .5))
    d = downhill(k); c = np.array([-d[1], d[0]])
    q = np.vstack([p.exterior.coords for p in s.get_parts(sheet)])
    places = bar_at(k, g)[0]; low = -1 if up[k] > 0 else 1        # low: which way is inward along R[k][2]
    def strip(at, w): return s.Polygon([c * u + d * v for u, v in [(at - w / 2, -2e4), (at + w / 2, -2e4), (at + w / 2, 2e4), (at - w / 2, 2e4)]])
    bars = []; cutout = s.Polygon(); seal = inset(g, 30).difference(d40)            # where the gasket goes, in plan
    for at in places:
        cutout = cutout.union(strip(at, 16))
        seal = seal.union(strip(at, FLANGE).difference(strip(at, 22)).intersection(d40))  # under the flanges, from 11 mm beside the web
        I = (prism(k, strip(at, FLANGE), 10.5, 12.5) + prism(k, strip(at, FLANGE), -12.5, -10.5)) ^ prism(k, d40, -13, 13)
        lay = lambda a, b: sorted((low * a, low * b)); fin = inset(g, 80)      # the fin hangs under the panel and stops 80 mm from the edge
        I = I + prism(k, strip(at, 3).intersection(fin), *lay(12.4, 12.5 + FIN - FOOT_T + .1)) + prism(k, strip(at, FOOT).intersection(fin), *lay(12.5 + FIN - FOOT_T, 12.5 + FIN))
        bars += ((I + (prism(k, strip(at, 2).intersection(inset(g, 21)), -10.5, 10.5))) - rim).decompose()      # the web stops 1 mm before the wall
    out = [dict(id=k + '-Rim', kind='Rim', panels=[k], material='aluminium', solid=rim)]
    for i, (kind, mat, m) in enumerate(extra_): out.append(dict(id='%s-%s%d' % (k, kind, i + 1), kind=kind, panels=[k], material=mat, solid=m))
    pieces = [p for p in s.get_parts(sheet.difference(cutout)) if not inset(p, 3).is_empty]
    for i, p in enumerate(pieces):
        v = np.array(p.exterior.coords)
        out.append(dict(id='%s-Sheet%d' % (k, i + 1), kind='Sheet', panels=[k], material='polycarbonate sheet 16',
                        solid=prism(k, p, -8, 8), downhill=[float(x) for x in d], width=float(np.ptp(v @ c))))
    for i, m in enumerate(b for b in bars if b.volume() > 100):
        out.append(dict(id='%s-Bar%d' % (k, i + 1), kind='Bar', panels=[k], material='aluminium', solid=m))
    # fills the 2.5 mm between sheet (8) and lips or flanges (10.5), both faces: one part, loose pieces
    gasket = union([prism(k, seal, 8, 10.495), prism(k, seal, -10.495, -8)]) - union([rim] + bars)
    out.append(dict(id=k + '-Gasket', kind='Gasket', panels=[k], material='EPDM', solid=gasket))
    return out


MAKE = {}; MORE = {}; BARE = []


def plain(k, p):
    """pieces() as plain numbers for out/make.json"""
    L = lambda a: np.asarray(a).round(4).tolist(); a, b = p['split']; A, B = halves(p, a, b); J = p['joints']
    return dict(outline=L(p['v']), bars={str(i): dict(plan=L(x['plan']), cut=x['cut'], angle=[round(y, 3) for y in x['angle']], length=round(x['length'], 2)) for i, x in p['bars'].items()},
                blocks=[dict(plan=L(np.array(x['plan'].exterior.coords)[:-1]), before=x['before'], after=x['after'], angle=round(x['angle'], 2)) for x in p['blocks']],
                joints=[dict(kind=x[0], before=x[1], after=x[2], at=L(x[3])) for x in J], split=[int(a), int(b)], cleats=MORE[k], entries=[L(np.array(e.exterior.coords)[:-1]) for e in p['entries']], weeps=[L(e.centroid.coords[0]) for e in s.get_parts(p['weeps'])],
                halves=[dict(pieces=[int(i) for i in h], slide=L(way(p, h)[0]), free=round(way(p, h)[1], 4)) for h in (A, B)])


if __name__ == '__main__':
    bay = '--bay' in sys.argv
    want = BAY if bay else ks
    o = Outlines()
    near = [(q, e) for q, e in closed.items() if panels[q[0]].min_gap(panels[q[1]], 60) < 59]
    short = heat_outlines(o, list(direct.items()) + [(q, N[q[1]][[0, 2]]) for q in EXTRA] + near)
    if short: print('STILL SHORT', short)
    lost = {k: polys[k].area - o.g[k].area for k in ks}
    print('trimmed %d panels, %d edges, most %.2f mm, %.2f m2' % (sum(v > 1 for v in lost.values()), len(o.cut), max(o.cut.values(), default=0), sum(lost.values()) / 1e6))
    json.dump({k: np.array(o.g[k].exterior.coords)[:-1].tolist() for k in ks}, open(os.path.join(OUT, 'outlines.json'), 'w'))
    parts = [p for k in want for p in panel(k, o.g[k])]
    save('rims', parts); save('bare', BARE)              # bare: the welded rim before the pockets, holes and slots are milled (for cad_export.py)
    json.dump({k: plain(k, p) for k, p in MAKE.items()}, open(os.path.join(OUT, 'make.json'), 'w'))
