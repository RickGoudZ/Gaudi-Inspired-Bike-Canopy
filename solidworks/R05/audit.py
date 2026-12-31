from panels import *
from pathlib import Path
import math
Q=json.load(open('fit.json'))
def sweep(q,d):
 p=s.Polygon(q);v=np.array(q);d=np.array(d)
 return s.union_all([p,s.Polygon(v+d),*[s.Polygon([a,b,b+d,a+d]).convex_hull for a,b in zip(v,np.roll(v,1,axis=0))]])
def hull_near(k,t,r):
 q=local(k,t)
 a=q[:,:,2]
 return q[(a.max(1)>=-r)&(a.min(1)<=r)]
def projected(t,h):
 z=t[:,:,2];d=np.roll(t,1,1)-t
 pts=[np.where((abs(z)<=h)[:,:,None],t,np.nan)]
 for l in [-h,h]:
  u=(l-z)/np.where(d[:,:,2]==0,np.nan,d[:,:,2])
  pts.append(np.where(((u>=0)&(u<=1))[:,:,None],t+u[:,:,None]*d,np.nan))
 v=np.concatenate(pts,1)[:,:,:2];i,j=np.where(np.isfinite(v[:,:,0]))
 return s.convex_hull(s.multipoints(v[i,j],indices=i))
def check(k,sw,margin):
 p=P[k]
 t=T[indices[k]]
 t=hull_near(k,t,12.5+margin)
 if not len(t):return np.inf
 g=projected(t,12.5+margin)
 dist=s.distance(sw,g)
 if np.min(dist)<margin:
  loc=s.get_coordinates(g[dist.argmin()])[0]
  print('STEEL',k,np.min(dist),world(k,loc),flush=True)
 return np.min(dist)
def mesh():
 global T,indices
 T=np.fromfile('../R04/frame.STL',offset=84,dtype='3f4,(3,3)f4,u2')['f1'][:,:,[0,2,1]].copy()*[1,-1,1]
 print(T.shape,T.min((0,1)),T.max((0,1)))
 c=T.mean(1);t=cKDTree(c);r=norm(T-c[:,None],axis=2).max(1)
 indices={}
 for k,p in P.items():
  b=p.mean(0);rad=max(norm(p-b,axis=1))+60
  ix=np.array(t.query_ball_point(b,rad+r.max()),int)
  indices[k]=ix[norm(c[ix]-b,axis=1)<rad+r[ix]]
def inspect(k):
 q,d=Q[k];p=s.Polygon(q);sw=sweep(q,d)
 assert p.is_valid and not p.interiors
 worst=1e5;other=''
 for l,b in pr.items():
  if l==k or not near(pr[k],b,45):continue
  # The entire uncut neighbour bounds its final solid.
  f=footprint(local(k,b),14.0)
  if f.is_empty:continue
  if sw.distance(f)<worst:worst=sw.distance(f);other=l
 if worst<1.5:print('PANEL',k,other,round(worst,2),flush=True)
 return worst,other,check(k,sw,4)
if __name__=='__main__':
 mesh()
 rows=[]
 for k in P:rows.append([k,*inspect(k)])
 with open('audit.csv','w',newline='') as f:csv.writer(f).writerows([['panel','adjacent projected clearance at 1.5mm slab expansion','ID','frame projected clearance at 4mm slab expansion'],*rows])
 print('Done',len(rows))
