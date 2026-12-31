import bpy,json,os,csv
from mathutils import Vector
D=bpy.data;S=bpy.context.scene
S.name='02   AFTER   |   Raised edge bays'
P=json.load(open('faces.json'))
rows=list(csv.DictReader(open('seating.csv')))
lift=float(rows[0]['rise mm'])/1000
assert lift==.075
def collection(name):
 return D.collections.new(name)
before=collection('R01   |   Trimmed edge bays')
after=collection('R02   |   Full triangles +75 mm')
rig=D.objects.new('SEATING   |   Z = 0.075 m',None);after.objects.link(rig);rig.location.z=lift;rig.empty_display_size=.15
frame=D.objects['SW23 | Barca Roof A Frame']
frame.color=(.075,.097,.113,1)
for o in bpy.context.visible_objects:
 if o.type=='MESH' and o!=frame:o.color=(.44,.58,.61,1)
for row in rows:
 k=row['Panel'];o=D.objects[k]
 for c in list(o.users_collection):c.objects.unlink(o)
 before.objects.link(o)
 o.color=(.94,.45,.095,1) if int(k[1:])%2 else (.075,.48,.46,1)
 a=o.copy();a.name=k+' | R02';a.data=D.meshes.new(k+' | Approved triangle')
 a.data.from_pydata([o.matrix_world.inverted()@(Vector(p)*.001) for p in P[k]],[],[(0,1,2)])
 a.data.update();after.objects.link(a);a.parent=rig
 a['profile']='R02-'+k;a['bay']='E'+str((int(k[1:])-53)//4+1)
 a['clearance bound mm at 75']=float(row['frame bound mm'])
 a['recovered m2']=float(row['restored m2'])
before.hide_select=True
cams=collection('Views   |   matched orthographic')
def camera(name,target,eye,span):
 cam=D.cameras.new(name);cam.type='ORTHO';cam.ortho_scale=span
 o=D.objects.new(name,cam);cams.objects.link(o)
 o.location=Vector(target)+Vector(eye).normalized()*32
 o.rotation_euler=(-Vector(eye)).to_track_quat('-Z','Y').to_euler()
 return o
views=[camera('01   |   B065 corner',(-3.17,-9.27,3),(-.94,-.44,.87),3.35),
 camera('02   |   Eave elevation',(-3.09,-9.5,2.95),(0,-1,.035),3.55),
 camera('03   |   Whole roof',(0,0,3.8),(-1,-.38,.73),25),
 camera('04   |   Plan',(-3.09,-9.06,3),(0,0,1),3.15)]
S.collection.children.link(cams)
B=D.scenes.new('01   BEFORE   |   R01 clearance cuts')
A=D.scenes.new('00   APPROVED   |   Original silhouettes')
for c in S.collection.children:
 if not c.hide_viewport:B.collection.children.link(c)
 if c==cams or c in frame.users_collection:A.collection.children.link(c)
orig=collection('Approved   |   Original triangles')
A.collection.children.link(orig);orig.hide_select=True
for k,p in P.items():
 o=D.objects[k] if k in before.objects else None
 m=D.meshes.new('Original '+k);m.from_pydata([Vector(x)*.001 for x in p],[],[(0,1,2)]);m.update()
 u=D.objects.new('REF '+k,m);orig.objects.link(u);u.color=o.color if o else (.44,.58,.61,1)
 mod=u.modifiers.new('Original thickness','SOLIDIFY');mod.thickness=.025;mod.offset=0 if k.startswith('W') else -1
B.collection.children.link(before);S.collection.children.link(after)
for scene in [S,B,A]:
 scene.camera=views[0];scene.render.engine='BLENDER_WORKBENCH'
 scene.render.resolution_x=1120;scene.render.resolution_y=900;scene.render.resolution_percentage=100
 scene.render.image_settings.file_format='PNG';scene.render.film_transparent=True
 scene.view_settings.view_transform='Standard'
 scene.unit_settings.system='METRIC'
 scene.display.render_aa='8'
 for i,cam in enumerate(views):
  m=scene.timeline_markers.new(cam.name,frame=1+i*10);m.camera=cam
 scene.frame_end=31;scene.frame_set(1)
def setup(sh):
 sh.light='STUDIO';sh.color_type='OBJECT';sh.show_cavity=True;sh.cavity_type='BOTH';sh.show_object_outline=True;sh.object_outline_color=(.055,.084,.093)
setup(S.display.shading);setup(B.display.shading);setup(A.display.shading)
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.camera=views[0];sp.region_3d.view_perspective='CAMERA';sp.region_3d.view_camera_zoom=7;setup(sp.shading)
S['R01']='Use scene selector for approved, before and after. Frames 1 detail, 11 elevation, 21 overall, 31 plan. R01 blanks and options retained as references.'
D.texts.new('START HERE | R02').write(S['R01']+'\nOrange = high-loss panels. Teal = companions. Steel = charcoal. Move SEATING empty Z for studies only. Frame checks valid at 75 mm. No attachment design.')
bpy.context.view_layer.update()
for row in rows:
 k=row['Panel'];a=D.objects[k+' | R02']
 assert a.visible_get() and max((a.matrix_world@v.co-Vector(p)*.001-rig.location).length for v,p in zip(a.data.vertices,P[k]))<.000003
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R02.blend'),compress=True)
for j,scene in enumerate([A,B,S]):
 for i in [0,1,2,3]:
  S.frame_set(1+10*i);S.camera=views[i];scene.frame_set(1+10*i);scene.camera=views[i];scene.render.filepath=os.path.abspath('r02_%s_%s.png'%(j,i))
  bpy.ops.render.render(scene=scene.name,write_still=True)
