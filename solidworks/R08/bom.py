"""Bill of materials, from every group that exists in out/: parts.csv (one row per part) and weights.csv (per kind).

Mass is volume x DENSITY. Main size: area in m2 for sheets (volume / 16 mm sheet thickness), otherwise the length
along the main axis of the solid in mm. weights.csv ends with the total above ground: drains are set in or flush
with the ground, so Channel and Grate are listed per kind but left out of that total.
"""
from ctx import *
import csv

GROUPS = ['rims', 'clamps', 'covers', 'drains', 'under']
BELOW_GROUND = {'Channel', 'Grate'}
SHEET_T = 16.                                                    # polycarbonate sheet thickness, mm
path = lambda *a: os.path.join(HERE, *a)

rows = []
for g in GROUPS:
    if not os.path.exists(path('out', g + '.z')): continue
    for p in load_parts(g):
        m = p['solid']; v = m.volume()                           # mm3
        mass = v / 1e9 * DENSITY[p['material']]
        if p['kind'] == 'Sheet': size = '%.3f m2' % (v / SHEET_T / 1e6)
        else:
            q = vv(m); c = q - q.mean(0); axis = np.linalg.svd(c, full_matrices=False)[2][0]
            size = '%.0f mm' % np.ptp(q @ axis)
        rows.append(dict(id=p['id'], kind=p['kind'], panels=' '.join(p['panels']), material=p['material'],
                         mass=mass, size=size))

with open(path('parts.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['id', 'kind', 'panels', 'material', 'mass in kg', 'main size'])
    for r in rows: w.writerow([r['id'], r['kind'], r['panels'], r['material'], '%.4f' % r['mass'], r['size']])

per = {}
for r in rows:
    n, t = per.get(r['kind'], (0, 0.))
    per[r['kind']] = (n + 1, t + r['mass'])
above = [r for r in rows if r['kind'] not in BELOW_GROUND]
with open(path('weights.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['kind', 'number', 'total mass in kg'])
    for kind, (n, t) in per.items(): w.writerow([kind, n, '%.3f' % t])
    w.writerow(['total above ground', len(above), '%.3f' % sum(r['mass'] for r in above)])
print('parts', len(rows), {k: v[0] for k, v in per.items()}, 'above ground %.1f kg' % sum(r['mass'] for r in above))
