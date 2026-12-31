"""Does the SolidWorks port hold exactly the design? Compares the dump of cad/Dump.cs with the design solids.

    python cad_check.py dump.json [more.json ...] [--groups rims,clamps,covers,under,drains,collars] [--list 8]

The expected values come from out/*.z and the R06 collars only: nothing is taken from the placement code of the port.
Port bodies and design parts are paired by place, volume and shape, never by name. One body per part, except that a rim is
welded from several bodies, a late rail comes with its two flanges, and a part in loose pieces has one body per piece.
The steel frame (Frame.SLDPRT) is not a design part here and is not checked. Exit code 0 only when every line says PASS.
"""
import sys, os, json, time, gc
from ctx import *
from scipy.spatial import cKDTree

GROUPS = ('rims', 'clamps', 'covers', 'under', 'drains', 'collars')
VOLUME, CENTRE, BOX, SHAPE, POINT, HAIR = .005, .5, 1.0, .02, .6, 2.5      # part of volume, mm, mm, part of second moments, mm, mm3 of a tip that may be missing
# The design draws a 6 mm spring pin as a 20-gon and a rail as a 32-gon, native SolidWorks parts are truly round: that volume is right too.
ROUND = {k: (2 * np.pi / n) / np.sin(2 * np.pi / n) for k, n in (('Pin', 20), ('Rail', 32))}
# The slot of a real rim extrusion runs straight to the saw cut; the design lets it follow the corner. Corners in that slot differ up to 3.8 mm.
POINTS_OF = {'Rim': 4.}
FRAME = 'frame.sldprt'
B = np.array([[1., 0, 0], [0, 0, -1], [0, 1, 0]])              # SolidWorks (X, Y, Z) is roof (x, y, z) = (X, -Z, Y)
# accepted SolidWorks material names, matched as pieces of the name in lower case
ALU = ('6063', '6061', '6005', '6082', '5754', '1060', 'alumin'); STAINLESS = ('aisi 3', '1.4301', '1.4401', 'stainless'); S355 = ('s355', '1.0577', '1.0570')
PC = ('pc ', 'polycarbonate', '(pc)'); SOFT = ('rubber', 'epdm'); CONCRETE = ('concrete', 'beton')
MATERIAL = {'aluminium': ALU, 'stainless': STAINLESS, 'steel': S355 + ('steel',), 'EPDM': SOFT, 'polycarbonate 2': PC, 'polycarbonate sheet 16': PC, 'concrete': CONCRETE}
# the R06 collars carry no material: steel parts of S355 (S460 where strength.py asks it), bolts, and soft layers
COLLAR = {'Back': S355 + ('s460',), 'Split': S355 + ('s460',), 'Ear': S355 + ('s460',), 'Clamp': S355 + ('s460',), 'M5': STAINLESS + ('steel',) + S355,
          'Bedding': SOFT, 'Liner': SOFT + ('ptfe', 'nylon', 'pa ', 'pom', 'pe '), 'Slip': SOFT + ('ptfe', 'nylon', 'pa ', 'pom', 'pe ')}


# ---- design ---------------------------------------------------------------------------------------
def moments(tris, com):
    """Second moments (integral of x x^T dV) about com of a closed mesh, tris (n, 3, 3)."""
    a, b, c = (tris[:, i] - com for i in range(3)); d = np.einsum('ij,ij->i', a, np.cross(b, c)); s_ = a + b + c
    S = sum(np.einsum('n,ni,nj->ij', d, q, q) for q in (a, b, c, s_)) / 120; V = d.sum() / 6
    return S, V


def mesh(m):
    g = m.to_mesh64(); return np.array(g.vert_properties)[:, :3][np.array(g.tri_verts).astype(int)]


def summary(i, kind, material, solid):
    t = mesh(solid); lo, hi = t.min((0, 1)), t.max((0, 1)); mid = (lo + hi) / 2; q = t - mid
    d = np.einsum('ij,ij->i', q[:, 0], np.cross(q[:, 1], q[:, 2])); V = d.sum() / 6; com = (d[:, None] * q.sum(1)).sum(0) / 24 / V; C, _ = moments(q, com)
    return dict(id=i, kind=kind, material=material, vol=float(V), com=com + mid, C=C, box=np.array([lo, hi]), pieces=max(1, sum(1 for p in solid.decompose() if p.volume() >= 1)), tris=t.astype(np.float32))


def tip(p, ax, side, at):
    """Volume of design part p beyond the plane where its body in the port ends."""
    t = p['tris'].astype(float); lo = p['box'][0]; f = 1 if side else -1; h = (t[:, :, ax] - at) * f; keep = h.max(1) > 0; t, h = t[keep], h[keep]; V = 0.
    base = p['com'].copy(); base[ax] = at                         # cones from a point in the cutting plane: the cut face itself adds nothing
    for q, g in zip(t, h):
        poly = [];
        for i in range(3):
            j = (i + 1) % 3
            if g[i] >= 0: poly.append(q[i])
            if g[i] * g[j] < 0: poly.append(q[i] + (q[j] - q[i]) * g[i] / (g[i] - g[j]))
        for i in range(1, len(poly) - 1): V += np.dot(poly[0] - base, np.cross(poly[i] - base, poly[i + 1] - base)) / 6
    return abs(V)


def design(groups=GROUPS, pick=None):
    """Summaries of the design parts, one group (one .z file) in memory at a time."""
    out = []
    for g in groups:
        if g == 'collars': rows = [('%s|%s|%d' % (a, t, n), t.split()[-1], None, m) for a, ps in collars.items() for n, (t, m) in enumerate(ps)]
        else: rows = [(p['id'], p['kind'], p['material'], p['solid']) for p in load_parts(g)]
        out += [dict(summary(*r), group=g) for r in rows if pick is None or pick(*r)]
        rows = None; gc.collect()
    return out


# ---- port ------------------------------------------------------------------------------------------
def port(dumps):
    """Bodies of the dumps in roof axes, and what is wrong with the components themselves."""
    bodies = []; notes = dict(suppressed=[], unresolved=[], errors=[], warnings=[], empty=[], frame=0, components=0, assemblies=[], calibrated=True)
    for d in dumps:
        notes['assemblies'].append(d.get('assembly', '?')); notes['calibrated'] &= bool(d.get('calibrated', False))
        for e in d.get('errors', []): notes['warnings' if e.startswith('warning') else 'errors'].append(e)
        for c in d['components']:
            notes['components'] += 1
            if c.get('suppressed'): notes['suppressed'].append(c['name']); continue
            if c.get('unresolved'): notes['unresolved'].append(c['name']); continue
            if c.get('assembly'): continue
            if os.path.basename(c['file'].replace('\\', '/')).lower() == FRAME: notes['frame'] += len(c['bodies']); continue
            if not c['bodies']: notes['empty'].append(c['name'])
            for b in c['bodies']:
                x = np.array(b['box'], float).reshape(2, 3) @ B.T; C = None
                if b.get('c'): v = b['c']; C = B @ np.array([[v[0], v[3], v[4]], [v[3], v[1], v[5]], [v[4], v[5], v[2]]], float) @ B.T
                bodies.append(dict(name='%s / %s' % (c['name'], b['name']), file=os.path.basename(c['file'].replace('\\', '/')), material=b.get('material') or '', vol=float(b['volume']), com=B @ np.array(b['com'], float), box=np.array([x.min(0), x.max(0)]), C=C, pts=np.array(b.get('points') or np.zeros((0, 3)), float) @ B.T))
    return bodies, notes


# ---- geometry tests ----------------------------------------------------------------------------------
def surface_distance(pts, tris):
    """Distance of each point to the surface of the mesh."""
    out = np.full(len(pts), np.inf)
    if not len(pts): return out
    T = tris.astype(float); lo, hi = T.min(1), T.max(1); plo, phi = pts.min(0) - 3, pts.max(0) + 3; near = np.all((hi >= plo) & (lo <= phi), axis=1)
    for part in ([T[near], T] if near.any() else [T]):              # first only the triangles close by; the rest for points that are far off
        todo = np.flatnonzero(out > 2.9)
        if not len(todo): break
        for n in range(0, len(todo), 16):
            i = todo[n:n + 16]; out[i] = np.minimum(out[i], _dist(pts[i], part))
    return out


def _dist(P, T):
    a, b, c = T[:, 0], T[:, 1], T[:, 2]; n = np.cross(b - a, c - a); nn = np.maximum((n * n).sum(1), 1e-20); p = P[:, None, :]
    h = ((p - a) * n).sum(2) / nn; q = p - h[..., None] * n          # foot in the plane: inside when left of all three edges
    inside = np.ones(q.shape[:2], bool); best = np.full(q.shape[:2], np.inf)
    for u, v in ((a, b), (b, c), (c, a)):
        e = v - u; inside &= (np.cross(e, q - u) * n).sum(2) >= 0
        s_ = np.clip(((p - u) * e).sum(2) / np.maximum((e * e).sum(1), 1e-20), 0, 1); best = np.minimum(best, ((p - u - s_[..., None] * e) ** 2).sum(2))
    return np.sqrt(np.where(inside, np.minimum(best, h * h * nn), best).min(1))


def inside(pts, tris):
    """True for points inside the closed mesh (winding number)."""
    out = np.zeros(len(pts), bool); T = tris.astype(float)
    for i, p in enumerate(pts):
        a, b, c = (T[:, k] - p for k in range(3)); la, lb, lc = norm(a, axis=1), norm(b, axis=1), norm(c, axis=1)
        num = np.einsum('ij,ij->i', a, np.cross(b, c)); den = la * lb * lc + (a * b).sum(1) * lc + (b * c).sum(1) * la + (c * a).sum(1) * lb
        out[i] = abs(np.arctan2(num, den).sum() / (2 * np.pi)) > .5
    return out


def off_points(body, part, composite):
    d = surface_distance(body['pts'], part['tris'])
    if composite:                                                  # where the bodies of one part meet, points lie inside it
        far = np.flatnonzero(d > POINT)
        if len(far): d[far[inside(body['pts'][far], part['tris'])]] = 0
    return d


# ---- pairing -----------------------------------------------------------------------------------------
composite_kind = lambda p: p['kind'] in ('Rim', 'Rail') or p['pieces'] > 1


def pair(parts, bodies):
    """{part number: [body numbers]}, extra bodies, doubled bodies."""
    got = defaultdict(list); owner = {}
    if not parts: return got, list(range(len(bodies))), []
    Pc = np.array([p['com'] for p in parts]); Pb = np.array([p['box'] for p in parts]); Pv = np.array([p['vol'] for p in parts]); tree = cKDTree(Pc)
    def take(j, i): owner[j] = i; got[i].append(j)
    cand = []                                                    # 1: one body that is the part
    for j, b in enumerate(bodies):
        for i in tree.query_ball_point(b['com'], 2.0):
            r = abs(b['vol'] / Pv[i] - 1); x = abs(b['box'] - Pb[i]).max()
            if r < .05 and x < 5: cand.append([norm(b['com'] - Pc[i]) + x + 100 * r, j, i])
    many = Counter(c[1] for c in cand); many_p = Counter(c[2] for c in cand)
    for c in cand:                                               # where more than one could fit, the surface decides
        _, j, i = c
        if many[j] > 1 or many_p[i] > 1: c[0] += min(50., float(off_points(bodies[j], parts[i], False).max(initial=0)))
    for _, j, i in sorted(cand):
        if j not in owner and i not in got: take(j, i)
    def same_body(a, b): return abs(a['vol'] / b['vol'] - 1) < .005 and norm(a['com'] - b['com']) < .5 and abs(a['box'] - b['box']).max() < 1
    mtree = cKDTree(np.array([bodies[j]['com'] for j in owner])) if owner else None; mine = list(owner)
    def doubled(j): return mtree is not None and any(same_body(bodies[j], bodies[mine[k]]) for k in mtree.query_ball_point(bodies[j]['com'], .5))
    comp = np.array([i for i, p in enumerate(parts) if composite_kind(p)], int)      # 2: one of the bodies of a part made of several
    for j in sorted((j for j in range(len(bodies)) if j not in owner), key=lambda j: -bodies[j]['vol']):
        b = bodies[j]
        if not len(comp) or doubled(j): continue
        if any(i not in got and not composite_kind(parts[i]) and abs(b['vol'] / Pv[i] - 1) < .02 for i in tree.query_ball_point(b['com'], 10.)): continue      # a single part that is only moved: step 3 takes it, not the rim around it
        fit = comp[np.all(Pb[comp, 0] <= b['box'][0] + BOX, axis=1) & np.all(Pb[comp, 1] >= b['box'][1] - BOX, axis=1) & (Pv[comp] * 1.05 >= b['vol'])]
        best = None
        for i in sorted(fit, key=lambda i: np.prod(Pb[i, 1] - Pb[i, 0])):
            most_of = b['vol'] > .5 * Pv[i] and norm(b['com'] - Pc[i]) < 15             # a tube has no corners and its centre is air; volume, centre and shape of the sum are checked below
            share = float((off_points(b, parts[i], True) <= POINTS_OF.get(parts[i]['kind'], POINT)).mean()) if len(b['pts']) else 1. if most_of else float(inside(b['com'][None], parts[i]['tris'])[0])
            if share >= .9 and (best is None or share > best[0]): best = (share, i)
            if share == 1: break
        if best: take(j, int(best[1]))
    cand = []; left = [j for j in range(len(bodies)) if j not in owner]                 # 3: a part that is moved or wrong, so that it shows how much
    for j in left:
        b = bodies[j]
        for i in tree.query_ball_point(b['com'], 150.):
            if i not in got and .7 < b['vol'] / Pv[i] < 1.4: cand.append((norm(b['com'] - Pc[i]) + 100 * abs(b['vol'] / Pv[i] - 1) + .1 * abs(b['box'] - Pb[i]).max(), j, i))
    for _, j, i in sorted(cand):
        if j not in owner and i not in got and not doubled(j): take(j, i)
    left = [j for j in range(len(bodies)) if j not in owner]
    twice = [j for j in left if doubled(j)]
    return got, [j for j in left if j not in set(twice)], twice


# ---- the check ---------------------------------------------------------------------------------------
def check(parts, dumps, show=8, say=print):
    """Prints the report and returns {check: [what is wrong]}."""
    bodies, notes = port(dumps); got, extra, twice = pair(parts, bodies)
    bad = {a: [] for a in ('missing', 'extra', 'duplicate', 'split', 'volume', 'centre', 'box', 'shape', 'points', 'material', 'suppressed', 'errors', 'data')}
    stat = {}
    for i, p in enumerate(parts):
        S = stat.setdefault(p['kind'], dict(design=0, found=0, bodies=0, volume=0., centre=0., box=0., shape=0., points=0.)); S['design'] += 1
        js_ = got.get(i)
        if not js_: bad['missing'].append('%s %s at %s' % (p['kind'], p['id'], p['com'].round().tolist())); continue
        bs = [bodies[j] for j in js_]; S['found'] += 1; S['bodies'] += len(bs); who = '%s %s = %s%s' % (p['kind'], p['id'], bs[0]['name'], ' and %d more' % (len(bs) - 1) if len(bs) > 1 else '')
        most = {'Rim': 10 ** 9, 'Rail': 3}.get(p['kind'], p['pieces'])
        if len(bs) > most: bad['split'].append('%s: %d bodies for one part' % (who, len(bs)))
        twins = [(x, y) for n, x in enumerate(bs) for y in bs[n + 1:] if norm(x['com'] - y['com']) < .5 and abs(x['vol'] / y['vol'] - 1) < .005 and abs(x['box'] - y['box']).max() < 1]
        for x, y in twins: bad['duplicate'].append('%s and %s lie in the same place (%s)' % (x['name'], y['name'], p['id']))
        V = sum(b['vol'] for b in bs); com = sum(b['vol'] * b['com'] for b in bs) / V
        box = np.array([np.min([b['box'][0] for b in bs], axis=0), np.max([b['box'][1] for b in bs], axis=0)])
        true = ROUND.get(p['kind']); round_ = bool(true) and abs(V / (p['vol'] * true) - 1) < abs(V / p['vol'] - 1)
        ev = V / (p['vol'] * (true if round_ else 1)) - 1; ec = float(norm(com - p['com'])); off = box - p['box']; eb = 0.
        for side in (0, 1):
            for ax in range(3):
                o = off[side, ax]; short = o < 0 if side else o > 0
                if abs(o) > BOX and short and tip(p, ax, side, box[side, ax]) < HAIR: S['hairs'] = max(S.get('hairs', 0.), abs(o)); continue      # rounding left a hair in the design
                eb = max(eb, float(abs(o)))
        ep = max((float(off_points(b, p, len(bs) > 1 or composite_kind(p)).max(initial=0)) for b in bs), default=0.)
        em = 0.
        if all(b['C'] is not None for b in bs):
            C = sum(b['C'] + b['vol'] * np.outer(b['com'] - com, b['com'] - com) for b in bs); var = np.sqrt(np.maximum(np.diag(p['C']), p['vol']))
            em = float(abs((C - p['C']) / np.outer(var, var)).max())
            if round_: em = max(0., em - 2 * (true - 1))
        else: bad['data'].append('%s: no second moments' % who)
        if not any(len(b['pts']) for b in bs) and p['kind'] not in ('Pin',): stat[p['kind']]['nopoints'] = S.get('nopoints', 0) + 1
        if p['kind'] == 'Rim' and ec > CENTRE and -2000 < V - p['vol'] < 0:      # the design bends the T-slot round the last 12 mm of a bar, a real extrusion is straight up to the saw cut: 1 to 1.7 cm3 less at one corner. Only when the shift is that metal, and lies at the rim
            where = (V * com - p['vol'] * p['com']) / (V - p['vol'])
            if norm(p['tris'].reshape(-1, 3) - where, axis=1).min() < 25: S['slots'] = S.get('slots', 0) + 1; S['slotmax'] = max(S.get('slotmax', 0.), ec); ec = 0.
        for key, e, limit, text in (('volume', ev, VOLUME, '%+.2f %%' % (100 * ev)), ('centre', ec, CENTRE, '%.2f mm' % ec), ('box', eb, BOX, '%.2f mm' % eb), ('shape', em, SHAPE, 'second moments off by %.1f %%' % (100 * em)), ('points', ep, POINTS_OF.get(p['kind'], POINT), 'a corner lies %.2f mm off the design' % ep)):
            if abs(e) > abs(S[key]): S[key] = e
            if abs(e) > limit: bad[key].append((abs(e), '%s: %s' % (who, text)))
        want = MATERIAL.get(p['material']) if p['material'] else COLLAR.get(p['kind'], ())
        for b in bs:
            low = b['material'].lower() + ' '
            if not b['material'] or not any(w in low for w in want): bad['material'].append('%s: %s, design says %s' % (b['name'], repr(b['material']) if b['material'] else 'no material', p['material'] or p['kind'] + ' of a collar'))
    for key in ('volume', 'centre', 'box', 'shape', 'points'): bad[key] = [t for _, t in sorted(bad[key], key=lambda q: -q[0])]
    bad['extra'] = ['%s (%.0f mm3 at %s)' % (bodies[j]['name'], bodies[j]['vol'], bodies[j]['com'].round().tolist()) for j in extra] + ['%s: component without a solid body' % n for n in notes['empty']]
    bad['duplicate'] += ['%s is a second copy of a body that is there already' % bodies[j]['name'] for j in twice]
    bad['suppressed'] = ['suppressed: ' + n for n in notes['suppressed']] + ['not resolved: ' + n for n in notes['unresolved']]
    bad['errors'] = notes['errors']
    if not notes['calibrated']: bad['data'].insert(0, 'the dump has no calibrated second moments: the shape test is not complete')
    if not bodies: bad['data'].insert(0, 'the dump holds no bodies')

    say('%d components, %d bodies compared with %d design parts; %d frame bodies not checked' % (notes['components'], len(bodies), len(parts), notes['frame']))
    say('%-11s %7s %7s %7s %9s %9s %8s %9s %9s' % ('kind', 'design', 'found', 'bodies', 'volume %', 'centre mm', 'box mm', 'moment %', 'corner mm'))
    for k, S in sorted(stat.items()):
        say('%-11s %7d %7d %7d %9.3f %9.3f %8.3f %9.3f %9.3f%s' % (k, S['design'], S['found'], S['bodies'], 100 * S['volume'], S['centre'], S['box'], 100 * S['shape'], S['points'], '   (%d without corner points)' % S['nopoints'] if S.get('nopoints') else ''))
    for k in stat:
        if stat[k].get('slots'): say('note: %s: %d with 1 to 2 cm3 less metal at one corner, where the slot of the design bends; centre up to %.2f mm off by that' % (k, stat[k]['slots'], stat[k]['slotmax']))
        if k in ROUND: say('note: %s may also have the volume of a true circle, %+.2f %% over the design polygon' % (k, 100 * (ROUND[k] - 1)))
    for k, S in stat.items():
        if S.get('hairs'): say('note: %s: tips of less than %.1f mm3 of the design are missing, the longest %.1f mm' % (k, HAIR, S['hairs']))
    if notes['warnings']: say('note: %d feature warnings, first: %s' % (len(notes['warnings']), notes['warnings'][0]))
    names = dict(missing='every design part has a body', extra='no body without a design part', duplicate='nothing doubled', split='one body per part', volume='volume within %.1f %%' % (100 * VOLUME), centre='centre of mass within %.1f mm' % CENTRE,
                 box='bounding box within %.1f mm' % BOX, shape='second moments within %.0f %% (mirrored, turned)' % (100 * SHAPE), points='corners on the design surface within %.1f mm (rim slot %.0f)' % (POINT, POINTS_OF['Rim']), material='material present and right', suppressed='nothing suppressed or unresolved', errors='no feature errors', data='the dump is complete')
    for key, text in names.items():
        say('%s  %-52s %s' % ('FAIL' if bad[key] else 'PASS', text, len(bad[key]) or ''))
        for t in bad[key][:show]: say('        ' + t)
    say('RESULT: ' + ('FAIL' if any(bad.values()) else 'PASS'))
    return bad


if __name__ == '__main__':
    args = sys.argv[1:]; groups = GROUPS; show = 8; files = []
    while args:
        a = args.pop(0)
        if a == '--groups': groups = args.pop(0).split(',')
        elif a == '--list': show = int(args.pop(0))
        else: files.append(a)
    if not files or set(groups) - set(GROUPS): sys.exit(__doc__)
    t = time.time(); parts = design(groups); dumps = [json.load(open(f, encoding='utf-8-sig')) for f in files]
    for f in files:
        newer = [g for g in groups if g != 'collars' and os.path.getmtime(os.path.join(OUT, g + '.z')) > os.path.getmtime(f)]
        if newer: print('note: out/%s.z is newer than %s' % ('.z, out/'.join(newer), os.path.basename(f)))
    bad = check(parts, dumps, show); print('seconds %.0f' % (time.time() - t)); sys.exit(1 if any(bad.values()) else 0)
