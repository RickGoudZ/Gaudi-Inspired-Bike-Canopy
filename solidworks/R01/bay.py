from geo import *
import geo
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull
keys=['B065','B066','B067','B068']
O=P[keys[0]][0]
x=unit(P[keys[0]][1]-O);y=np.array([0.,1.,0.]);z=np.cross(x,y);D=np.array([x,y,z])
def local(p):return (p-O)@D.T
def world(p):return p@D+O
def axis(k):
 n=R[k][2]@D.T
 return np.r_[-n[:2]/n[2],n@local(P[k][0])/n[2]]
def top(k,x,y):return np.array([x,y,1])@axis(k)
def panel(k):
 v=local(P[k]);p=s.Polygon(v[:,:2]).intersection(s.box(-500,320,2500,3000))
 return np.array([[x,y,top(k,x,y)] for x,y in list(s.orient_polygons(p).exterior.coords)[:-1]])
def fit(v,c):
 a,b,h=v[(abs(v[:,0]-c)<100)&(abs(v[:,1]-229)<61)&(abs(v[:,2]+30)<180)].T
 def res(t):
  L,M,N,R=t
  return abs(np.hypot(b-M,np.hypot(a-L,h-N)-R)-54.65)-2.5
 r=least_squares(res,[400,229,-9900,9900],loss='soft_l1')
 l,m,n,rad=r.x;dz=np.sqrt(rad**2-(c-l)**2)
 return np.array([c,m,n+dz]),unit(np.array([1.,0,(l-c)/dz])),np.percentile(abs(r.fun),[50,95,100])
if __name__=='__main__':
 load();v=local(geo.T[::3].reshape(-1,3))
 for c in [180,930,1670]:print(c,fit(v,c))
 for k in keys:print(k,panel(k).round(2),axis(k))
