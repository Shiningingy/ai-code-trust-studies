"""v0.3 blocking check (AUTONOMOUS_LOG entry 13), development episodes only (rng 99), seed-0 wiring, no
development phase. After each episode (learning on), for every shown fact (A, B) -> C, the Wk weight onto
C's outcome cells is split by the kind of KC it comes from:
  conj   KCs with a claw on stone A's channel AND potion B's channel
  stone  KCs with a claw on A but not on B
  potion KCs with a claw on B but not on A
  other  all other KCs
Reported: mean weight per KC of each kind (onto C's outcome cells), and each kind's share of the total.
Blocking predicts that the delta rule moves weight from 'stone' / 'potion' KCs to 'conj' KCs (relative to
the trace Hebb). Run from the study folder: python output/stage_a/step3/v03_dev/blocking.py [cuda:1]"""
import sys

import numpy as np
import torch

sys.path.insert(0, ".")
import data as D
import model_reservoir as MR
from oracle import outcome

dev = sys.argv[1] if len(sys.argv) > 1 else "cuda:1"
KC = dict(kc=True, fast_hebb=False)
V03 = dict(kc_rule="delta", kc_err="pos", eta_d=1.0, beta_kc=0.6)
cal_eps = (lambda g: [D.make_episode(g) for _ in range(32)])(np.random.default_rng(5))   # fixed 2026-12-28: one rng, 32 different episodes
eps = (lambda g: [D.make_episode(g) for _ in range(64)])(np.random.default_rng(99))   # fixed: one rng (was 64 copies of one episode)


def final_Wk(R, ch):
    U, CH, L, T = R._inputs(ch)
    st = R.init_state((len(ch),))
    Wk = R.new_Wk(len(ch))
    W = R.W()
    for t in range(T):
        st = R.step(st, U[t], W, None, learn=True, ch=CH[t], Wk=Wk)
    return Wk.cpu().numpy()


print("%-22s %9s %9s %9s %9s | %7s %7s %7s %7s" % ("config", "conj/KC", "stone/KC", "potion/KC", "other/KC",
                                                 "conj%", "stone%", "potion%", "other%"))
for name, over in [("hebb (v0.2)", {}), ("hebb bkc0.6", dict(beta_kc=0.6)), ("delta v0.3", V03),
                   ("hebb shared", dict(shared_id=True)), ("delta v0.3 shared", dict(V03, shared_id=True))]:
    R = MR.Reservoir(dict(MR.DEFAULT, **KC, **over), dev, 0)
    R.calibrate(cal_eps)
    claws = R.Wkc.cpu().numpy() > 0                                     # (n_kc, P)
    per, tot = {k: [] for k in ("conj", "stone", "potion", "other")}, {k: 0.0 for k in ("conj", "stone", "potion", "other")}
    for a in range(0, len(eps), 16):
        ch = eps[a:a + 16]
        Wk = final_Wk(R, ch)
        for j, e in enumerate(ch):
            for s, p in {(s, p) for k, s, p in e["events"] if k == D.EV_EXP}:
                A, B = int(e["st"][s]), int(e["pt"][p])
                C = int(e["st"][outcome(e["sigma"], e["pmap"], s, p)])
                ca, cb = claws[:, R.role_off[0] + A], claws[:, R.role_off[1] + B]
                kind = {"conj": ca & cb, "stone": ca & ~cb, "potion": cb & ~ca, "other": ~ca & ~cb}
                w = Wk[j][R.in_cells[2][C]].mean(0)                     # (n_kc,) mean weight onto C's outcome cells
                for k, m in kind.items():
                    if m.any():
                        per[k].append(w[m].mean())
                    tot[k] += w[m].sum()
    T = sum(tot.values()) or 1.0
    print("%-22s %9.4f %9.4f %9.4f %9.5f | %6.1f%% %6.1f%% %6.1f%% %6.1f%%" % (
        name, *(np.mean(per[k]) for k in ("conj", "stone", "potion", "other")),
        *(100 * tot[k] / T for k in ("conj", "stone", "potion", "other"))), flush=True)
