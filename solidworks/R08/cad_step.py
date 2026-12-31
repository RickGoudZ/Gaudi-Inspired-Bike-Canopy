"""Solids with flat faces as STEP files (AP214, millimetres, SolidWorks axes: y up) for the parts that are not built natively in SolidWorks.

    from cad_step import write_step;  write_step(file, [(name, manifold solid), ...])

Neighbouring triangles in one plane become one face with its holes, so SolidWorks gets real flat faces and not a mesh.
"""
from ctx import *
SW = np.array([[1., 0, 0], [0, 0, 1], [0, -1, 0]])                # Blender (x, y, z) -> SolidWorks (x, z, -y)


def faces(m, tol=.004):
    """(points, [(normal, [loop of point numbers, ...])]): outer loop first, counter-clockwise seen from outside."""
    for size, thin in ((1e-4, 0), (1e-3, .002), (1e-3, .01), (1e-2, .03), (0, .01)):      # weld points that lie together; when an edge then has more than two faces, take out the smallest slivers first
        g = (m.simplify(thin) if thin else m).to_mesh64(); v = np.array(g.vert_properties)[:, :3]; f = np.array(g.tri_verts).astype(int)
        if size:
            _, first, inv = np.unique(np.round(v / size).astype(np.int64), axis=0, return_index=True, return_inverse=True); v = v[first]; f = inv.reshape(-1)[f]; f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])]
        e = np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); one = {tuple(q) for q in e}
        if len(one) == len(e) and all((y, x) in one for x, y in one): break
    c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]); A = norm(c, axis=1); n = c / np.maximum(A, 1e-12)[:, None]
    edge = {}
    for t, (a, b, d) in enumerate(f):
        for q in ((a, b), (b, d), (d, a)): edge[q] = t
    group = -np.ones(len(f), int); out = []
    for t0 in np.argsort(-A):                                     # grow from the largest triangle: small slivers follow the plane of the big one
        if group[t0] >= 0: continue
        gid = len(out); nn = n[t0]; h = nn @ v[f[t0, 0]]; group[t0] = gid; todo = [t0]
        while todo:
            t = todo.pop(); a, b, d = f[t]
            for q in ((b, a), (d, b), (a, d)):
                u = edge.get(q, -1)
                if u >= 0 and group[u] < 0 and abs(v[f[u]] @ nn - h).max() < tol and (n[u] @ nn > .999 or A[u] < .02): group[u] = gid; todo.append(u)
        out.append(nn)
    res = []; border = defaultdict(list)
    for (a, b), t in edge.items():
        if group[edge.get((b, a), t)] != group[t] or (b, a) not in edge: border[group[t]].append((a, b))
    used = Counter(); fan = defaultdict(set)
    for gid, es in border.items():
        for a, b in es: fan[a].add(gid)
    corner = {a for a, q in fan.items() if len(q) > 2}            # a point between two faces only lies on a straight edge
    for gid, es in border.items():
        nxt = defaultdict(list)
        for a, b in es: nxt[a].append(b)
        loops_ = []
        while nxt:
            a = next(iter(nxt)); loop = [a]; p = None
            while True:
                bs = nxt[loop[-1]]; b = bs[0]
                if len(bs) > 1 and p is not None:                  # two loops touch in a point: turn as sharply left as possible, to keep them apart
                    d = v[loop[-1]] - v[p]; nn = out[gid]; ang = [np.arctan2(np.cross(d, v[x] - v[loop[-1]]) @ nn, d @ (v[x] - v[loop[-1]])) for x in bs]; b = bs[int(np.argmin(ang))]
                bs.remove(b); p = loop[-1]
                if not bs: del nxt[p]
                if b == a: break
                loop.append(b)
            loops_.append(loop)
        res.append((out[gid], loops_))
    # straight runs: drop points that every face on them sees as straight
    keep = set()
    for nn, ls in res:
        for l in ls:
            q = v[l]; a = q - np.roll(q, 1, 0); b = np.roll(q, -1, 0) - q; dev = norm(np.cross(a, b), axis=1) / np.maximum(norm(a + b, axis=1), 1e-9)
            keep |= {i for i, x in zip(l, dev) if x > 1e-4 or i in corner}
    fin = []
    for nn, ls in res:
        ls = [[i for i in l if i in keep] for l in ls]; ls = [l for l in ls if len(l) > 2]
        if not ls: continue
        area = [.5 * np.cross(v[l], np.roll(v[l], -1, 0)).sum(0) @ nn for l in ls]; o = int(np.argmax(area)); fin.append((nn, [ls[o]] + [l for i, l in enumerate(ls) if i != o]))
    return v, fin


def write_step(file, solids, clean=0, tol=.004):
    L = []; add = lambda t: (L.append(t), len(L) + 20)[1]; R3 = lambda p: '(%.6f,%.6f,%.6f)' % tuple(p); breps = []; count = 0
    for name, m in solids:
        for q, part in enumerate(m.decompose()):
            if part.volume() < 1: continue
            if clean: ball = M.cube([2 * clean] * 3, True); part = max(part.minkowski_sum(ball).minkowski_difference(ball).simplify(clean / 2).decompose(), key=lambda x: x.volume())      # points .001 mm apart that do not touch: SolidWorks glues them and the part breaks
            v, fs = faces(part, tol); v = v @ SW.T; vid = {}; eid = {}; ids = []
            def vert(i):
                if i not in vid: p = add("CARTESIAN_POINT('',%s)" % R3(v[i])); vid[i] = (p, add("VERTEX_POINT('',#%d)" % p))
                return vid[i]
            for n, ls in fs:
                n = SW @ n; bounds_ = []
                for w, l in enumerate(ls):
                    o = []
                    for a, b in zip(l, l[1:] + l[:1]):
                        k = (min(a, b), max(a, b))
                        if k not in eid:
                            pa, pb = vert(k[0]), vert(k[1]); d = v[k[1]] - v[k[0]]; ln = norm(d); dr = add("DIRECTION('',%s)" % ('(%.9f,%.9f,%.9f)' % tuple(d / ln))); vc = add("VECTOR('',#%d,%.6f)" % (dr, ln)); li = add("LINE('',#%d,#%d)" % (pa[0], vc)); eid[k] = add("EDGE_CURVE('',#%d,#%d,#%d,.T.)" % (pa[1], pb[1], li))
                        o.append(add("ORIENTED_EDGE('',*,*,#%d,%s)" % (eid[k], '.T.' if a < b else '.F.')))
                    lp = add("EDGE_LOOP('',(%s))" % ','.join('#%d' % x for x in o)); bounds_.append(add("%s('',#%d,.T.)" % ('FACE_OUTER_BOUND' if w == 0 else 'FACE_BOUND', lp)))
                x = v[ls[0][1]] - v[ls[0][0]]; x = x - n * (x @ n); x = x / norm(x); a = add("AXIS2_PLACEMENT_3D('',#%d,#%d,#%d)" % (vert(ls[0][0])[0], add("DIRECTION('',(%.9f,%.9f,%.9f))" % tuple(n)), add("DIRECTION('',(%.9f,%.9f,%.9f))" % tuple(x))))
                ids.append(add("ADVANCED_FACE('',(%s),#%d,.T.)" % (','.join('#%d' % b for b in bounds_), add("PLANE('',#%d)" % a)))); count += 1
            sh = add("CLOSED_SHELL('',(%s))" % ','.join('#%d' % x for x in ids)); breps.append(add("MANIFOLD_SOLID_BREP('%s',#%d)" % (name if q == 0 else '%s part %d' % (name, q + 1), sh)))
    title = os.path.splitext(os.path.basename(file))[0]
    head = ["APPLICATION_CONTEXT('automotive design')", "APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#1)", "PRODUCT_CONTEXT('',#1,'mechanical')", "PRODUCT('%s','%s','',(#3))" % (title, title), "PRODUCT_DEFINITION_FORMATION('','',#4)",
            "PRODUCT_DEFINITION_CONTEXT('part definition',#1,'design')", "PRODUCT_DEFINITION('design','',#5,#6)", "PRODUCT_DEFINITION_SHAPE('','',#7)", "(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))", "(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))",
            "(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())", "UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.005),#9,'distance_accuracy_value','')", "(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#12)) GLOBAL_UNIT_ASSIGNED_CONTEXT((#9,#10,#11)) REPRESENTATION_CONTEXT('',''))",
            "CARTESIAN_POINT('',(0.,0.,0.))", "DIRECTION('',(0.,0.,1.))", "DIRECTION('',(1.,0.,0.))", "AXIS2_PLACEMENT_3D('',#14,#15,#16)", "ADVANCED_BREP_SHAPE_REPRESENTATION('%s',(#17,%s),#13)" % (title, ','.join('#%d' % b for b in breps)), "SHAPE_DEFINITION_REPRESENTATION(#8,#18)"]
    with open(file, 'w') as f:
        f.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('%s','2026-12-26T00:00:00',(''),(''),'','','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n" % title)
        f.writelines('#%d=%s;\n' % (i + 1, t) for i, t in enumerate(head)); f.writelines('#%d=%s;\n' % (i + 21, t) for i, t in enumerate(L)); f.write('ENDSEC;\nEND-ISO-10303-21;\n')
    return len(breps), count


if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'cad', 'step'), exist_ok=True); import time
    for g, kind, n in (('covers', 'Strip', 10), ('under', 'Hanger', 5), ('clamps', 'Bolt', 5)):
        t = time.time(); ps = [p for p in load_parts(g) if p['kind'] == kind][:n]; print(kind, write_step(os.path.join(HERE, 'cad', 'step', 'Test %s.step' % kind), [(p['id'], p['solid']) for p in ps]), sum(p['solid'].num_tri() for p in ps), round(sum(p['solid'].volume() for p in ps)), '%.1f s' % (time.time() - t))
