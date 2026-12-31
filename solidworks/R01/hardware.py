from testbay import *
import math
objects=[]
def item(name,v,f,mat):
 objects.append([group,name,mat,np.array(v).tolist(),f])
def extr(name,poly,fn,mat):
 # Watertight extrusions including clearance bores
 poly=s.orient_polygons(poly)
 v=[];ids={};f=[]
 def ix(p):
  if p not in ids:ids[p]=len(ids);v.extend(fn(*p))
  return 2*ids[p]
 for tri in s.get_parts(s.constrained_delaunay_triangles(poly)):
  q=[ix(p) for p in list(s.orient_polygons(tri).exterior.coords)[:-1]]
  f.extend([q[::-1],[j+1 for j in q]])
 for ring in [poly.exterior,*poly.interiors]:
  q=[ix(p) for p in list(ring.coords)]
  f.extend([[i,j,j+1,i+1] for i,j in zip(q,q[1:])])
 item(name,v,f,mat)
def box(name,a,b,c,d,lo,hi,mat):
 extr(name,s.box(a,c,b,d),lambda x,y: [[x,y,h(x,y) if callable(h) else h] for h in [lo,hi]],mat)
def disc(r,n=32):
 a=np.arange(n)*np.pi*2/n
 return s.Polygon(r*np.stack([np.cos(a),np.sin(a)],1))
def screw(name,origin,X,Y,Z,a,b):
 def sub(l,p,g,h,mat):
  extr(name+l,p,lambda x,y:[origin+x*X+y*Y+t*Z for t in (g,h)],mat)
 sub(' shank',disc(4),a-10,b,'bolt')
 sub(' head',disc(7.5,6),b,b+5.3,'bolt')
 sub(' nut',disc(7.5,6)-disc(4),a-7,a,'bolt')
def collar(c,u):
 global group
 w=np.cross(u,y)
 for sign in [1,-1]:
  def at(t):return np.array([sign*np.cos(t),np.sin(t)])
  for ri,ro,mat in [(57.15,59.15,'pad'),(59.15,65.15,'metal')]:
   a=np.linspace(-np.pi/2+.016,np.pi/2-.016,65)
   # flat weld land on inside half facing panel shoes
   def p(t,r):
    v=at(t)*r
    if r==65.15:v[0]=min(v[0],64);v[1]=np.clip(v[1],-64,64)
    return v
   profile=s.Polygon([p(t,ro) for t in a]+[p(t,ri) for t in a[::-1]])
   extr('Split collar '+str(sign),profile,lambda b,d:[c+b*y+d*w+i*u for i in [-18,18]],mat)
  for side in [1,-1]:
   center=c+side*76*w
   extr('Ear',s.box(-18,-12,18,12)-disc(4.5),lambda a,b:[center+u*a+w*b+y*t*sign for t in [1.2,8]],'metal')
   if sign==1:screw('Clamp M8',center,u,-w,y,-8,8)
 # flat-neck welded pedestal, terminating at straight crossbar
 extr('Pedestal',s.box(-14,-7,14,7),lambda a,b:[c+a*u+b*w+t*y for t in [64,71]],'metal')
def shoe(k,xc,width,center):
 a,b=xc-width/2,xc+width/2
 depth=25/(R[k][2]@z)
 h=lambda dz:lambda x,y:top(k,x,y)+dz
 for tag,lo,hi,mat,start,end in [
 ('sole',-depth-5.5,-depth-1.5,'metal',314,338),
 ('cap',1.5,5.5,'cap',314,338),
 ('stop',-depth-1.5,1.5,'metal',314,319),
 ('bumper',-depth-1.5,1.5,'pad',319,320),
 ('bed',-depth-1.5,-depth,'pad',320,338),
 ('slip',.5,1.5,'pad',320,338)]:
  box(k+' '+tag,a,b,start,end,h(lo),h(hi),mat)
 box(k+' riser',a+1,b-1,314,322,center[2]+10,h(-depth-5.5),'metal')
def saddle(c,u,shoes):
 collar(c,u)
 # bridge under the closed shoe backs
 box('Rail',min(i[1]-i[2]/2 for i in shoes),max(i[1]+i[2]/2 for i in shoes),c[1]+71,322,c[2]-10,c[2]+10,'metal')
 for k,x0,width in shoes:shoe(k,x0,width,c)
def seam(k,l,station,length,bolts,radius):
 def mid(d):
  ln=s.LineString([(-50,d),(2000,d)])
  return np.mean([s.Polygon(panel(j)[:,:2]).intersection(ln).bounds[idx] for j,idx in [(k,2),(l,0)]])
 def path(d):
  x=mid(d);return np.array([x,d,.5*(top(k,x,d)+top(l,x,d))])
 c=path(station);Y=unit(path(station+5)-c);X=unit(np.cross(Y,unit((R[k][2]+R[l][2])@D.T)));Z=np.cross(X,Y)
 def q(x,y,t):return c+x*X+y*Y+t*Z
 plate=s.box(-39+radius,-length/2+radius,39-radius,length/2-radius).buffer(radius,quad_segs=5)
 for j in bolts:plate-=s.Point(0,j).buffer(4.5,quad_segs=8)
 for up in [True,False]:
  a,b=(7,12) if up else (-37,-32)
  extr('Seam bridge',plate,lambda x,y:[q(x,y,t) for t in (a,b)],'cap' if up else 'metal')
  for key,side in [(k,-1),(l,1)]:
   n=R[key][2]@D.T
   def pad(x,y):
    t=((local(P[key][0])-q(x,y,0))@n-(0 if up else 25))/(Z@n)
    assert (t<a if up else t>b),(key,t)
    return [q(x,y,h) for h in ((t,a) if up else (b,t))]
   extr(key+' tapered liner',s.box(min(18*side,35*side),-length/2+6,max(18*side,35*side),length/2-6),pad,'pad')
 for j in bolts:screw('Seam M8',q(0,j,0),X,Y,Z,-37,12)
if __name__=='__main__':
 load();T=local(geo.T)
 for i,(pos,shoes) in enumerate([(180,[('B065',180,42)]),(930,[('B065',848,44),('B066',933,20),('B067',1012,44)]),(1650,[('B067',1594,40),('B068',1705,48)])]):
  group='H'+str(i+1)
  c,u,e=fit(T[::3].reshape(-1,3),pos);print(group,world(c),e)
  saddle(c,u,shoes)
 for i,(k,l) in enumerate(zip(keys,keys[1:])):
  group='A'+str(i+1)
  for station in [670,1000]:seam(k,l,station,48,[0],15)
  group='B'+str(i+1)
  seam(k,l,835,238,[-85,85],9)
 print(len(objects))
 json.dump(objects,open('links.json','w'))
