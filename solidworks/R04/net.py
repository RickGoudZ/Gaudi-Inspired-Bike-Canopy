from topology import *
from collections import Counter
import sys
sys.path.insert(0,'..')
from fit_declustered_arches import sample_arch_3d
A=json.load(open('arches_declustered.json'))
lines=[sample_arch_3d(a,2000)[:,[0,2,1]]*[1,-1,1]*1000 for a in A]
old=json.load(open('../R01/faces.json'))
seg=skeleton_segments()
def net(V):
 count=Counter();out={}
 for g in build_variant(V,seg):
  for p,r in zip(g['polys'],g['roles']):
   for q in enforce_planar(p):
    c=category(q,r)[0].upper();count[c]+=1;k=c+'%03d'%count[c]
    out[k]=np.array(orient(q,r))*1000
 return out
raw=net(VARIANTS[0])
assert len(raw)==180
if __name__=='__main__':
 print(max(np.max(abs(np.array(inset(p,12.5))-old[k])) for k,p in raw.items()))
 for p in np.unique(np.round(np.abs(np.vstack(list(raw.values()))),1),axis=0):print(*p)
