"""Flat patterns of the folded thin parts: strips, slit covers, flashings, junction covers, boots and their beds.

blank(part) -> [dict(faces={panel: shapely polygon in the flat sheet}, folds=[(line, degrees; more than 0: towards you, seen from outside)], weld=mm of open edge that meets again)]
Every part is a plate of one thickness that lies on one or more panels. Each face is measured at half thickness in the plane of its panel,
then the faces are laid out side by side over their fold lines. A cone of petals is cut open along one fold; that cut is welded.
If the petals would overlap when laid flat, the part is made of two or more blanks.
"""
from ctx import *

HEIGHT = dict(Strip=(14., 16.), Slit=(14., 16.), Flashing=(14., 16.), Cover=(17.5, 19.5), Boot=(14., 16.), Bed=(16., 17.5))
normal = {k: up[k] * R[k][2] for k in ks}


def _edges():
    """{(k, l): (middle, direction) of the common edge} for all panels that lie side by side, also with a tube between them."""
    out = {}; E = [(k, N[k][a], N[k][b]) for k in ks for a, b in combinations(range(3), 2)]; mid = np.array([(p + q) / 2 for _, p, q in E]); L = np.array([norm(q - p) for _, p, q in E])
    D = np.full((len(E), len(E)), 1e9)
    for i, (k, p, q) in enumerate(E):
        for j in np.flatnonzero(norm(mid - mid[i], axis=1) < 310):
            l, p2, q2 = E[j]
            if l != k: D[i, j] = min(max(norm(p - p2), norm(q - q2)), max(norm(p - q2), norm(q - p2)))
    best = D.min(1)
    for i, j in zip(*np.nonzero(D < 310)):                         # each edge has one partner: the nearest
        if D[i, j] < best[i] + 1 and D[i, j] < best[j] + 1:
            k, p, q = E[i]; l = E[j][0]; out[k, l] = ((mid[i] + mid[j]) / 2, unit(q - p))
    return out


edges_ = _edges(); near = defaultdict(set)
for k, l in edges_: near[k].add(l)


def frame(k):
    x, y, z = R[k]
    return (np.array([x, y, z]) if up[k] > 0 else np.array([y, x, -z])), N[k][0]


def poly(cs, least=4.):
    r = [np.asarray(c) for c in cs.to_polygons() if len(c) > 2]; ccw = [s.is_ccw(s.LinearRing(c)) for c in r]
    g = s.union_all([s.Polygon()] + [s.Polygon(c).buffer(0) for c, o in zip(r, ccw) if o]).difference(s.union_all([s.Polygon()] + [s.Polygon(c).buffer(0) for c, o in zip(r, ccw) if not o]))
    return s.union_all([s.Polygon()] + [q for q in s.get_parts(g) if q.area > least])


def layer_of(p): return HEIGHT['Boot' if p['id'].startswith('Boot') else p['kind']]


def fold(k, l, h):
    """Fold line of the layers at height h on panels k and l: point, direction, angle. Nearly flat folds lie on the common edge."""
    a, b = normal[k], normal[l]; t = np.cross(a, b); mid, e = edges_[k, l]; ang = float(np.degrees(np.arctan2(norm(t), a @ b)))
    if norm(t) < .1: return mid + unit(a + b) * h, e, ang
    t = unit(t); return np.linalg.solve([a, b, t], [a @ N[k][0] + h, b @ N[l][0] + h, t @ mid]), t, ang


def faces(p):
    """{panel: polygon at half thickness, in the flat frame of that panel}"""
    z0, z1 = layer_of(p); h = (z0 + z1) / 2; m = p['solid']; who = set(p['panels']) | {l for k in p['panels'] for l in near[k]}; who = sorted(who | {l for l in ks if norm(N[l] - bounds(m).mean(0), axis=1).min() < 250}) if p['id'].startswith('Boot') else sorted(who); out = {}
    for k in who:
        A, o = frame(k); q = m.transform(np.c_[A, -A @ o]); b = bounds(q).T[2]
        if b[0] > h or b[1] < h: continue
        g = poly(q.slice(h - .35 * (z1 - z0))) & poly(q.slice(h)) & poly(q.slice(h + .35 * (z1 - z0)))
        if g.area > 10: out[k] = g
    want = m.volume() / (z1 - z0); one = max(out, key=lambda k: out[k].area, default=None)
    if one and abs(out[one].area / want - 1) < (.06 if p['id'].startswith('Boot') else .02): return {one: out[one]}          # it lies on one panel only
    def side(k, l):                                                # the half of plane k that ends at the fold with l
        f = fold(k, l, h)
        A, o = frame(k); a, t = A[:2] @ (f[0] - o), unit(A[:2] @ f[1]); n = np.array([-t[1], t[0]]); inw = A[:2] @ (N[k].mean(0) - f[0])
        if n @ inw < 0: n = -n
        return s.Polygon([a - t * 9e3, a + t * 9e3, a + t * 9e3 + n * 9e3, a - t * 9e3 + n * 9e3])
    for k in list(out):
        for l in who:
            if l in near[k] and (l in out or not p['id'].startswith('Boot')):
                w = side(k, l)
                if w is not None: out[k] = out[k] & w.buffer(.02)
        out[k] = s.union_all([s.Polygon()] + [g for g in s.get_parts(out[k]) if g.geom_type == 'Polygon' and g.area > 12])
        if out[k].is_empty: del out[k]
    return out


def blank(p):
    F = faces(p); z0, z1 = layer_of(p); h = (z0 + z1) / 2; left = set(F); links_ = {}
    def seg(k, l):                                                 # the fold line in the frame of k, as far as both faces touch it
        f = fold(k, l, h); A, o = frame(k)
        a, t = A[:2] @ (f[0] - o), unit(A[:2] @ f[1]); L = s.LineString([a - t * 9e3, a + t * 9e3]); A2, o2 = frame(l); a2, t2 = A2[:2] @ (f[0] - o2), unit(A2[:2] @ f[1]); L2 = s.LineString([a2 - t2 * 9e3, a2 + t2 * 9e3])
        u = L & F[k].buffer(.4); v = L2 & F[l].buffer(.4); iv = lambda g, a_, t_: s.union_all([s.LineString([(0, 0), (0, 0)])] + [s.LineString([((np.array(c.coords[0]) - a_) @ t_, 0), ((np.array(c.coords[-1]) - a_) @ t_, 0)]) for c in s.get_parts(g) if c.length > 1])
        c = iv(u, a, t) & iv(v, a2, t2)
        if c.length < 4: return None
        sign = 1 if (normal[k] @ (N[l].mean(0) + normal[l] * h - f[0])) > 0 else -1      # 1: the other face rises towards you, seen from outside
        x0, _, x1, _ = c.bounds; return s.LineString([a + t * x0, a + t * x1]), sign * f[2], c.length
    for k in F:
        for l in F:
            if k < l and l in near[k]:
                e = seg(k, l)
                if e and len(e) == 3: links_[k, l] = links_[l, k] = e[2]
    out = []
    while left:
        root = max(left, key=lambda k: F[k].area); left.discard(root); T = {root: np.eye(3)}; lay = {root: F[root]}; folds = []; used = set()
        while True:
            c = sorted(((links_[a, b], a, b) for a, b in links_ if a in lay and b in left), reverse=True); done = True
            for L_, a, b in c:
                f = fold(a, b, h); A, o = frame(a); B, o2 = frame(b); pa, ta = A[:2] @ (f[0] - o), unit(A[:2] @ f[1]); pb, tb = B[:2] @ (f[0] - o2), unit(B[:2] @ f[1])
                r = np.array([[ta[0], -ta[1]], [ta[1], ta[0]]]) @ np.array([[tb[0], tb[1]], [-tb[1], tb[0]]]); X = np.eye(3); X[:2, :2] = r; X[:2, 2] = pa - r @ pb; X = T[a] @ X
                g = s.transform(F[b], lambda q: q @ X[:2, :2].T + X[:2, 2])
                if sum((g.buffer(-.1) & y.buffer(-.1)).area for y in lay.values()) > 3: continue
                T[b] = X; lay[b] = g; left.discard(b); e = seg(a, b); folds.append((s.transform(e[0], lambda q: q @ T[a][:2, :2].T + T[a][:2, 2]), e[1], a, b)); used |= {(a, b), (b, a)}; done = False; break
            if done: break
        out.append(dict(faces=lay, folds=folds, weld=sum(v for (a, b), v in links_.items() if a < b and a in lay and b in lay and (a, b) not in used), rest=sum(v for (a, b), v in links_.items() if a in lay and b not in lay)))
    return out


def sheet_volume(p): z0, z1 = layer_of(p); return sum(g.area for g in faces(p).values()) * (z1 - z0)


FLAT = lambda p: p['kind'] in ('Strip', 'Slit', 'Flashing') or p['id'].startswith(('Cover-', 'Boot-'))

if __name__ == '__main__':
    from multiprocessing import Pool
    ps = [p for p in load_parts('covers') if FLAT(p) and (len(sys.argv) < 2 or p['id'].startswith(sys.argv[1]))]; tag = lambda p: 'Boot' if p['id'].startswith('Boot') else p['kind']
    st = defaultdict(list)
    for p in ps:
        try: b = blank(p); v = sum(g.area for x in b for g in x['faces'].values()) * (layer_of(p)[1] - layer_of(p)[0]); st[tag(p)].append((abs(1 - v / p['solid'].volume()), len(b), p['id'], sum(x['weld'] for x in b), round(p['solid'].volume())))
        except Exception as e: st[tag(p)].append((9, 0, p['id'], repr(e)[:90], 0))
    for t, v in st.items(): print(t, len(v), 'blanks', Counter(x[1] for x in v), 'volume off', [(round(x[0], 3),) + x[1:] for x in sorted(v, key=lambda x: -x[0])[:6]])
