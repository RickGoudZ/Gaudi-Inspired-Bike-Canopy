from register import *
for k in ['C003','C005','C007','C011','C013']:
 j='C001' if int(k[1:])<8 else 'C009'
 flip=np.sign(N[k].mean(0)*N[j].mean(0))
 q,d=Q[j]
 a=local(k,world(j,q)*flip)[:,:2]
 a=coords(s.Polygon(a))
 b=(np.array(d)@R[j][:2]*flip)@R[k][:2].T
 print(k,seat(k,a,b)[:4],s.Polygon(a).difference(poly(k)).area)
 Q[k]=[a.tolist(),b.tolist()]
json.dump(Q,open('fit.json','w'))
