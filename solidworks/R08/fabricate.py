"""Shop files for the skin -> make/: cut lists (csv) and flat drawings (dxf, 1:1 in mm).

    bars.csv      every rim bar: length, both saw angles, pockets, entry slot, T-nuts
    stock.csv     how the bars are sawn from 6 m lengths
    panels.dxf    per panel: outline, bars, corner blocks, milled pockets and slots, drain holes, sheets with the direction of the cells
    blocks.dxf    corner blocks: a 21 mm core and two 2 mm lip plates each, welded together; and the joint blocks
    joint-bars.csv   bars between two sheets: length and end angles of web, flanges and fin
    strips.dxf covers.dxf flashings.dxf      flat patterns, fold lines with their angle (a flange shorter than 10 mm is cut longer, folded, and trimmed to TRIM_AFTER_FOLDING)
    boots.csv     junction boots: pieces of uncured EPDM forming membrane, cut square and moulded to shape on site
    tape.csv      tape on the open cell ends of each sheet: closed tape on the high ends, breathing tape on the low ends
    unique.csv    how many different parts there are per kind (mirror twins count as one)
"""
from flats import *
from multiprocessing import Pool
import csv
MAKE = os.path.join(HERE, 'make'); os.makedirs(MAKE, exist_ok=True)
WASTE = 6000.


class Dxf:
    """Small R12 writer: closed or open polylines, circles and text on named layers, drawings side by side."""
    def __init__(self): self.e = []; self.x = self.y = self.row = 0.
    def add(self, *v): self.e += [str(q) for q in v]
    def poly(self, layer, pts, closed=True):
        self.add(0, 'POLYLINE', 8, layer, 66, 1, 70, int(closed), 10, 0, 20, 0, 30, 0)
        for p in pts: self.add(0, 'VERTEX', 8, layer, 10, '%.3f' % (p[0] + self.o[0]), 20, '%.3f' % (p[1] + self.o[1]), 30, 0)
        self.add(0, 'SEQEND', 8, layer)
    def ring(self, layer, g, least=20):
        g = s.make_valid(g).buffer(-.03, join_style=2).buffer(.03, join_style=2)      # no slivers and no outline that touches itself
        for q in s.get_parts(g):
            if q.area < least or q.geom_type != 'Polygon': continue
            q = s.Polygon(q.exterior, [h for h in q.interiors if s.Polygon(h).area > 4]).simplify(.01)
            for r in (q.exterior, *q.interiors): self.poly(layer, np.array(r.coords)[:-1])
    def circle(self, layer, c, r): self.add(0, 'CIRCLE', 8, layer, 10, '%.3f' % (c[0] + self.o[0]), 20, '%.3f' % (c[1] + self.o[1]), 30, 0, 40, r)
    def text(self, layer, c, h, t): self.add(0, 'TEXT', 8, layer, 10, '%.3f' % (c[0] + self.o[0]), 20, '%.3f' % (c[1] + self.o[1]), 30, 0, 40, h, 1, t)
    def place(self, bounds_, name, gap=60., width=30000.):
        x0, y0, x1, y1 = bounds_
        if self.x and self.x + x1 - x0 > width: self.x = 0.; self.y += self.row + 2 * gap; self.row = 0.
        self.o = (self.x - x0, self.y - y0); self.x += x1 - x0 + gap; self.row = max(self.row, y1 - y0); self.text('NAME', (x0, y0 - 25), 14, name)
    def save(self, name):
        with open(os.path.join(MAKE, name), 'w') as f: f.write('\n'.join(['0', 'SECTION', '2', 'ENTITIES'] + self.e + ['0', 'ENDSEC', '0', 'EOF']) + '\n')


def pattern(p): return p['id'], p['material'], p['solid'].volume(), blank(p)


def halfway(m, i, b):
    """A bar with an open joint halfway is sawn into two pieces, a and b."""
    j = next((q for q in (m['joints'][x] for x in m['split']) if q['kind'] == 'butt' and str(q['before']) == str(i)), None)
    if j is None: return [(i, b, '')]
    q = np.array(b['plan'], float); t = unit(q[1] - q[0]); n = unit(np.array([-t[1], t[0]])); n = n if n @ (q[3] - q[0]) > 0 else -n; c = np.array(j['at'], float); d = c + n * 47
    return [(i, dict(plan=[q[0], c, d, q[3]]), 'a'), (i, dict(plan=[c, q[1], q[2], d]), 'b')]


def long_flanges(b, least=10.):
    """A press brake holds no flange under 10 mm: such a flange is cut longer, folded, and trimmed to the line TRIM_AFTER_FOLDING."""
    out = []; times = Counter(k for f in b['folds'] for k in f[2:4])
    for l, a, *two in b['folds']:
        for k in two:
            if times[k] > 1: continue
            g = b['faces'][k]; p = np.array(l.coords); t = unit(p[1] - p[0]); n = np.array([-t[1], t[0]]); c = s.get_coordinates(g) - p[0]; h = c @ n; h = h if abs(h.max()) > abs(h.min()) else -h; n = n if ((c @ n).max() == h.max()) else -n
            if h.max() < least: out.append(s.Polygon([p[0], p[1], p[1] + n * least, p[0] + n * least]) - s.union_all([f for q, f in b['faces'].items() if q != k]).buffer(.5))
    return [g for g in out if g.area > 1]


def main():
    mk = json.load(open(os.path.join(OUT, 'make.json'))); rims = defaultdict(list); O = lambda a: np.array(a, float)
    for p in load_parts('rims'): rims[p['panels'][0]].append(p)
    screws = defaultdict(list)
    if os.path.exists(os.path.join(OUT, 'under.z')):
        for p in load_parts('under'):
            if p['kind'] == 'Screw': screws[p['panels'][0]].append(local(p['panels'][0], bounds(p['solid']).mean(0)[None])[0][:2])
    # ---- bars
    rows = []
    for k in ks:
        m = mk[k]; hold = {i: [] for i in m['bars']}
        for x in screws[k]:
            if any(s.Polygon(b['plan']).contains(s.Point(x)) for b in m['blocks']): continue      # drawn in blocks.dxf
            hold[min(m['bars'], key=lambda i: s.Polygon(m['bars'][i]['plan']).distance(s.Point(x)))].append(x)
        for i, b, tag in [z for i, b in m['bars'].items() for z in halfway(m, i, b)]:
            q = O(b['plan']); t = unit(q[1] - q[0]); n = np.array([-t[1], t[0]]); L = norm(q[1] - q[0]); ang = lambda a: float(np.degrees(np.arctan2(abs(a[0] * t[1] - a[1] * t[0]), a @ t)))
            start, end = ang(q[3] - q[0]), 180 - ang(q[2] - q[1]); at = lambda g: sorted(round(float((O(c) - q[0]) @ t), 1) for c in g)
            ent = [O(e).mean(0) for e in m['entries'] if s.Polygon(e).intersection(s.Polygon(q)).area > 150]
            pock = ['%.1f to %.1f' % (max(0, u.min()), min(L, u.max())) for c in m['cleats'] for g in [s.Polygon(c['pocket']) & s.Polygon(q)] if g.area > 150 for u in [(np.array(max(s.get_parts(g), key=lambda y: y.area).exterior.coords) - q[0]) @ t]]
            rows.append({'whole': float(np.ptp(q @ t)), 'panel': k, 'bar': 'R%d%s' % (int(i) + 1, tag), 'length at outer edge mm': '%.1f' % L, 'length at inner edge mm': '%.1f' % norm(q[2] - q[3]), 'saw angle start deg': '%.2f' % start, 'saw angle end deg': '%.2f' % end, 'pocket from start mm': '; '.join(pock), 'entry slot centre mm': '; '.join(map(str, at(ent))), 'T-nuts at mm': '; '.join(str(x) for x in at(hold[i]) if 0 < x < L)})
    need_ = [dict(r) for r in rows]; [r.pop('whole') for r in rows]
    with open(os.path.join(MAKE, 'bars.csv'), 'w', newline='', encoding='utf-8') as f: w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
    need = sorted(((r.pop('whole') + 8, r['panel'] + '-' + r['bar']) for r in need_), reverse=True); bins = []      # each bar from its first to its last corner, so the slanted cuts need not fit into each other; 8 mm for the saw
    for L, name in need:
        b = next((b for b in bins if b[0] + L <= WASTE - 40), None)
        if b is None: b = [0., []]; bins.append(b)
        b[0] += L; b[1].append('%s %.1f' % (name, L - 8))
    with open(os.path.join(MAKE, 'stock.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['6 m length', 'used mm', 'bars']); [w.writerow([i + 1, '%.0f' % u, '; '.join(l)]) for i, (u, l) in enumerate(bins)]
    print('bars', len(rows), 'from', len(bins), 'lengths of 6 m, used %.0f %%' % (100 * sum(L for L, _ in need) / 6000 / len(bins)))
    # ---- panels and blocks
    D, B = Dxf(), Dxf()
    for k in ks:
        m = mk[k]; g = s.Polygon(m['outline']); D.place(g.bounds, '%s  rim, seen from outside; twin sheets 16 mm' % k); D.poly('OUTLINE', m['outline'])
        for i, b in m['bars'].items(): D.poly('BARS', b['plan']); D.text('NAME', O(b['plan']).mean(0), 12, 'R%d' % (int(i) + 1))
        for j, b in enumerate(m['blocks']):
            D.poly('BLOCKS', b['plan'])
            q = s.Polygon(b['plan']); f = s.Polygon(m['outline']); d20 = f.buffer(-20, join_style=2, mitre_limit=10); d20 = d20 - ((d20 - d20.buffer(-6, 8).buffer(6, 8)) & q); mill = [s.Polygon(c['pocket']) & q for c in m['cleats']]; slots = [s.Polygon(e) & q for e in m['entries']]; nuts = [x for x in screws[k] if q.contains(s.Point(x))]
            for part, shape_ in (('core 21 mm', q - d20), ('lip top 2 mm', q), ('lip under 2 mm', q)):
                B.place(q.bounds, '%s-K%d %s' % (k, j + 1, part)); B.ring('CUT', shape_)
                if part != 'lip top 2 mm':
                    for z in mill: B.ring('MILL_POCKET_FROM_BELOW', z) if not z.is_empty else None
                    for z in slots: B.ring('MILL_ENTRY', z) if not z.is_empty else None
                    if nuts:
                        for a, c in zip(O(m['outline']), np.roll(O(m['outline']), -1, 0)):          # T-slot for the nuts: 8.4 wide, 16 wide behind it
                            t = unit(c - a); n = np.array([-t[1], t[0]]); n = n if f.contains(s.Point((a + c) / 2 + n)) else -n; l = s.LineString([a + n * 10, c + n * 10]) & q
                            if l.length > 20 and any(l.distance(s.Point(x)) < 3 for x in nuts): B.ring('T_SLOT_8.4_16x7', l.buffer(4.2, cap_style=2))
                if part == 'lip under 2 mm': [B.circle('DRILL_6', e, 3.) for e in m['weeps'] if q.contains(s.Point(e))]
        for j, c in enumerate(m['cleats']):
            D.poly('MILL_POCKET_23_DEEP', c['pocket']); B.place(s.Polygon(c['block']).bounds, '%s-J%d 22.8 mm' % (k, j + 1)); B.poly('CUT', c['block'])
            for p in c['pins']: p = O(p); D.poly('PIN_6', [p[:2] - p[2:] * 9.8, p[:2] + p[2:] * 9.8], False); B.poly('PIN_6', [p[:2] - p[2:] * 7.8, p[:2] + p[2:] * 7.8], False)
        for e in m['entries']: D.poly('MILL_ENTRY_3.5_DEEP', e)
        for e in m['weeps']: D.circle('DRILL_6', e, 3.)
        for p in rims[k]:
            if p['kind'] == 'Sheet':
                q = [np.asarray(c) for c in to_local(k, p['solid']).project().to_polygons()]; q = [flat(k, c) for c in q]; [D.poly('SHEET', c) for c in q]; c = s.Polygon(max(q, key=len)).representative_point().coords[0]; d = O(p['downhill']) * 60
                D.poly('CELL_DIRECTION', [O(c) - d, O(c) + d], False); D.text('NAME', c, 12, p['id'])
    D.save('panels.dxf'); B.save('blocks.dxf')
    with open(os.path.join(MAKE, 'tape.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['sheet', 'closed aluminium tape, high ends mm', 'breathing tape, low ends mm']); tot = np.zeros(2)
        for k in ks:
            for p in rims[k]:
                if p['kind'] != 'Sheet': continue
                q = np.array(s.orient_polygons(s.Polygon(max(to_local(k, p['solid']).project().to_polygons(), key=lambda c: abs(s.Polygon(c).area)))).exterior.coords); d = unit(flat(k, np.array(p['downhill'])))
                e = np.diff(q, axis=0); L = norm(e, axis=1); n = np.c_[e[:, 1], -e[:, 0]] / L[:, None]; c = n @ d; v = np.array([L[c < -.09].sum(), L[c > .09].sum()]); tot += v; w.writerow([p['id'], *('%.0f' % x for x in v)])
        w.writerow(['total', *('%.0f' % x for x in tot)]); print('tape m', (tot / 1000).round())
    from strength import bar_at
    jb = []
    for k in ks:
        for i, p in enumerate(q for q in rims[k] if q['kind'] == 'Bar'):
            m = to_local(k, p['solid']); d = flat(k, np.array(rims[k][next(n for n, q in enumerate(rims[k]) if q['kind'] == 'Sheet')]['downhill'])); d = unit(d); n = np.array([-d[1], d[0]]); row = {'panel': k, 'bar': p['id']}; z = bounds(m)[:, 2]; low = z[0] if -z[0] > z[1] else z[1]
            for name, h in (('web', 0.), ('flanges', 11.5), ('foot of the fin', low - np.sign(low) * 1.)):
                g = max((s.Polygon(c) for c in m.slice(float(h)).to_polygons()), key=lambda c: abs(c.area)); v = np.array(s.orient_polygons(g.simplify(.05)).exterior.coords)[:-1]; u, w = v @ d, v @ n; ends = []
                a, b = w.min(), w.max(); row[name + ' longest mm'] = '%.1f' % np.ptp(u)
                for sg in (-1, 1):
                    e = [(sg * (np.array(max(s.get_parts(g & s.LineString([d * -1e4 + n * y, d * 1e4 + n * y])), key=lambda x: x.length).coords) @ d)).max() for y in (a + .05 * (b - a), b - .05 * (b - a))]
                    ends.append('%.1f' % (up[k] * np.degrees(np.arctan2((e[1] - e[0]), .9 * (b - a))) + 0.))      # + = longer on the left, seen from outside with downhill ahead
                row[name + ' end cuts deg from square'] = ' / '.join(ends)
            jb.append(row)
    with open(os.path.join(MAKE, 'joint-bars.csv'), 'w', newline='', encoding='utf-8') as f: w = csv.DictWriter(f, jb[0]); w.writeheader(); w.writerows(jb)
    # ---- folded sheet
    trims = []; ps = [p for p in load_parts('covers') if FLAT(p) and not p['id'].startswith('Boot')]; lay = defaultdict(Dxf); stat = defaultdict(list); jobs = [p for p in ps]
    for ident, mat, vol, bl in map(pattern, jobs):
        name = dict(Strip='strips', Slit='strips', Flashing='flashings', Cover='covers')[ident.split('-')[0]]; stat[name].append((len(bl), sum(len(b['folds']) for b in bl), sum(b['weld'] + b['rest'] / 2 for b in bl)))
        for n, b in enumerate(bl):
            g = s.union_all([f.buffer(.03) for f in b['faces'].values()]).buffer(-.03).simplify(.02); g = s.union_all([q for q in s.get_parts(g) if q.area > 60]); g0 = g; g = s.union_all([g] + long_flanges(b)).buffer(.03).buffer(-.03).simplify(.02); f = lay[name]; f.place(g.bounds, '%s%s %s %g mm' % (ident, chr(97 + n) if len(bl) > 1 else '', mat, 2)); f.ring('CUT', g)
            if g.area > g0.area + 60: f.ring('TRIM_AFTER_FOLDING', g0); trims.append(ident)
            for l, a, _, _ in b['folds']: c = np.array(l.coords); f.poly('FOLD_UP' if a > 0 else 'FOLD_DOWN', c, False); f.text('ANGLE', c.mean(0), 6, '%.1f' % abs(a))
    for name, f in lay.items(): f.save(name + '.dxf')
    print('flanges folded longer and trimmed', len(trims), sorted(set(trims))[:8])
    if os.path.exists(os.path.join(MAKE, 'boots.dxf')): os.remove(os.path.join(MAKE, 'boots.dxf'))      # boots are moulded on site, see boots.csv
    with open(os.path.join(MAKE, 'boots.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['boot', 'panels', 'cut from 2 mm forming membrane mm']); n_ = 0
        for p in load_parts('covers'):
            if not p['id'].startswith('Boot'): continue
            v = vv(p['solid']); e = np.linalg.svd(v - v.mean(0), full_matrices=False)[2]; d = np.sort(np.ptp(v @ e.T, axis=0))[::-1]; w.writerow([p['id'], ' '.join(p['panels']), '%d x %d' % tuple(np.ceil((d[:2] + d[2] + 20) / 10) * 10)]); n_ += 1
        print('boots', n_)
    print({a: dict(parts=len(v), blanks=sum(x[0] for x in v), folds=sum(x[1] for x in v), weld_m=round(sum(x[2] for x in v) / 1000, 2)) for a, v in stat.items()})
    # ---- how many different parts
    seen = defaultdict(Counter)
    for g in ('rims', 'clamps', 'covers', 'under'):
        if not os.path.exists(os.path.join(OUT, g + '.z')): continue
        for p in load_parts(g):
            v = vv(p['solid']); e = np.linalg.svd(v - v.mean(0), full_matrices=False)[2]; L = tuple(int(round(x / 2.)) for x in np.ptp(v @ e.T, axis=0)); seen[p['kind'], p['material']][L[0], int(round(p['solid'].volume() / max(60., p['solid'].volume() * .01)))] += 1
    with open(os.path.join(MAKE, 'unique.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['kind', 'material', 'number', 'different (about)']); [w.writerow([*a, sum(c.values()), len(c)]) for a, c in sorted(seen.items())]
    print({a[0]: (sum(c.values()), len(c)) for a, c in seen.items()})


if __name__ == '__main__': main()
