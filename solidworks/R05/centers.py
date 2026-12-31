from redistribute import *
update(json.load(open('change.json')))
seen=set();rows=[]
for k in N:
 for i,(p,b) in enumerate(zip(N[k],ref[ks.index(k)])):
  if norm(p-b)<.01 or tuple(p.round(2)) in seen:continue
  seen.add(tuple(p.round(2)))
  n=idx[ks.index(k),i]
  if n in [24,33]:rows.append([b.tolist(),p.tolist(),'wall junction',norm(p-b),'']);continue
  l=lines[int(np.repeat(np.arange(len(lines)),list(map(len,lines)))[tree.query(p)[1]])]
  edges=np.diff(l,axis=0)
  t=np.clip(((p-l[:-1])*edges).sum(1)/np.maximum((edges*edges).sum(1),1e-14),0,1)
  gap=norm(l[:-1]+t[:,None]*edges-p,axis=1).min()
  rows.append([b.tolist(),p.tolist(),'arch',norm(p-b),gap])
print(len(rows),sum(r[2]=='arch' for r in rows),max(float(r[4]) for r in rows if r[2]=='arch'))
with open('junctions.csv','w',newline='') as f:csv.writer(f).writerows([['R04 xyz','R05 xyz','reference','movement mm','axis deviation mm'],*rows])
