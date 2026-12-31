from assemble import *
import graphlib
ac.rings=loadm('mounted');ac.ids=list(ac.rings);ac.boxes=np.array([bbparts(p) for p in ac.rings.values()])
seq=read('sequence')
for k in ks:
 v=np.array(seq[k]['vector'])
 if k=='C021':v=np.array(read('angled'))
 if k=='C031':v=-500*R[k][2]
 if norm(np.cross(v,R[k][2]))>1:
  f,h,o=test(k,v)
 else:
  a=stage(k,np.sign(v@R[k][2])*500)
  f,h,o=hits(a),hardware(a),other(a,k)
 if f or h:print('blocked',k,f,h,flush=True)
 a=travel[k]
 if hits(a) or hardware(a) or other(a,k):print('slide',k,hits(a),hardware(a),other(a,k),flush=True)
 seq[k].update(vector=v.tolist(),before=o,steel=f,hardware=h)
dependencies={k:[] for k in ks}
for k,r in seq.items():
 for l in r['before']:dependencies[l].append(k)
order=sorted(ks,key=lambda k:(not seq[k]['before'],-np.mean(pts[k],axis=0)[2],k))
for i,k in enumerate(order):
 assert all(j in order[:i] for j in dependencies[k])
 seq[k]['step']=i+1
print('sequence',order[:5],flush=True)
dump('order',seq)
with open('assembly.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['step','ID','frame collar','predecessors','approach start from slide entry XYZ mm','slide entry from seat XYZ mm','approach frame or hardware hits'])
 for k in order:
  r=seq[k];w.writerow([r['step'],k,data[k]['station'],' '.join(dependencies[k]),np.round(r['vector'],5).tolist(),np.round(entry[k],5).tolist(),len(r['steel'])+len(r['hardware'])])
# volume, contact and connection verification
def touch(a,b,t=.003):return a.min_gap(b,.1)<t
for g,parts in ac.rings.items():
 i=readspec[g][0][0] if False else 0
 for n,m in parts:
  if m.volume()<=0:print('bad mesh',g,n)
  if n.endswith('Clamp') and not any(touch(m,parts[j][1]) for j in (0,2)):print('loose',g,n)
 for k in {n[:4] for n,m in parts if n.endswith('Clamp')}:
  if not any(touch(m,panels[k]) for n,m in parts if n.startswith(k)):print('no seat',g,k)
print('done')
