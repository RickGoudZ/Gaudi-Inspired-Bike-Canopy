from seats import *
data=json.load(open('R05.json'))
rows=list(csv.reader(open('schedule.csv')))
for k,a in data.items():a['station']='S-'+k
for k,a in data.items():
 if a['direct']:continue
 j=next(j for j,b in data.items() if b['direct'] and b['beam']==a['beam'] and norm(np.array(b['axis_point'])-a['axis_point'])<15)
 a['station']=data[j]['station']
 print(k,j)
for r in rows[1:]:
 a=data[r[0]];r.append(a['station'])
rows[0][5]='independent candidate';rows[0].append('collar group')
with open('stations.csv','w',newline='') as f:csv.writer(f).writerows(rows)
json.dump(data,open('R05.json','w'))
print('stats',sum(float(r[2]) for r in rows[1:]),np.percentile([float(r[7]) for r in rows[1:]],[50,90,100]),sum(float(r[7])<3 for r in rows[1:]))
