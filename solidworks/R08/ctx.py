"""Shared R06 geometry for every R08 script. Read only: nothing here writes to R04, R05 or R06.

    from ctx import *

Millimetres, world axes, z up. k is a panel name such as 'C001'.
N[k]      3 corners of the full facet (its edges are the seam lines and tube lines)
R[k]      rows x, y, z of the panel frame. z may point down: use up[k] for the outward/up normal sign
polys[k]  R06 panel outline (shapely, local xy). panels[k] is that outline as a 25 mm solid
world(k, xy), local(k, xyz)      local xy at mid-plane <-> world
direct    {(k, l): seam line, 2 points}   194 open seams that carry clamps
closed    {(k, l): line}                  40 panel pairs with a tube between them
lines, rads, beams     17 tube centre lines, radii, solids; plates = 6 foot plates
"""
import os, sys
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')      # one thread per worker: saves 1 GB of memory each
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
_cwd = os.getcwd()
os.chdir(os.path.join(HERE, '..', 'R06')); sys.path.insert(0, os.getcwd())
from common import *
import seams as r06seams
loadm_r06 = lambda n: {a: [(t, mload(m)) for t, m in b] for a, b in json.load(open(os.path.join(HERE, "..", "R06", n + ".json"))).items()}
links = read('links'); order = json.load(open(os.path.join(HERE, 'mount.json'))); spec06 = read('finalspec')
collars = loadm('mounted')
os.chdir(_cwd)
# Two crown seams that carry no R06 clamp: each is one edge of both panels.
extra = {('C021', 'C030'): N['C030'][[1, 2]], ('C023', 'C032'): N['C032'][[0, 1]]}
# Outward side of each panel: spread one consistent side over the whole skin, start from a crown panel.
# This matters for the vertical panels, where z of the normal says nothing.
def _outward():
    side = lambda k, e: next(1 if j == (i + 1) % 3 else -1 for i in range(3) for j in range(3) if i != j
                             and norm(N[k][i] - e[0]) < 260 and norm(N[k][j] - e[1]) < 260)
    near = defaultdict(list)
    for (k, l), e in list(pairs.items()) + list(extra.items()):
        try: near[k].append((l, -side(k, e) * side(l, e))); near[l].append((k, -side(k, e) * side(l, e)))
        except StopIteration: pass
    turn = {}; todo = []
    for s0 in ks:                                    # islands are joined by tubes or the light slit
        if s0 in turn or abs(R[s0][2][2]) < .5: continue
        turn[s0] = 1. if R[s0][2][2] > 0 else -1.; todo.append(s0)
        while todo:
            k = todo.pop()
            for l, f in near[k]:
                if l not in turn: turn[l] = turn[k] * f; todo.append(l)
                elif turn[l] != turn[k] * f: raise ValueError(('sides disagree', k, l))
    return turn


up = _outward()
OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)


# ---- shared file format -------------------------------------------------------------------------
# A part is a dict: id, kind, panels (list), material, solid (Manifold). Extra plain values are kept.
import zlib
DENSITY = {'aluminium': 2700., 'polycarbonate sheet 16': 2700. / 16, 'polycarbonate 2': 1200., 'EPDM': 1200.,
           'steel': 7850., 'stainless': 7900., 'concrete': 2300.}      # kg/m3; the 16 mm multiwall sheet is 2.7 kg/m2


def save(group, parts):
    """Write out/<group>.z . Every solid must be one valid closed body."""
    rows = []
    for p in parts:
        m = p['solid']; assert not m.is_empty() and m.volume() > 0, (p['id'], 'empty', m.status())
        assert p['material'] in DENSITY, p['material']
        rows.append({**{a: b for a, b in p.items() if a != 'solid'}, 'mesh': mm(m)})
    assert len({r['id'] for r in rows}) == len(rows), 'double id'
    with open(os.path.join(OUT, group + '.z'), 'wb') as f: f.write(zlib.compress(json.dumps(rows).encode(), 1))
    print(group, len(rows), dict(Counter(r['kind'] for r in rows)))


def load_parts(group):
    with open(os.path.join(OUT, group + '.z'), 'rb') as f: rows = json.loads(zlib.decompress(f.read()))
    for r in rows: r['solid'] = mload(r.pop('mesh'))
    return rows


def to_local(k, m):
    """Solid m in the frame of panel k: x, y in the panel, z along the OUTWARD normal, 0 at mid-plane."""
    x, y, z = R[k]; o = N[k][0]
    if up[k] < 0: x, y, z = y, x, -z
    A = np.array([x, y, z]); return m.transform(np.c_[A, -A @ o])


def flat(k, xy):
    """R06 local xy -> xy used by to_local."""
    xy = np.asarray(xy); return xy[..., ::-1] if up[k] < 0 else xy


def few(most, gb=1.1):
    """Workers for a Pool: at most `most`, and no more than the free memory holds. More workers than that swap, and take far longer."""
    import ctypes
    class S(ctypes.Structure): _fields_ = [('n', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(c, ctypes.c_ulonglong) for c in 'abcdefg']
    q = S(); q.n = ctypes.sizeof(q); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(q)); return max(1, min(most, int(q.b / 2 ** 30 / gb)))
