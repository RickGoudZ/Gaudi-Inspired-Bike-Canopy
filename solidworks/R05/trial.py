from redistribute import *
import seats
def pick(i):
 k=ks[i]
 d=unit((np.array(Q[k][1])@basis(ref[i])[:2])@R[k][:2].T)*24
 options=[]
 for a in [0,20,-20,40,-40,60,-60,90,-90,120,-120,150,-150,180]:
  x=np.deg2rad(a);e=d@np.array([[np.cos(x),np.sin(x)],[-np.sin(x),np.cos(x)]])
  g=tidy(build(k,e))
  if not g.is_valid or g.interiors or g.area<.6*original[i]:continue
  q=coords(g)
  if min(norm(q-np.roll(q,1,axis=0),axis=1))<5:continue
  ss=seats.seat(k,q,e)
  if not ss:continue
  r=min(ss)
  score=g.area-70*len(q)-30*abs(a)-200*r[4]
  options.append((score,q,e))
 if not options:
  print('no clean seat',k,flush=True)
  return refresh(i)
 return max(options,key=lambda o:o[0])[1:]
if __name__=='__main__':
 t=json.load(open('change.json'));update(t);cfg=Q.copy()
 for i in quad:
  k=ks[i];q,d=pick(i)
  for j in use:
   if sorted(idx[i])!=sorted(idx[j]):continue
   l=ks[j]
   flip=np.sign(N[l].mean(0)*N[k].mean(0));flip[flip==0]=1
   v=coords(s.Polygon(local(l,world(k,q)*flip)[:,:2]))
   e=(np.array(d)@R[k][:2]*flip)@R[l][:2].T
   cfg[l]=[v.tolist(),e.tolist()]
   if not seats.seat(l,v,e):print('seat?',l,flush=True)
  print(k,round(100*(1-s.Polygon(q).area/original[i]),2),flush=True)
 json.dump(cfg,open('candidate.json','w'))
