from choose_lib import *
from scipy.optimize import least_squares
ids=[12,14,16,19,20,21,24,25,18,26,27,31,33,30,17,22,11]
ks=list(N)
ref=np.array(list(N.values()))
nodes,idx=np.unique(np.round(abs(ref.reshape(-1,3)),1),axis=0,return_inverse=True)
idx=idx.reshape(-1,3)
use=np.where(np.isin(idx,ids).any(1))[0]
quad=[i for i in use if min(ref[i].mean(0)[:2])>0]
oldN=ref.copy()
start=np.array([s.Polygon(Q[k][0]).area for k in ks])
def area(p):return norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)*.5
def lens(p):return norm(p-np.roll(p,1,1),axis=2)
def gross(p):
 a=area(p);return a*(1-6.25*lens(p).sum(1)/a)**2
original=area(np.array([old[k] for k in ks]))
tab={}
for i in ids:
 if i in (24,33):continue
 arch=lines[int(np.repeat(np.arange(len(lines)),list(map(len,lines)))[tree.query(nodes[i])[1]])]
 j=np.argmin(norm(arch-nodes[i],axis=1))
 seg=arch[max(0,j-450):j+450];tab[i]=seg[np.argsort(seg[:,2])]
def adjusted(t):
 delta=np.zeros_like(nodes)
 for n,i in enumerate(ids):
  dz=t[n]*100
  if i in (24,33):delta[i,2]=dz;continue
  l=tab[i];z=nodes[i,2]+dz
  delta[i]=[np.interp(z,l[:,2],l[:,u])-np.interp(nodes[i,2],l[:,2],l[:,u]) for u in range(3)]
 return ref+np.sign(ref)*delta[idx]
def update(t):
 p=adjusted(t)
 for i in use:
  k=ks[i];N[k]=p[i];R[k]=basis(p[i]);P[k]=np.array(inset(p[i],12.5));pr[k]=extr(P[k],R[k][2])
def refresh(i):
 k=ks[i];q,d=Q[k]
 d=unit((np.array(d)@basis(ref[i])[:2])@R[k][:2].T)*24
 g=tidy(build(k,d));return coords(g),d
def solve():
 t=np.zeros(len(ids));pred=start.copy()
 for cycle in range(5):
  p0=adjusted(t)
  def cost(a):
   p=adjusted(a)
   adj=gross(p)-(gross(p0)-pred)*np.sqrt(area(p)/area(p0))
   fraction=adj[use]/original[use]
   return np.r_[np.minimum(0,fraction-.72)*80,np.minimum(0,fraction-.704)*180,(adj[use]-start[use])/original[use]*.55,a*.11,(a-t)*.05]
  t=least_squares(cost,t,bounds=(-1.8,1.8),max_nfev=35).x
  update(t)
  for i in quad:
   a=s.Polygon(refresh(i)[0]).area
   for j in use:
    if sorted(idx[i])==sorted(idx[j]):pred[j]=a
  print(cycle,(100*t).round(1),[(ks[i],round(100*(1-pred[i]/original[i]),2)) for i in quad if pred[i]/original[i]<.71],round((pred-start).sum()/1e6,3),round(((gross(adjusted(t))-pred)-(gross(ref)-start)).sum()/1e6,3),flush=True)
  json.dump(t.tolist(),open('change.json','w'))
if __name__=='__main__':solve()
