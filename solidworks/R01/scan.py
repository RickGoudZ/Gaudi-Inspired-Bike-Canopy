from geo import *
import pickle
load()
for k in P:
 for margin in [0,cfg["fit"]]:
  m=slab(k,margin)
  pickle.dump(m,open('.venv/'+k+str(margin),'wb'))
 print(k,flush=True)
