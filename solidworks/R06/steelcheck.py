import bpy,json
from mathutils.bvhtree import BVHTree
from mathutils import Vector
o=next(o for o in bpy.context.visible_objects if o.name.startswith('SW |'))
steel=BVHTree.FromPolygons([o.matrix_world@v.co for v in o.data.vertices],[tuple(f.vertices) for f in o.data.polygons],all_triangles=True)
def test(m):
 v,f=m
 b=BVHTree.FromPolygons([Vector(x)*.001 for x in v],f,all_triangles=True)
 return len(steel.overlap(b))
for k,a in json.load(open('envelopes.json')).items():
 n=sum(test(m)>0 for m in a['envelopes'])
 if n:print('path',k,n)
for name in ['mounted','seams']:
 hits=0;pad=0
 for g,parts in json.load(open(name+'.json')).items():
  for tag,m in parts:
   n=test(m)
   if n and tag=='Bedding':pad+=1
   elif n:
    hits+=1
    if hits<12:print('steel',g,tag,n)
 print(name,'hard hits',hits,'band lining contact',pad)
