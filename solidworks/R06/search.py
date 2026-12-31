from route import *
def dirs(k):
 # rank straight approaches by worst sampled tube clearance
 u=np.arange(1024);a=(u+.5)*np.pi*(3-np.sqrt(5));h=(u+.5)/512-1
 d=np.stack([np.sqrt(1-h*h)*np.cos(a),np.sqrt(1-h*h)*np.sin(a),h],1)
 d=d[abs(h)>.14]
 poly=polys[k]
 score=np.full(len(d),1000.)
 for j in [5,4,12,7]:
  v=local(k,lines[j][::10]-entry[k])
  v=v[(abs(v[:,2])<620)&(s.distance(s.points(v[:,:2]),poly)<620)]
  for t in (40,120,240,350,500):
   p=v[None]-t*d[:,None,:]
   ix,iy=np.where(abs(p[:,:,2])<rads[j]+20)
   q=p[ix,iy];ds=np.hypot(s.distance(s.points(q[:,:2]),poly),np.maximum(0,abs(q[:,2])-12.5))-rads[j]
   np.minimum.at(score,ix,ds)
 return d,score
if __name__=='__main__':
 init();k='C017'
 d,score=dirs(k)
 for i in np.argsort(-score)[:8]:
  print(d[i].round(2),round(score[i],2),test(k,d[i]@R[k]*500),flush=True)
