"""The 388 seam clamps on the R07 rims (BUILD.md section 2) -> out/clamps.z

seam07 is r06seams.seam with: the R07 outlines, the bolt size given, the top plate 3.5 mm higher (so the
bolt is 3.5 mm longer) and a rubber bed between the strip and that plate. Pads and everything below the panel
are unchanged. rims.py uses it too; the bolt stays the last item.
"""
from ctx import *
from common import s, np
contact, coords = r06seams.contact, r06seams.coords
KIND = {'Pad': ('Pad', 'EPDM'), 'Bed': ('Bed', 'EPDM'), 'Cap': ('Cap', 'aluminium'), 'Back': ('Back', 'aluminium'), 'Bolt': ('Bolt', 'stainless')}


def use_outlines(outlines):
    """Point contact() at the R07 outlines: {panel: local xy}."""
    for k, q in outlines.items(): r06seams.pts[k] = world(k, q)


def seam07(k, l, e, frac, dia, slabs=None, width=48):
    """[(tag, solid)] of one clamp, or a string saying why it cannot be made. slabs: panels for the pad bearing check."""
    t = unit(e[1] - e[0]); p = e[0] + frac * (e[1] - e[0])
    u = np.cross(R[k][2], R[l][2])
    if norm(u) > 1.e-7 and abs(unit(u) @ t) > .999: t = unit(u) * np.sign(u @ t)
    else: t = unit(t - (t @ R[k][2]) * R[k][2])
    v = [contact(i, p, t, width) for i in [k, l]]
    if any(q is None for q in v): return 'contact'
    y = unit(v[1][1] - v[0][1]); z = np.cross(t, y)
    if z @ (up[k] * R[k][2]) < 0: z = -z; t = -t
    v = [(a, b, n * np.sign(n @ z)) for a, b, n in v]
    def face(j, u): return v[j][0] + v[j][2] * u
    left = max((face(0, b) - p) @ y for b in (-12.5, 12.5))
    right = min((face(1, b) - p) @ y for b in (-12.5, 12.5))
    gap = right - left
    if gap < 4.2 or gap > 54: return 'gap %.1f' % gap
    if dia + 1.15 >= gap: return 'gap %.1f too small for M%d' % (gap, dia)
    o = p + (left + right) * y / 2
    land = dia * 1.04
    pieces = []; levels = []
    for side in [1, -1]:
        top_at = 17.5 if side == 1 else 14                    # underside of the plate: strip and bed go under the top one
        def atside(j, u, offset):
            norm0 = v[j][2]
            return ((face(j, offset * side) - o - u * y) @ norm0) / (z @ norm0)
        sides = []
        for j, key in enumerate([k, l]):
            sign = j * 2 - 1; pos, a, n = v[j]
            if a @ y * sign < .3: return 'angle'
            lead = (face(j, 12.5 * side) - o) @ y * sign
            base = max(land + 3, lead + 1)
            reach = max(base + 8, lead + 20 * (a @ y) * sign)
            if reach > 58: return 'reach'
            def section(u, f): return [u * sign, atside(j, u * sign, f)]
            def solid(poly, w): return trans(extrude(coords(s.Polygon(poly)), w), o - t * w / 2, y, z, t)
            pad = solid([section(base, 12.5), section(reach, 12.5), section(reach, 14), section(base, 14)], width - 6)
            if slabs is not None and pad.min_gap(slabs[key], 1) > .001: return 'pad does not bear on ' + key
            pieces.append((key + (' Top Pad' if side == 1 else ' Bottom Pad'), pad))
            sides.append([section(reach + 1, top_at), section(base - .5, top_at), section(land, top_at)])
        def profile(d):
            g = np.array(sides).copy(); g[:, :, 1] += side * d
            z0 = side * max((side * g[:, 2, 1]).max(), max(side * atside(j, 0, top_at) for j in (0, 1)) + d)
            g[:, 2, 1] = z0
            return list(g[0]) + list(g[1, ::-1]), z0
        bot, b = profile(0); top, a = profile(4); levels.append(a)
        cap = solid(bot + top[::-1], width)
        if cap.volume() < 0: return 'cap inside out'
        if side == 1:       # bed: all the space under the plate, down to the strip top (+16 on both panels)
            low = min(q[1] for q in bot) - 60
            fill = solid(bot + [[bot[-1][0], low], [bot[0][0], low]], width)
            above = [fill.trim_by_plane(v[j][2].tolist(), float(v[j][2] @ face(j, 16.01))) for j in (0, 1)]
            # inward fold: the strip top is the higher of the two planes, ridge: the lower one
            bed = above[0] ^ above[1] if v[0][2] @ v[1][1] > 0 else above[0] + above[1]
        pieces.append(('Cap' if side == 1 else 'Back', cap))
    a, b = levels
    if a - b < 26 or a - b > 102: return 'thickness %.0f' % (a - b)
    hole = cyl(o + z * (a + b) / 2, z, dia * .5 + .35, a - b + 1, 16)
    pieces = [(n, m - hole if n in ('Cap', 'Back') else m) for n, m in pieces]
    screw = union([cy(o + z * (a + b - dia * .6) / 2, t, y, z, dia * .5, a - b + dia * 1.1, 16),
                   cy(o + z * (a + dia * .33), t, y, z, dia * .94, dia * .66, 6),
                   cy(o + z * (b - dia * .4), t, y, z, dia * .94, dia * .8, 6)])
    pieces += [('Bed', bed - screw), ('Bolt', screw)]
    return pieces


def one(link, slabs=None):
    key, k, l, frac, size = link
    return seam07(k, l, direct[k, l], frac, int(size[1:]), slabs)


if __name__ == '__main__':
    outlines = json.load(open(os.path.join(OUT, 'outlines.json')))
    use_outlines(outlines)
    bay = {'C008', 'C015', 'C016', 'F010', 'F029', 'F030'} if '--bay' in sys.argv else set(ks)
    todo = [x for x in links if {x[1], x[2]} & bay]
    slabs = {k: slab(k, s.Polygon(outlines[k])) for k in {k for x in todo for k in x[1:3]}}
    parts = []; bad = []
    for x in todo:
        key, k, l = x[:3]
        r = one(x, slabs)
        if isinstance(r, str): bad.append((key, r)); continue
        for tag, m in r:
            kind, material = KIND[tag.split()[-1]]
            parts.append(dict(id=key + '-' + tag.replace(' ', '-'), kind=kind, panels=[k, l], material=material, solid=m, link=key))
    if bad: print('NOT BUILT', bad)
    save('clamps', parts)
