"""Panels as recipes for SolidWorks -> cad/panels/<panel>.json. Millimetres, panel frame: x, y in the panel, z outward, 0 at mid-plane.

    python cad_export.py [panel ...]

chains   outer edge lines of the bars, joined where two bars meet in a mitre: each chain is one weldment group
layers   every other part is a stack of flat layers [z0, z1, loops]; a loop is a polygon or a circle [cx, cy, r]
"""
from ctx import *
from multiprocessing import Pool


def loops(cs):
    out = []
    for c in cs.simplify(.002).to_polygons():
        c = np.asarray(c)
        if len(c) < 3 or abs(s.Polygon(c).area) < .3: continue
        m = (c.min(0) + c.max(0)) / 2; r = norm(c - m, axis=1)
        if len(c) >= 12 and np.ptp(r) < .02: n = len(c); out.append([*m.round(4).tolist(), round(float(r.mean()), 4)])
        else:                                                  # drop points on a straight line and slivers SolidWorks can not sketch
            c = np.array(s.Polygon(c).simplify(.004).exterior.coords)[:-1]; c = c[norm(c - np.roll(c, 1, 0), axis=1) > .02]; out.append(c.round(4).tolist())
    return out


def layers(m):
    """Solid m (panel frame) as flat layers. Neighbouring layers with the same outline become one."""
    z = np.unique(vv(m)[:, 2].round(3)); out = []
    for a, b in zip(z[:-1], z[1:]):
        if b - a < .02: continue
        cs = m.slice((a + b) / 2)
        if cs.area() < .3: continue
        if out and 0 < a - out[-1][1] < .03: a = out[-1][1]      # a gap of .01 mm would make two bodies of one part
        if out and abs(out[-1][1] - a) < .001 and (cs - out[-1][2]).area() + (out[-1][2] - cs).area() < .05: out[-1][1] = float(b); continue
        out.append([float(a), float(b), cs])
    return [[a, b, loops(cs)] for a, b, cs in out]


def recipe(k):
    mk = MAKE[k]; ps = PARTS[k]; rim = to_local(k, next(p['solid'] for p in ps if p['kind'] == 'Rim')); F = lambda a: flat(k, np.array(a, float))
    bars = {int(i): b for i, b in mk['bars'].items()}; order_ = sorted(bars); J = mk['joints']; butt = {q['before']: q['at'] for q in J if q['kind'] == 'butt' and J.index(q) in mk['split']}
    segs = []                                                    # [start, end, joins the next]
    for i in order_:
        a, b = bars[i]['plan'][:2]; joined = bars[i]['cut'][1] != 'square'
        if i in butt: segs += [[a, butt[i], False], [butt[i], b, joined]]
        else: segs.append([a, b, joined])
    start = next((n for n in range(len(segs)) if not segs[n - 1][2]), 0); segs = segs[start:] + segs[:start]; chains = [[]]
    for a, b, j in segs:
        chains[-1].append([a, b])
        if not j: chains.append([])
    chains = [c for c in chains if c]; closed_ = all(q[2] for q in segs); out = []
    for c in chains:
        pts = F([c[0][0]] + [q[1] for q in c]); out.append(pts[::-1].round(5).tolist() if up[k] < 0 else pts.round(5).tolist())      # panel on the left hand side
    outline = s.Polygon(F(mk['outline'])); bare = to_local(k, BARE[k]); blocks = []
    for b in mk['blocks']: g = s.Polygon(F(b['plan'])).buffer(.02, join_style=2) & outline.buffer(.01, join_style=2); blocks.append(layers(bare ^ poly_cs(g).extrude(30).translate([0, 0, -15])))
    clips = []
    for q in J:
        if q['kind'] != 'clipped': continue
        P = F([q['at']])[0]; clips.append(dict(at=P.tolist(), cut=[loops(poly_cs(s.Point(P).buffer(90) - outline))], plate=layers(bare ^ poly_cs((outline - outline.buffer(-2, join_style=2, mitre_limit=10)) & s.Point(P).buffer(90) & near_clip(outline, P)).extrude(30).translate([0, 0, -15]))))
    # milled after welding: pockets for the joint blocks, entry slots for the T-nuts, drain holes; then the blocks and their pins
    P_ = lambda a: F(a).round(4).tolist(); mill = dict(pockets=[P_(c['pocket']) for c in mk['cleats']], entries=[P_(e) for e in mk['entries']], drains=[[*P_([e])[0], 3.] for e in mk['weeps']], blocks=[P_(c['block']) for c in mk['cleats']], pins=[[*F([q[:2]])[0], *F([q[2:]])[0]] for c in mk['cleats'] for q in c['pins']])
    parts = [dict(id=p['id'], kind=p['kind'], material=p['material'], volume=p['solid'].volume(), layers=layers(to_local(k, p['solid'])) if p['kind'] not in ('Cleat', 'Pin') else []) for p in ps if p['kind'] != 'Rim']
    x, y, z = R[k]; o = N[k][0]
    if up[k] < 0: x, y, z = y, x, -z
    new = json.dumps(dict(id=k, chains=out, closed=bool(closed_), blocks=blocks, clips=clips, mill=mill, parts=parts, outline=F(mk['outline']).tolist(), rim_volume=rim.volume(), axes=[list(map(float, x)), list(map(float, y)), list(map(float, z))], origin=list(map(float, o)))); f = os.path.join(HERE, 'cad', 'panels', k + '.json')
    if not os.path.exists(f) or open(f).read() != new: open(f, 'w').write(new)      # a file that stays the same keeps its time: panels.sh skips that panel
    return k, len(out), len(blocks), len(clips), len(mk['entries'])


def near_clip(outline, P):
    """The short edges that cut the point of a clipped corner off."""
    v = np.array(s.orient_polygons(outline).exterior.coords); e = [s.LineString([a, b]) for a, b in zip(v[:-1], v[1:]) if norm(b - a) < 85]
    e = sorted(e, key=lambda q: q.distance(s.Point(P)))[:1]; return s.union_all(e).buffer(6) if e else s.Polygon()


def poly_cs(g):
    rings = []
    for p in s.get_parts(g):
        if p.geom_type != 'Polygon' or p.area < 1e-3: continue
        p = s.orient_polygons(p); rings += [np.array(p.exterior.coords)[:-1]] + [np.array(r.coords)[:-1] for r in p.interiors]
    return CS(rings)


def init():
    global MAKE, PARTS, BARE
    MAKE = json.load(open(os.path.join(OUT, 'make.json'))); PARTS = defaultdict(list)
    BARE = {p['panels'][0]: p['solid'] for p in load_parts('bare')}
    for p in load_parts('rims'): PARTS[p['panels'][0]].append(p)


if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'cad', 'panels'), exist_ok=True); want = sys.argv[1:] or ks
    if len(want) < 8: init(); r = [recipe(k) for k in want]; print(r)
    else:
        with Pool(few(4), init) as pool: r = pool.map(recipe, want, 6)
        print(len(r), 'panels, chains', sum(q[1] for q in r), 'blocks', sum(q[2] for q in r), 'clipped', sum(q[3] for q in r))
