from seats import *
exec(open('check.py').read().split('S={')[0])
Q=json.load(open('profiles.json'))
keys=['B%03d'%i for i in range(53,69)]
def boxgap(a,b):return np.max(np.maximum(a.min(0)-b.max(0),b.min(0)-a.max(0)))
def clear(k,p,d):
 n=R[k][2];v=prism(p,n,25)
 # Conservative test of the outward offset prism against frame triangles
 c=v.mean(0);rad=norm(v-c,axis=1).max()+d*5
 t=geo.T[geo.tree.query_ball_point(c,rad+geo.r.max())]
 t=t[((t.min(1)<=v.max(0)+d*5)&(t.max(1)>=v.min(0)-d*5)).all(1)]
 for u,x in [(n,p[0]-25*n),(-n,p[0])]+[(unit(np.cross(n,b-a)),a) for a,b in zip(p,np.roll(p,-1,0))]:
  t=t[((t-x)@u).max(1)>=-d]
  if not len(t):return True
 # Clip the remaining individual triangles against all five planes
 for tri in t:
  for u,x in [(n,p[0]-25*n),(-n,p[0])]+[(unit(np.cross(n,b-a)),a) for a,b in zip(p,np.roll(p,-1,0))]:
   val=(tri-x)@u+d
   w=[]
   for i,a in enumerate(tri):
    if (val[i]>=0)!=(val[i-1]>=0):w.append(a+(tri[i-1]-a)*val[i]/(val[i]-val[i-1]))
    if val[i]>=0:w.append(a)
   if not w:break
   tri=np.array(w)
  else:return False
 return True
def check(h):
 out=[]
 for k in keys:
  p=P[k]+[0,0,h];v=prism(p,R[k][2],25)
  nei=[]
  for l,q in P.items():
   if k==l:continue
   b=prism(q+([0,0,h] if l in keys else R[l][2]*(12.5 if l.startswith('W') else 0)),R[l][2],25)
   if boxgap(v,b)<150:nei.append((sat(v,b),l))
  low=0;high=50
  for _ in range(10):
   m=(low+high)/2
   if clear(k,p,m):low=m
   else:high=m
  a=poly(k).area;cut=a-s.Polygon(Q[k]).area
  out.append([k,h,round(a/1e6,6),round(cut/1e6,6),round(100*cut/a,3),0,np.floor(low*100)/100,*min(nei),*min(i for i in nei if i[1] not in keys)])
 return out
if __name__=='__main__':
 load()
 for h in [70,75,80]:
  rows=check(h)
  print(h, min(r[6] for r in rows),min(r[7] for r in rows),min(r[9] for r in rows),sum(r[3] for r in rows))
  print(rows[-4:])
  if min(r[6] for r in rows)>=4.21 and min(r[7] for r in rows)>2:break
 with open('seating.csv','w',newline='') as f:csv.writer(f).writerows([['Panel','rise mm','approved m2','restored m2','R01 loss %','R02 loss %','frame bound mm','panel bound mm','panel ID','fixed neighbor bound mm','fixed neighbor ID'],*rows])
