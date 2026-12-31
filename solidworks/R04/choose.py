from register import *
def tidy(g):
 # Shorten fragile points with a flat termination. Merge tiny facet transitions.
 for _ in range(24):
  q=coords(g)
  lens=norm(np.roll(q,-1,0)-q,axis=1);i=np.argmin(lens)
  if lens[i]>=10:break
  q=np.roll(q,-i,0);a,b=q[:2]
  opts=[]
  for v in [q[1:],np.delete(q,1,axis=0),np.vstack([(a+b)/2,q[2:]])]:
   f=s.Polygon(v)
   if f.is_valid and g.hausdorff_distance(f)<1.2:opts.append(f)
  if opts:g=max(opts,key=lambda x:x.area);continue
  if len(q)<4:break
  f=s.Polygon([a+unit(q[-1]-a)*18,b+unit(q[2]-b)*18,*q[2:]])
  if f.is_valid and f.difference(g).area<.001:g=f
  else:break
 return g
out={}
for k,(q,d) in Q.items():
 g=tidy(s.Polygon(q));v=coords(g)
 rec=seat(k,v,d)
 options=[(rec,g,np.array(d))]
 if not rec[1]:
  for a,b in zip(v,np.roll(v,-1,axis=0)):
   if norm(a-b)<24:continue
   dd=24*unit((b-a)[::-1]*[-1,1])
   if min(norm(r[2]-dd) for r in options)<3:continue
   m=build(k,dd)
   if m is None:continue
   m=tidy(m)
   options.append((seat(k,coords(m),dd),m,dd))
   if options[-1][0][1] and m.area>=.97*g.area:break
 rec,g,d=max(options,key=lambda o:(o[0][1],o[1].area))
 out[k]=[coords(g).tolist(),d.tolist()]
 if not rec[1]:print(k,rec[:4],flush=True)
json.dump(out,open('fit.json','w'))
