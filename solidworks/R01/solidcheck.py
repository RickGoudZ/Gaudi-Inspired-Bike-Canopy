from testbay import *
from manifold3d import Mesh64,Manifold
M=json.load(open('links.json'))
def solid(v,f):
 tri=np.array([[p[0],p[i],p[i+1]] for p in f for i in range(1,len(p)-1)])
 a=Manifold(Mesh64(np.array(v,dtype='float64'),tri.astype('uint64')))
 assert a.volume()!=0,(a.status(),name)
 if a.volume()<0:a=Manifold(Mesh64(np.array(v,dtype='float64'),tri[:,::-1].copy().astype('uint64')))
 return a
items=[]
for group,name,mat,v,f in M:
 items.append((group,name,solid(v,f),np.array(v)))
for k,p in parts().items():
 if k not in keys and far(p,np.array([[100,240,-150],[1880,1100,255]])):continue
 for g,n,a,v in items:
  b=np.vstack([p,p+slide(k)]) if k in keys and g[0]=='H' else p
  if far(v,b,.01):continue
  vol=(a^Manifold.hull_points(b)).volume()
  if vol>.001:print('panel clash',k,g,n,vol)
for (g,n,a,u),(h,m,b,v) in combinations(items,2):
 if {g[0],h[0]}=={'A','B'} or far(u,v,.01):continue
 vol=(a^b).volume()
 if vol>.001:print('clash',g,n,h,m,round(vol,2))
print('checked',len(items))
