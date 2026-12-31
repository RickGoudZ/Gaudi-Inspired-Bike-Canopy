from geo import *
import geo
from matplotlib import pyplot as plt
from matplotlib.patches import Polygon
Q=json.load(open('profiles.json'))
O=P['F045'][1];D=basis(P['F045'][[1,2,0]])
n=R['F046'][2]@D.T
def z(y):return ((P['F046'][0]-O)@R['F046'][2]-n[1]*y)/n[2]
cfg=json.load(open("parameters.json"))
def parts(t=cfg["thickness"],lap=cfg["overlap"],offset=cfg["offset"]):
 out={}
 for opt in 'ABC':
  boxes={}
  for i,x in enumerate([580,1330,2080]):
   x+=offset
   h={'A':-49,'B':-47,'C':-46}[opt]-(t-25)
   width={'A':30,'B':24,'C':20}[opt]
   def block(name,a,b,u,v,base):
    boxes[opt+str(i+1)+name]=[[xx,y,w] for xx in (x-width,x+width) for y,w in [(a,base),(b,base),(b,v),(a,u)]]
   block('bridge',-62,36,h,h,h-4)
   block('upper',-62,-40,z(-62)-t/n[2]-.01,z(-40)-t/n[2]-.01,h)
   block('lower',12,36,-t,-t,h)
  if opt!='A':
   a,b=(210,2400) if opt=='B' else (150,2470)
   taper=0 if opt=='B' else 150
   l=lap if opt=='B' else lap-8
   boxes[opt+'-tongue']=[[x,y,z(y)-d] for d in (2,0) for x,y in [(a,-24.379),(b,-24.379),(b-taper,l),(a+taper,l)]]
  out[opt]=boxes
 return out
M=parts()
if cfg["thickness"]==25:assert parts(26)['A']['A1lower'][2][2]==-26 and parts(26)['B']['B1bridge']!=M['B']['B1bridge'] and parts()==M
json.dump(dict(O=O.tolist(),D=D.tolist(),M=M),open('detail.json','w'))
load()
T=(geo.T-O)@D.T
def bounds(v):
 return v.min(0),v.max(0)
lo,hi=T.min(1),T.max(1)
for opt,blocks in M.items():
 for name,v in blocks.items():
  a,b=bounds(np.array(v));assert not np.any(((hi>=a-2)&(lo<=b+2)).all(1)),name
print('frame boxes clear')
fig,axes=plt.subplots(4,2,figsize=(12,13),width_ratios=[1,1.35],layout='constrained')
fig.suptitle('ROOF A    /    F046 → F045      •      R01    /    provisional dimensions in mm',fontsize=16)
colors=['#D59853','#398783','#223D50','#aa4337']
for row,opt in enumerate(['Original','A','B','C']):
 ax,sec=axes[row]
 for k,col in zip(['F046','F045'],colors):
  v=P[k] if not row else np.array(Q[k])@R[k][:2]+P[k][0]
  a=(v-O)@D.T
  ax.fill(*a[:,:2].T,color=col)
  ax.text(*([1750,-900] if k=='F046' else [1300,440]),k,ha='center',color='white',weight='bold')
 for name,v in M.get(opt,{}).items():
  v=np.array(v)
  if 'tongue' in name:
   ax.fill(*v[:4,:2].T,color=colors[3])
   sec.fill(*v[[0,3,7,4],1:].T,color=colors[3])
  elif '2' in name[1:2]:sec.fill(*v[:4,1:].T,color=colors[2])
  if 'bridge' in name:ax.plot(v[:,0].mean(),-12,'s',color=colors[2],ms=4)
 for a,b,col in [(-110,-24.38,colors[0]),(0,95,colors[1])]:
  y=np.array([a,b]);top=z(y) if a else y*0
  sec.fill_between(y,top,top-(25/n[2] if a else 25),color=col)
 sec.annotate('',xy=(-15,z(-15)+6),xytext=(-90,z(-90)+6),arrowprops=dict(arrowstyle='->',lw=2,color='#1572bf'))
 ax.annotate('',xy=(1460,180),xytext=(900,-440),arrowprops=dict(arrowstyle='->',lw=2,color='#1572bf'))
 ax.axvline(1330,ls=':',color='k',lw=.8)
 ax.set(xlim=(-150,3150),ylim=(1150,-2500),aspect='equal');ax.axis('off')
 ax.set_title(['Approved','A   /   open seam','B   /   32 lap','C   /   24 lap • tapered ends'][row],loc='left')
 sec.set(xlim=(-110,95),ylim=(-65,32),aspect='equal',title=['Section at 1330   /   local normal up','24.4 open   /   underside saddle','2 skin   /   14.6 tip rise','2 skin   /   12.0 tip rise'][row])
 sec.grid(alpha=.15)
fig.savefig('options.png',dpi=155)
from PIL import Image
im=Image.open('options.png');im.thumbnail((450,490));im.save('.venv/view.png')

