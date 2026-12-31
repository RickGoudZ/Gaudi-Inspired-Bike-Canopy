from geo import *
from itertools import combinations
def prism(p,n,t):
 return np.vstack([p,p-n*t])
def sat(a,b):
 def axes(p):
  e=np.diff(p[[0,1,2,0]],axis=0);n=unit(p[0]-p[3])
  return np.vstack([n,np.cross(e,n)]),np.vstack([e,n])
 u,e=axes(a);v,f=axes(b)
 d=np.vstack([u,v,np.cross(e[:,None],f).reshape(-1,3)])
 d=d[norm(d,axis=1)>1e-8];d/=norm(d,axis=1)[:,None]
 l=a@d.T;r=b@d.T
 return max((l.min(0)-r.max(0)).max(),(r.min(0)-l.max(0)).max())
S={k:prism(p+R[k][2]*(th/2 if k.startswith('W') else 0),R[k][2],th) for k,p in P.items()}
Q=json.load(open('profiles.json'))
def pieces(k):
 for g in s.get_parts(s.constrained_delaunay_triangles(s.Polygon(Q[k]))):
  yield prism(np.array(g.exterior.coords)[:3]@R[k][:2]+S[k][0],R[k][2],th)
Q=json.load(open('first.json'))
for row in list(csv.reader(open('neighbors.csv')))[1:]:
 d,k,l,_=row
 if float(d)>=0:continue
 a=(S[l]-S[k][0])@R[k].T
 pts=[p for p in a if -th-2<p[2]<2]
 for u,v in combinations(a,2):
  for z in [-th-2,2]:
   if (u[2]-z)*(v[2]-z)<0:pts.append(u+(v-u)*(z-u[2])/(v[2]-u[2]))
 m=s.MultiPoint(np.array(pts)[:,:2]).convex_hull.buffer(2.1,quad_segs=4)
 g=max(s.get_parts(s.Polygon(Q[k]).difference(m)),key=lambda p:p.area)
 print(k,l,round(100*g.area/poly(k).area,1),np.round(np.array(m.intersection(poly(k)).centroid.coords),1))
 Q[k]=list(s.orient_polygons(g).exterior.coords)[:-1]
json.dump(Q,open('profiles.json','w'))

dist=[]
for k,l in combinations(P,2):
 a,b=S[k],S[l]
 if np.any(np.maximum(a.min(0)-b.max(0),b.min(0)-a.max(0))>40):continue
 d=sat(a,b)
 if d<30:
  after=min(sat(x,y) for x in pieces(k) for y in pieces(l)) if d<.01 else d
  dist.append((d,k,l,after))
print(sorted(dist)[:4],len([i for i in dist if i[0]<0]))
with open('neighbors.csv','w',newline='') as f:csv.writer(f).writerows([['SAT gap mm','ID','other','post lower bound mm'],*sorted(dist)])
groups={};links={}
for k in sorted(Q,key=lambda x:x!="F045"):
 q=Q[k]
 assert s.Polygon(q).difference(poly(k)).area<.01
 q=np.array(q)
 sig=min(tuple(np.round(((p-p[0])@np.array([unit(p[1]-p[0]),unit(p[1]-p[0])[::-1]*[-1,1]]).T).flatten(),2)) for p in (np.roll(q,i,axis=0) for i in range(len(q))))
 group=groups.setdefault(sig,[]);group.append(k);links[k]=group[0]
print(len(groups),links['F045'],[v for v in groups.values() if 'F045' in v])
json.dump(links,open('types.json','w'))
with open('schedule.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['Profile','Hand viewed from outside','qty','instances','mm provisional','m2 each'])
 for v in groups.values():w.writerow([v[0],'RH as drawn',len(v),' '.join(v),th,round(s.Polygon(Q[v[0]]).area/1e6,5)])


