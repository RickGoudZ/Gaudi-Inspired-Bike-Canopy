from cross import *
def split(spec,parts,angle):
 i,c,t,ss=spec;r=rads[i];band=parts[0][1];pad=parts[1][1]
 u=unit(np.cross(t,[0,0,1.]));v=np.cross(t,u)
 x=np.cos(angle)*u+np.sin(angle)*v;y=np.cross(t,x)
 tabs=[]
 for side in [-1,1]:
  o=c+side*(r+11.8)*x
  tab=box(o,x,y,t,17,7.6,20)
  if clearance(tab) or any(inter(tab,m) for _,m in parts[2:]):return
  tabs.append(o)
 # avoid splitting any integral shoe
 for tag,m in parts[2:]:
  q=(vv(m)-c)@y
  if q.min()<2 and q.max()>-2:return
 objects=[]
 for side in [-1,1]:
  sideband=band.trim_by_plane(side*y,side*(c@y)+.6)
  label='Split' if side>0 else 'Back'
  objects+=[(label,sideband),('Bedding',pad.trim_by_plane(side*y,side*(c@y)+.6))]
 for o in tabs:
  hole=cyl(o,y,2.8,12,16)
  for s0 in [-1,1]:
   lug=box(o+s0*2.2*y,x,y,t,17,3.2,20)-hole-band-pad
   objects.append(('Ear',lug))
  fast=union([cyl(o,y,2.5,15,16),cyl(o+y*5.45,y,4.6,3.3,6),cyl(o-y*5.8,y,4.6,4,6)])
  if clearance(fast) or any(inter(fast,m) for _,m in parts[2:]):return
  objects.append(('M5',fast))
 return objects+parts[2:]
def serialize(spec):
 i,c,t,ss=spec
 return [i,c.tolist(),t.tolist(),{k:v.tolist() for k,v in ss.items()}]
def spec_of(a):
 i,c,t,ss=a;return i,np.array(c),np.array(t),{k:np.array(v) for k,v in ss.items()}
if __name__=='__main__':
 allp={};allbb=[];centers=[];specs={}
 def blocked(P):
  return any(overlap(allp[list(allp)[i]],P) for i in candidates(bbparts(P),np.array(allbb))) if allbb else False
 def add(name,spec,w,h):
  parts=collar(spec,w,h)
  err=collisions(spec,parts)
  if err or blocked(parts):return err or ['other collar']
  for ang in np.arange(24)*np.pi/24:
   result=split(spec,parts,ang)
   if result and not blocked(result) and not any(hits(m,[spec[0]]) for _,m in result[4:10]):
    allp[name]=result;allbb.append(bbparts(result));centers.append(spec[1]);specs[name]=[serialize(spec),w,h,ang]
    return []
  return ['split']
 for g in groups:
  i,c,t,s0=primary(g);errs=[]
  for w,h,off in [(18,14,0),(14,12,5),(14,12,-5),(12,11,7),(12,10,-7),(10,10,0)]:
   ss={k:v+off*rect(k,v)[1] for k,v in s0.items()}
   errs=add(g,(i,c,t,ss),w,h)
   if not errs:break
  if errs:print('FIX',g,errs,flush=True)
 print('primary',len(allp),flush=True)
 for (k,l),e in closed.items():
  if data[k]['station']==data[l]['station']:continue
  options1,i=options(k,l,e,centers)
  errs=['no match']
  for score,spec,approach in options1[:80:2]:
   if approach<13:continue
   errs=add('X-'+k+'-'+l,spec,16,12)
   if not errs:break
  if errs:print('FIX X',k,l,len(options1),errs,flush=True)
 print('all',len(allp),flush=True)
 write('rings',allp);dump('spec',specs)
