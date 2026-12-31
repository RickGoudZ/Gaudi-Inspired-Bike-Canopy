from base import *
rads=np.array([96.85 if i in (6,12,14) else 57.15 for i in range(len(lines))])
trees=[cKDTree(l) for l in lines]
def axis(i,c):
 l=lines[i];j=trees[i].query(c)[1]
 tang=unit(l[min(j+2,len(l)-1)]-l[max(j-2,0)])
 return l[j]+(c-l[j])@tang*tang,tang
def rib(l,r,step=30):
 ds=norm(np.diff(l,axis=0),axis=1)
 ix=np.unique(np.r_[np.arange(0,len(l),max(1,int(step/max(ds)))),len(l)-1])
 v=l[ix];t=unit(np.cross(v[-1]-v[0],[0,0,1.]))
 z=np.gradient(v,axis=0);z/=norm(z,axis=1)[:,None]
 w=np.cross(z,t)
 n=48;a=np.arange(n)*np.pi*2/n
 p=v[:,None]+(r/np.cos(np.pi/n))*(np.cos(a)[None,:,None]*t+np.sin(a)[None,:,None]*w[:,None])
 i=np.arange((len(v)-1)*n);j=i+1-(i%n==n-1)*n
 faces=np.vstack([np.c_[i,j,j+n],np.c_[i,j+n,i+n]])
 j=np.arange(1,n-1)
 f=np.c_[j*0,j+1,j]
 tr=np.vstack([faces,f,f[:,::-1]+(len(v)-1)*n])
 m=M(Mesh64(p.reshape(-1,3),tr.astype('uint64')))
 assert m.volume()>0,m.status()
 return m
beams=[rib(l,r+.35) for l,r in zip(lines,rads)]
plates=[M.cube([450,450,25]).translate([x-225,y-225,0]) for x in [-5000,5000] for y in [-10000,0,10000]]
steel=beams+plates
sb=np.array([bounds(m) for m in steel])
def hits(m,skip=[]):return [int(i) for i in candidates(bounds(m),sb) if i not in skip and inter(m,steel[i])]
pairs['C025','C026']=N['C025'][[0,1]]
pairs['C027','C028']=N['C027'][[2,1]]
closed={p:e for p,e in pairs.items() if panels[p[0]].min_gap(panels[p[1]],81)>80}
for k,l in [('C001','C029'),('C005','C029'),('C003','C031'),('C007','C031')]:
 closed[k,l]=N[l][[0,1 if N[k].mean(0)[0]>0 else 2]]
direct={p:e for p,e in pairs.items() if p not in closed}
if __name__=='__main__':
 print(len(direct),len(closed))
 print([(k,h) for k,m in travel.items() if (h:=hits(m))])
