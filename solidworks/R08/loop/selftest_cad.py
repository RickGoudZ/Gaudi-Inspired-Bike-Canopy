"""Break a made-up port on purpose and see that cad_check.py notices each break. Changes nothing on disk.

    python loop/selftest_cad.py [rims|clamps]

The made-up dump is built from the design solids of one group, a few hundred parts, in SolidWorks axes like cad/Dump.cs writes it.
It does not test Dump.cs: that needs SolidWorks.
"""
import sys, os, copy, io; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from ctx import *
import cad_check as CC

SWAXES = np.array([[1., 0, 0], [0, 0, 1], [0, -1, 0]])            # roof (x, y, z) -> SolidWorks (x, z, -y)
NAMES = {'aluminium': '6063-T6', 'stainless': 'AISI 304', 'EPDM': 'Rubber', 'polycarbonate sheet 16': 'PC High Viscosity', 'polycarbonate 2': 'PC High Viscosity'}


def body(name, m, material):
    S = CC.summary(name, '', material, m); x = S['box'] @ SWAXES.T; C = SWAXES @ S['C'] @ SWAXES.T; g = m.to_mesh64(); v = np.array(g.vert_properties)[:, :3]; v = v[::max(1, len(v) // 60)][:60]
    return dict(name=name, material=NAMES[material], volume=S['vol'], com=(SWAXES @ S['com']).tolist(), box=np.r_[x.min(0), x.max(0)].tolist(), c=[C[0, 0], C[1, 1], C[2, 2], C[0, 1], C[0, 2], C[1, 2]], points=(v @ SWAXES.T).tolist())


def component(i, bodies): return dict(name=i + '-1', file='C:/x/' + i + '.SLDPRT', suppressed=False, unresolved=False, assembly=False, bodies=bodies)


if __name__ == '__main__':
    group = sys.argv[1] if len(sys.argv) > 1 else 'rims'; rows = load_parts(group)
    panels_ = sorted({p['panels'][0] for p in rows}); step = max(1, len(panels_) // 24)
    if group == 'rims':                                          # whole panels, the ones with a joint bar first
        with_bar = [p['panels'][0] for p in rows if p['kind'] == 'Bar'][:4]; chosen = set(with_bar) | set(panels_[::step][:18]); rows = [p for p in rows if p['panels'][0] in chosen]
    else: rows = rows[:320]
    solid = {p['id']: p['solid'] for p in rows}; mat = {p['id']: p['material'] for p in rows}; kind = {p['id']: p['kind'] for p in rows}
    parts = [dict(CC.summary(p['id'], p['kind'], p['material'], p['solid']), group=group) for p in rows]
    good = []
    for i, m in solid.items():
        ps = [q for q in m.decompose() if q.volume() >= 1]
        good.append(component(i, [body('%s %d' % (i, n), q, mat[i]) for n, q in enumerate(ps)]))
    rim = next((i for i in solid if kind[i] == 'Rim'), None)
    if rim:                                                      # one rim as two welded bodies, as the port has it
        m = solid[rim]; h = float(bounds(m).mean(0)[0]); n = next(n for n, c in enumerate(good) if c['name'] == rim + '-1')
        halves = [m.trim_by_plane([1, 0, 0], h), m.trim_by_plane([-1, 0, 0], -h)]
        good[n] = component(rim, [body('Rim bar %d' % k, q, mat[rim]) for k, q in enumerate(q for half in halves for q in half.decompose() if q.volume() >= 1)])
    at = {c['name'][:-2]: n for n, c in enumerate(good)}
    print('%d design parts of group %s, %d bodies in the made-up port' % (len(parts), group, sum(len(c['bodies']) for c in good)))

    def mirrored(m):
        mid = bounds(m).mean(0); return m.translate((-mid).tolist()).scale([-1, 1, 1]).translate(mid.tolist())
    # the victim for mirroring: a part whose mirror image is really another shape
    def differs(i): m = solid[i]; w = mirrored(m); return ((m - w).volume() + (w - m).volume()) / m.volume()
    single = [i for i in solid if len(good[at[i]]['bodies']) == 1 and kind[i] != 'Pin']
    chiral = next(i for i in sorted(single, key=lambda i: solid[i].volume()) if differs(i) > .2)
    victim = next(i for i in single if i != chiral)
    b0 = good[at[chiral]]['bodies'][0]; flipped = body(chiral, mirrored(solid[chiral]), mat[chiral]); hidden = dict(flipped, com=b0['com'], box=b0['box'])

    def run(name, change, want, errors=()):
        comps = copy.deepcopy(good); change(comps); text = []
        bad = CC.check(parts, [dict(assembly='made up', calibrated=True, components=comps, errors=list(errors))], say=text.append)
        seen = [k for k, v in bad.items() if v]; ok = (set(want) <= set(seen)) if want else not seen
        print('%-58s %-6s %s' % (name, ('passes' if ok else 'FAILS') if not want else ('SEEN' if ok else 'MISSED'), ', '.join(seen)))
        if not ok and not want: print('\n'.join(text))
        return ok

    def set_(i, **k): return lambda c: c[at[i]]['bodies'][0].update(k)
    def moved(i, d):
        def f(c):
            for b in c[at[i]]['bodies']:
                D = SWAXES @ d; b['com'] = (np.array(b['com']) + D).tolist(); b['box'] = (np.array(b['box']) + np.r_[D, D]).tolist(); b['points'] = (np.array(b['points']).reshape(-1, 3) + D).tolist()
        return f
    def doubled(c): c.append(dict(copy.deepcopy(c[at[victim]]), name=victim + '-2'))
    def thinner(c):
        m = solid[victim]; mid = bounds(m).mean(0); t = mesh_axis(m); Q = np.eye(3) - .01 * np.outer(t, t)          # 1 % off the thickness
        c[at[victim]]['bodies'] = [body(victim, m.transform(np.c_[Q, mid - Q @ mid]), mat[victim])]
    def mesh_axis(m):
        S = CC.summary('', '', None, m); return np.linalg.eigh(S['C'])[1][:, 0]
    def stray(c): c.append(component('stray', [dict(c[at[victim]]['bodies'][0], com=[0, 9e4, 0], box=[-1, 9e4 - 1, -1, 1, 9e4 + 1, 1], points=[])]))
    def suppressed(c): c[at[victim]].update(suppressed=True, bodies=[])
    wrong = '6063-T6' if mat[victim] != 'aluminium' else 'AISI 304'

    ok = [run('nothing changed', lambda c: None, []),
          run('%s moved 3 mm' % victim, moved(victim, np.array([3., 0, 0])), ['centre', 'box']),
          run('%s moved 0.8 mm' % victim, moved(victim, np.array([0, 0, .8])), ['centre']),
          run('%s moved 400 mm' % victim, moved(victim, np.array([0, 0, 400.])), ['missing', 'extra']),
          run('%s left out' % victim, lambda c: c.pop(at[victim]), ['missing']),
          run('%s twice' % victim, doubled, ['duplicate']),
          run('%s mirrored' % chiral, lambda c: c[at[chiral]].update(bodies=[flipped]), ['shape', 'points']),
          run('%s mirrored, box and centre agree' % chiral, lambda c: c[at[chiral]].update(bodies=[hidden]), ['shape', 'points']),
          run('  the same, seen by the second moments alone', lambda c: c[at[chiral]].update(bodies=[dict(hidden, points=[])]), ['shape']),
          run('  the same, seen by the corner points alone', lambda c: c[at[chiral]].update(bodies=[dict(hidden, c=b0['c'])]), ['points']),
          run('%s of the wrong material' % victim, set_(victim, material=wrong), ['material']),
          run('%s without material' % victim, set_(victim, material=''), ['material']),
          run('%s 1 %% thinner' % victim, thinner, ['volume']),
          run('a body that is in no design', stray, ['extra']),
          run('%s suppressed' % victim, suppressed, ['suppressed', 'missing']),
          run('a feature error', lambda c: None, ['errors'], errors=['error x.SLDPRT: Cut code 1'])]
    if rim:
        def light(c):                                            # the slot rule must not hide a rim that lies wrong
            moved(rim, np.array([0, 0, .8]))(c); b = c[at[rim]]['bodies'][0]; b['volume'] -= 1000
        ok += [run('welded rim %s moved 0.8 mm and 1 cm3 lighter' % rim, light, ['centre'])]
        ok += [run('one bar of the welded rim %s left out' % rim, lambda c: c[at[rim]]['bodies'].pop(0), ['volume']),
               run('one bar of the welded rim %s twice' % rim, lambda c: c[at[rim]]['bodies'].append(c[at[rim]]['bodies'][0]), ['duplicate', 'volume'])]
    print('all as it should be: %d of %d' % (sum(ok), len(ok)) if all(ok) else 'THE CHECK IS BLIND SOMEWHERE: %d of %d' % (sum(ok), len(ok))); sys.exit(not all(ok))
