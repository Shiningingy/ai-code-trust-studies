import json,numpy as np,sys
R=json.load(open('ablation.json'))
names=['REF stay','REF rules','Prand','Pgraph','Pscr','Pcube','Prand_post','Pgraph_post','Pscr_post','Pcube_post','P0_10k','P0_50k']
def tags(nm):
    if nm.startswith('REF'): return [nm]
    if nm=='P0_10k': return ['P0_s%d_post_b010000'%s for s in range(3)]
    if nm=='P0_50k': return ['P0_s%d_post'%s for s in range(3)]
    if nm.endswith('_post'): return [nm[:-5]+'_s%d_post'%s for s in range(3)]
    return [nm+'_s%d'%s for s in range(3)]
def get(nm,g,k,sub=None):
    vs=[]
    for t in tags(nm):
        v=R[t].get(g)
        if not v: continue
        if sub: v=v[sub]
        if v.get(k) is not None: vs.append(v[k])
    return np.mean(vs) if vs else None
def show(groups,k,sub=None):
    print('== %s%s'%(k,' ['+sub+']' if sub else ''))
    print('%-12s'%''+''.join('%-9s'%g.replace('SUB ','').replace('DEL ','')[:8] for g in groups))
    for nm in names:
        print('%-12s'%nm+''.join(('%-9.3f'%get(nm,g,k,sub)) if get(nm,g,k,sub) is not None else '-        ' for g in groups))
sub=['SUB all rules','SUB stay answers','SUB move answers']+['SUB '+r for r in ['STAYS','UNDO','PSTAY','SQUARE','SIDE','PAIR']]
print('SUB n:',{g:R['REF stay'][g]['n'] if R['REF stay'][g] else 0 for g in sub})
for k in ['dependence','change_abl','change_ctl','acc_full']: show(sub,k)
dl=['DEL all rules','DEL s and p still shown','DEL s or p gone']+['DEL '+r for r in ['STAYS','UNDO','SQUARE','SIDE','PAIR']]
print('DEL n:',{g:R['REF stay'][g]['n'] if R['REF stay'][g] else 0 for g in dl})
for k in ['dependence','change_abl','change_ctl']: show(dl,k)
for s in ['right','wrong']: show(['SUB all rules','DEL all rules','DEL s and p still shown'],'dependence',s)
show(['SUB all rules','DEL all rules'],'n','right')
show(['SUB all rules','DEL all rules'],'wrong_is_stay')
show(['SUB all rules','DEL all rules'],'wrong_becomes_right_abl')
print('ideal SUB',R['REF stay']['SUB all rules']['ideal'],'DEL',R['REF stay']['DEL all rules']['ideal'], 'DEL s&p shown', R['REF stay']['DEL s and p still shown']['ideal'])
print('k/depth: SUB main',R['REF stay']['SUB all rules']['k_mean'],R['REF stay']['SUB all rules']['depth_mean'],' DEL main',R['REF stay']['DEL all rules']['k_mean'],R['REF stay']['DEL all rules']['depth_mean'])
