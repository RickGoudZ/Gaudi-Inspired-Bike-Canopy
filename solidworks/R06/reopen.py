import bpy,json,csv
from mathutils import Vector
D=bpy.data;W=bpy.context.window;seq=json.load(open('order.json'));rows=list(csv.DictReader(open('connections.csv')))
S=W.scene;panels={k:S.objects['R06 '+k] for k in seq}
assert len(rows)==602 and all(r['Group'] in S.objects for r in rows)
for kind in ['Seam','Collar']:
 assert set(seq)=={k for r in rows if (r['Kind']=='Seam')==(kind=='Seam') for k in r['Panels'].split()}
print('assembly objects',len(bpy.context.visible_objects),len(panels),len(rows))
A=D.scenes['02   R06   |   Installation sequence'];W.scene=A
for t,n in [(0,214),(1,215),(450,304),(900,394),(901,782)]:
 A.frame_set(t);bpy.context.view_layer.update();print(t,len(bpy.context.visible_objects));assert len(bpy.context.visible_objects)==n+6
for k in ['C010','C021','B065','W009']:
 a=seq[k];t=5*a['step']-4
 ob=A.objects['Step %03d   '%a['step']+k]
 for delta,vec in [(0,Vector(a['vector'])+Vector(a['slide'])),(2,Vector(a['slide'])),(4,Vector((0,0,0)))]:
  A.frame_set(t+delta);assert (ob.location-panels[k].location-vec*.001).length<.000005
print('OK')
