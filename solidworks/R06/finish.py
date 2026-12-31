import seams,seamfit
from common import *
def far1(a,b):return np.any(a[0]>b[1]) or np.any(a[1]<b[0])
rings=loadm('mounted');clamps=loadm('seams');links=read('links')
for row in links:
 key,k,l,f,d=row
 if key not in ('W009-W010-1','W011-W012-1'):continue
 for a in [.37,.41,.45,.48,.52,.56,.61]:
  pp=seams.seam(k,l,direct[k,l],a)
  if seams.check(pp):continue
  sw=seamfit.seam(k,l,direct[k,l],a)
  if any(hits(m) or clearance(m,False) for m in sw):continue
  allh={**rings,**clamps}; ids=list(allh);boxes=np.array([bbparts(p) for p in allh.values()])
  if any(inter(m,b) for m in sw for i in candidates(bounds(m),boxes) if ids[i]!=key for _,b in allh[ids[i]]):continue
  print(key,f,a);row[3]=a;row[4]=pp[-1][0];clamps[key]=pp;break
 else:raise ValueError(key)
write('seams',clamps);dump('links',links)
spec=read('finalspec')
with open('connections.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['Group','Kind','Beam','Panels','Bolt','Station XYZ mm or fraction'])
 for g,(v,b,d,a) in spec.items():
  i,c,t,ss=v
  w.writerow([g,'Cross beam' if g.startswith('X') else 'Shared' if len(ss)>1 else 'Single',i+1,' '.join(ss),'2x M5',np.round(c,3).tolist()])
 for key,k,l,a,d in links:w.writerow([key,'Seam','',k+' '+l,d,a])
print(len(spec),len(links),Counter(p[-1] for p in links),set(ks)-set(k for row in links for k in row[1:3]))
