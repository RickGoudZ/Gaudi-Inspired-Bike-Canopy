from testbay import *
from shapely import Polygon
doc=dict(O=O.tolist(),D=D.tolist(),panels={})
for k in keys:
 v=panel(k)
 doc['panels'][k]=dict(outline=world(v).tolist(),cut=((world(v)-P[k][0])@R[k][:2].T).tolist(),slide=(slide(k)@D).tolist(),area=area(v)/1e6)
json.dump(doc,open('R03-panels.json','w'),indent=2)
