"""Break the supports on purpose and see that check.under notices. Changes nothing on disk."""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import check as CK
from ctx import *
if __name__ == '__main__':
    good = CK.P('under'); rims = CK.P('rims')
    def run(name, ps, want):
        CK._parts['under'] = ps; r = CK.under(full=True); hit = any(want in x for x in r); print('%-34s %s %s' % (name, 'noticed' if hit else 'MISSED', [x for x in r if want in x][:1])); return hit
    first = lambda kind, **k: next(i for i, p in enumerate(good) if p['kind'] == kind and all(p.get(a) == b for a, b in k.items()))
    def moved(i, v): q = list(good); q[i] = dict(q[i], solid=q[i]['solid'].translate(v)); return q
    base = CK.under(); print('as built: %s' % (base[:4] or 'pass')); ok = []
    i = next(i for i, p in enumerate(good) if p['kind'] == 'Node' and 'tube' in p and len(p['rails']) > 1)
    ok.append(run('joint left out', good[:i] + good[i + 1:], 'free'))
    def off(p): x = bounds(p['solid']).mean(0); l = lines[p['tube'] - 1]; return unit(x - l[norm(l - x, axis=1).argmin()]) * 3
    j = next(j for j, p in enumerate(good) if p['kind'] == 'Node' and 'tube' in p and (p['solid'].translate(off(p).tolist()) ^ beams[p['tube'] - 1]).volume() < 1)      # one that does not grip round the tube
    ok.append(run('joint 3 mm off its tube', moved(j, off(good[j]).tolist()), 'does not touch its tube'))
    h = first('Hanger'); ok.append(run('hanger 40 mm lower', moved(h, (0, 0, -40.)), 'does not touch its rail or tube'))
    c = first('Clip'); ok.append(run('clip 40 mm lower', moved(c, (0, 0, -40.)), 'rubber is not on a wing'))
    u = first('Rubber'); ok.append(run('rubber 5 mm lower', moved(u, (0, 0, -5.)), 'rubber is not'))
    q = first('Screw'); ok.append(run('screw left out', good[:q] + good[q + 1:], 'no rubber or screw'))
    r = first('Rail'); ok.append(run('rail left out', good[:r] + good[r + 1:], 'no Rail'))
    print('all noticed' if all(ok) else 'THE CHECK IS BLIND SOMEWHERE'); sys.exit(not all(ok))
