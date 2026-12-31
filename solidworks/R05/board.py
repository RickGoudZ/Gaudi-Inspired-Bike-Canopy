import matplotlib.pyplot as plt
from matplotlib.image import imread
fig=plt.figure(figsize=(14,11),facecolor='#f6f5f0')
def txt(x,y,t,size=12,b=False,col='#16353e'):
 fig.text(x,y,t,fontsize=size,weight='bold' if b else 'normal',color=col)
def show(i,x,y,w,h,limits=None):
 a=fig.add_axes([x,y,w,h]);a.imshow(imread(f'bay{i:02}.png'));a.axis('off')
 if limits:a.set_ylim(*limits)
txt(.04,.948,'Roof A    /    Moving the seams',22,True)
txt(.04,.904,'The same 16 border panels and 12 wall panels are highlighted in both versions. Gray shows the rest of the roof.',12)
for j,(i,title,sub) in enumerate([(0,'R04    /    Before','Worst loss among the 28     41.05%'),(10,'R05    /    Revised','Worst loss among the 28     28.59%')]):
 x=.04+j*.474;txt(x,.85,title,15,True,'#a94019' if not j else '#116c61')
 show(i,x,.562,.442,.27,(1050,130))
 show(i+1,x,.233,.442,.315)
 txt(x,.19,sub,12,True)
txt(.04,.123,'Northeast corner    /    Matched Blender views',13,True)
txt(.04,.079,'All 180 panels are below 30% loss against their approved areas. The largest remaining difference is 29.43% on four field panels.',11)
txt(.04,.041,'The revised layout adds 1.30 m² of fitted panel area. Clearance checks use 25 mm trial stock and a 24 mm slide.',11)
fig.savefig('Roof-A-R05-review.png',dpi=150)
fig.savefig('preview.png',dpi=46)
