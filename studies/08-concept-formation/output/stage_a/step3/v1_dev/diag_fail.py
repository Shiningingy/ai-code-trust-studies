"""Where does the v1.0 binder fail on the dev set? Shown-fact accuracy and consistency by number of move events,
and whether the seen potions' beliefs stay split between two moves (the 2 symmetries left after the pin).
Run from the study folder: python output/stage_a/step3/v1_dev/diag_fail.py [k=v ...]
"""
import sys

import numpy as np

sys.path.insert(0, ".")
import data as D
import model_bind as MB
import oracle as orc

cfg = {"replay": 10}
for kv in sys.argv[1:]:
    k, v = kv.split("=")
    cfg[k] = type(MB.DEFAULT[k])(eval(v))
g = np.random.default_rng(7)
eps = [D.make_episode(g) for _ in range(300)]
Bd = MB.Binder(cfg, 0)
rows = []
for i, e in enumerate(eps):
    evs, ch = Bd.run_episode(e, i)
    nmove = sum(o != s for s, p, o in evs)
    ok = []
    for s, p, o in evs:
        a, _ = Bd.answer(s, p)
        ok.append(a == o)
    pmax = [Bd.Bb[:, p].max() for p in Bd.seen_p]
    amax = [Bd.Ab[:, t].max() for t in Bd.seen_s]
    rows.append((nmove, len(evs), np.mean(ok) if ok else np.nan, Bd.consistent(evs),
                 np.mean(pmax) if pmax else np.nan, np.mean(amax) if amax else np.nan, ch[-1] if ch else 0))
R = np.array(rows, float)
print("bins of move events: n_eps, shown acc, consistent, mean max potion belief, mean max stone belief, last change")
for lo, hi in ((0, 0), (1, 3), (4, 6), (7, 9), (10, 14), (15, 20)):
    m = (R[:, 0] >= lo) & (R[:, 0] <= hi)
    if m.any():
        print("%2d-%2d  %3d  %.3f  %.3f  %.3f  %.3f  %.3f" % (lo, hi, m.sum(), np.nanmean(R[m, 2]), R[m, 3].mean(),
                                                         np.nanmean(R[m, 4]), np.nanmean(R[m, 5]), R[m, 6].mean()))
