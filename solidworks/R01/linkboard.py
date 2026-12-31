import matplotlib.pyplot as plt
from matplotlib.image import imread
fig=plt.figure(figsize=(14,11.3),facecolor='#f4f4ef')
def txt(x,y,s,size=12,b=False,col='#16353e'):
 fig.text(x,y,s,fontsize=size,weight='bold' if b else 'normal',color=col)
def show(i,x,y,w):
 ax=fig.add_axes([x,y,w,w*14/11.3*820/1200]);ax.imshow(imread(f'link{i}.png'));ax.axis('off')
txt(.029,.947,'Roof A    /    Inside the edge tube',23,True)
txt(.029,.909,'R03     •     B065 – B068     /     Orange caps grip the faces. All bolts pass outside the panels.',13)
for j,(i,title,sub) in enumerate([(10,'A    /    Short clamps','Two independent 78 × 48 mm clamps per seam'),(20,'B    /    Long bridges','One 78 × 238 mm plate pair per seam, with two bolts')]):
 x=.029+.48*j
 txt(x,.852,title,16,True)
 txt(x,.82,sub,11)
 show(i,x,.422,.462)
txt(.029,.371,'Shared corner    /    Three panel shoes on one split collar',16,True)
for j,(i,title) in enumerate([(31,'1    Align the straight edges'),(11,'2    Slide into the lined shoes'),(13,'3    Check the underside seats')]):
 x=.029+j*.32
 show(i,x,.088,.302);txt(x,.064,title,11,True)
txt(.029,.021,'Install seam clamps last. Panel thickness 25 mm is provisional. No holes or closed cutouts in the four blanks.',10)
fig.savefig('Roof-A-R03-links.png',dpi=145)
fig.savefig('.venv/proof3.png',dpi=48)
