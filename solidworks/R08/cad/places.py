"""place/Panels.json and place/Roof A R08.json for Place.cs, and log/seam.txt for the close-up picture. Reads json only.   python cad/places.py"""
import json, os, glob
os.chdir(os.path.dirname(os.path.abspath(__file__))); os.makedirs('place', exist_ok=True); os.makedirs('log', exist_ok=True)
SETS = ['Joints', 'Clips and hangers', 'Clamps', 'Collars', 'Rain skin', 'Seals', 'Drains']
sw = lambda p: (p[0], p[2], -p[1])                                  # roof (x, y, z) -> SolidWorks (x, z, -y)


def write(f, data):                                                 # a file that stays the same keeps its time: port.sh skips that step
    new = json.dumps(data)
    if not os.path.exists(f) or open(f).read() != new: open(f, 'w').write(new)


rows = []
for f in sorted(glob.glob('panels/*.json')):
    j = json.load(open(f)); k = j['id']; X, Y, Z = j['axes']; o = j['origin']; out = j['outline']
    # a panel part is drawn in (x, y, z) of the panel frame: point in roof = origin + x X + y Y + z Z
    mid = [sum(q[i] for q in out) / len(out) for i in (0, 1)]                  # 'in': points that have to lie inside the box of the placed part
    pts = [sw([(o[i] + (mid[0] + .8 * (x - mid[0])) * X[i] + (mid[1] + .8 * (y - mid[1])) * Y[i]) / 1000 for i in range(3)]) for x, y in out]
    rows.append({'file': 'Panel ' + k, 'id': k, 'R': [v for a in (X, Y, Z) for v in sw(a)], 't': [v / 1000 for v in sw(o)], 'in': pts})
assert len(rows) == 180, ('panel recipes', len(rows))
write('place/Panels.json', {'rows': rows})

top = ['Frame.SLDPRT', 'Rails.SLDPRT', 'Panels.SLDASM'] + [n + '.SLDASM' for n in SETS]
write('place/Roof A R08.json', {'rows': [{'file': f, 'id': f, 'R': [1, 0, 0, 0, 1, 0, 0, 0, 1], 't': [0, 0, 0]} for f in top]})

if os.path.exists('place/Clamps.json'):                             # close-up: a clamp with a free view from the isometric side, else the highest one
    pads = [r for r in json.load(open('place/Clamps.json'))['rows'] if r['id'].endswith('-Top-Pad')]
    q = next((r for r in pads if r['id'] == 'F046-C027-2-C027-Top-Pad'), None) or max(pads, key=lambda r: r['box'][4])
    b = q['box']; open('log/seam.txt', 'w').write('at=%.4f,%.4f,%.4f,0.2' % tuple((b[i] + b[i + 3]) / 2 for i in range(3)))
print('panels', len(rows), 'top', len(top))
