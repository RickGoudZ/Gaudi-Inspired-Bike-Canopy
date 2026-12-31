import sys,json,numpy as np
sys.path.insert(0,'..')
from fit_declustered_arches import sample_arch_3d,biarc,arc_mid
A=json.load(open('../arches_declustered.json'))
C=json.load(open('../critical_points.json'))
H=4.8423479*9.5791756/(4.8423479+4.7895878)
K=H/(2+H/4.8423479)
def line(a):return sample_arch_3d(a,2000)
print(H,K)
for i,a in enumerate(A):
 if i not in (4,5,7,8,10,11,15,16):continue
 p=np.array(a['a']);b=np.array(a['b']);b[2]=np.sign(b[2])*H
 u=b-p;u[1]=0;L=np.linalg.norm(u);u/=L
 orig=line(a)
 t=orig[1]-orig[0];theta=np.arcsin(t[1]/np.linalg.norm(t))
 arcs=biarc(np.zeros(2),np.array([L,b[1]-p[1]]),1.09,0.,.85)
 def world(q):return (p+q[0]*u+[0,q[1],0]).round(10).tolist()
 a['b']=b.tolist();a['arcs']=[dict(start=world(j),mid=world(arc_mid(c,r,j,k)),end=world(k),radius=r) for c,r,j,k in arcs]
 pts=line(a);a['length']=np.linalg.norm(np.diff(pts,axis=0),axis=1).sum()
 del a['upper_dev_mm'],a['error_mm']
 print(i,[round(x[1],3) for x in arcs],pts[-1])
for p in C['points']:
 idx=p['arch_indices'][0];v=p['sw_xyz']
 if p['id'] in ['T1-2','T1-3']:v[2]=np.sign(v[2])*H
 if p['id'] in ['T2-'+str(i) for i in [1,2,3,4,9,10,11,12]]:
  pts=line(A[idx]);x=np.sign(v[0])*K;order=np.argsort(pts[:,0])
  p['sw_xyz']=[x,np.interp(x,pts[order,0],pts[order,1]),np.sign(v[2])*2*K]
json.dump(A,open('arches_declustered.json','w'),indent=2)
json.dump(C,open('critical_points.json','w'),indent=2)
