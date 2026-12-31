"""How the rim of a panel is made: straight bars, corner blocks and the two bolted corners.

    pieces(g)  -> dict(v, bars, blocks, joints)      g: panel outline, local xy

One extruded bar (47 x 25) makes every rim.
Bar      saw cut at both ends: on the mitre between two bars, or square against a block. Plan: 4 points, outer edge first
Clipped  a mitred corner whose point is cut off (at most CLIP mm) and closed with a welded 2 mm plate
Block    a corner too sharp for a mitre saw (under 40 degrees) or with short edges: milled from 25 mm plate, same outside shape
Joint    a place where the ring can be split: a mitre, the end of a bar on a block, or (four panels) halfway a bar. The ring is made as two welded halves that slide over the edges of the finished
         sheet pack from two sides. Two joints are bolted with cleats, all other corners are welded before the sheets go in.
"""
from ctx import *
from common import s, np
WIDE = 47.           # width of the bar in plan
MITRE = 40.          # sharpest corner that is mitred: the saw blade then stands at 20 degrees to the bar
LMIN = 85.           # a shorter edge is milled as part of a block
NET = 60.            # shortest inner length of a bar
OPEN = -.01          # sliding along a bar is fine: the pocket has 7 mm room. Below 0 the sheet would run into the bar
CLEAT = 70.          # leg length of a cleat, shorter on a short bar
CLIP = 32.           # most that is cut off the point of a mitred corner

cross2 = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def inset(g, d): return g.buffer(-d, join_style=2, mitre_limit=10) if d else g


def pieces(g, butt=False):
    v = np.array(s.orient_polygons(g).exterior.coords)[:-1]; n = len(v); t = np.roll(v, -1, 0) - v; L = norm(t, axis=1); t = t / L[:, None]; q = np.c_[-t[:, 1], t[:, 0]]      # q points inward
    turn = np.degrees(np.arctan2(cross2(np.roll(t, 1, 0), t), (np.roll(t, 1, 0) * t).sum(1)))         # at vertex i, between edge i-1 and edge i
    band = g.difference(inset(g, WIDE)).buffer(.05, join_style=2); s.prepare(band); short = L < LMIN
    while True:
        assert (~short).sum() >= 2, 'nearly all edges are short'
        x0, x1 = np.zeros(n), np.zeros(n); end = np.full((n, 2), None, object); long_ = np.flatnonzero(~short); clusters = []; tip = {}
        for a, i in enumerate(long_):                               # from long edge i to the next long edge j
            j = long_[(a + 1) % len(long_)]; m = [(i + 1 + u) % n for u in range((j - i - 1) % n + 1)]; th = 180 - turn[m].sum()
            if len(m) == 1 and th >= MITRE: x1[i] = x0[j] = max(0, WIDE / np.tan(np.radians(th / 2))); end[i, 1] = end[j, 0] = 'mitre'; continue
            if th >= MITRE and len(m) > 1:                          # do both bars reach the sharp corner, but for a small point?
                P = v[i] + t[i] * (cross2(v[j] - v[i], t[j]) / cross2(t[i], t[j])); a_, b_ = (P - v[(i + 1) % n]) @ t[i], (v[j] - P) @ t[j]
                deep = max(0, max(-cross2(unit(v[j] - v[(i + 1) % n]), v[u] - v[(i + 1) % n]) for u in m)) + s.LineString([v[(i + 1) % n], v[j]]).distance(s.Point(P)); r = WIDE / np.tan(np.radians(th / 2)); inn = P - t[i] * r + q[i] * WIDE
                if a_ > 0 and b_ > 0 and deep <= CLIP and inset(g, WIDE).boundary.distance(s.Point(inn)) < .5: x1[i] = r - a_; x0[j] = r - b_; end[i, 1] = end[j, 0] = 'clipped'; tip[i, 1] = tip[j, 0] = P; continue
            clusters.append((i, j, th))
            c_ = cross2(t[i], t[j]); inn = v[i] + q[i] * WIDE + t[i] * (cross2(v[j] + q[j] * WIDE - v[i] - q[i] * WIDE, t[j]) / c_) if c_ > .1 else None      # inner corner of the block
            for e, back in ((i, 1), (j, 0)):                        # square cut, as near to the corner as the full bar fits
                x = max(0., (L[e] - (inn - v[e]) @ t[e] if back else (inn - v[e]) @ t[e])) if inn is not None else 0.
                for x in np.arange(x, max(x, L[e]) + 1, 1.):
                    p = v[(e + 1) % n] - t[e] * x if back else v[e] + t[e] * x; w = t[e] * (-6 if back else 6)
                    if s.covers(band, s.Polygon([p, p + w, p + w + q[e] * WIDE, p + q[e] * WIDE])): break
                (x1 if back else x0)[e] = x; end[e, 1 - (not back)] = 'square'
        thin = (~short) & (L - x0 - x1 < NET)
        if not thin.any(): break
        short = short | thin
    bars, left = {}, g.difference(inset(g, WIDE))
    for i in long_:
        a, b = v[i], v[(i + 1) % n]; cut0, cut1 = end[i]
        c0, c1 = cut0 != 'square', cut1 != 'square'; o0 = tip.get((i, 0), a) if c0 else a + t[i] * x0[i]; o1 = tip.get((i, 1), b) if c1 else b - t[i] * x1[i]
        lt = long_[list(long_).index(i) - 1]; nx = long_[(list(long_).index(i) + 1) % len(long_)]
        bend = lambda e, f: float(np.degrees(np.arctan2(cross2(t[e], t[f]), t[e] @ t[f])))
        # at an inward corner the mitre runs the other way: the inside of the bar is the longer side
        r0 = WIDE * np.tan(np.radians(bend(lt, i) / 2)) if c0 else 0.; r1 = WIDE * np.tan(np.radians(bend(i, nx) / 2)) if c1 else 0.
        plan_ = np.array([o0, o1, o1 + q[i] * WIDE - t[i] * r1, o0 + q[i] * WIDE + t[i] * r0]); left = left.difference(s.Polygon(plan_).buffer(.03, join_style=2))
        ang = lambda c, th: (180 - abs(th)) / 2 if c else 90.                              # between blade and bar axis
        bars[int(i)] = dict(plan=plan_, cut=(cut0, cut1), angle=(float(ang(c0, bend(lt, i))), float(ang(c1, bend(i, nx)))), length=float(max(norm(o1 - o0), norm(plan_[2] - plan_[3]))), normal=q[i], dir=t[i])
    blocks = []
    for i, j, th in clusters:
        near = v[(i + 1) % n]; p = [b for b in s.get_parts(left) if b.area > 20 and b.distance(s.Point(near)) < 1]
        assert len(p) == 1, ('block', len(p)); blocks.append(dict(plan=p[0].buffer(.03, join_style=2), before=int(i), after=int(j), angle=float(th)))
    assert abs(left.area - sum(b['plan'].buffer(-.03, join_style=2).area for b in blocks)) < 40, 'part of the rim is in no piece'
    joints = []                                                    # (kind, long edge before, long edge after, point): order round the ring
    for a, i in enumerate(long_):
        j = long_[(a + 1) % len(long_)]
        if butt and min(norm(bars[int(i)]['plan'][1] - bars[int(i)]['plan'][0]), norm(bars[int(i)]['plan'][2] - bars[int(i)]['plan'][3])) > 600: joints.append(('butt', int(i), int(i), bars[int(i)]['plan'][:2].mean(0)))
        if end[i, 1] != 'square': joints.append((end[i, 1], int(i), int(j), tip.get((j, 0), v[j])))
        else:
            b = next(x for x in range(len(blocks)) if blocks[x]['before'] == i)
            joints += [('end', int(i), -1 - b, bars[int(i)]['plan'][1]), ('start', -1 - b, int(j), bars[int(j)]['plan'][0])]
    return dict(v=v, t=t, q=q, L=L, bars=bars, blocks=blocks, joints=joints, long=[int(i) for i in long_])


def way(p, items):
    """Best direction to slide the sheet pack out of these pieces, and how freely (0 = stuck, 1 = straight out)."""
    nn = []
    for i in items:
        if i >= 0: nn.append(p['q'][i])
        else:                                                      # a block holds the sheet along all outline edges between its two bars
            b = p['blocks'][-1 - i]; e = (b['before'] + 1) % len(p['v']); nn += [p['q'][b['before']], p['q'][b['after']]]
            while e != b['after']: nn.append(p['q'][e]); e = (e + 1) % len(p['v'])
    a = np.radians(np.arange(0, 360, 1.)); d = np.c_[np.cos(a), np.sin(a)]; w = (d @ np.array(nn).T).min(1); return d[w.argmax()], float(w.max())


def halves(p, a, b):
    """The pieces between joint a and joint b, and the rest."""
    order_ = [];
    for kind, i, j, _ in p['joints']: order_.append(j)              # the piece that starts at each joint
    A = order_[a:b]; return A, order_[b:] + order_[:a]


def inner_length(p, i): q = p['bars'][i]['plan']; return min(norm(q[1] - q[0]), norm(q[2] - q[3]))


def leg_room(p, x):
    """How far the leg of the joint block can run straight into the solid corner block of joint x."""
    kind, i, j, P = p['joints'][x]
    if i >= 0 and j >= 0: return 1e3
    t, q = p['t'], p['q']; o = i if i >= 0 else j; sg = -1 if i < 0 else 1; c = P + q[o] * 10; edge = s.Polygon(p['v']).buffer(-3, join_style=2, mitre_limit=10).exterior
    outer = min(s.LineString([c + q[o] * w + t[o] * sg * .5, c + q[o] * w + t[o] * sg * 300]).intersection(edge).distance(s.Point(c + q[o] * w)) for w in (0, 6.5))      # the edge may bend a little here
    pocket = s.Polygon(p['v']).buffer(-20, join_style=2, mitre_limit=10); cut = s.LineString([c + q[o] * 8.5 + t[o] * sg * .5, c + q[o] * 8.5 + t[o] * sg * 300]).intersection(pocket)      # nor into the pocket of the sheet
    return outer if cut.is_empty else min(outer, cut.distance(s.Point(c + q[o] * 8.5)) - 2)


def make(g):
    """pieces and splits of an outline. Only where no corner will do, a bar is cut halfway ('butt')."""
    p = pieces(g); z = splits(p)
    if not z: p = pieces(g, True); z = splits(p)
    return p, z


def splits(p):
    """All pairs of joints where the ring can be split, best first: [(free, a, b)]."""
    out = []; J = p['joints']
    def fits(x):                                                   # room for the legs of the cleat
        kind, i, j, _ = J[x]; return leg_room(p, x) > 38 and all(inner_length(p, e) > 62 for e in (i, j) if e >= 0)
    ok = [x for x in range(len(J)) if fits(x)]
    for a, b in combinations(ok, 2):
        if J[a][0] == J[b][0] == 'butt' and J[a][1] == J[b][1]: continue
        A, B = halves(p, a, b)
        if not [i for i in A if i >= 0] or not [i for i in B if i >= 0]: continue
        f = min(way(p, A)[1], way(p, B)[1])
        if f > OPEN: out.append((f, a, b))
    return sorted(out, key=lambda x: -min(x[0], .5) - .2 * sum(J[y][0] in ('mitre', 'clipped') for y in x[1:]) + .2 * sum(J[y][0] == 'butt' for y in x[1:]))


if __name__ == '__main__':
    O = json.load(open(os.path.join(OUT, sys.argv[1] if len(sys.argv) > 1 else 'cutlines.json'))); nb = Counter(); bl = []; bad = []; sp = []; joints = Counter(); lens = []
    for k in ks:
        try: p, z = make(s.Polygon(O[k]))
        except AssertionError as e: bad.append((k, str(e))); continue
        nb[len(p['bars'])] += 1; bl += [(b['plan'].area / 100, k, round(b['angle'])) for b in p['blocks']]; lens += [b['length'] for b in p['bars'].values()]
        if not z: bad.append((k, 'cannot be split')); continue
        sp.append((z[0][0], k, len(z))); joints[tuple(sorted(p['joints'][x][0] for x in z[0][1:]))] += 1
    print('bars per panel', sorted(nb.items()), 'bars', len(lens), 'shortest %.0f longest %.0f total %.0f m' % (min(lens), max(lens), sum(lens) / 1000)); print('blocks', len(bl), 'largest cm2', sorted(bl)[-5:]); print('bad', bad); print('tightest slide', sorted(sp)[:8]); print(joints)
