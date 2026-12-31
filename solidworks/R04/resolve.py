from seats import *
from choose_lib import tidy
data=json.load(open('R04.json'))
use=[v['axis_point'] for v in data.values() if v['direct']]
for k,v in data.items():
 if v['direct']:continue
 q,d=Q[k]
 opts=[]
 for ang in np.arange(0,360,15):
  e=24*np.array([np.cos(np.radians(ang)),np.sin(np.radians(ang))])
  p=tidy(build(k,e))
  if p.area<.92*s.Polygon(q).area:continue
  for r in sorted(seat(k,coords(p),e)):
   if norm(np.array(use)-r[-1],axis=1).min()>43:
    opts.append((p.area-r[0]*1000,p,e,r));break
 print(k,len(opts),flush=True)
 if opts:
  _,p,e,r=max(opts,key=lambda x:x[0]);Q[k]=[coords(p).tolist(),e.tolist()];use.append(r[-1])
json.dump(Q,open('fit.json','w'))
