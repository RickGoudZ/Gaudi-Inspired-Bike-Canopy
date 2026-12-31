from audit import *
radii=np.array([96.85 if i in (6,12,14) else 57.15 for i in range(len(lines))])
sid=np.repeat(np.arange(len(lines)),list(map(len,lines)))
def seat(k,q,d):
 pts=[];offset=[]
 for a,b in zip(q,np.roll(q,1,axis=0)):
  if norm(a-b)<24:continue
  t=unit(b-a)
  for m in np.linspace(12,norm(a-b)-12,int(norm(a-b)/6)+2):
   pts.append(a+t*m)
   offset.append(t)
 if not pts:return None
 w=world(k,pts)
 dist,ix=tree.query(w)
 v=cloud[ix]-w
 reach=dist-radii[sid[ix]]
 rise=abs(v@R[k][2])
 inward=np.array(offset)[:,::-1]*[1,-1]
 inward3=inward@R[k][:2]
 direction=unit(np.array(d)@R[k][:2])
 radial=v/dist[:,None]
 valid=(radial@direction<-.55)&((inward3@direction)>.6)&((inward3*radial).sum(1)<-.45)&(reach<=34)&(reach>=5)&(rise<=12.5)
 score=rise+abs(reach-16)*.15+1e4*(~valid)
 good=np.where(valid)[0]
 if len(good):
  for j,st in enumerate(trees):
   ids=good[sid[ix[good]]!=j]
   if len(ids):
    gap=st.query(cloud[ix[ids]])[0]-radii[j]-radii[sid[ix[ids]]]
    valid[ids[gap<16]]=False
 return [(score[i],int(sid[ix[i]])+1,valid[i].item(),round(reach[i],2),round(rise[i],2),w[i].round(2).tolist(),cloud[ix[i]].round(2).tolist()) for i in np.where(valid)[0]]
trees=[cKDTree(l) for l in lines]
if __name__=='__main__':
 from redistribute import update
 update(json.load(open("change.json")))
 Q.update(json.load(open("candidate.json")))
 picks={};used=[];choices={k:seat(k,q,d) for k,(q,d) in Q.items()}
 for k in sorted(Q,key=lambda j:len(choices[j])):
  for opt in sorted(choices[k]):
   if used and norm(np.array(used)-opt[-1],axis=1).min()<42:continue
   picks[k]=opt[1:];used.append(opt[-1]);break
 from register import seat as fallback

 rows=[];data={}
 for k,(q,d) in Q.items():
  g=s.Polygon(q);p=world(k,q)
  area=s.Polygon((np.array(old[k])-np.array(old[k])[0])@basis(np.array(old[k]))[:2].T).area
  r=picks[k] if k in picks else fallback(k,q,d)
  if k not in picks:r[1]=False
  rows.append([k,len(q),round(g.area/1e6,5),round(100*(1-g.area/area),2),*r,(np.array(d)@R[k][:2]).round(3).tolist()])
  data[k]=dict(origin=N[k][0].tolist(),axes=R[k].tolist(),outline=q,entry=d,beam=r[0],seat=r[4],axis_point=r[5],direct=r[1])
 with open('schedule.csv','w',newline='') as f:csv.writer(f).writerows([['ID','sides','m2','area loss vs approved %','arch number','direct candidate','radial gap mm','normal miss mm','edge XYZ','axis XYZ','retraction XYZ mm'],*rows])
 json.dump(data,open('R05.json','w'))
 print('direct',sum(i[5] for i in rows),'exceptions',[i[0] for i in rows if not i[5]])
 print(sorted((i[3],i[0]) for i in rows)[-12:])
 print([i[:8] for i in rows if i[0] in ['B065','B067','F045']])



