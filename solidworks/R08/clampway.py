"""Can every seam clamp be put on when the rails hang under the roof? check.py `mount` uses way() for all 388.

The back plate carries its rubber pads and a press nut. It comes in from the side, between the rims and the rail, and is held against the rims.
In a steep fold over a rail there is no way past the rail: there the plate waits on the rail before the two panels come; the bolt comes from above and is turned from above.
    python clampway.py      list of the clamps that have no way in, and the room under each bolt
"""
from ctx import *
import heapq
from multiprocessing import Pool
WAIT = True
QUICK = '--quick' in sys.argv
NUT = .8                                    # height of the nut under the plate as a share of the bolt size, as in clamps.py


def setup():
    """Solids that are there when the clamps go on."""
    global S_, B_, C_, TUBES, PATHS, STEP, LATE_
    LATE_ = json.load(open(os.path.join(HERE, 'late.json')))['rails']
    mo = json.load(open(os.path.join(HERE, 'mount.json'))); STEP = {i: x["step"] for i, x in mo.items()}; PATHS = {p['panels'][0]: (p['solid'], bounds(p['solid']), np.array(mo[p['panels'][0]]['slide'], float), np.array(mo[p['panels'][0]]['vector'], float)) for p in load_parts('rims') if p['kind'] == 'Rim'}
    S_ = [(p['id'], p['solid']) for p in load_parts('rims') if p['kind'] in ('Rim', 'Cleat', 'Bar')] + [(p['id'], p['solid']) for p in load_parts('under')]
    TUBES = [('tube %d' % (j + 1), b) for j, b in enumerate(beams)] + [('%s %s' % (g, t), m) for g, ps in collars.items() for t, m in ps] + [('foot', b) for b in plates]
    S_ += TUBES; B_ = np.array([bounds(m) for _, m in S_]); C_ = defaultdict(dict)
    for p in load_parts('clamps'): C_[p['link']][p['id'].replace(p['link'], '')] = p


def way(link):
    r = way_(link); own = [r_ for r_ in LATE_ if r_[5:] in ('%s-%s' % (link[1], link[2]), '%s-%s' % (link[2], link[1]))]
    return (r[0], r[1], [['before ' + own[0], 0, 0]] + r[2]) if own and r[2] else r


def way_(link):
    """(why it fails or None, free room under the bolt tip in mm, path)"""
    c = C_[link[0]]; key, k, l = link[:3]; d = int(link[4][1:]); by = {p['kind']: p['solid'] for p in c.values() if p['kind'] in ('Cap', 'Back', 'Bolt')}
    z = unit(bounds(by['Cap']).mean(0) - bounds(by['Back']).mean(0)); ax = vv(by['Bolt']); cen = ax.mean(0); e = np.linalg.svd(ax - cen, full_matrices=False)[2][0]; z = e * np.sign(e @ z)      # the bolt is the longest thing here
    t = unit(direct[k, l][1] - direct[k, l][0]); t = unit(t - z * (t @ z)); y = np.cross(z, t); low = (ax @ z).min(); top = (ax @ z).max(); o = cen - z * (cen @ z)
    disc = lambda r, a, b: M.hull_points([o + z * h + r * (np.cos(w) * t + np.sin(w) * y) for h in (a, b) for w in np.arange(24) * np.pi / 12])
    tip = low + .05 * d; body = [by['Back'], disc(.94 * d, tip, tip + NUT * d + .5)] + [p['solid'] for i, p in c.items() if p['kind'] == 'Pad' and 'Bottom' in i]; m = union(body); b0 = bounds(m)
    near = [i for i in candidates(b0 + np.array([[-220] * 3, [220] * 3]), B_, 0)]; box = M.cube([440 + float(x) for x in b0[1] - b0[0]]).translate((b0[0] - 220).tolist()); near = [(S_[i][0], S_[i][1] ^ box) for i in near]; near = [(i, q, bounds(q)) for i, q in near if q.num_tri()]; NB = np.array([q[2] for q in near]).reshape(-1, 2, 3)
    own = [r for r in LATE_ if r[5:] in ('%s-%s' % (k, l), '%s-%s' % (l, k))]      # the rail of this seam goes up last: the plate is put in its place before that
    if own: keep_ = [i for i, q in enumerate(near) if not q[0].startswith((own[0], 'Clip-' + own[0][5:]))]; tail = near; near = [near[i] for i in keep_]; NB_all, NB = NB, NB[keep_]
    def hit(v, lim=5, skip='-'):
        w = None
        for i in candidates(b0 + v, NB, 0):
            if near[i][0].startswith(skip): continue
            w = w or m.translate(v.tolist())
            if (w ^ near[i][1]).volume() > lim: return near[i][0]
    free = 60.
    for h in np.arange(0, 60, 1.):          # straight down under the bolt
        q = disc(.5 * d, low - h - 1, low - h)
        if any((q ^ (tail if own else near)[i][1]).volume() > .5 for i in candidates(bounds(q), NB_all if own else NB, 0)): free = float(h); break
    # head: a socket from above, 16 mm wider than half the bolt, 70 mm long
    q = disc(.94 * d + 3, top + .3, top + 70); w = [n for n, s_ in TUBES if (bounds(s_)[0] < bounds(q)[1]).all() and (bounds(s_)[1] > bounds(q)[0]).all() and (q ^ s_).volume() > 5]
    if w: return 'socket on the bolt head hits ' + w[0], free, None
    # way in: steps of 6 mm along and across, 1.5 mm down; done when it can drop 90 mm
    seen = set(); todo = [(0., (0, 0, 1))]; back = {(0, 0, 1): None}; why = Counter(); H = hit(-z * 1.5)
    if H: return 'back plate touches %s' % H, free, None
    for q in range(1, 28):                  # first straight pulls: down a little, then out to one side
        if hit(-z * 1.5 * q): break
        if not any(hit(-z * (1.5 * q + h)) for h in range(3, 93, 6)): return None, free, [[0, 0, q]]
        for w in np.arange(24) * np.pi / 12:
            g = np.cos(w) * y + np.sin(w) * t
            for x in range(6, 205, 6):
                v = g * x - z * 1.5 * q
                if hit(v): break
                if x % 24 == 0 and not any(hit(v - z * h) for h in range(3, 93, 6)): return None, free, [[0, 0, q], [float(g @ t) * x / 6, float(g @ y) * x / 6, q]]
    if WAIT or QUICK:                       # it waits on the rail, a little low, before the panels come: does a panel hit it on its way in?
        why = Counter()
        def meets(v, skip=None):                      # the first panel that hits the plate waiting at v on its way in
            w = m.translate(v.tolist()); bw = bounds(w)
            for i, (rim, br, sl, vec) in PATHS.items():
                if i == skip: continue
                off = np.array([sl * a / 24 + vec * b_ / 500 for a, b_ in [(0, 0)] + [(x, 0) for x in range(2, 25, 2)] + [(24, x) for x in range(4, 301, 6)]]); f = [o_ for o_ in off if (br[0] + o_ < bw[1]).all() and (br[1] + o_ > bw[0]).all()]
                if not f: continue
                lim = np.array([bw[0] - np.max(f, 0) - 2, bw[1] - np.min(f, 0) + 2]); piece = rim ^ M.cube((lim[1] - lim[0]).tolist()).translate(lim[0].tolist())
                if any((piece.translate(o_.tolist()) ^ w).volume() > 5 for o_ in f): return i
        for q in range(2, 28):
            if hit(-z * 1.5 * q, 1): break
            bad = meets(-z * 1.5 * q)
            if bad is None: return None, free, [['waits', 0, q]]
            why[bad] += 1
        for i in (k, l):                   # or a little to the side, flat under one of the two panels
            n = up[i] * R[i][2]; e_ = unit(np.cross(n, t)); e_ = e_ * np.sign(e_ @ (N[i].mean(0) - cen))
            for q in (1., 2., 3., 4.5):
                for x in range(0, 91, 6):
                    v = e_ * x - n * q
                    if hit(v, 2): break
                    if x and x % 12 == 0:
                        bad = meets(v)
                        if bad is None: return None, free, [['waits under ' + i, x, q]]
                        why[bad] += 1
        first, second = sorted((k, l), key=lambda i: STEP[i]); n = up[first] * R[first][2]; e_ = unit(np.cross(n, t)); e_ = -e_ * np.sign(e_ @ (N[first].mean(0) - cen))      # out from under the first panel, in its plane
        for q in (.7, 1.3, 2., 3., 4.5):   # or it is laid in from the open side, after the first panel and before the second
            v = -n * q
            if hit(v, 2): break
            bad = meets(v, first)
            if bad: why['then ' + bad] += 1; continue
            for x in range(6, 151, 6):
                if hit(v + e_ * x, 2, second + '-'): break
                if x % 12 == 0 and not any(hit(v + e_ * x + n * h, 2, second + '-') for h in range(4, 125, 6)): return None, free, [['waits, laid in after ' + first, x, q]]
        if QUICK or q < 3: return 'no straight way in, and no place to wait: %s' % why.most_common(2), free, None
    while todo:
        _, n = heapq.heappop(todo)
        if n in seen: continue
        seen.add(n); a, b, q = n; v = t * 6 * a + y * 6 * b - z * 1.5 * q
        if not any(hit(v - z * h) for h in range(3, 93, 6)):
            path_ = [n]
            while back[path_[-1]]: path_.append(back[path_[-1]])
            return None, free, path_[::-1]
        for da, db, dq in ((0, 1, 0), (0, -1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1)):
            w = (a + da, b + db, q + dq)
            if w in back or max(abs(w[0]), abs(w[1])) > 33 or w[2] > 40: continue
            x = hit(t * 6 * w[0] + y * 6 * w[1] - z * 1.5 * w[2])
            if x: why[x] += 1; continue
            back[w] = n; heapq.heappush(todo, (len(seen) * 0 + abs(w[0]) + abs(w[1]) + w[2] * .5, w))
        if len(seen) > 1500: break
    return 'back plate has no way in: %s' % why.most_common(3), free, None


if __name__ == '__main__':
    only = {i for i, v in json.load(open(os.path.join(HERE, 'out', 'clampway.json'))).items() if v['path'] is None} if '--failed' in sys.argv else {l[0] for l in links if any(r[5:] in ('%s-%s' % (l[1], l[2]), '%s-%s' % (l[2], l[1])) for r in json.load(open(os.path.join(HERE, 'late.json')))['rails'])} if '--late' in sys.argv else None; all_ = links; links = [l for l in links if not only or l[0] in only]
    with Pool(few(3), setup) as pool: r = pool.map(way, links, 4)
    bad = [(l[0], l[4], w) for l, (w, f, p) in zip(links, r) if w]; print('clamps', len(r), 'no way', len(bad)); [print('  ', *b) for b in bad]
    f = np.array([x[1] for x in r]); print('room under the bolt mm: least %.0f, under 5: %d, under 10: %d, free: %d' % (f.min(), (f < 5).sum(), (f < 10).sum(), (f >= 60).sum()))
    F = os.path.join(HERE, 'out', 'clampway.json'); old = json.load(open(F)) if only else {}; json.dump({**old, **{l[0]: dict(room=f, path=p) for l, (w, f, p) in zip(links, r)}}, open(F, 'w')); print('wait on the rail:', sum(bool(p and str(p[0][0]).startswith('waits')) for _, _, p in r))
