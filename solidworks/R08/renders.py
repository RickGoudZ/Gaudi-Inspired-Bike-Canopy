"""Workbench pictures of Roof-A-R08.blend -> renders/*.png (1600 x 1000, sections 1600 x 1200). The .blend is not saved.

    "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --python-exit-code 3 --python renders.py [-- name ...]

The close-ups are aimed at the parts themselves, so they follow the model. Give names (e.g. -- 04 05) to
render only those.
"""
import bpy, bmesh, os, sys
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'renders'); os.makedirs(OUT, exist_ok=True)
ONLY = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, 'Roof-A-R08.blend'))
D = bpy.data
S = next(s for s in D.scenes if 'Assembled' in s.name); A = next(s for s in D.scenes if 'nstallation' in s.name)
Z = Vector((0, 0, 1))


for sc in D.scenes: sc.timeline_markers.clear()             # markers bound to cameras would override scene.camera


def use(scene, frame=1):
    bpy.context.window.scene = scene; scene.frame_set(frame); bpy.context.view_layer.update()


use(S)
for m in {o.data for o in S.objects if o.type == 'MESH' and o.name.startswith('SW |')}: m.set_sharp_from_angle(angle=.35)      # else the light is smeared over the mitres of the tubes


def verts(o): return [o.matrix_world @ v.co for v in o.data.vertices]
def mean(v): return sum(v, Vector()) / len(v)
def size(v): return Vector([max(p[i] for p in v) - min(p[i] for p in v) for i in range(3)])
def mid(v): return Vector([(max(p[i] for p in v) + min(p[i] for p in v)) / 2 for i in range(3)])


kinds = {}
for o in S.objects:
    if o.type == 'MESH' and o.get('kind'): kinds.setdefault(o['kind'], []).append(o)
C = {o: mean(verts(o)) for os_ in kinds.values() for o in os_}


def camera(loc, target, ortho=None, lens=None, up=Z, scene=None):
    m = D.cameras.new('shot'); o = D.objects.new('shot', m); (scene or S).collection.objects.link(o)
    back = (Vector(loc) - Vector(target)).normalized(); right = Vector(up).cross(back).normalized(); y = back.cross(right)
    from mathutils import Matrix
    o.matrix_world = Matrix(((right.x, y.x, back.x, loc[0]), (right.y, y.y, back.y, loc[1]), (right.z, y.z, back.z, loc[2]), (0, 0, 0, 1)))
    m.clip_start = .01; m.clip_end = 200
    if ortho: m.type = 'ORTHO'; m.ortho_scale = ortho
    else: m.lens = lens
    return o


def shot(name, cam, scene=S, frame=1):
    if ONLY and not any(name.startswith(n) for n in ONLY): return
    use(scene, frame); scene.camera = cam; scene.render.filepath = os.path.join(OUT, name + '.png')
    bpy.ops.render.render(write_still=True)


# ---- the clamps: outward normal and seam direction of each -----------------------------------------
clamp = {}
for o in kinds.get('Bolt', []):
    clamp[o['link']] = dict(bolt=C[o])
for kind in ('Cap', 'Back'):
    for o in kinds.get(kind, []): clamp[o['link']][kind] = C[o]
for ln, q in clamp.items():
    q['n'] = (q['Cap'] - q['Back']).normalized()
    other = clamp.get(ln[:-1] + ('2' if ln[-1] == '1' else '1'))
    q['t'] = (other['bolt'] - q['bolt']).normalized() if other else q['n'].orthogonal().normalized()
    q['other'] = other

# ---- ground, only for the pictures: a slab with the drain trenches cut out ---------------------------
def ground():
    bm = bmesh.new()
    for o in kinds.get('Channel', []):                       # the flat underside of a channel is its outline
        low = min(v.z for v in verts(o)); vs = {}
        for f in o.data.polygons:
            ps = [o.matrix_world @ o.data.vertices[i].co for i in f.vertices]
            if max(v.z for v in ps) < low + 1e-4:
                bm.faces.new([vs.setdefault((round(v.x, 5), round(v.y, 5)), None) or vs.__setitem__((round(v.x, 5), round(v.y, 5)), bm.verts.new((v.x, v.y, -.5))) or vs[round(v.x, 5), round(v.y, 5)] for v in ps])
    top = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])['geom']
    bmesh.ops.translate(bm, verts=[v for v in top if isinstance(v, bmesh.types.BMVert)], vec=(0, 0, 1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = D.meshes.new('trenches'); bm.to_mesh(me); hole = D.objects.new('trenches', me); S.collection.objects.link(hole)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); me = D.meshes.new('Ground'); bm.to_mesh(me); g = D.objects.new('Ground', me)
    g.scale = (15, 25, .3); g.location = (0, 0, -.1505); S.collection.objects.link(g); g.color = (.42, .45, .40, 1)
    m = D.materials.new('ground'); m.diffuse_color = (.42, .45, .40, 1); me.materials.append(m)
    mod = g.modifiers.new('cut', 'BOOLEAN'); mod.object = hole; mod.operation = 'DIFFERENCE'; mod.solver = 'EXACT'
    hole.hide_render = True; A.collection.objects.link(g)


ground()

# ---- whole roof --------------------------------------------------------------------------------------
shot('01_overview', D.objects['Overview'])
shot('02_top', D.objects['Top'])
shot('03_underside', camera((-1.6, -8.3, 1.65), (-2.2, -3.0, 4.5), lens=17))
for c in D.collections:
    if c.name.startswith('R08 support'): c.hide_render = True
shot('03b_underside_without_rails', camera((-1.6, -8.3, 1.65), (-2.2, -3.0, 4.5), lens=17))
for c in D.collections:
    if c.name.startswith('R08 support'): c.hide_render = False

# ---- one seam: clamped, with its strip, flattest fold first (the section reads best), then the biggest bolt --
strips = {tuple(sorted(o['panels'].split())): o for o in kinds.get('Strip', [])}
skin = {o['panels']: (o.matrix_world.to_3x3() @ max(o.data.polygons, key=lambda f: f.area).normal) for o in kinds['Rim']}
bolts = {o['link']: o for o in kinds['Bolt']}
taped = {o['panels'] for o in kinds.get('Tape', [])}


def rank(ln):
    a, b, _ = ln.split('-')
    flat = round(abs(skin[a].dot(skin[b])), 1) if a in skin and b in skin else 0
    return (tuple(sorted((a, b))) in strips, a in taped and b in taped, flat, round(size(verts(bolts[ln])).length, 3), clamp[ln]['bolt'].z)


ln = max((l for l in clamp if l.endswith('-1')), key=rank); q = clamp[ln]
n, t, p = q['n'], q['t'], q['bolt']
strip = strips.get(tuple(sorted(ln.split('-')[:2])))
if strip:                                        # up in the pictures is the side the strip is on
    close = [v for v in verts(strip) if (v - p).length < .12]
    if close and (mean(close) - p).dot(n) < 0: n = -n; t = -t
side = t.cross(n).normalized()
shot('04_seam', camera(p + (n * 1.0 + t * .55 + side * .45), p + t * .09, ortho=.52, up=n))

# ---- sections through that seam: at the clamp bolt and halfway between the two clamps ----------------
CUT = dict(Rim=(.50, .53, .57), Bar=(.38, .41, .45), Sheet=(.55, .85, .82), Gasket=(.02, .02, .02), Pad=(.20, .06, .04),
           Tape=(.45, .04, .40), Lip=(.10, .62, .20), Bed=(.55, .30, .75), Strip=(.05, .25, .90), Slit=(.05, .25, .90), Flashing=(.10, .10, .10), Cover=(.75, .75, .20),
           Cap=(.97, .36, .065), Back=(.30, .55, .30), Bolt=(.80, .05, .05), FlangeBolt=(.80, .05, .05), Shim=(.55, .58, .62), Rail=(.93, .72, .16), Node=(.80, .58, .10), Clip=(.98, .50, .05), Hanger=(.98, .50, .05), Rubber=(.20, .06, .04), Screw=(.80, .05, .05), Tube=(.16, .20, .23))
NAMES = dict(Rim='aluminium rim', Bar='joint bar', Sheet='16 mm sheet', Gasket='gasket', Pad='clamp pad', Tape='EPDM tape', Lip='EPDM lip', Bed='EPDM bed',
             Strip='cover strip', Slit='slit cover', Flashing='flashing', Cover='junction cover', Cap='clamp top plate',
             Back='clamp back plate', Bolt='bolt', FlangeBolt='M10 bolt of a late rail', Shim='3 mm shims', Rail='rail', Node='joint star', Clip='clip', Hanger='hanger', Rubber='rubber', Screw='M6 stud and nut', Tube='steel tube')


def paint(name, rgb):
    m = D.materials.new(name); m.diffuse_color = (*rgb, 1); return m


def section(name, p, t, n, width, title, extra={}, near=.15):
    if ONLY and not any(name.startswith(x) for x in ONLY): return
    use(S)
    sc = D.scenes.new('section'); sc.render.engine = 'BLENDER_WORKBENCH'; sc.world = S.world
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1200; sc.view_settings.view_transform = 'Standard'
    sc.render.image_settings.file_format = 'PNG'
    sh = sc.display.shading; sh.light = 'FLAT'; sh.color_type = 'MATERIAL'; sh.show_object_outline = True; sh.object_outline_color = (0, 0, 0)
    n = (n - t * n.dot(t)).normalized(); right = n.cross(t).normalized()
    seen = []
    for kind, objects in {**kinds, **extra}.items():
        for o in objects:
            v = verts(o)
            if any(min(x[i] for x in v) > p[i] + near or max(x[i] for x in v) < p[i] - near for i in range(3)): continue
            bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world)
            for co, clear_outer in ((p, True), (p - t * .0005, False)):
                r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=t,
                                           clear_outer=clear_outer, clear_inner=not clear_outer)
                edges = [e for e in r['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
                if edges:
                    vs = list({v for e in edges for v in e.verts}); at = {v: i for i, v in enumerate(vs)}      # flat, in mm; triangle_fill skipped parts of thin strips
                    xy, _, tris, *_ = delaunay_2d_cdt([Vector(((v.co - p).dot(right) * 1000, (v.co - p).dot(n) * 1000)) for v in vs], [(at[e.verts[0]], at[e.verts[1]]) for e in edges], [], 0, 1e-3)
                    walls = [[((v.co - p).dot(right) * 1000, (v.co - p).dot(n) * 1000) for v in e.verts] for e in edges]
                    def solid(f):                             # inside, when a line to the left crosses an odd number of cut edges
                        q = (xy[f[0]] + xy[f[1]] + xy[f[2]]) / 3; return sum((a[1] > q.y) != (b[1] > q.y) and a[0] + (q.y - a[1]) / (b[1] - a[1]) * (b[0] - a[0]) < q.x for a, b in walls) % 2
                    new = [bm.verts.new(p + (co - p).dot(t) * t + right * (q.x / 1000) + n * (q.y / 1000)) for q in xy]
                    for f in {tuple(sorted(f)) for f in tris if len(set(f)) == 3 and solid(f)}: bm.faces.new([new[i] for i in f]).material_index = 1 if clear_outer else 0
            if bm.faces:
                mesh = D.meshes.new('cut'); bm.to_mesh(mesh)
                mesh.materials.clear()
                base = paint('side ' + kind, [c * .75 for c in CUT.get(kind, (.5, .5, .5))]); cap = paint('cut ' + kind, CUT.get(kind, (.5, .5, .5)))
                mesh.materials.append(base); mesh.materials.append(cap)
                sc.collection.objects.link(D.objects.new('cut ' + o.name, mesh))
                if any(abs((x.co - p).dot(right)) < width / 2 and abs((x.co - p).dot(n)) < width * .335 for x in bm.verts) and kind not in seen: seen.append(kind)
            bm.free()
    p = p + n * .008; cam = camera(p + t * 1.0, p, ortho=width, up=n, scene=sc)

    def label(text, x, y, h, mat_):
        cu = D.curves.new('label', 'FONT'); cu.body = text; cu.size = h; cu.materials.append(mat_)
        o = D.objects.new('label', cu); sc.collection.objects.link(o)
        o.matrix_world = cam.matrix_world.copy(); o.matrix_world.translation = p + right * x + n * y + t * .01
    h = width / 62; black = paint('ink', (.02, .02, .02))
    for i, kind in enumerate(k for k in CUT if k in seen):
        x = -width * .48 + (i % 5) * width * .195; y = width * .345 - (i // 5) * h * 1.7
        label(u'\u25a0', x, y, h * 1.3, paint('key ' + kind, CUT[kind])); label(NAMES[kind], x + h * 1.3, y, h, black)
    m = D.meshes.new('band'); m.from_pydata([p + right * x * width + n * y * width + t * .009 for x, y in ((-.5, -.375), (.5, -.375), (.5, -.335), (-.5, -.335))], [], [(0, 1, 2, 3)]); m.materials.append(paint('band', (.80, .83, .87))); sc.collection.objects.link(D.objects.new('band', m))
    label(title + '.  Up is outward.', -width * .48, -width * .36, h, black)
    shot(name, cam, sc)


section('05a_section_clamp', p, t, n, .21, 'section square to seam %s, through the clamp bolt' % ln[:-2])
if q['other']: section('05b_section_tape', (p + q['other']['bolt']) / 2, t, n, .21, 'section square to seam %s, halfway between the two clamps' % ln[:-2])

if kinds.get('Clip'):                              # a clip on its rail, halfway along a seam between two panels that lie nearly flat
    c = max((o for o in kinds['Clip'] if len(o['panels'].split()) == 2 and tuple(sorted(o['panels'].split())) in strips), key=lambda o: (round(abs(skin[o['panels'].split()[0]].dot(skin[o['panels'].split()[1]])), 1), C[o].z))
    a, b = c['panels'].split(); r = next(o for o in kinds['Rail'] if sorted(o['panels'].split()) == sorted((a, b))); v = verts(r); far = max(v, key=lambda x: (x - v[0]).length); tr = (far - max(v, key=lambda x: (x - far).length)).normalized()
    sc_ = [C[o] for o in kinds['Screw'] if o.name.startswith(c.name + '-Screw')]; ps = mean(sc_); ps = C[r] + tr * (ps - C[r]).dot(tr); nr = (skin[a] * (1 if skin[a].z > 0 else -1) + skin[b] * (1 if skin[b].z > 0 else -1)).normalized(); nr = (nr - tr * nr.dot(tr)).normalized()
    section('05c_section_clip', ps + nr * .05, tr, nr, .24, 'section square to seam %s-%s, through the clip screws' % (a, b))
    use(S); shot('05d_clip', camera(ps + (-nr * .3 + tr * .35 + tr.cross(nr) * .6) * .5, ps - nr * .01, ortho=.3, up=nr))

# ---- tube crossing: the longest flashing, seen from outside and above --------------------------------
use(S)
if kinds.get('Flashing'):                        # the longest one, looked at from the outer side of the roof
    o = max(kinds['Flashing'], key=lambda o: (round(size(verts(o)).length, 1), C[o].z))
    target = min(verts(o), key=lambda v: (v - mean(verts(o))).length)
    out = max(o.data.polygons, key=lambda f: f.area).normal.copy()
    if out.dot(target - Vector((0, target.y * .5, 1.5))) < 0: out = -out
else:
    target = Vector((-4.83, -3.6, 4.1)); out = Vector((-.7, 0, .7))
side, along = Vector((-.7, .7, 0)), Vector((0, 0, 1))
if kinds.get('Flashing'):                        # look past the tube: tilt towards the panel the flashing lies on
    panel = mean(verts(next(x for x in kinds['Rim'] if x['panels'] == o['panels'].split()[0])))
    v = verts(o); far = max(v, key=lambda x: (x - v[0]).length); along = (far - max(v, key=lambda x: (x - far).length)).normalized()
    out = (out - along * out.dot(along)).normalized()
    side = along.cross(out).normalized()
    if side.dot(panel - target) < 0: side = -side
orange = paint('shown', (.95, .45, .05)); was = {}      # a strong colour on the flashing, only for this picture
for x in kinds.get('Flashing', []):
    was[x] = (tuple(x.color), list(x.data.materials)); x.color = (.95, .45, .05, 1); x.data.materials.clear(); x.data.materials.append(orange)
shot('06a_tube_flashing', camera(target + (out + side * .8).normalized() * 3, target + side * .15, ortho=1.7, up=along))
for x, (c, ms) in was.items():
    x.color = c; x.data.materials.clear()
    for m in ms: x.data.materials.append(m)
section('06b_section_tube', target + out * .055 - side * .02, along, out, .62, 'section square to the tube at %s' % (o.name if kinds.get('Flashing') else 'the edge'),
        {'Tube': [x for x in S.objects if x.name.startswith('SW |')]}, near=.4)

# ---- junction with its cover ------------------------------------------------------------------------
if kinds.get('Cover'):
    o = max(kinds['Cover'], key=lambda o: (len(o['panels'].split()), C[o].z)); target = mid(verts(o))
else:
    target = Vector((-1.65, -3.2, 5.1))
near = min(clamp.values(), key=lambda c: (c['bolt'] - target).length)
shot('07_junction', camera(target + (near['n'] + Vector((0, -.35, .25))).normalized() * 3, target, ortho=.55))

# ---- crown light slit (|y| < 150) -------------------------------------------------------------------
slits = [v for o in kinds.get('Slit', []) for v in verts(o) if v.x < 0]
if not slits:
    v = [v for o in kinds['Rim'] for v in verts(o) if abs(v.y) < .2 and v.x < -.5]
    top = max(x.z for x in v); slits = [x for x in v if x.z > top - 1.0]
target = mid(slits); w = size(slits).x * 1.2
shot('08_crown_slit', camera(target + Z * 6, target, ortho=w, up=Vector((0, 1, 0))))
t = Vector((-size(slits).x, 0, -size(slits).z)).normalized(); n = Vector((t.z, 0, -t.x)); n = n if n.z > 0 else -n
section('08b_section_slit', target + n * .08, t, n, .75, 'section across the crown slit, halfway along the cover. The tube runs above this view',
        {'Tube': [x for x in S.objects if x.name.startswith('SW |')]}, near=.5)

# ---- one foot with its drain ------------------------------------------------------------------------
drain = [v for o in kinds.get('Channel', []) if o['foot'] == min(x['foot'] for x in kinds['Channel']) for v in verts(o)]
target = mid(drain) + Vector((0, 0, .5)); away = Vector((target.x, target.y, 0)).normalized()
shot('09_foot_drain', camera(target + (away + Z * 1.7).normalized() * 12, target, ortho=4.6))

drain = [v for o in kinds.get('Channel', []) if abs(C[o].y) < 1 and C[o].x > 0 for v in verts(o)]
target = mid(drain) + Vector((0, 0, .3))
shot('09b_middle_foot', camera(target + Vector((.6, -.5, 1.2)).normalized() * 12, target, ortho=3.9))

# ---- installation -----------------------------------------------------------------------------------
for name, frame in (('10_install_panels_a', 300), ('11_install_panels_b', 700), ('12_install_done', A.frame_end)):
    shot(name, D.objects['Overview'], A, frame)
print('renders in', OUT)
