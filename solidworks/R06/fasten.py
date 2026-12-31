from seamfit import *
if __name__=='__main__':
 allp={**loadm('mounted'),**loadm('seams')};ids=list(allp)
 boxes=np.array([bbparts(p) for p in allp.values()])
 ok=[]
 for key,k,l,f,d in read('links'):
  faults=set()
  for j,m in enumerate(seam(k,l,direct[k,l],f)):
   if hits(m):faults.add('frame')
   for other in clearance(m,False):faults.add(other)
   for i in candidates(bounds(m),boxes):
    if ids[i]!=key and any(inter(m,b) for _,b in allp[ids[i]]):faults.add(ids[i])
  if faults:print(key,faults,flush=True)
  else:ok.append(key)
 print(len(ok))
