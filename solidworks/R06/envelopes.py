from route import *
seq=read('order')
for k in ks:
 v=np.array(seq[k]['vector'])
 seq[k]['envelopes']=[mm(travel[k])]+([mm(p) for p in paths(k,v)] if norm(np.cross(v,R[k][2]))>1 else [mm(stage(k,np.sign(v@R[k][2])*500))])
dump('envelopes',seq)
