from redistribute import *
initial=np.array([poly(k).area for k in ks])
update(json.load(open('change.json')))
final=np.array([poly(k).area for k in ks])
qq=json.load(open('candidate.json'))
end=np.array([s.Polygon(qq[k][0]).area for k in ks])
flag=start/original<.7
changed=np.isin(np.arange(len(ks)),use)
def stats(a):
 print(sum(a),'original, R04, R05, added, trim04, trim05', [round(np.sum(r[a])/1e6,5) for r in (original,start,end,end-start,initial-start,final-end)],'max',round(100*(1-min(end[a]/original[a])),2))
for a in [flag,changed&~flag,changed,~changed,changed|~changed]:stats(a)
with open('comparison.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['Panel','Group','Approved m2','R04 fitted m2','R05 fitted m2','R04 loss %','R05 loss %','Area change m2','R04 trim m2','R05 trim m2'])
 for i in np.argsort(start/original):
  w.writerow([ks[i],'Flagged' if flag[i] else 'Neighbor' if changed[i] else 'Fixed',*[round(r[i]/1e6,6) for r in [original,start,end]],round(100*(1-start[i]/original[i]),2),round(100*(1-end[i]/original[i]),2),*[round(r[i]/1e6,6) for r in [end-start,initial-start,final-end]]])
print('max movement',norm(ref-np.array(list(N.values())),axis=2).max())
print('minima',[(j,min(float(i[j]) for i in list(csv.reader(open('audit.csv')))[1:])) for j in (1,3)])
