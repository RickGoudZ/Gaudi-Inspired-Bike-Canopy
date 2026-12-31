import bpy, json, os
E = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'expect.json')))
F = lambda *a: print('FAULT', *a)
S = [s for s in bpy.data.scenes if 'Assembled' in s.name]; A = [s for s in bpy.data.scenes if 'nstallation' in s.name]
if len(S) != 1 or len(A) != 1: F('scenes', [s.name for s in bpy.data.scenes])
else:
    S, A = S[0], A[0]; bpy.context.window.scene = S; bpy.context.view_layer.update(); have = {}; box = {}
    for o in S.objects:
        if o.type != 'MESH' or o.hide_render: continue
        for i in str(o.get('ids', '')).split():
            have[i] = have.get(i, 0) + 1
        k = o.get('kind')
        if k and len(o.data.vertices):
            c = [o.matrix_world @ v.co * 1000 for v in o.data.vertices]
            q = box.setdefault(k, [1e9] * 3 + [-1e9] * 3)
            for n in range(3): q[n] = min(q[n], min(v[n] for v in c)); q[n + 3] = max(q[n + 3], max(v[n] for v in c))
    miss = [i for i in E['ids'] if i not in have]; extra = [i for i in have if i not in set(E['ids'])]; twice = [i for i in have if have[i] > 1]
    if miss: F(len(miss), 'parts missing', miss[:6])
    if extra: F(len(extra), 'unknown parts', extra[:6])
    if twice: F(len(twice), 'parts twice', twice[:6])
    for k, b in E['box'].items():
        if k not in box or max(abs(a - c) for a, c in zip(b, box[k])) > .5: F('place of', k, 'is wrong', [round(x) for x in box.get(k, [])])
    if any(o.name.startswith('R06 ') and o.type == 'MESH' and not o.hide_render for o in S.objects): F('old R06 panels still shown')
    if not any(o.name.startswith('SW |') for o in S.objects): F('steel frame missing')
    # installation scene: panels appear in the order of mount.json
    first = {}
    bpy.context.window.scene = A; n0 = None
    for t in (1, 450, 900, A.frame_end):
        A.frame_set(t); vis = sum(1 for o in A.objects if o.type == 'MESH' and not o.hide_render); print('frame', t, 'shown', vis)
        if n0 is not None and vis <= n0: F('nothing is added between frames before', t)
        n0 = vis
    for o in A.objects:
        if o.get('panel') and o.animation_data:
            A_ = [k for l in o.animation_data.action.layers for s in l.strips for b in s.channelbags for f in b.fcurves if f.data_path == 'hide_render' for k in f.keyframe_points if k.co[1] == 0]
            if A_: first[o['panel']] = min(k.co[0] for k in A_)
    want = sorted(E['panels'], key=lambda k: E['steps'][k]); got = sorted(first, key=first.get)
    if want != got: F('installation order differs from mount.json', len(got), got[:5], want[:5])
print('CHECKED')
