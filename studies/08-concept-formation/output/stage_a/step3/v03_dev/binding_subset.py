"""Shown facts that need binding (dev episodes rng 99, 256 episodes, seed-0 wiring; never the probe).
Votes (no binding: outcomes counted for the asked stone token plus for the asked potion token) answers
about 0.9 of shown facts. This script scores each config's prediction readout separately on the shown facts
votes gets RIGHT and those it gets WRONG (the ones where a separate tally misleads, so the pair itself must
be remembered). Run from the study folder: python output/stage_a/step3/v03_dev/binding_subset.py [cuda:1]"""
import sys

import numpy as np
import torch

sys.path.insert(0, ".")
sys.path.insert(0, "output/stage_a/step3/v03_dev")
import data as D
import model_reservoir as MR
from oracle import outcome

dev = sys.argv[1] if len(sys.argv) > 1 else "cuda:1"
TIE = torch.tensor(np.random.default_rng(4242).random(D.STONE_POOL) * 1e-6, dtype=torch.float32)
E2 = (lambda g: [D.make_episode(g) for _ in range(256)])(np.random.default_rng(99))   # fixed: one rng
cal_eps = (lambda g: [D.make_episode(g) for _ in range(32)])(np.random.default_rng(5))   # fixed 2026-12-28: one rng, 32 different episodes


def votes(ex, A, B):
    cnt = np.zeros(D.STONE_POOL)
    for sa, pb, o in ex:
        cnt[o] += (sa == A) + (pb == B)
    best = np.flatnonzero(cnt == cnt.max())
    return A if (cnt.max() == 0 or A in best) else int(best[0])


def readout(R, x, null, toks, shared):                 # same as tune.py / 48_reservoir.py recall_pred
    OUTC = torch.tensor(np.stack([R.in_cells[2][t] for t in range(D.STONE_POOL)]))
    diff = (x - null[:, None]).cpu()
    keep = torch.ones_like(diff)
    for i in range(toks.shape[0]):
        for q in range(toks.shape[1]):
            if not shared:
                keep[i, q, R.in_cells[0][int(toks[i, q, 0])]] = 0
            keep[i, q, R.in_cells[1][int(toks[i, q, 1])]] = 0
    num = (diff * keep)[:, :, OUTC].sum(-1)
    den = keep[:, :, OUTC].sum(-1).clamp(min=1)
    return (num / den + TIE).argmax(-1).numpy()


DL = dict(kc=True, fast_hebb=False, kc_rule="delta", kc_err="pos", eta_d=1.0, beta_kc=0.6)
HB = dict(kc=True, fast_hebb=False)
configs = [("hebb (v0.2)", HB), ("kc3", DL), ("kc3 claw1", dict(DL, k_claw=1)),
           ("kc3 reset", dict(DL, kc_reset_gap=2)), ("kc3 reset claw1", dict(DL, kc_reset_gap=2, k_claw=1)),
           ("kc3 reset shared", dict(DL, kc_reset_gap=2, shared_id=True)),
           ("kc3 reset claw1 shared", dict(DL, kc_reset_gap=2, shared_id=True, k_claw=1))]
first = True
for name, cfg in configs:
    R = MR.Reservoir(dict(MR.DEFAULT, **cfg), dev, 0)
    R.calibrate(cal_eps)
    hit = {"votes right": [0, 0], "votes wrong": [0, 0]}
    for a in range(0, len(E2), 32):
        ch = E2[a:a + 32]
        q = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
        q49 = np.concatenate([q, np.full((len(ch), 1, 2), -1, q.dtype)], 1)
        out = R.run(ch, q49)
        P = readout(R, out["pred"][:, :48], out["pred"][:, 48], q, R.c["shared_id"])
        for j, e in enumerate(ch):
            exps = [(s, p) for k, s, p in e["events"] if k == D.EV_EXP]
            ex = [(int(e["st"][s]), int(e["pt"][p]), int(e["st"][outcome(e["sigma"], e["pmap"], s, p)])) for s, p in exps]
            for s, p in set(exps):
                t = int(e["st"][outcome(e["sigma"], e["pmap"], s, p)])
                g = "votes right" if votes(ex, int(e["st"][s]), int(e["pt"][p])) == t else "votes wrong"
                hit[g][0] += int(P[j, s * 6 + p] == t)
                hit[g][1] += 1
    if first:
        print("dev, 256 episodes: shown facts votes gets right %d, wrong %d (votes accuracy %.3f)" % (
            hit["votes right"][1], hit["votes wrong"][1], hit["votes right"][1] / (hit["votes right"][1] + hit["votes wrong"][1])))
        print("%-24s %12s %12s" % ("config (prediction)", "votes right", "votes wrong"))
        first = False
    print("%-24s %12.3f %12.3f" % (name, hit["votes right"][0] / hit["votes right"][1],
                                   hit["votes wrong"][0] / max(hit["votes wrong"][1], 1)), flush=True)
