"""Which solids are the same part, and where does each copy sit.

    kinds, place = same(list of (id, solid));  place[id] = (kind number, R, t)   with   point in roof = R @ point in part + t

A mirror twin is another part, because a real part can not be turned inside out. Copies agree within 0.05 mm.
"""
from ctx import *
from scipy.spatial import cKDTree


def sig(v): r = np.sort(norm(v - v.mean(0), axis=1)); return r


def frame(c, p, q):
    x = unit(p - c); z = np.cross(x, q - c); z = unit(z); return np.stack([x, np.cross(z, x), z], 1)


def corners(m):
    """Real corners only: points where the surface turns, each once, so that another triangulation does not matter."""
    g = m.to_mesh64(); v = np.array(g.vert_properties)[:, :3]; f = np.array(g.tri_verts).astype(int); c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); A = norm(c, axis=1); ok = A > 1e-3; n = c / np.maximum(A, 1e-12)[:, None]; fan = defaultdict(list)
    key = np.unique(np.round(v / 2e-3).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1); pos = {}
    for t in np.flatnonzero(ok):
        for a in f[t]: fan[key[a]].append(n[t]); pos[key[a]] = v[a]
    return np.array([pos[k] for k, q in fan.items() if np.linalg.matrix_rank(np.array(q), tol=.02) == 3])


def fit(A, B, tol=.05):
    """Turn and move that brings corner cloud A onto B, or None."""
    if len(A) != len(B): return None
    ca, cb = A.mean(0), B.mean(0); ra, rb = norm(A - ca, axis=1), norm(B - cb, axis=1)
    if abs(np.sort(ra) - np.sort(rb)).max() > tol: return None
    i = int(ra.argmax()); u = unit(A[i] - ca); off = norm(np.cross(A - ca, u), axis=1); j = int(off.argmax()); dij = norm(A[i] - A[j]); Fa = frame(ca, A[i], A[j]); T = cKDTree(B)
    for p in np.flatnonzero(abs(rb - ra[i]) < tol):
        for q in np.flatnonzero((abs(rb - ra[j]) < tol) & (abs(norm(B - B[p], axis=1) - dij) < 2 * tol)):
            Rm = frame(cb, B[p], B[q]) @ Fa.T; t = cb - Rm @ ca; d, at = T.query(A @ Rm.T + t)
            if d.max() < 3 * tol and len(set(at)) == len(A):
                X, Y = A - ca, B[at] - cb; U, _, Vt = np.linalg.svd(X.T @ Y); D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))]); Rm = Vt.T @ D @ U.T; t = cb - Rm @ ca
                if norm(A @ Rm.T + t - B[at], axis=1).max() < tol: return Rm, t
    return None


def same(parts, tol=.05):
    kinds = []; place = {}; bin_ = defaultdict(list)
    for i, m in parts:
        v = corners(m); vol = m.volume(); found = None
        for g in {(len(v), int(round(vol / 40)) + a) for a in (-1, 0, 1)}:
            for n in bin_[g]:
                r = fit(kinds[n][2], v, tol)
                if r and abs(kinds[n][1].volume() - vol) < 1e-3 * vol + 2: found = (n, *r); break
            if found: break
        if not found:
            c = np.round(v.mean(0), 3); found = (len(kinds), np.eye(3), c); kinds.append((i, m.translate((-c).tolist()), v - c)); bin_[len(v), int(round(vol / 40))].append(found[0])
        place[i] = found
    return kinds, place


if __name__ == '__main__':
    import time
    for g in sys.argv[1:] or ('clamps', 'under'):
        by_ = defaultdict(list)
        for p in load_parts(g): by_[p['kind']].append((p['id'], p['solid']))
        for a, ps in by_.items():
            t = time.time(); k, pl = same(ps); solid_ = dict(ps); worst = max(norm(bounds(solid_[i]) - bounds(k[n][1].transform(np.hstack([Rm, t_[:, None]]))), axis=1).max() for i, (n, Rm, t_) in pl.items()); print(g, a, len(ps), 'parts', len(k), 'different', 'box off by at most %.3f mm' % worst, '%.0f s' % (time.time() - t), flush=True)
