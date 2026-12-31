import bpy,json,os,bmesh
from mathutils import Vector,Matrix
D=bpy.data;S=bpy.context.scene
d=json.load(open('R03-panels.json'));O=Vector(d['O']);R=Matrix(d['D']).transposed()
def pt(v):return (O+R@Vector(v))*.001
def obj(c,k,v,f,color):
 m=D.meshes.new(k);m.from_pydata(v,[],f);m.update()
 bm=bmesh.new();bm.from_mesh(m);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(m);bm.free()
 o=D.objects.new(k,m);c.objects.link(o);o.color=(*color,1)
 return o
def col(name):return D.collections.new(name)
S.name='01 A | Short seam clamps'
B=D.scenes.new('02 B | Long seam bridges')
I=D.scenes.new('03 | Slide entry - no seam plates')
J=D.scenes.new('00 | R01 before')
common=col('Edge bay | B065 to B068');entry=col('Entry | 24 mm back');old=col('R01 cut edges');cams=col('Matched views')
flats=col('R03 | Local flat profiles - isolate one');flats.hide_viewport=flats.hide_render=True
S.collection.children.link(flats)
for o in bpy.context.visible_objects:
 if o.type=='MESH':o.color=(.49,.58,.61,1)
D.objects['SW23 | Barca Roof A Frame'].color=(.09,.13,.16,1)
for k,p in d['panels'].items():
 o=D.objects[k]
 for c in list(o.users_collection):c.objects.unlink(o)
 old.objects.link(o);o.color=(.21,.55,.57,1)
 a=o.copy();a.name=k+' | R03';a.data=D.meshes.new('Blank '+k)
 a.data.from_pydata([o.matrix_world.inverted()@(Vector(v)*.001) for v in p['outline']],[],[list(range(len(p['outline'])))])
 a.data.update();common.objects.link(a);a['profile']='R03-CUT-'+k;a['bay']='E4'
 a.color=((.12,.42,.46,1) if k in ['B065','B067'] else (.29,.61,.59,1))
 e=a.copy();e.name=k+' | Slide start';entry.objects.link(e);e.location+=Vector(p['slide'])*.001
 obj(flats,'R03-CUT-'+k,[(x*.001,y*.001,0) for x,y in p['cut']],[list(range(len(p['cut'])))],a.color[:3])
colors=dict(metal=(.35,.42,.47),cap=(.94,.39,.066),bolt=(.12,.13,.14),pad=(.034,.05,.058))
groups={}
for g,k,mat,v,f in json.load(open('links.json')):
 if g not in groups:groups[g]=col(g+(' | Corner saddle' if g[0]=='H' else ' | Seam link'))
 orig=pt(v[0]);o=obj(groups[g],g+' '+k,[pt(w)-orig for w in v],f,colors[mat]);o.location=orig;o['Assembly']=g
def cam(name,c,view,span):
 m=D.cameras.new(name);m.type='ORTHO';m.ortho_scale=span/1000;m.clip_start=17.65 if span<800 else 16.4
 a=D.objects.new(name,m);cams.objects.link(a)
 v=Vector(view).normalized();right=Vector((1,0,0));right=(right-v*right.dot(v)).normalized()
 a.matrix_world=(R@Matrix([right,v.cross(right),v]).transposed()).to_4x4()
 a.location=pt(c)+R@v*18
 return a
views=[cam('Bay',[967,840,135],[.23,-.68,1],2340),cam('H2 shoes',[930,274,20],[.48,-.64,1],340),cam('Seam 2',[874,828,170],[.4,-.45,1],710),cam('H2 underneath',[930,270,24],[.5,.55,-1],390),cam('Frame context',[875,860,110],[-.65,-1,1],4480)]
for v in [J,B,I]:
 for c in S.collection.children:
  if not c.hide_viewport:v.collection.children.link(c)
for scene in [J,S,B,I]:
 scene.collection.children.link(cams)
 scene.collection.children.link(old if scene==J else entry if scene==I else common)
 for g,c in groups.items():
  if (g.startswith('H') and scene!=J) or (g.startswith('A') and scene==S) or (g.startswith('B') and scene==B):scene.collection.children.link(c)
 scene.unit_settings.system='METRIC';scene.camera=views[0]
 scene.render.engine='BLENDER_WORKBENCH';scene.render.resolution_x=1200;scene.render.resolution_y=820;scene.render.resolution_percentage=100
 scene.render.image_settings.file_format='PNG';scene.render.film_transparent=True
 scene.view_settings.view_transform='Standard';scene.display.render_aa='8'
 for i,view in enumerate(views):scene.timeline_markers.new(view.name,frame=1+i*10).camera=view
 scene.frame_end=41;scene.frame_set(1)
def setup(sh):
 sh.light='STUDIO';sh.color_type='OBJECT';sh.show_cavity=True;sh.cavity_type='BOTH';sh.show_object_outline=True;sh.object_outline_color=(.055,.084,.093)
for scene in [J,S,B,I]:setup(scene.display.shading)
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.camera=views[0];sp.region_3d.view_perspective='CAMERA';sp.region_3d.view_camera_zoom=8;setup(sp.shading);sp.overlay.show_overlays=False
S['R01']='R03 trial only. Select scene 01 or 02 to compare, 03 for slide start. Timeline frames 1 bay, 11 corner, 21 seam, 31 underside, 41 context.'
D.texts.new('START HERE | R03').write(S['R01']+'\nE4 is the only revised bay. Other bays and profiles remain R01 references. 25 mm trial stock. No machining release.')
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R03.blend'),compress=True)
for j,scene in enumerate([J,S,B,I]):
 for i in [[0],[0,1,2,3,4],[0,2],[0,1]][j]:
  for ss in (S,scene):ss.frame_set(1+10*i);ss.camera=views[i]
  scene.render.filepath=os.path.abspath('link%d%d.png'%(j,i))
  bpy.ops.render.render(scene=scene.name,write_still=True)
