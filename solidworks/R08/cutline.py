"""Cut lines: the outline of every panel as a few straight cuts, so that its rim can be made from straight bars.

The R06 outlines follow the tubes in steps of 10 to 60 mm. No shop can bend or mitre a rim round those. Here every
outline becomes a polygon inside the R06 outline with few corners and edges of at least LMIN, that still holds
  - the grip of every collar (both rubber pads) and
  - the panel edge under every seam clamp.
A panel only gets smaller, so the R06 slide-in order and all clearances to steel still hold.
"""
from ctx import *
from common import s, np
from shapely.ops import orient
GRIP = 2.5           # mm of the 14 mm deep collar grip that may be lost
LMIN = 100.          # shortest outer edge of a rim bar
CORNER = 5500.       # mm2 of panel that one corner less is worth; an inward corner costs double


def needed(k, g):
    """Points that must stay inside panel k, with what may be lost there: under the collar pads and at the seam clamps."""
    pts = []; tol = []
    for ps in collars.values():
        for t, m in ps:
            w = t.split()
            if w[0] == k and w[-1] in ('Liner', 'Slip'):
                x, y, z = R[k]; q = m.transform(np.c_[np.array([x, y, z]), -np.array([x, y, z]) @ N[k][0]])
                a = s.union_all([s.Polygon(c) for c in q.project().to_polygons()]).convex_hull & g.buffer(-.3)
                if not a.is_empty: c = list(a.convex_hull.exterior.coords); pts += c; tol += [GRIP] * len(c)
    for key, a, b, f, size in links:
        if k in (a, b):
            e = local(k, direct[a, b])[:, :2]; t = unit(e[1] - e[0]); p = e[0] + f * (e[1] - e[0])
            for d in (-30, 30):
                q = s.LineString([p + t * d - 60 * np.array([-t[1], t[0]]), p + t * d + 60 * np.array([-t[1], t[0]])]) & g
                if not q.is_empty: c = np.array(q.coords) if q.geom_type == 'LineString' else np.vstack([x.coords for x in q.geoms]); pts.append(c[norm(c - (p + t * d), axis=1).argmin()]); tol.append(1.)
    from shapely.ops import nearest_points
    core = g.buffer(-.5); return [np.array(nearest_points(core, s.Point(p))[0].coords[0]) for p in pts], tol


def cutline(k, lmin=LMIN, step=12., price=CORNER):
    """Cheapest closed path of chords through points on the R06 outline: area lost, plus a price per corner."""
    g = orient(polys[k], 1.); v = np.array(g.exterior.coords)[:-1]; must, tol = needed(k, g)
    L = norm(np.roll(v, -1, 0) - v, axis=1); i0 = int(L.argmax()); v = np.roll(v, -i0, 0); L = np.roll(L, -i0)
    start = (v[0] + v[1]) / 2; pts = [start]                    # an extra point halfway the longest edge, not a corner
    fine = lambda n: np.arange(step, n - step / 2, step)
    pts += [v[0] + (v[1] - v[0]) * x / L[0] for x in fine(L[0]) if x > L[0] / 2 and L[0] - x < 420]
    for i in range(1, len(v)):
        a, b = v[i], v[(i + 1) % len(v)]
        pts += [a + (b - a) * x / L[i] for x in [0.] + [x for x in fine(L[i]) if min(x, L[i] - x) < 420]]
    pts += [v[0] + (v[1] - v[0]) * x / L[0] for x in [0.] + [x for x in fine(L[0]) if x < L[0] / 2 and x < 420]] + [start]
    P = np.array(pts); n = len(P); gb = g.buffer(.02); s.prepare(gb)
    I, J = np.triu_indices(n, 1); D = P[J] - P[I]; ln = norm(D, axis=1)
    ok = (ln > 1e-6) & ((ln >= lmin) | (I == 0) | (J == n - 1)); ok[ok] = s.covers(gb, s.linestrings(np.stack([P[I[ok]], P[J[ok]]], 1)))
    x, y = P.T; run = np.r_[0, np.cumsum(x[:-1] * y[1:] - x[1:] * y[:-1])]          # area between the outline and each chord
    lost = abs(run[J] - run[I] + x[J] * y[I] - x[I] * y[J]) / 2
    for p, z in zip(must, tol):                                 # a needed point may not end up in the part that is cut off
        d = (D[:, 0] * (p[1] - P[I, 1]) - D[:, 1] * (p[0] - P[I, 0])) / np.maximum(ln, 1e-9); far = np.flatnonzero(ok & (J > I + 1) & (d < -z))
        if not len(far): continue
        ang = np.unwrap(np.arctan2(y - p[1], x - p[0]))         # the cut-off part goes round the point: turning number
        full = ang[J[far]] - ang[I[far]]; back_ = np.arctan2(np.sin(-full), np.cos(-full))
        ok[far[abs(full + back_) > 3]] = False
    OK = np.zeros((n, n), bool); OK[I, J] = ok; U = np.zeros((n, n, 2)); U[I, J] = D / np.maximum(ln, 1e-9)[:, None]
    A = np.zeros((n, n)); A[I, J] = lost + price * (1 + 3 * ((ln < LMIN) & (I > 0) & (J < n - 1)))
    C = np.full((n, n), np.inf); back = np.full((n, n), -1); C[0] = np.where(OK[0], A[0], np.inf)
    for j in range(1, n - 1):
        i = np.flatnonzero(np.isfinite(C[:j, j])); o = np.flatnonzero(OK[j])
        if not len(i) or not len(o): continue
        a, b = U[i, j][:, None], U[j, o][None]; cr = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]; dt = (a * b).sum(2)
        T = np.where((cr > 0) | (dt > 0), C[i, j][:, None], np.inf) + price * (cr < -1e-4); b = T.argmin(0)
        val = T[b, np.arange(len(o))]; C[j, o] = val + A[j, o]; back[j, o] = np.where(np.isfinite(val), i[b], -1)
    last = np.where(abs(U[:, n - 1] @ unit(v[1] - v[0]) - 1) < 1e-9, C[:, n - 1], np.inf); last[0] = np.inf     # ends along the line it began on
    if not np.isfinite(last).any(): return None
    path = [n - 1, int(last.argmin())]
    while path[-1] != 0: path.append(int(back[path[-1], path[-2]]))
    return orient(s.Polygon(P[path[::-1][1:-1]]).simplify(.01), 1.)


def shape(g):
    v = np.array(g.exterior.coords)[:-1]; a = v - np.roll(v, 1, 0); b = np.roll(v, -1, 0) - v
    return norm(b, axis=1), 180 - np.degrees(np.arccos(np.clip((a * b).sum(1) / norm(a, axis=1) / norm(b, axis=1), -1, 1)))


def job(k):
    """Try several prices per corner and take the outline whose rim is simplest to make: it must split in two halves."""
    from barwork import make
    best = (np.inf, 0, 0, None)
    for l in (LMIN, 70., 45., 28., 12.):
        for price in (3500., 5500., 9000., 15000.):
            g = cutline(k, l, 12. if l > 20 else 7., price)
            if g is None: break
            try: p, z = make(g)
            except AssertionError: continue
            if not z: continue
            free = z[0][0]; cost = polys[k].area - g.area + 9000 * len(p['blocks']) + 4000 * len(p['bars']) + 40000 * max(0, .15 - free) + 60 * max(0, polys[k].hausdorff_distance(g) - 70) ** 2
            if cost < best[0]: best = (cost, l, price, np.array(g.exterior.coords)[:-1].tolist())
        if best[3] and l <= LMIN and best[0] < 60000: break
    return k, best[1], best[3]


if __name__ == '__main__':
    from multiprocessing import Pool
    with Pool(few(6)) as pool: r = pool.map(job, ks, 2)
    print('no cut line', [k for k, l, g in r if g is None]); print('short edges', Counter(l for k, l, g in r))
    out = {k: s.Polygon(g) for k, l, g in r if g}; ok = list(out)
    print('corners', sorted(Counter(len(g.exterior.coords) - 1 for g in out.values()).items()))
    ang = np.concatenate([shape(out[k])[1] for k in ok]); print('angles', np.histogram(ang, [0, 15, 20, 25, 30, 35, 40, 45, 60, 90, 120, 150, 170, 180]))
    d = {k: polys[k].hausdorff_distance(out[k]) for k in ok}; ls = {k: (polys[k].area - out[k].area) / 1e6 for k in ok}
    print('lost %.2f m2 of %.1f' % (sum(ls.values()), sum(p.area for p in polys.values()) / 1e6), 'most moved', [(k, round(x)) for k, x in sorted(d.items(), key=lambda x: -x[1])[:16]])
    json.dump({k: g for k, l, g in r}, open(os.path.join(OUT, 'cutlines.json'), 'w'))
