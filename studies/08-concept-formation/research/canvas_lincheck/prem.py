import sys, numpy as np
sys.path.insert(0, r"G:\PhD-Prototype-s08\studies\08-concept-formation")
import oracle as orc, derive
from lincheck_fn import rowspace_implied
rng = np.random.default_rng(1); st = {}
for _ in range(1500):
    sigma, pmap = orc.true_world(rng); n = int(rng.integers(1, 21))
    exps = rng.permutation(48)[:n]
    shown = [(int(e)//6, int(e)%6, orc.outcome(sigma, pmap, int(e)//6, int(e)%6)) for e in exps]
    known = derive.closure(shown)
    for (s, p), (o, rule, prem, rnd) in known.items():
        if rule in ("UNDO", "SQUARE", "PAIR"):
            pm = [(a, b, known[(a, b)][0]) for (a, b) in prem if known[(a, b)][0] != a]
            d = st.setdefault(rule, [0, 0]); d[0] += 1; d[1] += rowspace_implied(pm, s, p, o)
for k, v in st.items(): print(k, v[0], "implied by own premises' moves", round(v[1]/v[0], 3))
