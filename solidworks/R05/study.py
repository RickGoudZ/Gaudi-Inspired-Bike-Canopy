import bpy,json,os,numpy as np,csv
from mathutils import Matrix,Vector
D=bpy.data;B=bpy.context.scene
B.name='01   R04   |   28 flagged panels'
S=D.scenes.new('02   R05   |   Revised seams')
I=D.scenes.new('03   R04   |   Isolate 28')
J=D.scenes.new('04   R05   |   Isolate 28')
L=D.scenes.new('05   Profiles   |   All 28 IDs')
for sc in list(D.scenes):
 if sc not in [B,S,I,J,L]:D.scenes.remove(sc)
def group(name,*scenes):
 c=D.collections.new(name)
 for scene in scenes:scene.collection.children.link(c)
 return c
frame=next(c for c in B.collection.children if c.name.startswith('SW | R04'))
S.collection.children.link(frame)
for scene in [I,J]:scene.collection.children.link(frame)
for c in list(B.collection.children):
 if c.name=='Matched views':B.collection.children.unlink(c)
before=group('01   |   R04 high loss',B,I)
after=group('02   |   R05 same 28',S,J)
others=group('R05   |   92 neighbors',S);fixed=group('R05   |   60 fixed',S)
cams=group('Study cameras',B,S,I,J)
flats=group('R05   |   Flat blanks',S);seats=group('R05   |   Seat axes',S);entry=group('R05   |   Slide start',S)
for c in (flats,seats,entry):c.hide_viewport=c.hide_render=True
r4=json.load(open('../R04/R04.json'));r5=json.load(open('R05.json'))
rows={r['Panel']:r for r in csv.DictReader(open('comparison.csv'))}
flag=sorted(k for k,r in rows.items() if r['Group']=='Flagged')
assert len(flag)==28
orange=(1,.235,.045,1);blue=(.012,.48,.42,1);grey=(.54,.63,.66,1)
def mesh(c,k,v,edges=False):
 m=D.meshes.new(k);m.from_pydata(v,[(0,1)] if edges else [],[] if edges else [list(range(len(v)))]);m.update()
 o=D.objects.new(k,m);c.objects.link(o);return o
for k,a in r5.items():
 old=D.objects[k];old.color=grey
 if k in flag:
  for c in list(old.users_collection):c.objects.unlink(old)
  before.objects.link(old);old.color=orange
 c=after if k in flag else others if rows[k]['Group']=='Neighbor' else fixed
 v=[(x/1000,y/1000,0.) for x,y in a['outline']]
 o=mesh(c,'R05 '+k,v)
 rot=Matrix(a['axes']).transposed();m=rot.to_4x4();m.translation=Vector(a['origin'])*.001;o.matrix_world=m
 md=o.modifiers.new('25 mm centered','SOLIDIFY');md.thickness=.025;md.offset=0
 o.color=blue if k in flag else grey
 for ob in (o,old):
  ob['Panel ID']=k;ob['R04 loss %']=float(rows[k]['R04 loss %']);ob['R05 loss %']=float(rows[k]['R05 loss %'])
 o['Station']=a['station'];o['Arch']=a['beam'];o['Profile']='R05-CUT-'+k;o['Entry offset mm']=a['entry'];o['Clamp']='R03 A short pair | reserved'
 mesh(flats,o['Profile'],v)
 g=mesh(seats,a['station']+' | '+k,[Vector(a['axis_point'])*.001,Vector(a['seat'])*.001],True);g.show_in_front=True;g.show_name=True
 e=o.copy();entry.objects.link(e);e.name='R05 enter '+k;e.location+=rot@Vector([*a['entry'],0])*.001;e.display_type='WIRE'
def camera(c,name,target,d,size):
 m=D.cameras.new(name);m.type='ORTHO';m.ortho_scale=size
 a=D.objects.new(name,m);c.objects.link(a)
 v=Vector(d).normalized();a.location=Vector(target)+v*40
 if d!=(0,0,1):a.rotation_euler=(-v).to_track_quat('-Z','Y').to_euler()
 return a
views=[camera(cams,'Whole roof',(0,0,3.55),(1,-.38,.61),24.8),camera(cams,'NE border',(3.92,8.35,2.4),(1,.42,.9),5.4),camera(cams,'NE walls',(4.37,9.3,1.8),(1,1,.29),5.5),camera(cams,'Mid walls',(4.56,0,1.96),(1,.1,.22),5.8),camera(cams,'Overhead',(0,0,3),(0,0,1),30)]
for i in [1,4,5,8]:
 angle=2*np.pi*i/10
 views.append(camera(cams,'Corner '+str(i),(0,0,3.3),(np.cos(angle),np.sin(angle),.65),25))
def setup(sh):
 sh.light='STUDIO';sh.color_type='OBJECT';sh.show_cavity=True;sh.cavity_type='BOTH';sh.show_object_outline=True;sh.object_outline_color=(.055,.084,.093)
for scene in [S,B,I,J,L]:
 scene.unit_settings.system='METRIC';scene.render.engine='BLENDER_WORKBENCH'
 scene.render.resolution_x=1560;scene.render.resolution_y=1080;scene.render.resolution_percentage=100
 scene.render.image_settings.file_format='PNG';scene.render.film_transparent=True
 scene.view_settings.view_transform='Standard';scene.display.render_aa='8';setup(scene.display.shading)
 if scene==L:continue
 scene.timeline_markers.clear();scene.camera=views[0]
 for i,view in enumerate(views):scene.timeline_markers.new(view.name,frame=1+i*10).camera=view
 scene.frame_end=81;scene.frame_set(1)
sheet=group('Panel key | R04 and R05',L)
L.camera=camera(sheet,'Blank schedule',(0,0,0),(0,0,1),32)
L.render.resolution_x=2520;L.render.resolution_y=1960
sh=L.display.shading;sh.light='FLAT';sh.show_cavity=sh.show_object_outline=False
def text(s,x,y,size,color=(.02,.066,.09,1)):
 f=D.curves.new(s,'FONT');f.body=s;f.size=size;f.align_x='CENTER';f.align_y='CENTER'
 a=D.objects.new(s,f);sheet.objects.link(a);a.location=(x,y,.04);a.color=color
mesh(sheet,'Paper',[(-17,-13,-.1),(17,-13,-.1),(17,13,-.1),(-17,13,-.1)]).color=(.93,.94,.9,1)
text('ROOF A     /     28 PANELS ABOVE 30% LOSS IN R04',0,11.58,.69)
text('R04   BEFORE',-7.9,10.8,.46,(.68,.105,.015,1));text('R05   REVISED',0,10.8,.46,(.006,.27,.25,1));text('LOSS VS APPROVED AREA',8,10.8,.42)
for i,k in enumerate(flag):
 x=(i%4-1.5)*7.8;y=9.04-3.18*(i//4)
 for j,(cfg,color) in enumerate([(r4,orange),(r5,blue)]):
  q=np.array(cfg[k]['outline'])*.001
  a,b=np.unravel_index(np.argmax(np.linalg.norm(q[:,None]-q,axis=2)),(len(q),len(q)))
  u=q[b]-q[a];u/=np.linalg.norm(u)
  v=q@np.array([u,u[::-1]*[-1,1]]).T
  if (v[:,1]-v[a,1]).mean()<0:v=-v
  v-=(v.max(0)+v.min(0))/2;v+=np.array([x+(j-.5)*3.02,y])
  mesh(sheet,('Before ' if not j else 'After ')+k,[(a,b,0) for a,b in v]).color=color
 text(k,x,y+.98,.46)
 text(rows[k]['R04 loss %']+'%',x-1.51,y-.99,.40);text(rows[k]['R05 loss %']+'%',x+1.51,y-.99,.40)
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.camera=views[0];sp.region_3d.view_perspective='CAMERA';sp.region_3d.view_camera_zoom=8;setup(sp.shading);sp.overlay.show_overlays=False
D.texts.new('START HERE | R05').write('Compare scenes 01 and 02 at frame 1 whole, 11 NE border, 21 NE walls, 31 middle wall, 41 plan. 03/04 show the same 28 alone on steel. 05 gives every ID and area comparison. Hidden seat indicators and entry wires are per revision. No clamps fitted.')
bpy.context.view_layer.update();bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R05.blend'),compress=True)
for j,scene in enumerate([B,S,I,J,L]):
 for i in ([0,1,2,3] if j<2 else [0]):
  if scene!=L:
   for ss in (B,scene):ss.frame_set(1+10*i);ss.camera=views[i]
  else:B.camera=L.camera
  scene.render.filepath=os.path.abspath('panels.png' if scene==L else 'bay%d%d.png'%(j,i))
  bpy.ops.render.render(scene=scene.name,write_still=True)
