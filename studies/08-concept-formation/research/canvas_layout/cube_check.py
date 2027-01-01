import numpy as np, sys, itertools
rng=np.random.default_rng(1)
C=np.array(list(itertools.product([0,1],repeat=3)),float)
def r2(X,Y):
    A=np.c_[X,np.ones(len(X))]; beta,*_=np.linalg.lstsq(A,Y,rcond=None); res=Y-A@beta
    return 1-(res**2).sum()/((Y-Y.mean(0))**2).sum()
for tag in sys.argv[1:]:
    d=np.load("output/stage_a/ink/"+tag+"/canvas_dump.npz")
    pos,st,truth,shown,sig=d["mark_pos"],d["mark_str"][...,0],d["truth"],d["shown"],d["sigma"]
    R,N,arr,arrN=[],[],[],[]
    for e in range(pos.shape[0]):
        drawn=np.array([f for f in range(48) if shown[e,f] or st[e,f]>1e-3])
        S=np.array([pos[e,[f for f in drawn if f//6==s]].mean(0) for s in range(8)])   # stone position = mean of its marks
        corner=C[sig[e]]                      # assumes sigma[e][stone] = corner index
        R.append(r2(corner,S)); N.append(np.mean([r2(corner[rng.permutation(8)],S) for _ in range(500)]))
        # arrows: offsets of moved facts, per potion, spread vs overall
        off=[(f%6,S[truth[e,f]]-S[f//6]) for f in range(48) if truth[e,f]!=f//6]
        p=np.array([a for a,_ in off]); v=np.array([b for _,b in off])
        def spread(lab): return np.mean([np.linalg.norm(v[lab==k]-v[lab==k].mean(0),axis=1).mean() for k in np.unique(lab)])
        arr.append(spread(p)/np.linalg.norm(v-v.mean(0),axis=1).mean()); arrN.append(np.mean([spread(rng.permutation(p))/np.linalg.norm(v-v.mean(0),axis=1).mean() for _ in range(200)]))
    print("%-22s affine R2 stone pos ~ cube corner %.3f (shuffled corners %.3f)   arrow spread per potion %.3f (shuffled %.3f)"%(tag,np.mean(R),np.mean(N),np.mean(arr),np.mean(arrN)))
