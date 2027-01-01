import numpy as np, sys
rng=np.random.default_rng(0)
for tag in sys.argv[1:]:
    d=np.load(tag+"/canvas_dump.npz")
    pos,st,mr,truth,shown=d["mark_pos"],d["mark_str"][...,0],d["mark_round"],d["truth"],d["shown"]
    res={k:[] for k in ["start s","outcome o","potion p","edge {s,o}","moved?"]}
    for e in range(pos.shape[0]):
        drawn=np.where(mr[e]>=0)[0] if (mr[e]>=0).sum()<48 else np.arange(48)
        drawn=np.array([f for f in drawn if shown[e,f] or st[e,f]>1e-3])
        P=pos[e,drawn]; s=drawn//6; p=drawn%6; o=truth[e,drawn]
        D=np.linalg.norm(P[:,None]-P[None],axis=-1); iu=np.triu_indices(len(drawn),1)
        labs={"start s":s,"outcome o":o,"potion p":p,"edge {s,o}":np.minimum(s,o)*8+np.maximum(s,o),"moved?":(s!=o).astype(int)}
        for k,l in labs.items():
            same=(l[:,None]==l[None])[iu]
            w=D[iu][same].mean()/D[iu].mean() if same.any() else np.nan
            nulls=[]
            for _ in range(200):
                lp=rng.permutation(l); sm=(lp[:,None]==lp[None])[iu]; nulls.append(D[iu][sm].mean()/D[iu].mean())
            res[k].append((w,np.mean(nulls)))
    print(tag, "n marks/ep", len(drawn))
    for k,v in res.items():
        v=np.array(v); print("  %-12s within/overall distance %.3f  (shuffled %.3f)"%(k,np.nanmean(v[:,0]),np.nanmean(v[:,1])))
