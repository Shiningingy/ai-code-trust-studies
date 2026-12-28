"""Reviewer ablations of kc_reset_gap (dev episodes rng 99 only). Run from the study folder.
Variants (all delta, kc_err pos, eta_d 1, beta_kc 0.6):
  none      : no reset
  reset2    : as committed
  q_only    : reset only in the question phase (episode learning unchanged)
  ep_only   : reset only during the episode (question starts with end-of-episode trace)
  nolearn_b : no trace reset; only the delta update at boundary onsets (quiet>=2) uses pre=0
Also reports how often the pred readout is decided by TIE (top-2 margin < 1e-5)."""
import sys
import types

import numpy as np
import torch

sys.path.insert(0, ".")
import data as D
import model_reservoir as MR
from oracle import outcome

dev = "cuda:1"
TIE = torch.tensor(np.random.default_rng(4242).random(D.STONE_POOL) * 1e-6, dtype=torch.float32)
orig_step = MR.Reservoir.step


def make_step(mode):
    def step(self, st, u, W, Wf=None, learn=False, ch=None, Wk=None):
        q = st["pn"].dim() == 3
        quiet = st["quiet"]
        if mode == "none" or (mode == "q_only" and not q) or (mode == "ep_only" and q) or mode == "nolearn_b":
            # disable reset for this round: pretend quiet = 0 for the reset check
            st2 = dict(st, quiet=torch.zeros_like(quiet))
        else:
            st2 = st
        if mode == "nolearn_b" and learn:
            bnd = (quiet >= 2).float()            # (B,1) boundary onset rounds
            # run the normal step with the trace, but learning with pre zeroed at boundaries:
            # do it by temporarily calling with zeroed kctr for learning only -> reimplement minimal
            saved = Wk.clone()
            new = orig_step(self, st2, u, W, Wf, learn=False, ch=ch, Wk=Wk)
            st3 = dict(st2, kctr=st2["kctr"] * (1 - bnd))
            tmp = saved
            _ = orig_step(self, st3, u, W, Wf, learn=True, ch=ch, Wk=tmp)
            Wk.copy_(tmp)
            new["quiet"] = torch.where((u > 0).any(-1, keepdim=True), torch.zeros_like(quiet), quiet + 1)
            return new
        new = orig_step(self, st2, u, W, Wf, learn=learn, ch=ch, Wk=Wk)
        new["quiet"] = torch.where((u > 0).any(-1, keepdim=True), torch.zeros_like(quiet), quiet + 1)
        return new
    return step


def readout(R, x, null, toks, shared):
    OUTC = torch.tensor(np.stack([R.in_cells[2][t] for t in range(D.STONE_POOL)]))
    diff = (x - null[:, None]).cpu()
    keep = torch.ones_like(diff)
    for i in range(toks.shape[0]):
        for qq in range(toks.shape[1]):
            if not shared:
                keep[i, qq, R.in_cells[0][int(toks[i, qq, 0])]] = 0
            keep[i, qq, R.in_cells[1][int(toks[i, qq, 1])]] = 0
    num = (diff * keep)[:, :, OUTC].sum(-1)
    den = keep[:, :, OUTC].sum(-1).clamp(min=1)
    s = num / den
    top2 = s.topk(2, -1).values
    tie = (top2[..., 0] - top2[..., 1]) < 1e-5
    return (s + TIE).argmax(-1).numpy(), tie.numpy(), float(null.abs().max())


def score(R, n=128):
    rng2 = np.random.default_rng(99)
    E2 = [D.make_episode(rng2) for _ in range(n)]
    shared = R.c["shared_id"]
    h = [0, 0]; ties = [0, 0]; nullmax = 0.0
    for a in range(0, n, 32):
        ch = E2[a:a + 32]
        q = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
        q49 = np.concatenate([q, np.full((len(ch), 1, 2), -1, q.dtype)], 1)
        out = R.run(ch, q49)
        P, T, nm = readout(R, out["pred"][:, :48], out["pred"][:, 48], q, shared)
        nullmax = max(nullmax, nm)
        for j, e in enumerate(ch):
            exps = [(s, p) for k, s, p in e["events"] if k == D.EV_EXP]
            for x in {s * 6 + p for s, p in exps}:
                t = e["st"][outcome(e["sigma"], e["pmap"], x // 6, x % 6)]
                ok = int(P[j, x] == t)
                h[0] += ok; h[1] += 1
                if T[j, x]:
                    ties[0] += 1; ties[1] += ok
    return h[0] / h[1], ties[0] / h[1], ties[1] / max(ties[0], 1), nullmax


cal_eps = [D.make_episode(np.random.default_rng(5)) for _ in range(32)]
DL = dict(kc=True, fast_hebb=False, kc_rule="delta", kc_err="pos", eta_d=1.0, beta_kc=0.6, kc_reset_gap=2)
modes = sys.argv[1:] or ["none", "reset2", "q_only", "ep_only", "nolearn_b"]
for sh in (False, True):
    for mode in modes:
        R = MR.Reservoir(dict(MR.DEFAULT, **DL, shared_id=sh), dev, 0)
        R.step = types.MethodType(make_step(mode), R)
        R.gain = 0.63    # pred is reservoir-independent under delta
        acc, tf, tacc, nm = score(R)
        print("shared=%d %-10s shown pred %.3f | TIE-decided %.3f (acc among them %.3f) | max|null pred| %.3g"
              % (sh, mode, acc, tf, tacc, nm), flush=True)
