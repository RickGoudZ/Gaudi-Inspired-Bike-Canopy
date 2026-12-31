from bay import *
from itertools import combinations
def hull(k,p):return np.vstack([p,p-25*R[k][2]@D.T])
def slide(k):return np.array([0,24,24*axis(k)[1]])
def axes(a):
 h=ConvexHull(a);return h.equations[:,:3],unitrows((a[h.simplices[:,1]]-a[h.simplices[:,0]]))
def unitrows(d):return d/norm(d,axis=1)[:,None]
def sat(a,b):
 u,e=axes(a);v,f=axes(b)
 d=np.vstack([u,v,np.cross(e[:,None],f).reshape(-1,3)])
 d=unitrows(d[norm(d,axis=1)>1e-8])
 l=a@d.T;r=b@d.T
 return max((l.min(0)-r.max(0)).max(),(r.min(0)-l.max(0)).max())
def far(a,b,m=60):return np.any((a.max(0)+m<b.min(0))|(b.max(0)+m<a.min(0)))
def frame(a,t,g):
 # clip frame triangles against offset hull
 h=ConvexHull(a);tt=t[((t.min(1)<=a.max(0)+g*6)&(t.max(1)>=a.min(0)-g*6)).all(1)]
 for u in h.equations:
  tt=tt[((tt@u[:3]+u[3]).max(1)>=-g)]
  if not len(tt):return True
 return False
def parts():
 Q=json.load(open('profiles.json'));allp={}
 for k,p in P.items():
  q=local(np.array(Q[k])@R[k][:2]+p[0])
  if k in keys:q=panel(k)
  if k.startswith('W'):q+=12.5*R[k][2]@D.T
  allp[k]=hull(k,q)
 return allp
def area(p):return norm(np.cross(p[1:-1]-p[0],p[2:]-p[0]),axis=1).sum()/2
if __name__=='__main__':
 load();T=local(geo.T)
 pp=parts()
 for k in keys:
  a=pp[k];b=np.vstack([a,a+slide(k)])
  print(k,round(100*(1-area(panel(k))/area(P[k])),2),[frame(v,T,4) for v in [a,b]],[(l,round(sat(a,x),1),round(sat(b,x),1)) for l,x in pp.items() if k!=l and not far(b,x) and sat(b,x)<40])
 for i in [180,930,1650]:
  o,u,err=fit(T[::3].reshape(-1,3),i);print(o,u,err)
