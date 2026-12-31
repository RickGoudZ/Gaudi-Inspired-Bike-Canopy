from common import *
def contact(k,p,t,width):
 # bound both skins at the inner edge of a strip through the seam
 z=R[k][2];a=np.cross(z,t)
 if (pts[k].mean(0)-p)@a<0:a=-a
 v=(pts[k]-p)@np.array([t,a]).T
 q=s.Polygon(v).intersection(s.box(-width/2,-180,width/2,135))
 if q.is_empty:return
 y=q.bounds[1]
 return p+a*y+z*((N[k][0]-p)@z),a,z
def seam(k,l,e,frac,width=48):
 t=unit(e[1]-e[0]);p=e[0]+frac*(e[1]-e[0])
 u=np.cross(R[k][2],R[l][2])
 if norm(u)>1.e-7 and abs(unit(u)@t)>.999:t=unit(u)*np.sign(u@t)
 else:t=unit(t-(t@R[k][2])*R[k][2])
 v=[contact(i,p,t,width) for i in [k,l]]
 if None in v:return
 y=unit(v[1][1]-v[0][1]);z=np.cross(t,y)
 if z@R[k][2]<0:z=-z;t=-t
 v=[(a,b,n*np.sign(n@z)) for a,b,n in v]
 def face(j,u):return v[j][0]+v[j][2]*u
 left=max((face(0,b)-p)@y for b in (-12.5,12.5))
 right=min((face(1,b)-p)@y for b in (-12.5,12.5))
 gap=right-left
 if gap<4.2 or gap>54:return
 dia=next(d for d in [8,6,5,4,3] if d+1.15<gap)
 o=p+(left+right)*y/2
 land=dia*1.04
 pieces=[];levels=[]
 for side in [1,-1]:
  def atside(j,u,offset):
   norm0=v[j][2]
   return ((face(j,offset*side)-o-u*y)@norm0)/(z@norm0)
  sides=[]
  for j,key in enumerate([k,l]):
   sign=j*2-1;pos,a,n=v[j]
   if a@y*sign<.3:return
   lead=(face(j,12.5*side)-o)@y*sign
   base=max(land+3,lead+1)
   reach=max(base+8,lead+20*(a@y)*sign)
   if reach>58:return
   def section(u,f):return [u*sign,atside(j,u*sign,f)]
   def solid(poly,w):return trans(extrude(coords(s.Polygon(poly)),w),o-t*w/2,y,z,t)
   pad=solid([section(base,12.5),section(reach,12.5),section(reach,14),section(base,14)],width-6)
   # Check both faces have bearing, even at angled joints
   if pad.min_gap(panels[key],1)>.001:return
   pieces.append((key+' Pad',pad))
   sides.append([section(reach+1,14),section(base-.5,14),section(land,14)])
  def profile(d):
   g=np.array(sides).copy();g[:,:,1]+=side*d
   z0=side*max((side*g[:,2,1]).max(),max(side*atside(j,0,14) for j in (0,1))+d)
   g[:,2,1]=z0
   return list(g[0])+list(g[1,::-1]),z0
  bot,b=profile(0);top,a=profile(4);levels.append(a)
  cap=solid(bot+top[::-1],width)
  if cap.volume()<0:return
  pieces.append(('Cap' if side==1 else 'Back',cap))
 a,b=levels
 if a-b<26 or a-b>100:return
 hole=cyl(o+z*(a+b)/2,z,dia*.5+.35,a-b+1,16)
 pieces=[(n,m-hole if n in ('Cap','Back') else m) for n,m in pieces]
 screw=union([cy(o+z*(a+b-dia*.6)/2,t,y,z,dia*.5,a-b+dia*1.1,16),cy(o+z*(a+dia*.33),t,y,z,dia*.94,dia*.66,6),cy(o+z*(b-dia*.4),t,y,z,dia*.94,dia*.8,6)])
 pieces.append(('M'+str(dia),screw))
 return pieces
def check(parts):
 if not parts:return 'shape'
 for tag,p in parts:
  if p.volume()<=0 or len(p.decompose())!=1:return 'solid'
  if (v:=clearance(p,False)):return 'panel'+' '.join(v)
  if hits(p):return 'steel'
 for (tag,p),(other,b) in combinations(parts,2):
  if inter(p,b):return tag+other
 return ''
if __name__=='__main__':
 rings=loadm('mounted');allp=list(rings.values());boxes=[bbparts(p) for p in allp]
 links={};stats=[]
 for (k,l),e in direct.items():
  for j,f in enumerate([.29,.71]):
   fails=Counter()
   for offset in [0,.04,-.04,.08,-.08,.12,-.12,.16,-.16,.19,-.19]:
    frac=f+offset
    p=seam(k,l,e,frac)
    err=check(p)
    if err:fails[err]+=1;continue
    b=bbparts(p)
    if any(overlap(p,allp[i]) for i in candidates(b,np.array(boxes))):fails['other']+=1;continue
    key=k+'-'+l+'-'+str(j+1)
    links[key]=p;allp.append(p);boxes.append(b)
    stats.append([key,k,l,frac,p[-1][0]])
    break
   else:print(k,l,j,fails,flush=True)
 print('done',len(links),Counter(p[-1][0] for p in links.values()))
 write('seams',links);dump('links',stats)

