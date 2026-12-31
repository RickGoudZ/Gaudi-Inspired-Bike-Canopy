from access import *
from rings import *
import access as ac
ac.setup()
specs=read('spec');bodies=ac.rings
for g in ['S-C006','S-C003','S-C005']:
 a,width,depth,ang=specs[g];i,c,t,ss=spec_of(a)
 keys1=list(ss)
 if g=='S-C006':config=[(ss,w,d) for w,d in [(16,10),(14,9),(12,8),(10,7)]]
 else:
  l='C031' if g=='S-C003' else 'C029'
  possible=sorted(contact(l,i),key=lambda q:norm(q[1]-c)+q[2]*.2)
  config=[({**ss,l:q[0]},w,d) for q in possible[:6] for w,d in [(16,12),(12,10)]]
 def find():
  for seats,w,d in config:
   spec=i,c,t,seats
   p=collar(spec,w,d)
   err=collisions(spec,p)
   if g!='S-C006':
    err=[ex for ex in err if not(ex[0].startswith(l) and ex[1]=='panel' and ex[2]==[l])]
   if err:continue
   for angle in [ang,*np.arange(36)*np.pi/36]:
    res=split(spec,p,angle)
    if not res:continue
    if any(overlap(res,bodies[ac.ids[j]]) for j in candidates(bbparts(res),ac.boxes) if ac.ids[j]!=g):continue
    if any(clearance(m,False) for _,m in res):continue
    if g=='S-C006' and any(inter(m,stage(k,z)) for k,z in [('C006',-500),('C030',500)] for _,m in res):continue
    print('fitted',g,w,d,angle,[(n,clearance(m)) for n,m in res if clearance(m)])
    bodies[g]=res;specs[g]=[serialize(spec),w,d,angle]
    return
  print('unresolved',g)
 find()
write('tuned',bodies);dump('tuned_spec',specs)
