from net import *
import shapely as s, csv
from scipy.spatial import cKDTree
norm=np.linalg.norm
def unit(u):return u/norm(u)
def align(p):
 x,y,z=np.abs(p);sg=np.where(p<0,-1.,1.)
 def choose(i):
  l=lines[i]
  if z>=l[:,2].max()-.1:return np.abs(l[(l[:,2]>l[:,2].max()-.002)].mean(0))
  d=np.abs(l)-[x,y,z]
  ix=np.argmin(norm(d*[1,1,45],axis=1))
  if ix in (0,len(l)-1) or abs(l[ix,2]-z)>2:return np.abs(l[ix])
  b=ix+1 if (l[ix+1,2]-l[ix,2])*(z-l[ix,2])>0 else ix-1
  return np.abs(l[ix]+(l[b]-l[ix])*(z-l[ix,2])/(l[b,2]-l[ix,2]))
 if x>4999 and (y>9999 or y<1):
  q=np.array([4879.3711,9758.7422,max(z,25)]) if y>9999 else np.array([4911.6503,0,max(z,25)])
 elif x>4999:q=choose(3)
 elif y>9999:q=choose(13)
 elif x<1 and y>5000:q=choose(4)
 elif abs(x-1701)<1:
  i=14 if z>5500 else 5
  l=lines[i];ix=np.argsort(l[:,0])
  q=np.array([1608.21084,3216.42168,np.interp(1608.21084,l[ix,0],l[ix,2])])
 elif y<151:
  q=choose(6);q[1]=y
 elif abs(y-2*x)<1:q=choose(14)
 elif y>5157:q=choose(4)
 else:q=choose(5)
 return q*sg
N={k:np.array([align(v) for v in p]) for k,p in raw.items()}
def basis(p):
 x=unit(p[1]-p[0]);z=unit(np.cross(x,p[2]-p[0]));return np.array([x,np.cross(z,x),z])
R={k:basis(p) for k,p in N.items()}
P={k:np.array(inset(p,12.5)) for k,p in N.items()}
for k,p in P.items():
 assert R[k][2]@basis(raw[k])[2]>.5,(k,p)
def local(k,p):return (p-N[k][0])@R[k].T
def world(k,q):return np.array(q)@R[k][:2]+N[k][0]
def poly(k):return s.Polygon(local(k,P[k])[:,:2])
def mov(k):
 p=local(k,P[k])[:,:2];h=p.mean(0)
 # entry from inboard toward the closest edge carried by a beam
 a,b=min(zip(p,np.roll(p,-1,axis=0)),key=lambda ab:tree.query(world(k,np.mean(ab,axis=0)))[0]-.02*norm(ab[1]-ab[0]))
 return 24*unit((b-a)[::-1]*[-1,1])
cloud=np.vstack(lines);tree=cKDTree(cloud)
if __name__=='__main__':
 for p in np.unique(np.round(np.abs(np.vstack(list(raw.values()))),1),axis=0):print(*p,'=>',align(p).round(1))
 print('areas',min(poly(k).area for k in P))
