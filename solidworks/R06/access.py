from common import *
def stage(k,distance):
 x,y,z=R[k]
 return trans(extrude(coords(polys[k]),25+abs(distance)),N[k][0]+entry[k]+(min(0,distance)-12.5)*z,x,y,z)
def other(m,k):
 return [l for i in candidates(bounds(m),static) if (l:=ks[i])!=k and inter(m,panels[l])]
def hardware(m):
 b=bounds(m)
 return [(g,n) for i in candidates(b,boxes) for g in [ids[i]] for n,p in rings[g] if inter(m,p)]
def setup():
 global rings,boxes,ids
 rings=loadm('rings');boxes=np.array([bbparts(p) for p in rings.values()]);ids=list(rings)
if __name__=='__main__':
 setup();out={}
 for k in ks:
  out[k]=[]
  for dz in [500,-500]:
   a=stage(k,dz);f=hits(a)
   h=hardware(a)
   o=other(a,k)
   out[k].append([f,h,o])
  if all(r[0] or r[1] for r in out[k]):print(k,*out[k],flush=True)
 dump('access',out)
 print('clear',sum(any(not f and not h and not o for f,h,o in vals) for vals in out.values()))
