"""Drains, group `drains`: per foot one Channel (concrete, set in the ground, rim at z = 0) and one Grate (steel, flush on top).

Water runs down the outside face of each foot wall and drips off its sloping lower edge. Each foot gets one arm under
each of its two walls. An arm is a trough 200 mm wide outside (30 mm walls and floor, 150 mm deep). Its centreline sits
20 mm inside the wall line, so the drips from the outside face land inside it. Arms reach at least 1500 mm from the foot.
At a corner foot the two arms meet in one L. At a middle foot the plate lies between the two arms and rain also runs down
the tube onto it, so the channel closes round all four sides of the plate. The grate lies in a rebate 20 mm below the rim.
"""
from ctx import *
from itertools import product
from shapely.ops import substring

HALF, WALL, REBATE = 100., 30., 80.     # trough half width outside, wall and floor, grate half width (rebate)
DEPTH, LIP = 150., 20.                  # trough depth, grate thickness
REACH, CLEAR = 1520., 15.               # arms reach past 1500 mm from the foot; keep this much clear of the plate
OFF = -20.                              # centreline offset from the wall line (positive is outward)
OFFS = np.arange(-20., -121., -10.)     # offsets tried for a corner arm that would hit the plate


def prism(g, z0, z1):
    """Shapely polygon(s) extruded from z0 to z1, holes included."""
    parts = s.get_parts(s.orient_polygons(g))
    return CS([np.array(r.coords)[:-1] for p in parts for r in [p.exterior, *p.interiors]]).extrude(z1 - z0).translate([0, 0, z0])


def wall(k):
    """Foot point A (wall on its plate, z = 25), unit direction of the sloping lower edge, outward normal, far end C. All xy."""
    v = np.asarray(N[k], float); low = v[:, 2].argmin(); a = v[low]
    c = next(p for i, p in enumerate(v) if i != low and np.linalg.norm(p[:2] - a[:2]) > 1)
    u = c[:2] - a[:2]; u = u / np.linalg.norm(u)
    n = np.asarray(R[k][2], float)[:2] * up[k]; n = n / np.linalg.norm(n)
    assert n @ a[:2] > 0, k                  # outward is away from the roof centre
    return a[:2], u, n, c[:2]


def offset_line(k, o):
    a, u, n, _ = wall(k); return a + o * n, u


def walk(X, u, f, t_min):
    """X + t u, with t at least t_min and far enough that the end is REACH from the foot f."""
    d = X - f; b = u @ d; c = d @ d - REACH ** 2
    return X + max(t_min, -b + np.sqrt(b * b - c)) * u


def arm_end(k, o, X, f):
    """Far end of the arm of wall k that starts at X (on its offset line)."""
    _, u, n, c = wall(k)
    return walk(X, u, f, (c + o * n - X) @ u)


def corner_route(k1, k2, o1, o2, f):
    """Two arms that meet at a right angle: far end, corner, far end."""
    p1, u1 = offset_line(k1, o1); p2, u2 = offset_line(k2, o2)
    t, _ = np.linalg.solve(np.c_[u1, -u2], p2 - p1); X = p1 + t * u1
    return [arm_end(k1, o1, X, f), X, arm_end(k2, o2, X, f)]


def middle_route(kN, kS, f, plate_half, sx):
    """Two arms in one line. The channel leaves each arm before the plate, runs round its outside and joins the other arm."""
    pN, uN = offset_line(kN, OFF); pS, uS = offset_line(kS, OFF)
    y0 = plate_half[1] + HALF + CLEAR                    # clear of the plate's north and south edges
    xr = f[0] + sx * (plate_half[0] + HALF + CLEAR)     # clear of the plate's outside edge
    XN = pN + (y0 - pN[1]) / uN[1] * uN; XS = pS + (-y0 - pS[1]) / uS[1] * uS
    xi = f[0] - sx * (plate_half[0] + HALF + CLEAR)     # clear of the plate's inside edge
    return [arm_end(kN, OFF, XN, f), XN, XS, arm_end(kS, OFF, XS, f)], s.Polygon([(xr, y0), (xr, -y0), (xi, -y0), (xi, y0)]).exterior


def foot_drain(f, walls, plate):
    """Channel and grate for foot number f (index in ctx.plates), fed by the two walls."""
    fc, fh = plate
    k1, k2 = walls
    box_plate = s.box(*(fc - fh), *(fc + fh))
    _, u1, n1, _ = wall(k1); _, u2, _, _ = wall(k2)
    ring = None
    wide = lambda g, w, cap='flat': g.buffer(w, cap_style=cap, join_style='mitre', mitre_limit=10)
    if abs(u1 @ u2) < .5:                                 # corner: the walls are at a right angle
        for o1, o2 in sorted(product(OFFS, OFFS), key=lambda p: -(p[0] + p[1])):
            route = corner_route(k1, k2, o1, o2, fc)
            if wide(s.LineString(route), HALF).distance(box_plate) >= CLEAR: break
        else: raise ValueError(('corner has no clear route', walls))
        print('   corner offsets', walls, o1, o2)
    else:                                                 # middle: the walls are in one line, a ring joins the arms
        north = k1 if u1[1] > 0 else k2; south = k2 if north == k1 else k1
        route, ring = middle_route(north, south, fc, fh, np.sign(n1[0]))

    def shape(w, cut):
        """Channel shape at half width w; the far ends are cut back by `cut` (the 30 mm end walls)."""
        line = s.LineString(route)
        if ring is None: return wide(substring(line, cut, line.length - cut), w)
        A, B, C_, D = map(np.asarray, route)              # arm, ring, arm; nothing across the plate
        arms = [wide(s.LineString([p + cut * unit(q - p), q]), w) for p, q in ((A, B), (D, C_))]
        return s.union_all(arms + [wide(s.LinearRing(ring.coords), w)])

    outer = shape(HALF, 0); inner = shape(HALF - WALL, WALL); rebate = shape(REBATE, WALL)
    assert outer.distance(box_plate) >= CLEAR - .01, ('too close to plate', walls, outer.distance(box_plate))
    far = max(np.linalg.norm(np.asarray(outer.exterior.coords)[:, :2] - fc, axis=1))
    assert far >= 1500, ('arm too short', walls, far)
    channel = prism(outer, -DEPTH, 0) - prism(inner, -DEPTH + WALL, -LIP + 1) - prism(rebate, -LIP, 1)

    # slots: 10 x 50 mm, pitch 20 x 60, kept inside a 12 mm solid frame so the grate stays in one piece
    x0, y0, x1, y1 = rebate.bounds
    cells = [s.box(x, y, x + 10, y + 50) for x in np.arange(x0, x1, 20) for y in np.arange(y0, y1, 60)]
    slots = s.union_all(cells).intersection(rebate.buffer(-12))
    grate = prism(rebate, -LIP, 0) - prism(slots, -LIP - 1, 1)

    for m in (channel, grate):
        assert m.volume() > 0 and len(m.decompose()) == 1, 'not one solid'
    return channel, grate, far, outer.distance(box_plate)


if '--bay' in sys.argv: print('drains: no bay option, the first bay has no foot, so all six feet are built')

# walls per foot: each wall stands on the plate nearest its foot point A
FEET = [np.asarray(bounds(p), float).mean(0)[:2] for p in plates]
HALFS = [(np.asarray(bounds(p), float)[1] - np.asarray(bounds(p), float)[0])[:2] / 2 for p in plates]
feet = defaultdict(list)
for k in ['W%03d' % i for i in range(1, 13)]:
    a = wall(k)[0]; feet[min(range(len(plates)), key=lambda i: np.linalg.norm(a - FEET[i]))].append(k)
assert sorted(feet) == list(range(6)) and all(len(v) == 2 for v in feet.values()), dict(feet)

parts = []
for f in range(6):
    channel, grate, far, gap = foot_drain(f, sorted(feet[f]), (FEET[f], HALFS[f]))
    print('foot %d walls %s arm reach %.0f mm, clear of plate %.1f mm' % (f, feet[f], far, gap))
    base = dict(panels=sorted(feet[f]), foot=f)
    parts.append(dict(id='DR%d-CH' % f, kind='Channel', material='concrete', solid=channel, **base))
    parts.append(dict(id='DR%d-GR' % f, kind='Grate', material='steel', solid=grate, **base))
save('drains', parts)
