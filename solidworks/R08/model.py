"""R08 Blender file: the R06 steel and collars with the R08 parts of out/*.z (BUILD.md section 6).

    "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --python-exit-code 3 --python model.py

Reads ../R06/Roof-A-R06.blend (never saved) and writes Roof-A-R08.blend next to this script. Takes whatever
groups exist in out/, so run it again after any builder changes its parts. Needs no manifold3d: out/<group>.z
is zlib-compressed JSON with plain vertex and triangle lists.
"""
import bpy, json, os, time, zlib
from mathutils import Vector

T = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
R06 = os.path.join(HERE, '..', 'R06')
GROUPS = ('rims', 'clamps', 'covers', 'drains', 'under')
order = json.load(open(os.path.join(HERE, 'mount.json'))); LATE = json.load(open(os.path.join(HERE, 'late.json')))['rails']

bpy.ops.wm.open_mainfile(filepath=os.path.join(R06, 'Roof-A-R06.blend'))
D = bpy.data
S = next(s for s in D.scenes if 'Assembled' in s.name)
A = next(s for s in D.scenes if 'nstallation' in s.name)
S.name = '01   R08   |   Assembled'; A.name = '02   R08   |   Installation sequence'
bpy.context.window.scene = S

# ---- remove the R06 panels and seam clamps; steel (SW |) and collars stay untouched ------------------
KEEP = ('SW |', '01   |', '02   |   Six', '03   |', 'R06   |   Cameras')
keep = {o for c in D.collections if c.name.startswith(KEEP) for o in c.objects}
D.batch_remove([o for o in D.objects if o not in keep])
D.batch_remove([c for c in D.collections if not c.name.startswith(KEEP)])
cameras = next(c for c in D.collections if c.name.startswith('R06   |   Cameras'))
cameras.name = 'R08   |   Cameras'
D.batch_remove([o for o in cameras.objects if o.name != 'Overview'])
S.timeline_markers.clear(); S.timeline_markers.new('Overview', frame=1).camera = D.objects['Overview']
top = D.cameras.new('Top'); top.type = 'ORTHO'; top.ortho_scale = 21.5
top = D.objects.new('Top', top); cameras.objects.link(top); top.location = (0, 0, 40); top.rotation_euler = (0, 0, 1.5707963)
S.timeline_markers.new('Top', frame=11).camera = top
D.batch_remove(list(D.texts))


# ---- colours ----------------------------------------------------------------------------------------
def mat(name, rgb, alpha=1.):
    m = D.materials.get('R08 ' + name) or D.materials.new('R08 ' + name)
    m.diffuse_color = (*rgb, alpha); m.roughness = .55; m.metallic = 0.
    return m


def colour(kind, material):
    if material == 'EPDM': return mat('EPDM', (.012, .012, .014))
    if material == 'polycarbonate sheet 16': return mat('Sheet', (.86, .96, .95), .30)
    if material == 'polycarbonate 2': return mat('Clear polycarbonate', (.20, .50, .95), .50)
    if kind == 'Cap': return mat('Pressure plate', (.97, .36, .065))          # the R06 orange
    if kind == 'Back': return mat('Split band', (.49, .57, .60))              # as in R06
    if kind in ('Bolt', 'Pin', 'FlangeBolt', 'Shim'): return mat('Fastener', (.07, .091, .115))
    if kind in ('Rail', 'Node', 'Clip', 'Hanger', 'Screw'): return mat('Support', (.14, .19, .21))      # as dark as the tubes, so that the arches lead
    if kind == 'Channel': return mat('Drain concrete', (.16, .165, .17))
    if kind == 'Grate': return mat('Drain grate', (.055, .06, .065))
    if kind == 'Cover': return mat('Junction cover', (.47, .49, .52))
    if kind == 'Strip': return mat('Folded aluminium', (.55, .58, .61))
    return mat('Aluminium', (.66, .68, .70))


# ---- objects: one per panel and kind (rims), per clamp and kind (clamps), else one per part ----------
def load(group):
    f = os.path.join(HERE, 'out', group + '.z')
    if not os.path.exists(f): print('not built yet:', group); return []
    with open(f, 'rb') as h: return json.loads(zlib.decompress(h.read()))


def collection(name, scene):
    c = D.collections.get(name)
    if not c: c = D.collections.new(name); scene.collection.children.link(c)
    return c


bunch = {}
for g in GROUPS:
    for p in load(g):
        key = p['panels'][0] if g == 'rims' else p['link'] if g == 'clamps' else p['id']
        bunch.setdefault((g, p['kind'], key), []).append(p)

centre = {}                                     # panel -> origin shared by all its objects (metres)
for (g, kind, key), parts in bunch.items():
    if kind == 'Rim':
        v = [a for p in parts for a in p['mesh'][0]]; centre[key] = Vector([sum(c) / len(v) / 1000 for c in zip(*v)])

made = {}
for (g, kind, key), parts in bunch.items():
    name = parts[0]['id'] if len(parts) == 1 and g in ('covers', 'drains', 'under') else '%s %s' % (key, kind)
    vs, fs = [], []
    for p in parts:
        v, f = p['mesh']; n = len(vs)
        fs += [(a + n, b + n, c + n) for a, b, c in f]; vs += [Vector(a) * .001 for a in v]
    o0 = centre[key] if g == 'rims' else sum(vs, Vector()) / len(vs)
    m = D.meshes.new(name); m.from_pydata([v - o0 for v in vs], [], fs); m.materials.append(colour(kind, parts[0]['material'])); m.update()
    o = D.objects.new(name, m); o.location = o0
    o['kind'] = kind; o['ids'] = ' '.join(p['id'] for p in parts); o['material'] = parts[0]['material']
    o['panels'] = ' '.join(sorted({k for p in parts for k in p['panels']}))
    for a in ('link', 'foot', 'width', 'downhill'):
        if a in parts[0]: o[a] = parts[0][a]
    if g == 'rims': o['step'] = order[key]['step']
    collection(('R08 support   |   ' if g == 'under' else 'R08   |   ') + kind, S).objects.link(o)
    made[g, kind, key] = o
print('%d parts in %d objects (%.0f s)' % (sum(map(len, bunch.values())), len(made), time.time() - T))


# ---- installation: collars and welded supports, panels (mount.json), the bolted rails, flashing and strips, then covers and clamps --
def is_late(i): return i in LATE or any(i.startswith((r + '-', 'Clip-' + r[5:] + '-')) for r in LATE)


def animate(objects, keys):
    """Give all objects the same action; keys(o) keys the first one."""
    first = objects[0]; keys(first)
    ad = first.animation_data
    for o in objects[1:]:
        o.animation_data_create(); o.animation_data.action = ad.action; o.animation_data.action_slot = ad.action_slot


def show(o, frame):
    for value, t in ((True, frame - 1), (False, frame)):
        for path in ('hide_viewport', 'hide_render'):
            setattr(o, path, value); o.keyframe_insert(data_path=path, frame=t)


def copy(o, col):
    p = o.copy(); p.name = 'Install ' + o.name; col.objects.link(p); return p


panel_objects = {}
for (g, kind, key), o in made.items():
    if g == 'rims': panel_objects.setdefault(key, []).append(o)
col = collection('Install   |   180 panels', A)
for k, objects in panel_objects.items():
    q = order[k]; t = 5 * q['step'] - 4
    copies = [copy(o, col) for o in objects]
    for c in copies: c['panel'] = k; c['step'] = q['step']; c.name = 'Step %03d   %s %s' % (q['step'], k, c['kind'])

    def keys(o, q=q, t=t):
        show(o, t); base = o.location.copy()
        for dt, v in ((0, Vector(q['vector']) + Vector(q['slide'])), (2, Vector(q['slide'])), (4, Vector())):
            o.location = base + v * .001; o.keyframe_insert(data_path='location', frame=t + dt)
        for layer in o.animation_data.action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        if fc.data_path == 'location':
                            for point in fc.keyframe_points: point.interpolation = 'LINEAR'
    animate(copies, keys)

last = 5 * max(q['step'] for q in order.values()) + 1                 # 901
stages = [('Install   |   Flashing and strips', last + 5, ('Flashing', 'Strip', 'Slit', 'Tape', 'Lip')),
          ('Install   |   Junction covers and clamps', last + 10, ('Cover', 'Bed', 'Pad', 'Cap', 'Back', 'Bolt')),
          ('Install   |   Bolted rails from below', last, ('Rail', 'Clip', 'Rubber', 'Screw', 'FlangeBolt', 'Shim')),
          ('Install   |   Supports that are up first', 1, ('Rail', 'Node', 'Clip', 'Hanger', 'Rubber', 'Screw'))]
for name, frame, kinds in stages:
    col = collection(name, A)
    copies = [copy(o, col) for (g, kind, key), o in made.items() if g in ('covers', 'clamps', 'under') and kind in kinds and (g == 'under') == ('rails' in name or 'first' in name) and (g != 'under' or is_late(key) == ('rails' in name))]
    if copies: animate(copies, lambda o: show(o, frame))
for (g, kind, key), o in made.items():                                # drains are in the ground before the roof
    if g == 'drains': collection('Install   |   Drains', A).objects.link(o)

# ---- scene settings, notes, save ---------------------------------------------------------------------
S.frame_start = 1; S.frame_end = 11; A.frame_start = 1; A.frame_end = last + 20
world = D.worlds.get('R08 sky') or D.worlds.new('R08 sky'); world.color = (.80, .83, .86)
for sc in (S, A):
    sc.world = world; sc.camera = D.objects['Overview']; sc.render.engine = 'BLENDER_WORKBENCH'
    sc.render.resolution_x = 1600; sc.render.resolution_y = 1000; sc.render.resolution_percentage = 100
    sc.render.film_transparent = False; sc.render.image_settings.file_format = 'PNG'; sc.view_settings.view_transform = 'Standard'
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'; sh.show_cavity = True; sh.cavity_type = 'BOTH'
    sh.show_object_outline = True; sh.object_outline_color = (.07, .09, .11)
    sc.frame_set(1)
A.frame_set(A.frame_end)
for screen in D.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            sp = area.spaces.active; sp.camera = D.objects['Overview']; sp.region_3d.view_perspective = 'CAMERA'
            sp.shading.color_type = 'MATERIAL'; sp.overlay.show_overlays = False
D.texts.new('START HERE | R08').write(
    'Roof A R08, rain-tight clear panels. Scene 01: the finished roof (frame 1 overview, frame 11 top view).\n'
    'Scene 02: installation. Collars, joints and welded rails first, then panels one per five frames (mount.json),\n'
    'then the bolted rails, frame %d flashing and strips, frame %d junction covers and clamps. One collection per kind of part; each object lists its part\n'
    'ids in the custom property "ids". Made by model.py; parts.csv has the masses.\n' % (last + 5, last + 10))
D.orphans_purge(do_recursive=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'Roof-A-R08.blend'), compress=True)
print('saved Roof-A-R08.blend (%.0f s)' % (time.time() - T))
