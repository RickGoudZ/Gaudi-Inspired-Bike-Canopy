from route import *
def tune():
 init()
 for k,g in [('C029','S-C005'),('C031','S-C003')]:
  x,y,z=R[k]
  cut=trans(extrude(coords(sweep(data[k]['outline'],data[k]['entry']).buffer(.6)),512.5),N[k][0]-500*z,x,y,z)
  fixed=[]
  for n,m in ac.rings[g]:
   if n.startswith(k):
    if n.endswith('Liner'):continue
    if n.endswith('Slip'):m=hull(np.vstack([vv(m),vv(m)-z*.45]))
    else:m=m-cut
   fixed.append((n,m))
  ac.rings[g]=fixed
 ac.boxes=np.array([bbparts(p) for p in ac.rings.values()])
def angle(k):
 v=np.array([-.49818152,.04536175,.86588537])@R['C017']
 return 500*v*np.sign(N[k].mean(0))
def order():
 out={};prev=read('access')
 for k in ks:
  choices=[]
  if k in ['C017','C019','C021','C023']:
   v=angle(k);f,h,o=test(k,v)
   choices=[(v,f,h,o)]
  else:
   for dz in [500,-500]:
    v=dz*R[k][2];a=stage(k,dz);f=prev[k][int(dz<0)][0];h=hardware(a);o=other(a,k)
    choices.append((v,f,h,o))
    if not f and not h and not o:break
  v,f,h,o=min(choices,key=lambda ch:(bool(ch[1] or ch[2]),len(ch[3])))
  if f or h:print('blocked',k,f,h,flush=True)
  out[k]=dict(vector=v.tolist(),before=o,steel=f,hardware=h,slide=entry[k].tolist())
 dump('sequence',out)
 print('precedence',[(k,v['before']) for k,v in out.items() if v['before']],flush=True)
if __name__=='__main__':
 tune();write('mounted',ac.rings);order()
 for g,parts in ac.rings.items():
  for n,m in parts:
   if (h:=clearance(m)):print('stroke',g,n,h)
