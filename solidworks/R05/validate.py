from redistribute import *
import audit
update(json.load(open('change.json')))
Q.update(json.load(open('candidate.json')))
audit.mesh()
rows=[]
for k in ks:rows.append([k,*audit.inspect(k)])
with open('audit.csv','w',newline='') as f:csv.writer(f).writerows([['panel','adjacent projected clearance at 1.5mm slab expansion','ID','frame projected clearance at 4mm slab expansion'],*rows])
print('done',len(rows))
