import bpy,json,mathutils
from mathutils.bvhtree import BVHTree
from mathutils import Vector,Matrix
from itertools import combinations
bpy.context.window.scene=bpy.data.scenes["02   R05   |   Revised seams"]
dg=bpy.context.evaluated_depsgraph_get()
B={};data=json.load(open('R05.json'));e=0
for o in bpy.context.visible_objects:
 if o.type!='MESH':continue
 k=o.name[4:] if o.name[4:] in data else 'Frame'
 a=o.evaluated_get(dg);mesh=a.data
 pts=[a.matrix_world@v.co for v in mesh.vertices]
 if k!='Frame':
  r=data[k];V=Matrix(r['axes']).transposed()
  n=len(r['outline'])
  assert len(pts)==n*2
  for x,y in r['outline']:
   for h in [-12.5,12.5]:
    p=(Vector(r['origin'])+V@Vector((x,y,h)))*.001
    e=max(e,min((p-t).length for t in pts))
  B[k]=BVHTree.FromPolygons(pts,[list(f.vertices) for f in mesh.polygons])
 else:
  B[k]=BVHTree.FromPolygons(pts,[list(f.vertices) for f in mesh.polygons],all_triangles=True)
print('Trees',len(B),'worst vertex error mm',e*1000)
assert len(B)==181
pairs=[(k,l) for k,l in combinations(B,2) if B[k].overlap(B[l])]
print('Surface intersections',len(pairs),pairs[:30])
for scene in bpy.data.scenes:
 scene.frame_set(11);print(scene.name,scene.camera.name)

