 good=np.where(valid)[0]
 if len(good):
  for j,st in enumerate(trees):
   ids=good[sid[ix[good]]!=j]
   if len(ids):
    gap=st.query(cloud[ix[ids]])[0]-radii[j]-radii[sid[ix[ids]]]
    valid[ids[gap<16]]=False
 return [(score[i],int(sid[ix[i]])+1,valid[i].item(),round(reach[i],2),round(rise[i],2),w[i].round(2).tolist(),cloud[ix[i]].round(2).tolist()) for i in np.where(valid)[0]]
trees=[cKDTree(l) for l in lines]
if __name__=='__main__':
 picks={};used=[];choices={k:seat(k,q,d) for k,(q,d) in Q.items()}
 for k in sorted(Q,key=lambda j:len(choices[j])):
  for opt in sorted(choices[k]):
   if used and norm(np.array(used)-opt[-1],axis=1).min()<42:continue
   picks[k]=opt[1:];used.append(opt[-1]);break
 from register import seat as fallback
