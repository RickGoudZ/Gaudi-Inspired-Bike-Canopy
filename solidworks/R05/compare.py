from redistribute import *
Z=json.load(open('candidate.json'))
t0=json.load(open('change.json'))
for h,u in [(150,95),(160,95),(164,90),(147,90),(150,100),(155,88)]:
 t=np.array(t0)
 for j in [24,25,18]:t[ids.index(j)]=h/100
 for j in [31,33]:t[ids.index(j)]=u/100
 update(t);loss=[];saved=0
 for k in ['B053','B070','B071','B069','B015','B009','B081','B082','W001','W002','W009']:
  i=ks.index(k);q,d=Z[k];a=tidy(build(k,d)).area
  loss.append(round(float(100*(1-a/original[i])),1))
  saved+=gross(ref)[i]-start[i]-poly(k).area+a
 print(h,u,loss,round(saved/1000))
