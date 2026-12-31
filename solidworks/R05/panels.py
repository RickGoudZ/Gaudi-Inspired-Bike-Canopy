from layout import *
from itertools import combinations
def extr(v,n):return np.vstack([v+n*12.5,v-n*12.5])
pr={k:extr(v,R[k][2]) for k,v in P.items()}
def near(v,b,m=35):return np.all(v.max(0)+m>b.min(0)) and np.all(v.min(0)<b.max(0)+m)
def footprint(t,hh):
 pts=list(t[abs(t[:,2])<=hh,:2])
 for a,b in combinations(t,2):
  for z in [-hh,hh]:
   if (a[2]-z)*(b[2]-z)<0:pts.append((a+(b-a)*((z-a[2])/(b[2]-a[2])))[:2])
 return s.MultiPoint(pts).convex_hull if pts else s.Polygon()
def swept(p,d):
 v=np.array(p.convex_hull.exterior.coords)
 return s.MultiPoint(np.vstack([v,v-d])).convex_hull
def neighbors(k,d):
 for l,b in pr.items():
  if k==l or not near(pr[k],b,45):continue
  t=footprint(local(k,b),16)
  if not t.is_empty:yield swept(t.buffer(3.05),d)
def pipes(k,d):
 # 16 mm chord samples. Bounding spheres cover the spaces between samples.
 for i,l in enumerate(lines):
  r=96.85 if i in (6,12,14) else 57.15
  if not near(l,pr[k],r+65):continue
  step=max(1,int(16/norm(np.diff(l,axis=0),axis=1).max()))
  u=local(k,np.vstack([l[::step],l[-1]]))
  dz=np.maximum(abs(u[:,2])-12.5,0)
  rr=(r+6.6)**2+8.1**2-dz**2
  mask=rr>0
  if not mask.any():continue
  u=u[mask,:2];rad=np.sqrt(rr[mask])
  good=s.distance(s.points(u),poly(k))<rad+35
  if not good.any():continue
  ang=np.arange(24)*np.pi/12
  v=u[good,None]+rad[good,None,None]*np.stack([np.cos(ang),np.sin(ang)],1)/np.cos(np.pi/24)
  for g in np.split(v,np.where(norm(np.diff(u[good],axis=0),axis=1)>35)[0]+1):
   if len(g):
    # Approximate the curved edge by straight relief facets
    for j in range(0,len(g),16):
     vs=g[j:j+17].reshape(-1,2)
     yield s.MultiPoint(np.vstack([vs,vs-d])).convex_hull
def clean(p,m):
 parts=[g for g in s.get_parts(s.difference(p,m,grid_size=.001)) if g.geom_type=='Polygon']
 if not parts:return None
 g=max(parts,key=lambda t:t.area)
 for hole in g.interiors:
  a,b=s.shortest_line(s.LinearRing(hole),g.exterior).coords
  g=max(s.get_parts(g.difference(s.LineString([a,b]).buffer(24))),key=lambda t:t.area)
 # Drop fragile remnants, with mitres to retain straight cuts.
 f=g.buffer(-8,join_style=2,mitre_limit=30).buffer(8,join_style=2,mitre_limit=30).intersection(g)
 if f.area>.8*g.area:g=max(s.get_parts(f),key=lambda t:t.area)
 for tol in (3.5,2,1,.4,.01):
  q=g.simplify(tol)
  if not q.interiors and q.is_valid and q.intersection(m.buffer(-1.5)).area<.001 and q.difference(p.buffer(.01)).area<.01:return q
 return g
def coords(g):return np.array(s.orient_polygons(g).exterior.coords)[:-1]
def build(k,d):
 p=poly(k)
 m=s.union_all([*pipes(k,d),*neighbors(k,d)],grid_size=.001)
 return clean(p,m)
if __name__=='__main__':
 out={}
 for k in P:
  d=mov(k);q=build(k,d)
  if q is None or q.area<.5*poly(k).area or q.interiors or len(coords(q))>18:print(k,None if q is None else (round(q.area/poly(k).area,2),len(coords(q)),len(q.interiors)),flush=True)
  if q is not None:out[k]=[coords(q).tolist(),d.tolist()]
 print(len(out))
 json.dump(out,open('fit.json','w'))
