from testbay import *
from hardware import *
import collections
load();T=local(geo.T);pp=parts()
M=json.load(open('links.json'))
counts=collections.Counter()
for group,name,mat,v,f in M:
 a=np.array(v)
 if name.startswith('Split collar'):continue
 for k,p in pp.items():
  b=np.vstack([p,p+slide(k)]) if k in keys and group[0]=='H' else p
  if far(a,b,1):continue
  # annular hardware against panels via convex envelope is conservative
  g=sat(a,b)
  if g<-.001:print('overlap',group,name,k,round(g,3))
  if abs(g)<.001:counts[(group,k)]+=1
print(counts)
# gaps to steel at each seat and moving panel
t=T[((T.min(1)<[2200,2000,600])&(T.max(1)>[-100,0,-300])).all(1)]
for group,name,mat,v,f in M:
 if name.startswith('Split collar'):continue
 if not frame(np.array(v),t,1):print('steel?',group,name)
for k in keys:
 a=pp[k];b=np.vstack([a,a+slide(k)])
 print(k,frame(a,T,4),frame(b,T,4),min((sat(b,x),l) for l,x in pp.items() if k!=l and not far(b,x)))

