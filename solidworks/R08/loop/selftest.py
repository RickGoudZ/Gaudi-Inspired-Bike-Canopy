"""Test the checks themselves on known good and known bad stand-ins. Writes to a temporary out folder only."""
import sys, os, tempfile; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import ctx
from ctx import *
def setp(**g): check._parts.clear(); check._parts.update(g); check._flow.clear()
def run(n):
    t = time.time(); r = getattr(check, n)(); print('  %-9s %-4s %.0fs %s' % (n, 'FAIL' if r else 'pass', time.time() - t, r[:2])); return r
import time, check
if __name__ == '__main__':
    rims = [dict(id=k + '-R', kind='Rim', panels=[k], material='aluminium', solid=panels[k]) for k in ks]
    cl = []
    for key, ps in loadm_r06('seams').items():
        k, l = key.split('-')[:2]; n = Counter()
        for t, m in ps:
            kind = 'Pad' if t.endswith('Pad') else 'Bolt' if t[0] == 'M' else t; n[t] += 1
            cl.append(dict(id=key + '-' + t.replace(' ', '-') + str(n[t]), kind=kind, panels=[k, l], link=key, material='stainless', solid=m))
    print('R06 as it is, no covers: envelope passes, heat fails about 36 clamps, cover, plan fail')
    setp(rims=rims, clamps=cl, covers=[], drains=[])
    for n in () if 'water' in sys.argv else ('envelope', 'heat'): run(n)
    # cover checks run in worker processes, so test the functions here directly
    def skin(extra=[], only=ks):
        check._W = [p['solid'] for p in rims + cl if p['kind'] in check.WEATHER] + extra + [m for ps in collars.values() for t, m in ps] + beams
        check._B = np.array([bounds(m) for m in check._W]); r = sum([check._facet(k) for k in only], []); return len(r), sorted({x[1] for x in r})[:9]
    if 'water' in sys.argv: skin = lambda *a, **b: ''
    some = check.BAY + ['W005', 'F014', 'C021', 'B040', 'C003']
    print('  open R06 seams  ', skin(only=some))
    def full(k, grow=6):  # the whole facet as one plate, a bit too big
        q = s.Polygon(local(k, N[k])[:, :2]).buffer(grow, join_style=2, mitre_limit=20); x, y, z = R[k]
        return trans(extrude(coords(q), 8), N[k][0] - 4 * z, x, y, z)
    plates_ = {k: full(k) for k in ks}
    print('  closed skin     ', skin(list(plates_.values()), some))
    ang = lambda q: up[q[0]] * up[q[1]] * R[q[0]][2] @ R[q[1]][2]
    for name, q in (('flat', max(direct, key=ang)), ('sharp', min(direct, key=ang)), ('C008-C015', ('C008', 'C015'))):
        e = direct[q].mean(0); h = M.sphere(9, 24).translate(e.tolist())
        print('  18 mm hole in a seam,', name, q, skin([m - h for m in plates_.values()], list(q)))
    if 'water' not in sys.argv: sys.exit()
    # water: a closed skin has no puddle, a dent has one
    setp(rims=[dict(id=k, kind='Rim', panels=[k], solid=m) for k, m in plates_.items()], covers=[], clamps=[], drains=[])
    run('pond'); f = check.flow(); print('   total m2', round(f['total']))
    k = 'C010'; x, y, z = R[k]; c = N[k].mean(0); q = [p for p in plates_ if p != k]
    dent = plates_[k] - M.cylinder(400, 200, 200, 24).translate((c - [0, 0, 200]).tolist()) + M.cylinder(5, 205, 205, 24).translate((c - [0, 0, 160]).tolist())
    setp(rims=[dict(id=p, kind='Rim', panels=[p], solid=plates_[p]) for p in q] + [dict(id=k, kind='Rim', panels=[k], solid=dent)], covers=[], clamps=[], drains=[])
    print('  dent in C010 at', c[:2].round()); run('pond')
