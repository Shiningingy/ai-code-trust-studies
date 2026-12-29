"""v0.3 tuning on development episodes (rng 99, never the probe): untrained recall of shown facts by two
readouts, evoked (as v0.2) and prediction (Wk . KC trace after the question's last token), each minus a
blank question, plus reverse errors (questions (A, B) with a shown event (X, B) -> A: share answering X).
Seed 0, calibrated gain, no development phase (as the v0.2 sweep). Run from the study folder."""
import sys
import time

import numpy as np
import torch

sys.path.insert(0, ".")
import data as D
import model_reservoir as MR
from oracle import outcome

dev = sys.argv[1] if len(sys.argv) > 1 else "cuda:1"
torch.set_num_threads(4)
TIE = torch.tensor(np.random.default_rng(4242).random(D.STONE_POOL) * 1e-6, dtype=torch.float32)


def readout(R, x, null, toks, shared):
    """x (B, Q, N), null (B, N) -> (B, Q) stone tokens; outcome cells minus the blank question, leaving out
    the question's own input cells (with shared codes, not the stone's own: those are the 'stays' answer)."""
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


def score(R, n=128):
    rng2 = np.random.default_rng(99)
    E2 = [D.make_episode(rng2) for _ in range(n)]
    shared = R.c["shared_id"]
    h = {"evoked": [0, 0], "pred": [0, 0]}
    rev = {"evoked": [0, 0], "pred": [0, 0]}
    for a in range(0, n, 32):
        ch = E2[a:a + 32]
        q = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
        q49 = np.concatenate([q, np.full((len(ch), 1, 2), -1, q.dtype)], 1)
        out = R.run(ch, q49)
        P = {"evoked": readout(R, out["evoked"][:, :48], out["evoked"][:, 48], q, shared),
             "pred": readout(R, out["pred"][:, :48], out["pred"][:, 48], q, shared)}
        for j, e in enumerate(ch):
            exps = [(s, p) for k, s, p in e["events"] if k == D.EV_EXP]
            for x in {s * 6 + p for s, p in exps}:
                t = e["st"][outcome(e["sigma"], e["pmap"], x // 6, x % 6)]
                for k in P:
                    h[k][0] += int(P[k][j, x] == t)
                    h[k][1] += 1
            for s, p in exps:                                   # (X=s, B=p) -> A; question (A, B), truth A
                A = outcome(e["sigma"], e["pmap"], s, p)
                if A == s:
                    continue
                for k in P:
                    rev[k][0] += int(P[k][j, A * 6 + p] == e["st"][s])
                    rev[k][1] += 1
    return {k: h[k][0] / h[k][1] for k in h}, {k: rev[k][0] / max(rev[k][1], 1) for k in rev}


cal_eps = (lambda g: [D.make_episode(g) for _ in range(32)])(np.random.default_rng(5))   # fixed 2026-12-28: one rng, 32 different episodes
KC = dict(kc=True, fast_hebb=False)
def baselines(n=128):
    """stays and votes (48_reservoir.py's no-binding baseline) on the same dev episodes: shown and reverse."""
    rng2 = np.random.default_rng(99)
    E2 = [D.make_episode(rng2) for _ in range(n)]
    r = {"stays": [0, 0, 0, 0], "votes": [0, 0, 0, 0]}
    for e in E2:
        exps = [(s, p) for k, s, p in e["events"] if k == D.EV_EXP]
        ex = [(int(e["st"][s]), int(e["pt"][p]), int(e["st"][outcome(e["sigma"], e["pmap"], s, p)])) for s, p in exps]

        def votes(A, B):
            cnt = np.zeros(D.STONE_POOL)
            for sa, pb, o in ex:
                cnt[o] += (sa == A) + (pb == B)
            best = np.flatnonzero(cnt == cnt.max())
            return A if (cnt.max() == 0 or A in best) else int(best[0])
        for s, p in set(exps):
            t = int(e["st"][outcome(e["sigma"], e["pmap"], s, p)])
            A, B = int(e["st"][s]), int(e["pt"][p])
            r["stays"][0] += int(A == t); r["votes"][0] += int(votes(A, B) == t)
            r["stays"][1] += 1; r["votes"][1] += 1
        for s, p in exps:
            A = outcome(e["sigma"], e["pmap"], s, p)
            if A == s:
                continue
            r["votes"][2] += int(votes(int(e["st"][A]), int(e["pt"][p])) == int(e["st"][s]))
            r["votes"][3] += 1
    print("dev baselines: shown stays %.3f, votes %.3f | reverse err votes %.3f (stays 0)" % (
        r["stays"][0] / r["stays"][1], r["votes"][0] / r["votes"][1], r["votes"][2] / max(r["votes"][3], 1)), flush=True)


baselines()
runs = []
DL = dict(kc_rule="delta", kc_err="pos", eta_d=1.0, beta_kc=0.6)
for sh in (False, True):
    t = " shared" if sh else ""
    runs += [("v03" + t, dict(DL, shared_id=sh)), ("v03 reset2" + t, dict(DL, shared_id=sh, kc_reset_gap=2)),
             ("v03 reset2 bkc0.75" + t, dict(DL, shared_id=sh, kc_reset_gap=2, beta_kc=0.75)),
             ("v03 reset2 bkc0.85" + t, dict(DL, shared_id=sh, kc_reset_gap=2, beta_kc=0.0)),
             ("v03 reset2 claw1" + t, dict(DL, shared_id=sh, kc_reset_gap=2, k_claw=1)),
             ("hebb reset2" + t, dict(shared_id=sh, kc_reset_gap=2))]
only = sys.argv[2:] if len(sys.argv) > 2 else None
for name, over in runs:
    if only and not any(o in name for o in only):
        continue
    t0 = time.time()
    R = MR.Reservoir(dict(MR.DEFAULT, **KC, **over), dev, 0)
    cal = R.calibrate(cal_eps)
    acc, rv = score(R)
    print("%-24s gain %.3f rate %.3f%s | shown: evoked %.3f pred %.3f | reverse err: evoked %.3f pred %.3f | %.0fs"
          % (name, cal["gain"], cal["rate"], " OFF" if cal["off_target"] else "", acc["evoked"], acc["pred"],
             rv["evoked"], rv["pred"], time.time() - t0), flush=True)
