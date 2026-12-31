"""Rims, 16 mm sheets, joint bars and gaskets for all panels (BUILD.md section 1) -> out/rims.z, out/outlines.json

First the outlines: where a clamp bolt has too little room for heat growth, the whole panel edge
along that seam moves inward (never more than 5 mm). Then every panel is built from 2D offsets.
"""
from ctx import *
from common import s, np
from shapely.ops import orient
from clamps import seam07, use_outlines, links
from strength import bar_at, SIZE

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
        self.g = {k: orient(polys[k], 1.) for k in ks}; self.cut = Counter()
        self.slab = {}; self.dirty = set(ks); self.refresh()

    def refresh(self):
        for k in self.dirty: self.slab[k] = slab(k, self.g[k])
        use_outlines({k: np.array(self.g[k].exterior.coords)[:-1] for k in self.dirty}); self.dirty = set()

    def grow(self, k): return .023 * 40 / 1000 * dia(self.g[k].exterior.coords) / 2

    def trim(self, k, seamline, at, amount):
        """Move the edge of panel k that runs along seamline, near world point at, inward by amount mm."""
        t = unit(local(k, seamline)[1, :2] - local(k, seamline)[0, :2]); p = s.Point(local(k, at)[:2])
        v = np.array(self.g[k].exterior.coords)
        segs = [(a, b) for a, b in zip(v[:-1], v[1:]) if norm(b - a) > 30 and abs(unit(b - a) @ t) > .98]
        a, b = min(segs, key=lambda q: s.LineString(q).distance(p))
        d = unit(b - a); n = np.array([d[1], -d[0]]); c = n @ a              # n points out of the panel
        same = np.array([q for q in zip(v[:-1], v[1:]) if norm(q[1] - q[0]) > 1 and abs(unit(q[1] - q[0]) @ d) > .9999
                         and abs(n @ q[0] - c) < .5]).reshape(-1, 2)
        lo, hi = (same @ d).min() - 30, (same @ d).max() + 30
        key = (k, int(round(np.degrees(np.arctan2(*n)))), int(round(c / 20)))
        key = next((q for q in self.cut if q[:2] == key[:2] and abs(q[2] - key[2]) <= 1), key)
        amount = min(amount, MAXCUT - self.cut[key])
        if amount < .005: return False
        self.cut[key] += amount
        half = s.Polygon([d * x + n * y for x, y in [(lo, c - amount), (hi, c - amount), (hi, c + 100), (lo, c + 100)]])
        self.g[k] = orient(biggest(self.g[k].difference(half)), 1.); self.dirty.add(k)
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


def panel(k, g):
    d20, d40, sheet = inset(g, 20), inset(g, LIP), inset(g, 27)              # 20 mm grip on the sheet, as in the maker's load table
    cavity = inset(g, 2).difference(inset(g, 18)); o = up[k]; lay = lambda a, b: sorted((o * a, o * b))      # heights with outward as plus
    b_, w3, deep, gr = SIZE['rim_box'] / 2, -12.5 + SIZE['groove_wall'], SIZE['groove_deep'], SIZE['groove'] / 2
    groove = inset(g, b_ - gr).difference(inset(g, b_ + gr))            # open groove on the inner side for slot nuts: supports bolt on anywhere, no holes
    rim = prism(k, g, -12.5, 12.5) - prism(k, d40, -13, 13) - prism(k, d20, -10.5, 10.5) - prism(k, cavity, *lay(w3 + deep + 2, 10.5)) - prism(k, cavity, *lay(w3, w3 + deep)) - prism(k, groove, *lay(-13, w3 + 1))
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
        bars += ((I + (prism(k, strip(at, 2).intersection(d20), -10.5, 10.5))) - rim).decompose()
    out = [dict(id=k + '-Rim', kind='Rim', panels=[k], material='aluminium', solid=rim)]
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
    save('rims', parts)
