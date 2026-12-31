import os,sys
os.chdir('../R05');sys.path.insert(0,os.getcwd())
from redistribute import *
update(json.load(open('change.json')))
data=json.load(open('R05.json'))
os.chdir('../R06')
from manifold3d import Manifold as M,Mesh64,CrossSection as CS,OpType
from collections import defaultdict,Counter
def at(p,x,y,z):return np.stack([x,y,z,p],1)
def trans(m,p,x,y,z):return m.transform(at(p,x,y,z))
def extrude(q,h):return CS([np.array(q)]).extrude(h)
def slab(k,g):
 x,y,z=R[k]
 return trans(extrude(coords(g),25),N[k][0]-12.5*z,x,y,z)
def val(m):return m.volume()
def inter(a,b,t=.0001):return (a^b).volume()>t
def bounds(m):
 return np.array(m.bounding_box()).reshape((2,3))
def candidates(b,bb,pad=.02):return np.flatnonzero(((b[0]-pad<=bb[:,1])&(b[1]+pad>=bb[:,0])).all(1))
def vv(m):return m.to_mesh64().vert_properties[:,:3]
def box(p,x,y,z,l,w,h):
 return trans(M.cube([l,w,h],center=True),p,x,y,z)
def cy(p,x,y,z,r,h,n=24):return trans(M.cylinder(h,r,r,n,True),p,x,y,z)
def union(ms):return M.batch_boolean(list(ms),OpType.Add)
def hull(ps):return M.hull_points(np.array(ps))
def cyl(p,z,r,h,n=32):
 x=unit(np.cross(z,[0,0,1] if abs(z[2])<.9 else [1,0,0]))
 return cy(p,x,np.cross(z,x),z,r,h,n)
polys={k:s.Polygon(a['outline']) for k,a in data.items()}
pts={k:world(k,a['outline']) for k,a in data.items()}
panels={k:slab(k,polys[k]) for k in ks}
entry={k:np.array(a['entry'])@R[k][:2] for k,a in data.items()}
travel={k:slab(k,sweep(a['outline'],a['entry'])) for k,a in data.items()}
bb=np.array([bounds(travel[k]) for k in ks])
static=np.array([bounds(panels[k]) for k in ks])
def clearance(m,moving=True,skip=[]):
 return [k for i in candidates(bounds(m),bb if moving else static) if (k:=ks[i]) not in skip and inter(m,(travel if moving else panels)[k])]
def endpoints(k):return [tuple(i) for i in N[k].round(1)]
edge=defaultdict(list)
for k in ks:
 for a,b in combinations(endpoints(k),2):edge[tuple(sorted([a,b]))].append(k)
pairs={(v[0],v[1]):np.array(e) for e,v in edge.items() if len(v)==2}
groups=defaultdict(list)
for k,a in data.items():groups[a['station']].append(k)
if __name__=='__main__':
 print(Counter(map(len,edge.values())),len(pairs),[v for v in edge.values() if len(v)>2])
 print('isolated',set(ks)-set(sum(pairs,())))
 print('invalid',[(k,v.status()) for k,v in travel.items() if v.volume()<=0])
 print(Counter(int((panels[k].min_gap(panels[l],300))//10)*10 for k,l in pairs))
 print('angles',sorted([(round(np.degrees(np.arccos(np.clip(R[k][2]@R[l][2],-1,1)))),k,l) for k,l in pairs],reverse=True)[:12])
 print('shared',[(g,v) for g,v in groups.items() if len(v)>1])
