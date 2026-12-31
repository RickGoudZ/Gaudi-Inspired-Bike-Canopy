"""Everything that is not a panel, a rail or the frame -> cad/step/<name>.step and cad/place/<assembly>.json (part file, turn, move; metres, SolidWorks axes).

    python cad_rest.py [assembly ...]
Parts that are the same come once, with all their places. Long thin seals go together in a few files with many bodies.
"""
from cad_instances import *
from cad_step import write_step as _write, SW


TIGHT = json.load(open('cad/tight.json')) if os.path.exists('cad/tight.json') else {}      # parts that SolidWorks read as an open skin or with a wrong volume: port.sh gives them the next level
LEVEL = [(0, .004), (0, .0005), (.01, .0005), (.02, .0005), (.02, .004), (.03, .0005)]      # (gaps up to twice this are closed, how flat a face must be)


def write_step(f, parts):
    """Leaves the file alone when nothing in it changed, so that the parts made from it need not be made again."""
    parts = [(i, Manifold.compose([q for q in m.decompose() if q.volume() >= 1]) if any(q.volume() < 1 for q in m.decompose()) else m) for i, m in parts]      # no crumbs
    clean, tol = LEVEL[min(TIGHT.get(os.path.splitext(os.path.basename(f))[0], 0), len(LEVEL) - 1)]; _write(f + '.new', parts, clean, tol); say = lambda p: open(p, encoding='utf-8').read().split('DATA;', 1)[1]
    if os.path.exists(f) and say(f) == say(f + '.new'): os.remove(f + '.new')
    else: os.replace(f + '.new', f)


def firm(m, hair=2.5):
    """Box of m without the tips that hold less than `hair` mm3: rounding leaves hairs up to 21 mm long, and SolidWorks drops them."""
    b = bounds(m).copy()
    for ax in range(3):
        for side in (0, 1):
            n = np.zeros(3); n[ax] = 1. if side else -1.; lo, hi = 0., 40.
            for _ in range(9):
                d = (lo + hi) / 2
                if m.trim_by_plane(n.tolist(), float(n[ax] * bounds(m)[side][ax] - d)).volume() < hair: lo = d
                else: hi = d
            b[side][ax] -= n[ax] * lo
    return b


import re
SETS = {'Clamps': ('clamps', ('Pad', 'Bed', 'Cap', 'Back', 'Bolt')), 'Clips and hangers': ('under', ('Clip', 'Hanger', 'Rubber', 'Screw', 'FlangeBolt', 'Shim', 'Flange')), 'Joints': ('under', ('Node',)), 'Collars': ('collars', None),
        'Rain skin': ('covers', ('Strip', 'Slit', 'Flashing', 'Cover', 'Bed')), 'Seals': ('covers', ('Tape', 'Lip')), 'Drains': ('drains', ('Channel', 'Grate'))}
LOOK = dict(aluminium=(.72, .75, .78, 0.), stainless=(.45, .48, .52, 0.), EPDM=(.07, .08, .09, 0.), steel=(.14, .19, .21, 0.), concrete=(.6, .6, .58, 0.))      # supports as dark as the tubes, so that the arches lead


def look(kind, mat):                                               # red green blue, ambient diffuse specular shine transparent emission
    r, g, b, clear = LOOK.get(mat, (.80, .90, .93, .55)) if mat else LOOK['steel'] if kind in ('Back', 'Split', 'Ear', 'Clamp', 'M5') else LOOK['EPDM']; return [r, g, b, .5, 1., .4, .35, clear, 0.]


def solids(group):
    if group == 'collars': return [('%s %s %d' % (g, t, n), t.split()[-1], None, m) for g, ps in collars.items() for n, (t, m) in enumerate(ps)]
    late = json.load(open('late.json'))['rails']; res = [(p['id'], p['kind'], p['material'] or ('steel' if p['kind'] in ('Clamp', 'Ear', 'Back', 'Split') else 'stainless' if p['kind'] == 'M5' else 'EPDM'), p['solid']) for p in load_parts(group)]
    if group == 'under':                                           # flanges are part of the rail solid here: cut them loose, the tube itself is a native weldment
        plan = {r['id']: r for r in json.load(open('plan.json'))['rails']}
        for i, kind, mat, m in list(res):
            if kind == 'Rail' and i in late:
                e = np.array(plan[i]['line'], float); t = unit(e[1] - e[0]); u = vv(m) @ t
                for w, q, h in ((0, -t, -(u.min() + 10)), (1, t, u.max() - 10)): res.append(('%s-Flange-%d' % (i, w), 'Flange', 'steel', m.trim_by_plane(q.tolist(), float(h))))
    return res


def middle(m):
    g = m.to_mesh64(); f = np.array(g.vert_properties)[:, :3][np.array(g.tri_verts)]; w = np.einsum('ij,ij->i', f[:, 0], np.cross(f[:, 1], f[:, 2])); return (w[:, None] * f.sum(1)).sum(0) / 4 / w.sum()


def typed(kind, ps):
    """Studs, bolts, shims and flanges by what they are, not by how their round faces are cut into flats. Same answer as same(): kinds, {part: (kind number, turn, move)}."""
    und = {p['id']: p for p in load_parts('under')}; plan = {r['id']: r for r in json.load(open('plan.json'))['rails']}; kinds = []; no = {}; place = {}; first = {}
    for i, m in ps:
        if kind == 'Screw': k = und[i]['panels'][0]; a, b = np.array(und[i]['notch']), up[k] * R[k][2]; key = kind
        else:
            r_ = re.match('(Rail-.*?)-(Shim|Flange|Bolt)-(\\d)', i); rail, end = r_[1], int(r_[3]); e = np.array(plan[rail]['line'], float); b = unit(e[1] - e[0]) * (1 if end else -1); c = [middle(und['%s-Bolt-%d-%d' % (rail, end, z)]['solid']) for z in (0, 1)]; a = unit(c[0] - c[1]) * (1 if end else -1)
            key = kind if kind == 'FlangeBolt' else (kind, plan[rail]['size'], plan[rail]['bar'])
        a = unit(a - b * (a @ b)); F = np.array([a, b, np.cross(a, b)]).T; c = middle(m)
        if key not in no: no[key] = len(kinds); kinds.append((i, m.translate((-c).tolist()))); first[key] = F
        Rm = F @ first[key].T; w = kinds[no[key]][1].transform(np.hstack([Rm, c[:, None]])); assert (w ^ m).volume() > .96 * m.volume() and abs(w.volume() / m.volume() - 1) < .02, (i, (w ^ m).volume() / m.volume(), w.volume() / m.volume()); place[i] = (no[key], Rm, c)
    return kinds, place


if __name__ == '__main__':
    os.makedirs('cad/step', exist_ok=True); os.makedirs('cad/place', exist_ok=True)
    for name in sys.argv[1:] or SETS:
        group, kinds = SETS[name]; by_ = defaultdict(list); mat = {}; rows = []; files = {}
        for i, kind, m_, solid in solids(group):
            if kinds is None or kind in kinds: by_[kind].append((i, solid)); mat[i] = m_
        for kind, ps in by_.items():
            if name == 'Joints':                                   # every joint its own part, in its place in the roof
                for i, m in ps: write_step('cad/step/%s.step' % i, [(i, m)]); files[i] = dict(volume=float(m.volume()), material=mat[i], bodies=1); rows.append(dict(file=i, id=i, color=look(kind, mat[i]), R=np.eye(3).ravel().tolist(), t=[0, 0, 0], box=(np.sort(bounds(m) @ SW.T, axis=0) / 1000).ravel().tolist()))
                continue
            if name == 'Seals':                                    # one file, all bodies in their place
                for n in range(0, len(ps), 400):
                    f = '%s %d' % (kind, n // 400 + 1); write_step('cad/step/%s.step' % f, ps[n:n + 400]); rows.append(dict(file=f, id=f, color=look(kind, mat[ps[0][0]]), R=np.eye(3).ravel().tolist(), t=[0, 0, 0])); files[f] = dict(volume=float(sum(m.volume() for _, m in ps[n:n + 400])), material=mat[ps[0][0]], bodies=len(ps[n:n + 400]))
                continue
            k, pl = typed(kind, ps) if kind in ('Screw', 'FlangeBolt', 'Shim', 'Flange') else same(ps); seen = {}
            for i, m in ps:
                n, Rm, t = pl[i]; f = '%s %s %02d' % (name.split()[0] if name in ('Collars',) else 'Clamp' if name == 'Clamps' else '', kind, n + 1); f = f.strip(); A = SW @ Rm @ SW.T; b = SW @ t / 1000
                if n not in seen: seen[n] = 1; write_step('cad/step/%s.step' % f, [(kind, k[n][1])]); files[f] = dict(volume=float(k[n][1].volume()), material=mat[i], bodies=len([q for q in k[n][1].decompose() if q.volume() >= 1]))
                rows.append(dict(file=f, id=i, color=look(kind, mat[i]), R=A.T.ravel().tolist(), t=b.tolist(), box=(np.sort((firm(m) if name == 'Rain skin' else bounds(m)) @ SW.T, axis=0) / 1000).ravel().tolist()))
        json.dump(dict(files=files, rows=rows), open('cad/place/%s.json' % name, 'w')); print(name, len(rows), 'places', len(files), 'files', dict(Counter(f.rsplit(' ', 1)[0] for f in files)), flush=True)
