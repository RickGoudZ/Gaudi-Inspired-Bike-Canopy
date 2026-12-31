from assemble import *
from rings import split,spec_of
tune()
specs=read('tuned_spec')
g='S-C003';s0,w,d,ang=specs[g];spec=spec_of(s0)
for a in np.linspace(0,np.pi,72,endpoint=False):
 objs=split(spec,collar(spec,w,d),a)
 if not objs:continue
 parts=objs[:10]+ac.rings[g][10:]
 if any(inter(stage('C031',-500),m) for _,m in parts):continue
 if any(overlap(parts,ac.rings[ac.ids[j]]) for j in candidates(bbparts(parts),ac.boxes) if ac.ids[j]!=g):continue
 ac.rings[g]=parts;specs[g][-1]=a
 print('rotated',g,a,flush=True);break
ac.boxes=np.array([bbparts(p) for p in ac.rings.values()])
write('mounted',ac.rings);dump('finalspec',specs)
k='C021';v=angle(k);y=unit(entry[k]);x=unit(np.cross(R[k][2],y))
for a,b in sorted([(a,b) for a in range(-10,11) for b in range(0,5)],key=lambda p:abs(p[0])+p[1]):
 z=unit(v+x*a*3+y*b*.52)*500
 res=test(k,z)
 if not any(res):
  print('approach',a,b,z,flush=True);dump('angled',z.tolist());break
else: print('failed')
