from common import *
def contact(k,i):
 l=lines[i];out=[]
 for a,b in zip(pts[k],np.roll(pts[k],-1,axis=0)):
  if norm(a-b)<16:continue
  x=unit(b-a);y=np.cross(R[k][2],x)
  w=a+np.linspace(8,norm(b-a)-8,int(norm(b-a)/3)+1)[:,None]*x
  ds,j=trees[i].query(w)
  v=(w-l[j])/ds[:,None]
  ind=(ds-rads[i]<34)&(ds-rads[i]>4)&(v@y>.48)&(abs(v@R[k][2])*ds<22)
  for a1,b1,r,h in zip(w[ind],l[j[ind]],ds[ind],v[ind]):
   out.append((a1,b1,r-rads[i],abs(h@R[k][2])*r,y@entry[k]))
 return out
def options(k,j,e,known):
 i=min(range(17),key=lambda i:sum(trees[i].query(e)[0]))
 aa,ab=contact(k,i),contact(j,i)
 if not aa or not ab:return [],i
 axis1=np.array([v[1] for v in aa]);axis2=np.array([v[1] for v in ab])
 dist,ix=cKDTree(axis2).query(axis1)
 mid=(axis1+axis2[ix])/2
 away=cKDTree(np.array(known)).query(mid)[0]
 res=[]
 for n in np.where((dist<=18)&(away>43))[0]:
  p,q=aa[n],ab[ix[n]]
  c,t=axis(i,mid[n])
  score=dist[n]+p[3]+q[3]+(p[2]+q[2])*.3+norm(c-e.mean(0))*.03
  if min(p[4],q[4])<13:score+=80
  res.append((score,(i,c,t,{k:p[0],j:q[0]}),min(p[4],q[4])))
 return sorted(res,key=lambda a:a[0]),i
if __name__=='__main__':
 centers=[primary(g)[1] for g in groups]
 for (k,l),e in closed.items():
  if min(e.mean(0)[:2])<0:continue
  opts,i=options(k,l,e,centers)
  print(k,l,i+1,len(opts),round(opts[0][2],1) if opts else '-')
