from geo import *
import geo
from itertools import combinations
def zone(k,margin=5):
 p=P[k];x,y,z=R[k]
 v=p-p[0]
 dirs=np.cross(z,np.roll(v,-1,0)-v);dirs/=norm(dirs,axis=1)[:,None]
 rhs=(v*dirs).sum(1)-margin
 c=p.mean(0);rad=norm(p-c,axis=1).max()+550
 ix=geo.tree.query_ball_point(c,rad+geo.r.max())
 t=geo.T[ix]-p[0]
 # Limit triangles by side half spaces swept along the vertical
 def clip(t,d,h):
  a=t@d-h
  t=t[a.max(1)>=0];a=a[a.max(1)>=0]
  stay=t[a.min(1)>=0]
  crossing=a.min(1)<0
  t=t[crossing];a=a[crossing]
  out=[stay]
  for count in (1,2):
   pick=(a>=0).sum(1)==count
   if not pick.any():continue
   b=a[pick];i=np.arange(len(b))
   j=(b>=0).argmax(1) if count==1 else (b<0).argmax(1)
   xyz=t[pick];u=xyz[i,j];l=b[i,j]
   def cut(jj):
    w=xyz[i,jj];return u+(w-u)*(l/(l-b[i,jj]))[:,None]
   g= cut((j+1)%3);f=cut((j+2)%3)
   if count==1:out.append(np.stack([u,g,f],1))
   else:
    r=xyz[i,(j+1)%3];s1=xyz[i,(j+2)%3]
    out.extend([np.stack([g,r,s1],1),np.stack([g,s1,f],1)])
  return np.concatenate(out)
 for d,h in zip(dirs,rhs):
  t=clip(t,d-z*d[2]/z[2],h+min(-6*d[2]/z[2],31*d[2]/z[2]))
 return ((t@z).max()+30)/z[2] if len(t) else 0
if __name__=='__main__':
 load()
 for k in ['B065','B067','B066','B064','B013','B015','B038','B040','B037','F033','F034','B001','B009']:
  print(k,round(R[k][2,2],2),round(zone(k),1))
