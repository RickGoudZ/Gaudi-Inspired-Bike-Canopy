"""Mounting order -> mount.json   {panel: step, slide, vector, side}

1. Frame, collars, joints, hangers and most rails with their clips are welded and painted before the first panel comes.
2. Panels come along `vector` (500 mm) and slide 24 mm into their collars along `slide`: from above, or from below where a canopy
   tube lies over the panel. The panel moves with its fins.
3. The rails in late.json have bolted ends. They go up last, from below, with their clips.
The script finds the order backwards: start with the finished roof and take away panels, one that can move out freely at a time.

    python mount.py            all panels, about 6 minutes     python mount.py C029 F014   only the ways out of these
late.json: rails (bolted ends), turn (studs whose notch looks the other way, see studs.py), shift (clips moved along their seam, mm, so that the stud fits), clear (panel: slide, vector; under.py keeps the joints out of that way), no_hanger (hangers left out).
"""
from ctx import *
from multiprocessing import Pool
import time
NEAR = 14; T0 = time.time()
STEPS = [(a, 0.) for a in (4., 12., 24.)] + [(24., b) for b in (6., 14., 25., 45., 75., 120., 190., 300., 500.)]
FINE = [(float(a), 0.) for a in range(3, 25, 3)] + [(24., float(b)) for b in range(4, 501, 8)]      # the final word on a way: no gap a 25 mm plate or a 16 mm bar could hide in


LATE = json.load(open(os.path.join(HERE, 'late.json')))
def late(i): return i in LATE['rails'] or i.startswith('Clip-') and any(i.startswith('Clip-' + r[5:] + '-') for r in LATE['rails'])


def load():
    global OBS, OB, PAN, PB
    OBS = [('tube', b) for b in beams] + [('collar', m) for ps in collars.values() for t, m in ps if 'Liner' not in t and 'Slip' not in t and 'Bedding' not in t]
    for p in load_parts('under'):
        if p['kind'] in ('Rail', 'Node', 'Clip', 'Hanger') and not late(p['id']) and p['id'] not in LATE['no_hanger']: OBS.append((p['id'], p['solid']))
    OB = np.array([bounds(m) for _, m in OBS]); parts = defaultdict(list)
    for p in load_parts('rims'):
        if p['kind'] in ('Rim', 'Bar'): parts[p['panels'][0]].append(p)
    O = json.load(open(os.path.join(OUT, 'outlines.json'))); PAN = {}
    for k in ks:                                                 # the panel as a plate, 0.1 mm thin on every side: touching is not hitting
        g = s.Polygon(O[k]).buffer(-.1, join_style=2); x, y, z = R[k]; c = CS([np.array(s.orient_polygons(g).exterior.coords)[:-1]]).extrude(24.8)
        PAN[k] = union([trans(c, N[k][0] - 12.4 * z, x, y, z)] + [p['solid'] for p in parts[k] if p['kind'] == 'Bar'])
    PB = {k: bounds(m) for k, m in PAN.items()}


def paths(k, side):
    z = side * up[k] * R[k][2]; x, y = R[k][0], R[k][1]; ang = np.radians(np.arange(0, 360, 15)); q = json.load(open(os.path.join(HERE, '..', 'R06', 'order.json')))[k]; sl0, v0 = np.array(q['slide'], float), np.array(q['vector'], float)
    first = [LATE['clear'][k]] if k in LATE['clear'] else []; first = [(np.array(a), [500 * unit(np.array(b) + 500 * f * (np.cos(w) * x + np.sin(w) * y)) for f, n in ((0, 1), (.02, 8), (.05, 8)) for w in np.arange(n) * 2 * np.pi / n]) for a, b in first if np.array(b) @ z > 0]
    outs = ([v0] if v0 @ z > 100 else []) + [500 * unit(z + f * (np.cos(a) * x + np.sin(a) * y)) for f, m in ((0, 1), (.4, 6), (1., 8), (2.2, 8)) for a in np.arange(m) * 2 * np.pi / m]
    return first + [(sl, outs) for sl in [sl0] + [24 * (np.cos(a) * x + np.sin(a) * y) for a in ang]]


def clash(m, box, d, obst, B, own=.4):
    b = box + d; near = np.flatnonzero((B[:, 0] < b[1]).all(1) & (B[:, 1] > b[0]).all(1)); w = m.translate(d.tolist())
    for i in near:
        if (w ^ obst[i]).volume() > own * 5: return int(i)
    return -1


def job(k):
    """Free ways out past the steel, and for each the panels that stand in it. No way at all: the best one past tubes and collars only, with what blocks it."""
    m, box = PAN[k], PB[k]; near = np.flatnonzero((OB[:, 0] < box[1] + 560).all(1) & (OB[:, 1] > box[0] - 560).all(1)); near = np.array(sorted(near, key=lambda i: OBS[i][0] not in ('tube', 'collar'))); hard = sum(OBS[i][0] in ('tube', 'collar') for i in near)
    zone = M.cube((box[1] - box[0] + 1110).tolist()).translate((box[0] - 555).tolist()); ob = [OBS[i][1] ^ zone for i in near]; B = np.array([bounds(o) if o.num_tri() else [[1e9] * 3, [-1e9] * 3] for o in ob]);      # only the part near by: much faster
    nb = [l for l in ks if l != k and (PB[l][0] < box[1] + 560).all() and (PB[l][1] > box[0] - 560).all()]; pm = [PAN[l] for l in nb]; pb = np.array([PB[l] for l in nb]); out = []; half = []
    for side in (1, -1):
        for sl, outs in paths(k, side):
            if any(clash(m, box, sl * a / 24, ob[:hard], B[:hard]) >= 0 for a in (4., 12., 24.)): continue
            soft = {clash(m, box, sl * a / 24, ob[hard:], B[hard:]) for a in (4., 12., 24.)} - {-1}
            for v in outs:
                if soft and len(half) > 40 or any(clash(m, box, sl + v * b / 500, ob[:hard], B[:hard]) >= 0 for a, b in STEPS[3:]): continue
                w = soft | ({clash(m, box, sl + v * b / 500, ob[hard:], B[hard:]) for a, b in STEPS[3:]} - {-1})
                if w: half.append((len(w), sorted(OBS[near[hard + i]][0] for i in w), sl.tolist(), v.tolist(), side)); continue
                if any(clash(m, box, sl * a / 24 + v * b / 500, ob, B) >= 0 for a, b in FINE): continue
                block = set()
                for a, b in FINE[::2] + FINE[-1:]:
                    d = sl * a / 24 + v * b / 500; bb = box + d; w = m.translate(d.tolist())
                    for i in np.flatnonzero((pb[:, 0] < bb[1]).all(1) & (pb[:, 1] > bb[0]).all(1)):
                        if nb[i] not in block and (w ^ pm[i]).volume() > 2: block.add(nb[i])
                out.append((sl.tolist(), v.tolist(), side, sorted(block)))
                if not block or len(out) >= NEAR: return k, out, []
    return k, out, sorted(half, key=lambda q: q[0])[:1]


if __name__ == '__main__':
    want = [a for a in sys.argv[1:] if a in ks] or ks
    with Pool(few(5, .8), load) as pool: r = pool.map(job, want, 3)
    ways = {k: o for k, o, _ in r}; none = [(k, w) for k, o, w in r if not o]; print('no free way past the steel:', len(none)); print('\n'.join('   %s %s' % (k, [(q[1], 'above' if q[4] > 0 else 'below') for q in w]) for k, w in none))
    json.dump({k: w for k, w in none}, open(os.path.join(HERE, 'loop', 'mount_stuck.json'), 'w'))
    print('from below', sorted(k for k, o in ways.items() if o and o[0][2] < 0), 'time %.0f' % (time.time() - T0))
    if len(want) == len(ks):
        left = set(ks); order_ = []
        while left:
            pick = [(k, next(w for w in ways[k] if not set(w[3]) & left)) for k in sorted(left) if any(not set(w[3]) & left for w in ways[k])]
            if not pick: break
            for k, w in pick: order_.append((k, w)); left.discard(k)
        print('taken out', len(order_), 'stuck', sorted(left)[:40])
        json.dump({k: dict(step=len(order_) - i, slide=w[0], vector=w[1], side=w[2]) for i, (k, w) in enumerate(order_)}, open(os.path.join(HERE, 'mount.json'), 'w'), indent=0)
