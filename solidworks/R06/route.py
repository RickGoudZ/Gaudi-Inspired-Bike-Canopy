from access import *
import access as ac
def path(k,v):
 x,y,z=R[k]
 if v@z<0:z=-z
 # Exact oblique sweep of the solid prism via triangular decomposition
 p=vv(panels[k])+entry[k]
 # first test the convex hull, then evaluate the exact pieces near a concavity
 return hull(np.vstack([p,p+v]))
def paths(k,v):
 for g in s.get_parts(s.constrained_delaunay_triangles(polys[k])):
  p=vv(slab(k,g))+entry[k]
  yield hull(np.vstack([p,p+v]))
def test(k,v):
 m=path(k,v)
 check=hits(m);hh=hardware(m);adj=other(m,k)
 if (check or hh or adj):
  exact=list(paths(k,v))
  check=[i for i in check if any(inter(a,steel[i]) for a in exact)]
  hh=[(g,n) for g,n in hh if any(inter(a,b) for a in exact for name,b in ac.rings[g] if n==name)]
  adj=[l for l in adj if any(inter(a,panels[l]) for a in exact)]
 return check,hh,adj
def init():
 ac.setup()
 ac.rings=loadm('tuned');ac.boxes=np.array([bbparts(p) for p in ac.rings.values()])
if __name__=='__main__':
 init()
 for k in ['C029','C031']:
  g='S-C005' if k=='C029' else 'S-C003'
  objs=ac.rings[g];x,y,z=R[k]
  # Retain an upper stop clear of the actual underside entry
  a=trans(extrude(coords(sweep(data[k]['outline'],data[k]['entry']).buffer(.6)),512.5),N[k][0]-500*z,x,y,z)
  for n,m in objs:
   if n.startswith(k):
    u=m-a;print(k,n,[(round(p.volume(),1),min(p.min_gap(objs[j][1],40) for j in [0,2])) for p in u.decompose()])
 for k in ['C017']:
  x,y,z=R[k]
  for d in [z,-z,x-z,y-z,-y-z,-x-z,unit(entry[k])-z]:
   print(k,d.round(2),test(k,unit(d)*500),flush=True)
