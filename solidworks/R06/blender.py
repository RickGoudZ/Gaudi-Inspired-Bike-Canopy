import bpy,json,os,csv
from mathutils import Vector
D=bpy.data;W=bpy.context.window;S=D.scenes['02   R05   |   Revised seams'];W.scene=S
for sc in list(D.scenes):
 if sc!=S:D.scenes.remove(sc)
S.name='01   R06   |   Assembled';S.timeline_markers.clear()
A=D.scenes.new('02   R06   |   Installation sequence')
def group(n,*sc):
 c=D.collections.new(n)
 for s in sc:s.collection.children.link(c)
 return c
frame=next(c for c in S.collection.children if c.name.startswith('SW | R04'))
A.collection.children.link(frame)
for c in list(S.collection.children):
 if c.name=='Study cameras':S.collection.children.unlink(c)
def mat(n,rgb):
 m=D.materials.new('R06 '+n);m.diffuse_color=(*rgb,1);return m
steel=mat('CHS',(.14,.19,.21));pads=mat('Lining',(.035,.044,.05));bolt=mat('Fastener',(.07,.091,.115))
silver=mat('Split band',(.49,.57,.60));gold=mat('Pressure plate',(.97,.36,.065));green=mat('Shared collar',(.05,.46,.39))
colors={k:mat(k,c) for k,c in dict(C=(.79,.72,.56),F=(.34,.59,.60),B=(.26,.51,.51),W=(.34,.47,.52)).items()}
for f in frame.objects:f.data.materials.clear();f.data.materials.append(steel)
seq=json.load(open('order.json'));spec=json.load(open('finalspec.json'))
rows={r['Group']:r for r in csv.DictReader(open('connections.csv'))}
def read(name):return json.load(open(name+'.json'))
def show(o,frame):
 for val,t in [(True,frame-1),(False,frame)]:
  for key in ['hide_viewport','hide_render']:
   setattr(o,key,val);o.keyframe_insert(data_path=key,frame=t)
anit=group('Install   |   180 panels',A)
for k,q in seq.items():
 o=D.objects['R05 '+k];o.name='R06 '+k;o.data.materials.clear();o.data.materials.append(colors[k[0]])
 o['Step']=q['step'];o['Clamp']='R06 fitted | see connections.csv'
 p=o.copy();p.name='Step %03d   '%q['step']+k;anit.objects.link(p)
 t=5*q['step']-4;show(p,t)
 for dt,v in [(0,Vector(q['vector'])+Vector(q['slide'])),(2,Vector(q['slide'])),(4,Vector((0,0,0)))]:
  p.location=o.location+v*.001;p.keyframe_insert(data_path='location',frame=t+dt)
 for layer in p.animation_data.action.layers:
  for strip in layer.strips:
   for bag in strip.channelbags:
    for fc in bag.fcurves:
     if fc.data_path=='location':
      for point in fc.keyframe_points:point.interpolation='LINEAR'
collections={'Single':group('01   |   166 single collars',S,A),'Shared':group('02   |   Six shared collars and two crown keepers',S,A),'Cross beam':group('03   |   40 paired beam connections',S,A),'Seam':group('04   |   388 short seam clamps',S)}
post=group('Install   |   Seam clamps last',A)
for src in ['mounted','seams']:
 for key,parts in read(src).items():
  info=rows[key];kind=info['Kind'];vs=[];faces=[];slots=[];mats=[]
  for tag,(v,f) in parts:
   color=(bolt if tag.startswith('M') else pads if tag.endswith(('Bedding','Pad','Liner','Slip')) else gold if tag.endswith(('Clamp','Cap')) else green if kind=='Shared' else silver)
   if color not in mats:mats.append(color)
   slots+=[mats.index(color)]*len(f)
   start=len(vs);faces.extend([tuple(i+start for i in tri) for tri in f]);vs.extend(Vector(a)*.001 for a in v)
  center=sum(vs,Vector())/len(vs)
  m=D.meshes.new(key);m.from_pydata([p-center for p in vs],[],faces)
  for col in mats:m.materials.append(col)
  m.polygons.foreach_set('material_index',slots);m.update()
  o=D.objects.new(key,m);collections[kind].objects.link(o);o.location=center
  for k,v in info.items():o[k]=v
  if kind=='Seam':
   a=o.copy();a.name='Install '+key;post.objects.link(a);show(a,901)
cameras=group('R06   |   Cameras',S,A)
def cam(name,c,v,size):
 m=D.cameras.new(name);m.type='ORTHO';m.ortho_scale=size;m.clip_start=40-max(.27,size*.75)
 o=D.objects.new(name,m);cameras.objects.link(o);u=Vector(v).normalized();o.location=Vector(c)+u*40;o.rotation_euler=(-u).to_track_quat('-Z','Y').to_euler()
 return o
views=[cam('Overview',(0,0,3.55),(1,-.38,.61),24.8),cam('Southwest bay',(-3.2,-9.12,3.1),(-1,-.45,1),2.95),cam('Seam detail',D.objects['B065-B066-1'].location,(-1,-.45,1),.31),cam('Shared collar',(3.878,0,3.03),(1,-.16,.65),.68),cam('Corner seat',D.objects['S-B065'].location,(-.83,-.64,1),.48)]
for j,v in enumerate(views):S.timeline_markers.new(v.name,frame=10*j+1).camera=v
S.frame_end=41;A.frame_end=901
for sc in [S,A]:
 sc.camera=views[0];sc.render.engine='BLENDER_WORKBENCH';sc.render.resolution_x=1440;sc.render.resolution_y=1000;sc.render.resolution_percentage=100
 sc.unit_settings.system='METRIC';sc.render.image_settings.file_format='PNG';sc.render.film_transparent=True;sc.view_settings.view_transform='Standard'
 sh=sc.display.shading;sh.light='STUDIO';sh.color_type='MATERIAL';sh.show_cavity=True;sh.cavity_type='BOTH';sh.show_object_outline=True;sh.object_outline_color=(.07,.09,.11)
 sc.frame_set(1)
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.camera=views[0];sp.region_3d.view_perspective='CAMERA';sp.region_3d.view_camera_zoom=8;sp.shading.color_type='MATERIAL';sp.overlay.show_overlays=False
D.texts.new('START HERE | R06').write('Scene 01 frames 1 overview, 11 corner bay, 21 seam, 31 shared band, 41 shoe. Scene 02 starts with fitted collars. Each panel has five frames from staging to seat. Frame 901 displays the last operation as a group. See HANDOVER.md before using this design.')
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R06.blend'),compress=True)
for j,v in enumerate(views):
 S.frame_set(10*j+1);S.camera=v;S.render.filepath=os.path.abspath('R06-%d.png'%j);bpy.ops.render.render(write_still=True)
