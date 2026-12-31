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

