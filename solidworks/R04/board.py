from layout import *
from matplotlib import pyplot as plt
from matplotlib.image import imread
fig=plt.figure(figsize=(14,11),facecolor='#f6f5f0')
def txt(x,y,t,size=12,b=False,col='#16353e'):
 fig.text(x,y,t,fontsize=size,weight='bold' if b else 'normal',color=col)
def show(i,x,y,w,h,limits=None):
 a=fig.add_axes([x,y,w,h]);a.imshow(imread(f'view{i:02}.png'));a.axis('off')
 if limits:a.set_ylim(*limits)
txt(.036,.945,'Roof A    /    Straight crossings and panel fit',22,True)
txt(.036,.908,'R04    •    The secondary arches follow the line between lifted feet. Their height at the crossing stays at 5,496 mm.',12)
for j,(i,title,sub) in enumerate([(21,'Before    /    5,157 mm','The old hub pulled the arch off its line.'),(11,'R04    /    4,816 mm','The hub moves 341.5 mm toward the center.')]):
 x=.036+j*.478;txt(x,.852,title,15,True)
 show(i,x,.504,.449,.324,(885,90))
 txt(x,.478,sub,11)
show(0,.028,.098,.551,.343,(821,175))
show(2,.592,.085,.376,.305)
txt(.036,.422,'All 180 panels',15,True);txt(.599,.422,'Inside the southwest edge tube',15,True)
txt(.036,.069,'Panel midplanes follow the beam layout. Straight cuts open to an edge. Hardware is omitted.',12)
txt(.036,.035,'Design review only    /    25 mm trial stock    /    24 mm insertion stroke    /    174 proposed collar positions',10)
fig.savefig('Roof-A-R04-review.png',dpi=150)
fig.savefig('layout-proof.png',dpi=47)
for fn in ['../arches_declustered.json','arches_declustered.json']:
 a=json.load(open(fn))
 for i,j in [(4,7),(5,8)]:
  u,v=[unit((np.array(a[k]['a'])-a[k]['b'])[[0,2]]) for k in (i,j)]
  print(fn,i,j,np.rad2deg(np.arccos(np.clip(-u@v,-1,1))))
