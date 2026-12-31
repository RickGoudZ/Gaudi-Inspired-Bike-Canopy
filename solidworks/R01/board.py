import matplotlib.pyplot as plt
from matplotlib.image import imread
fig=plt.figure(figsize=(15,10.6),facecolor='#f4f4ef')
def txt(x,y,s,size=12,b=False,col='#16353e'):
 fig.text(x,y,s,fontsize=size,weight='bold' if b else 'normal',color=col)
txt(.027,.953,'ROOF A    /    Edge seating study',22,True)
txt(.027,.917,'B065–B068    •    Orange panels had the largest cuts. Teal panels move with them. Charcoal shows the steel frame.',13)
for j,title in enumerate(['Approved geometry','R01   /   Trimmed to clear steel','R02   /   Raised 75 mm']):
 x=.027+j*.319
 txt(x,.864,title,15,True)
 for i,y,h in [(0,.489,.351),(1,.254,.222),(2,.071,.168)]:
  ax=fig.add_axes([x,y,.307,h])
  ax.imshow(imread(f'r02_{j}_{i}.png'));ax.axis('off')
  if i==1:ax.set_ylim(695,210)
  if i==2:ax.set_ylim(695,285)
 txt(x,.035,['Steel crosses both orange faces','B065 lost 36.98%   /   B067 lost 34.94%','Full triangles   /   4.78 mm frame bound'][j],11,True)
fig.savefig('Roof-A-R02-comparison.png',dpi=145)
fig.savefig('.venv/proof.png',dpi=48)
