from geo import *
load()
k='F045'
p=poly(k)
for fit in [4,6,4]:
 m=slab(k,fit)
 q=max(s.get_parts(p.difference(m.buffer(fit+1))),key=lambda g:g.area).simplify(.9)
 print(q.wkt,q.distance(m))
 assert q.distance(m)>=fit
np.savetxt('blank.txt',np.array(q.exterior.coords)[:-1]/1000)
np.savetxt('pose.txt',np.r_[R[k],P[k][:1]/1000][:,[0,2,1]]*[1,1,-1])
