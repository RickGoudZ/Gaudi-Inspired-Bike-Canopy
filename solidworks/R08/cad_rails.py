"""cad/rails.json for cad/Rails.cs: middle line, size and ends of every rail, metres, SolidWorks axes."""
from ctx import *
from cad_step import SW
def mass(m):
    g = m.to_mesh64(); v = np.array(g.vert_properties)[:, :3]; q = v[np.array(g.tri_verts)]; o = v.mean(0); q = q - o; w = np.einsum('ij,ij->i', q[:, 0], np.cross(q[:, 1], q[:, 2])); return o + (q.sum(1) * w[:, None]).sum(0) / 4 / w.sum()
P_ = json.load(open('plan.json'))['rails']; late = json.load(open('late.json'))['rails']; have = {p['id']: p for p in load_parts('under') if p['kind'] == 'Rail'}; out = []
for r in P_:
    m = have[r['id']]['solid']; e = np.array(r['line'], float); t = unit(e[1] - e[0]); u = vv(m) @ t; f = 10. if r['id'] in late else 0.
    c = m.trim_by_plane(t.tolist(), float((u.min() + u.max()) / 2 - 20)).trim_by_plane((-t).tolist(), -float((u.min() + u.max()) / 2 + 20)); c = mass(c); c = c - t * (c @ t)      # middle of the round tube, half-way: centre of mass, the mean of the corner points lies up to 1 mm beside it
    d, th = map(float, r['size'][3:].split('x')); a, b = c + t * (u.min() + f), c + t * (u.max() - f)
    out.append(dict(id=r['id'], size='CHS%.1fx%.1f' % (d, th), a=(SW @ a / 1000).tolist(), b=(SW @ b / 1000).tolist(), volume=float(np.pi * (d - th) * th * norm(b - a)), late=r['id'] in late))
json.dump(out, open('cad/rails.json', 'w')); print(len(out), Counter(r['size'] for r in out))
