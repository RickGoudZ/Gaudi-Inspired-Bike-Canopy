from geo import *
from matplotlib import pyplot as plt
Q=json.load(open('profiles.json'));L=json.load(open('types.json'))
detail=json.load(open('detail.json'));O=np.array(detail['O']);D=np.array(detail['D'])
fig,axes=plt.subplots(1,2,figsize=(10,10),layout='constrained')
fig.suptitle('ROOF A    /    R01      •      matched plan views     /     red shows removed area',fontsize=14)
with open('register.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['ID','type','loss %','P5 origin offset mm','E01','outward normal','nearest grid support'])
 for k,p in P.items():
  g=s.Polygon(Q[k]);v=np.array(Q[k])@R[k][:2]+p[0]
  loss=100*(1-g.area/poly(k).area)
  grid={i:np.array([x,y,0]) for i,x,y in [(5,-5000,0),(4,5000,0),(6,-5000,10000),(7,-5000,-10000),(8,5000,-10000),(9,5000,10000)]}
  w.writerow([k,L[k],round(loss,3),(p[0]-grid[5]).round(4).tolist(),R[k][0].tolist(),R[k][2].tolist(),min(grid,key=lambda i:norm(p[0]-grid[i]))])
  for i,ax in enumerate(axes):
   if i:ax.fill(*p[:,:2].T,color='#ba4838')
   ax.fill(*(v if i else p)[:,:2].T,color={'C':'#dfad69','F':'#49928c','B':'#83b1ac','W':'#284767'}[k[0]],edgecolor='white',lw=.35)
  if k not in ('F045','F046'):
   a=np.vstack([p,p-R[k][2]*25])
   if k[0]=='W':a+=R[k][2]*12.5
   a=(a-O)@D.T
   for b in detail['M'].values():
    for name,val in b.items():
     h=np.array(val)
     if not np.any((h.min(0)>a.max(0))|(h.max(0)<a.min(0))):
      from scipy.spatial import ConvexHull
      eq=ConvexHull(a).equations
      assert ((h@eq[:,:3].T+eq[:,3]).min(0)>0).any(),(k,name)
for ax,title in zip(axes,['Approved','A   /   frame and joint relief']):
 ax.set_aspect('equal');ax.axis('off');ax.set_title(title)
fig.savefig('plan.png',dpi=155)
rows=list(csv.reader(open('register.csv')))[1:]
print(sorted([(float(i[2]),i[0]) for i in rows],reverse=True)[:6],sum(float(i[2])>10 for i in rows))
print('area loss',1-sum(s.Polygon(q).area for q in Q.values())/sum(poly(k).area for k in P))
print('F045 + F043',Q['F043'])

