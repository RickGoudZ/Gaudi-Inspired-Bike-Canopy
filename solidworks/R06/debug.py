from seams import *
def show(k,l):
 e=direct[k,l]
 t=unit(e[1]-e[0]);p=e[0]+.4*(e[1]-e[0])
 z=unit(R[k][2]+R[l][2]);y=unit(np.cross(z,t));z=np.cross(t,y)
 if (pts[k].mean(0)-p)@y>0:t=-t;y=-y
 v=[contact(i,p,t,48) for i in [k,l]]
 print(k,l,'angles',np.round([R[k][2]@R[l][2],t@R[k][2],t@R[l][2]],6), 'faces',[(np.round((a-p)@np.array([y,z]).T,3).tolist(),round(b@y,3)) if u else '-' for u in v for a,b,n in [u or (np.zeros(3),z,z)]])
 if None in v:return
 def face(j,u):return v[j][0]+v[j][2]*u
 left=max((face(0,b)-p)@y for b in (-12.5,12.5))
 right=min((face(1,b)-p)@y for b in (-12.5,12.5))
 print('gap',right-left,'result',check(seam(k,l,e,.4)))
for pair in [('B009','B081'),('B081','W009'),('C002','C009'),('F015','C009'),('C009','C010'),('C025','C026'),('C027','C028'),('B082','B084'),('B014','B015')]:show(*pair)
print(N['C027'],N['C028'])
