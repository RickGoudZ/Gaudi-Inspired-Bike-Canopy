from testbay import *
from manifold3d import Manifold,Mesh64
load();T=local(geo.T)
pp=parts()
exec(open('solidcheck.py').read().split('for k,p in parts()')[0])
for k in keys:
 p=pp[k]+slide(k);q=np.vstack([p,p+500*R[k][2]@D.T])
 print(k,'approach frame',frame(q,T,4),'nearby',[(l,round(float(sat(q,x)),1)) for l,x in pp.items() if k!=l and not far(q,x) and sat(q,x)<2])
 for g,n,a,v in items:
  if g[0]=='H' and not far(q,v,.01) and (a^Manifold.hull_points(q)).volume()>.001:print('blocked',k,g,n)

