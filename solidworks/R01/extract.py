import bpy,json
C=bpy.data.collections['Roof_A_CalmCrown']
C.hide_select=True
p={}
for o in C.objects:
 for f in o.data.polygons:
  p[o.name[7]+str(f.index+1).zfill(3)]=[[1000*x for x in o.matrix_world@o.data.vertices[i].co] for i in f.vertices]
json.dump(p,open('faces.json','w'))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(r'') or 'Roof-A-baseline.blend')
