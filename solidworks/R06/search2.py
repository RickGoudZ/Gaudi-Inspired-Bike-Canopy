from route import *
from scipy.optimize import minimize
k='C017'
L=[]
for j in [4,5,12]:
 v=local(k,lines[j][::2]-entry[k])
 v=v[(v[:,2]>-120)&(v[:,2]<580)&(s.distance(s.points(v[:,:2]),polys[k])<480)]
 L.append((rads[j],v))
def cost(x,full=False):
 d=unit(np.array([*x,1.]))
 res=[]
 for r,v in L:
  t=np.linspace(0,500,51)
  p=v[None]-t[:,None,None]*d
  q=p[abs(p[:,:,2])<r+25]
  ds=np.hypot(s.distance(s.points(q[:,:2]),polys[k]),np.maximum(0,abs(q[:,2])-12.5))-r
  res.append(ds.min())
 return res if full else -min(res)
if __name__=='__main__':
 opt=minimize(cost,[-.39,.06],method='Nelder-Mead',options={'maxiter':60,'xatol':.0001})
 d=unit(np.r_[opt.x,1.]);print(d,cost(opt.x,True),flush=True)
 init();print(test(k,d@R[k]*500))
