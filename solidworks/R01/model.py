import bpy,json,os,numpy as np
from mathutils import Matrix,Vector
S=bpy.context.scene
def read(n):return json.load(open(n+'.json'))
P,Q,L,data=map(read,['faces','profiles','types','detail'])
for c in bpy.data.collections:
 c.hide_viewport=c.hide_render=True
 c.hide_select=True
def col(name,hide=False):
 c=bpy.data.collections.new(name);S.collection.children.link(c);c.hide_viewport=c.hide_render=hide;return c
ref=col('00 | SW Default As Machined | 0.200 mm')
ref.hide_select=True
bpy.ops.wm.stl_import(filepath=os.path.abspath('reference.STL'),global_scale=.001,forward_axis='NEGATIVE_Z',up_axis='Y')
f=bpy.context.object
for c in list(f.users_collection):c.objects.unlink(f)
ref.objects.link(f);f.name='SW23 | Barca Roof A Frame'
f.matrix_world=Matrix.Identity(4)
f.data.transform(Matrix.Rotation(np.pi/2,4,'X') @ Matrix.Scale(.001,4))
f.data.update();bpy.context.view_layer.update()
print('FRAME',f.dimensions[:],f.bound_box[0][:])
assert abs(f.dimensions.z-6.597)<.01 and abs(f.bound_box[0][2])<.001
main=col('01 | Roof A • corrected')
flat=col('05 | true plane blanks • isolate individually',True)
opt={i:col(i+' | BAY F046-F045',i!='A') for i in 'ABC'}
def obj(c,k,v,faces,color):
 m=bpy.data.meshes.new(k);m.from_pydata((np.array(v)/1000).tolist(),[],faces);m.update()
 o=bpy.data.objects.new(k,m);c.objects.link(o);o.color=(*color,1)
 return o
def unit(a):return a/np.linalg.norm(a)
def mat(r,p):
 m=Matrix(r.tolist()).transposed().to_4x4();m.translation=Vector(p/1000);return m
for k,q in Q.items():
 p=np.array(P[k]);x=unit(p[1]-p[0]);z=unit(np.cross(x,p[2]-p[0]));r=np.array([x,np.cross(z,x),z])
 v=[[a,b,0] for a,b in q];faces=[list(range(len(q)))]
 color={'F':(.15,.48,.46),'B':(.32,.61,.58),'C':(.81,.52,.25),'W':(.38,.47,.54)}[k[0]]
 if k==L[k]:obj(flat,'CUT-'+k,v,faces,color)
 for c in (opt.values() if k in ['F045','F046'] else [main]):
  o=obj(c,k+('-'+c.name[0] if c!=main else ''),v,faces,color)
  o.matrix_world=mat(r,p[0]);o['profile']='CUT-'+L[k];o['bay']='F046-F045' if c!=main else 'SW23-'+k
  o['datum']='E01 / source v0 to v1 / P5 grid';o['hand']='RH outside'
  m=o.modifiers.new('25 mm provisional','SOLIDIFY');m.thickness=read("parameters")["thickness"]/1000;m.offset=0 if k[0]=='W' else -1
D=np.array(data['D']);O=np.array(data['O'])
for i,b in data['M'].items():
 for name,v in b.items():
  faces=[(3,2,1,0),(4,5,6,7)]+[(j,(j+1)%4,(j+1)%4+4,j+4) for j in range(4)]
  o=obj(opt[i],name,v,faces,(.8,.18,.07) if 'tongue' in name else (.08,.15,.23));o.matrix_world=mat(D,O)
  o['bay']='F046-F045'
 cam=bpy.data.cameras.new('Seam '+i);cam.type='ORTHO';cam.ortho_scale=7.1
 ob=bpy.data.objects.new(cam.name,cam);opt[i].objects.link(ob);ob.matrix_world=mat(np.array([-D[0],-D[1],D[2]]),O+[1450,-650,5500]@D)
 if i=='A':S.camera=ob
for area in bpy.context.screen.areas:
 if area.type=='VIEW_3D':
  sp=area.spaces.active;sp.shading.type='SOLID';sp.shading.color_type='OBJECT';sp.overlay.show_overlays=False
  sp.region_3d.view_location=(0,0,3);sp.region_3d.view_distance=23;sp.region_3d.view_perspective='ORTHO'
S.unit_settings.system='METRIC'
S['R01']='A active. Switch A/B/C exclusively. Restore Roof_A_CalmCrown to compare. Set dimensions via parameters.json rebuild.'
S.render.resolution_x=1800;S.render.resolution_y=1200
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('Roof-A-R01.blend'),compress=True)

