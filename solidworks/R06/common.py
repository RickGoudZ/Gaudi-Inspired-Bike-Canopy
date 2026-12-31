from frame import *
import pickle
def dump(n,obj):json.dump(obj,open(n+'.json','w'))
def read(n):return json.load(open(n+'.json'))
def mm(m):
 g=m.to_mesh64()
 return [g.vert_properties[:,:3].tolist(),g.tri_verts.tolist()]
def mload(a):
 v,f=a;return M(Mesh64(np.array(v),np.array(f,dtype='uint64')))
def write(name,items):
 dump(name,{n:[[tag,mm(m)] for tag,m in objs] for n,objs in items.items()})
def loadm(name):return {n:[(tag,mload(m)) for tag,m in objs] for n,objs in read(name).items()}
def rect(k,w):
 g=polys[k]
 point=s.Point(local(k,w)[:2]);dist,_,a,b=min((s.LineString(local(k,np.array([a,b]))[:,:2]).distance(point),j,a,b) for j,(a,b) in enumerate(zip(pts[k],np.roll(pts[k],-1,axis=0))))
 x=unit(b-a);z=R[k][2];y=np.cross(z,x)
 return a+x*((w-a)@x),x,y,z
def primary(g):
 ids=groups[g];a=[data[k] for k in ids];i=a[0]['beam']-1
 c,t=axis(i,np.mean([b['axis_point'] for b in a],axis=0))
 return i,c,t,{k:np.array(data[k]['seat']) for k in ids}
def tube(i,c,t,width=34):
 r=rads[i];n=96
 # tangential approximation for 34 mm band, 1 mm compressible liner
 x=unit(np.cross(t,[0,0,1.]));y=np.cross(t,x)
 def cyl0(radius,h):return cy(c,x,y,t,radius,h,n)
 outer=cyl0(r+3.65,width);inner=cyl0(r+1.25,width+2)
 pad=cyl0(r+1.25,width)-cyl0(r,width+4)
 return [('Band',outer-inner),('Bedding',pad)],cyl0(r+3.65,120)
def shoe(k,w,c,t,i,cut,width=18,depth=14):
 p,x,y,z=rect(k,w)
 r=rads[i]
 def part(a,b,g,h):return box(p+y*(a+b)/2+z*(g+h)/2,x,y,z,width,b-a,h-g)-cut
 # Clip the heel along the radial direction in the panel plane.
 rad=unit(p-c-t*(t@(p-c)))
 start=-min(46,(norm(p-c-t*(t@(p-c)))-r+8)/max(rad@y,.45))
 heel=part(start,0,-12.5,12.95)
 # Formed channel and two replaceable liners
 bed=part(0,depth,-13.75,-12.5)
 upper=part(0,depth,12.95,14.2)
 a=part(start,depth,-16.5,-13.75)
 b=part(start,depth,14.2,16.95)
 foot=part(start,0,-13.75,-12.5)
 top=part(start,0,12.95,14.2)
 return [(k+' Clamp',union([heel,a,b,foot,top])),(k+' Liner',bed),(k+' Slip',upper)]
def collar(spec,width=18,depth=14):
 i,c,t,seats=spec
 parts,cut=tube(i,c,t)
 for k,w in seats.items():parts+=shoe(k,w,c,t,i,cut,width,depth)
 return parts
def collisions(spec,parts,verbose=False):
 i,c,t,seats=spec
 errs=[]
 for tag,m in parts:
  if m.volume()<=0 or len(m.decompose())!=1:errs.append((tag,'split'))
  if 'Clamp' in tag and m.min_gap(parts[0][1],2)>.005:errs.append((tag,'loose'))
  if (h:=clearance(m)):errs.append((tag,'panel',h))
  if (h:=hits(m,[i])):errs.append((tag,'steel',h))
  if 'Clamp' in tag and inter(m,parts[0][1]):errs.append((tag,'ring'))
 for (n,m),(l,u) in combinations(parts[2:],2):
  if n[:4]!=l[:4] and inter(m,u):errs.append((n,l))
 return errs
def overlap(P,Q):
 return any(inter(p,q) for a,p in P for b,q in Q)
def bbparts(P):
 b=np.array([bounds(m) for _,m in P])
 return np.array([b[:,0].min(0),b[:,1].max(0)])
if __name__=='__main__':
 allp={};bbx=[]
 for g in groups:
  spec=primary(g);parts=collar(spec)
  errs=collisions(spec,parts)
  if errs:print(g,errs,flush=True)
  for j in candidates(bbparts(parts),np.array(bbx)) if bbx else []:
   a=list(allp)[j]
   if overlap(allp[a],parts):print('overlap',g,a,flush=True)
  allp[g]=parts;bbx.append(bbparts(parts))
 write('bands',allp)
 print(len(allp))
