from geo import *
import pickle
def get(k,d):return pickle.load(open('.venv/'+k+str(d),'rb'))
def xyz(k,v):return np.asarray(v)@R[k]+P[k][0]
def coords(p):return np.array(s.orient_polygons(p).exterior.coords)[:-1]
def write(name,rows):
 with open(name+'.csv','w',newline='') as f:csv.writer(f).writerows(rows)
def correct(p,m,fit=cfg["fit"]):
 if p.distance(m)>=fit or m.is_empty:return p
 g=max(s.get_parts(p.difference(m.buffer(fit+1))),key=lambda g:g.area)
 if g.area<.6*p.area:return p
 for tol in [.9,.45,.2,.05]:
  a=g.simplify(tol)
  if a.distance(m)>=fit and not a.interiors and len(coords(a))<70:return a
 return p
A={}
log=[['ID','ref','mm XYZ inside original slab','projected frame wall mm2','depth from closest panel edge mm at witness','area removed %','expanded slab XY clearance mm','status']]
for k in P:
 p=poly(k);m=get(k,0);b=get(k,cfg["fit"]);a=A[k]=correct(p,b)
 hit=p.intersection(m)
 if hit.area or a!=p:
  for h in s.get_parts(hit) if hit.area else [hit]:
   if hit.area and h.area<.01:continue
   j=h.representative_point() if hit.area else p.centroid
   log.append([k,'SW23',xyz(k,[j.x,j.y,0]).round(2).tolist(),round(h.area,2),round(j.distance(p.boundary),3) if hit.area else '',round(100*(1-a.area/p.area),2),round(a.distance(b),3),'review' if a.distance(b)<cfg["fit"] else 'clear'])
write('frame',log)
print(len(log),len(set(i[0] for i in log[1:])),[k for k in P if A[k].distance(get(k,cfg["fit"]))<4],max(len(coords(a)) for a in A.values()))
print(coords(A['F036']),coords(A['F045']))
json.dump({k:coords(a).tolist() for k,a in A.items()},open('first.json','w'))

