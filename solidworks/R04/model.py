import bpy,json,os,numpy as np
from mathutils import Matrix,Vector
D=bpy.data;S=bpy.context.scene;S.name='01   Roof A   |   R04'
for c in D.collections:
 c.hide_viewport=c.hide_render=c.hide_select=True
def col(name,hide=False):
 c=D.collections.new(name);S.collection.children.link(c);c.hide_viewport=c.hide_render=hide;return c
def steel(file,c):
 bpy.ops.wm.stl_import(filepath=os.path.abspath(file),global_scale=.001,forward_axis='NEGATIVE_Z',up_axis='Y')
 f=bpy.context.object
 for cc in list(f.users_collection):cc.objects.unlink(f)
 c.objects.link(f);f.name='SW | '+c.name
 f.matrix_world=Matrix.Identity(4)
 f.data.transform(Matrix.Rotation(np.pi/2,4,'X') @ Matrix.Scale(.001,4))
 f.data.update();bpy.context.view_layer.update()
 assert abs(f.dimensions.z-6.597)<.01
 f.color=(.11,.16,.19,1);c.hide_select=True
 for p in f.data.polygons:p.use_smooth=True
 return f
frame=col('SW | R04 straight crossings');steel('frame.STL',frame)
old=col('SW | Source frame');steel('reference.STL',old);S.collection.children.unlink(old)
pan={k:col(name) for k,name in zip('CFBW',['C | Crown','F | Field','B | Border','W | Walls'])}
blanks=col('Cut profiles | isolate one',True);seats=col('Stations | axis to edge',True);motion=col('Entry | 24 mm to seat',True)
data=json.load(open('R04.json'))
def mesh(name,c,p,edges=[],face=True):
 m=D.meshes.new(name);m.from_pydata([Vector(x)*.001 for x in p],edges,[list(range(len(p)))] if face else []);m.update()
 o=D.objects.new(name,m);c.objects.link(o);return o
for k,a in data.items():
 v=[[*q,0.] for q in a['outline']]
 o=mesh(k,pan[k[0]],v)
 r=Matrix(a['axes']).transposed();m=r.to_4x4();m.translation=Vector(a['origin'])*.001;o.matrix_world=m
 md=o.modifiers.new('25 mm | centered on frame','SOLIDIFY');md.thickness=.025;md.offset=0
 o.color=(*dict(C=(.82,.70,.47),F=(.23,.52,.52),B=(.34,.66,.63),W=(.34,.44,.49))[k[0]],1)
 o['Station']=a['station'];o['Arch']=a['beam'];o['Profile']='CUT-'+k;o['Entry offset mm']=a['entry'];o['Clamp']='R03 A short pair | reserve only'
 f=mesh('CUT-'+k,blanks,v);f['Panel']=k
 g=mesh(a['station']+' | '+k,seats,[a['axis_point'],a['seat']],[(0,1)],False);g.show_in_front=True;g.show_name=True
 e=o.copy();motion.objects.link(e);e.name='Entry '+k;e.location+=r@Vector([*a['entry'],0])*.001;e.display_type='WIRE'
cams=col('Matched views')
def camera(name,c,view,size):
 m=D.cameras.new(name);m.type='ORTHO';m.ortho_scale=size
 a=D.objects.new(name,m);cams.objects.link(a)
 v=Vector(view).normalized();a.location=Vector(c)+v*40
 a.rotation_euler=(-v).to_track_quat('-Z','Y').to_euler()
 if view==(0,0,1):a.rotation_euler=(0,0,0)
 return a
views=[camera('Full roof',(0,0,3.8),(-1,-.44,.68),24),camera('Hub plan',(0,5,5),(0,0,1),12.8),camera('Southwest edge',(-3.12,-9.17,3.08),(-.98,-.4,1),3.7),camera('Crown relief',(1.6,3.25,5.55),(.41,.44,1),4.8),camera('Hub close',(0,4.995,5.5),(0,0,1),3.6)]
A=D.scenes.new('02   Frame   |   R04');B=D.scenes.new('03   Frame   |   Before')
for scene,c in [(A,frame),(B,old)]:
 scene.collection.children.link(c);scene.collection.children.link(cams)
def setup(sh):
 sh.light='STUDIO';sh.color_type='OBJECT';sh.show_cavity=True;sh.cavity_type='BOTH';sh.show_object_outline=True;sh.object_outline_color=(.055,.084,.093)
for scene in [S,A,B]:
 scene.unit_settings.system='METRIC';scene.camera=views[0]
 scene.render.engine='BLENDER_WORKBENCH';scene.render.resolution_x=1440;scene.render.resolution_y=1000;scene.render.resolution_percentage=100
 scene.render.image_settings.file_format='PNG';scene.render.film_transparent=True
 scene.view_settings.view_transform='Standard';scene.display.render_aa='8';setup(scene.display.shading)
 for i,view in enumerate(views):scene.timeline_markers.new(view.name,frame=1+i*10).camera=view
 scene.frame_end=41;scene.frame_set(1)
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.camera=views[0];sp.region_3d.view_perspective='CAMERA';sp.region_3d.view_camera_zoom=8;setup(sp.shading);sp.overlay.show_overlays=False
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='DESELECT')
D.texts.new('START HERE | R04').write('01 fitted roof. Compare 03 old vs 02 new frame on frames 11 and 41. Frame 21 is the southwest bay, 31 the crown. Show overlays for optional station wires. Short clamps reserved only. 25 mm trial stock.')
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R04.blend'),compress=True)
for j,scene in enumerate([S,A,B]):
 for i in [[0,2,3,1],[1,4],[1,4]][j]:
  for ss in (S,scene):ss.frame_set(1+10*i);ss.camera=views[i]
  scene.render.filepath=os.path.abspath('view%d%d.png'%(j,i))
  bpy.ops.render.render(scene=scene.name,write_still=True)
