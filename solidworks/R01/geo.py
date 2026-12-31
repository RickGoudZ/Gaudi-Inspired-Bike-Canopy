import numpy as np,json,shapely as s, csv
from scipy.spatial import cKDTree
norm=np.linalg.norm
def unit(a):return a/norm(a)
cfg=json.load(open("parameters.json"))
th=cfg["thickness"]
P={k:np.array(v) for k,v in json.load(open('faces.json')).items()}
def basis(p):
 x=unit(p[1]-p[0]);z=unit(np.cross(x,p[2]-p[0]));return np.array([x,np.cross(z,x),z])
R={k:basis(p) for k,p in P.items()}
def load():
 global T,tree,r
 T=np.fromfile('reference.STL',offset=84,dtype='3f4,(3,3)f4,u2')['f1'][:,:,[0,2,1]].copy()*[1,-1,1]
 c=T.mean(1);r=norm(T-c[:,None],axis=2).max(1);tree=cKDTree(c);print(T.min((0,1)),T.max((0,1)),r.max())
def slab(k,extra=0):
 p=P[k];c=p.mean(0);rad=norm(p-c,axis=1).max()+60
 ix=np.array(tree.query_ball_point(c,rad+r.max()),int)
 ix=ix[norm(tree.data[ix]-c,axis=1)<rad+r[ix]]
 t=(T[ix]-p[0])@R[k].T
 h=th/2 if k[0]=='W' else 0
 a,b=h-th-extra,h+extra
 t=t[(t[:,:,2].min(1)<=b)&(t[:,:,2].max(1)>=a)]
 if not len(t):return s.Polygon()
 q=np.roll(t,1,1);z=t[:,:,2];d=q-t
 pts=[np.where(((z>=a)&(z<=b))[:,:,None],t,np.nan)]
 for l in [a,b]:
  u=(l-z)/np.where(d[:,:,2]==0,np.nan,d[:,:,2])
  pts.append(np.where(((u>=0)&(u<=1))[:,:,None],t+u[:,:,None]*d,np.nan))
 v=np.concatenate(pts,1)[:,:,:2];i,j=np.where(np.isfinite(v[:,:,0]))
 return s.union_all(s.convex_hull(s.multipoints(v[i,j],indices=i)),grid_size=.001)
def poly(k):return s.Polygon(((P[k]-P[k][0])@R[k].T)[:,:2])
if __name__=='__main__':
 load()
 for x,y in [(-5000,10000),(-5000,0),(5000,0)]:
  v=T.reshape(-1,3);v=v[(v[:,2]==0)&(abs(v[:,0]-x)<230)&(abs(v[:,1]-y)<230)]
  print((v.min(0)+v.max(0))/2)
 pairs=[]
 for k,p in P.items():
  for l,q in P.items():
   if k==l:continue
   for i in range(3):
    a,b,c=np.roll(p,-i,0);x=unit(b-a);y=np.cross(R[k][2],x)
    if y[2]<.15:continue
    for j in range(3):
     e,d,f=np.roll(q,-j,0)
     if max(norm(a-d),norm(b-e))<160 and (f-a)@y<0:pairs.append((round(R[k][2]@R[l][2],5),k,l,i,j,round(y[2],2),round((a-d)@y,1),round(norm(a-b))))
 for pair in sorted(pairs,reverse=True)[:10]:
  k=pair[1];m=slab(k);print(pair,round(poly(k).intersection(m).area),poly(k).wkt[:90])

