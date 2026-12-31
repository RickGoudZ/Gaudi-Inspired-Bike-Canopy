import bpy,json,numpy as np
p=bpy.data.objects['Gaudi_Inverted'].data.splines[0].points
json.dump([list(q.co)[:3] for q in p],open('skeleton.json','w'))
