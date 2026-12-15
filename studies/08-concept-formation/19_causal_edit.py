"""Causal edit: is there a cube code in the decoder? (Study 08, 2026-12-14)

18_directions.py found cube-like edge alignment in decoder layers 1-2 but could not tell a
cube code from the answer taking shape early. Here the states are edited and the rest of
the network is run on the edited states.

A stone's state at a decoder layer = its 6 question states "stone s + potion p". For stone s
and axis a, take the axis step: the mean of the edge steps (stone vector at the +1 side minus
at the -1 side, as in 18) of the axis-a edges that do NOT touch s. Add it (s on the -1 side)
or subtract it (s on the +1 side) to all 6 of s's question states, run the remaining
decoder layers and the read-out, and compare s's new answers with the network's own
(unedited) answers for s's neighbour along axis a.
If the layer holds stones as cube corners with shared axis directions, moving s by another
edge's step makes s answer like its neighbour. Answer = the most likely stone token.

Conditions (each over all 8 stones x 3 axes per step):
  own edge      step = neighbour's vector minus s's own (upper bound: full swap of the average)
  other edges   step from the axis's other edges (the test)
  wrong cube    step from "edges" of the same stones put on shuffled corners (control)
  none          no edit (how often s already answers like its neighbour)
Reported: share of the 6 answers equal to the neighbour's answers; share still equal to s's
own answers; per scale of the step (x1, x2).
"""
import argparse
import importlib
import os
import pickle

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", action="append", required=True)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--min-step", type=int, default=13)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(6)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)


def edges(corner):
    st_of = {int(c): s for s, c in enumerate(corner)}
    return [(st_of[c], st_of[c | (1 << a)], a) for c in range(8) for a in range(3) if not (c >> a) & 1]


def nb(corner, s, a):
    """Neighbour of s along axis a and the sign of the move (+1: from -1 side to +1 side)."""
    c = int(corner[s])
    st_of = {int(x): k for k, x in enumerate(corner)}
    return st_of[c ^ (1 << a)], (1 if not (c >> a) & 1 else -1)


def axis_step(S, corner, a, skip):
    D = [S[b] - S[a_] for a_, b, ax in edges(corner) if ax == a and skip not in (a_, b)]
    return np.mean(D, 0)


lines = ["Causal edit in the decoder (probe set, steps with %d+ events)" % args.min_step, ""]
rng = np.random.default_rng(0)
for ck in args.ckpt:
    model = build("tf")
    model.load_state_dict(torch.load(ck, map_location="cpu"))
    model.eval()
    W = model.stone.weight
    res = {}
    with torch.no_grad():
        B, T = bt["typ"].shape
        Q = 48
        e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
        h = model.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
        q0 = model.q_mlp(torch.cat([model.stone(bt["qs"]), model.potion(bt["qp"])], -1))   # (B, T+1, 48, d)
        for i, ep in enumerate(eps):
            for t in range(args.min_step, len(labels[i])):
                mem = h[i:i + 1, :t + 1]                                   # memory up to step t
                q = q0[i, t].unsqueeze(0)                                  # (1, 48, d), query k = s*6+p
                layer_states = []
                for blk in model.dec:
                    q = blk(q, mem, None)
                    layer_states.append(q[0])
                ans = torch.einsum("nd,sd->ns", model.out(q[0]), W).argmax(-1).numpy()   # (48,) tokens
                ans = ans.reshape(8, 6)
                wrong = rng.permutation(ep["sigma"])
                while (wrong == ep["sigma"]).all():
                    wrong = rng.permutation(ep["sigma"])
                for L, st in enumerate(layer_states):                      # edit after decoder layer L+1
                    Sv = st.reshape(8, 6, -1).mean(1).numpy()               # stone vectors
                    batch, meta = [], []
                    for s in range(8):
                        for a in range(3):
                            n_, sign = nb(ep["sigma"], s, a)
                            steps = {"own edge": Sv[n_] - Sv[s],                        # already points s -> n_
                                     "other edges": sign * axis_step(Sv, ep["sigma"], a, s),
                                     "wrong cube": sign * axis_step(Sv, wrong, a, s)}
                            for cond, d in steps.items():
                                for k in (1, 2):
                                    batch.append(st.reshape(8, 6, -1)[s] + k * torch.from_numpy(d).float())
                                    meta.append((cond, k, s, n_))
                    qq = torch.stack(batch)                                 # (M, 6, d)
                    for blk in model.dec[L + 1:]:
                        qq = blk(qq, mem.expand(len(qq), -1, -1), None)
                    pa = torch.einsum("mpd,sd->mps", model.out(qq), W).argmax(-1).numpy()   # (M, 6)
                    for (cond, k, s, n_), row in zip(meta, pa):
                        r = res.setdefault((L + 1, cond, k), [0, 0, 0])
                        r[0] += (row == ans[n_]).mean()
                        r[1] += (row == ans[s]).mean()
                        r[2] += 1
                    for s in range(8):
                        for a in range(3):
                            n_, _ = nb(ep["sigma"], s, a)
                            r = res.setdefault((L + 1, "none", 0), [0, 0, 0])
                            r[0] += (ans[s] == ans[n_]).mean()
                            r[1] += 1.0
                            r[2] += 1
    lines.append(os.path.basename(ck))
    lines.append("  %-14s %-12s %5s | %-22s | %-18s" % ("edited after", "step", "scale", "answers like neighbour", "answers like itself"))
    for L in (1, 2):
        for cond in ("none", "own edge", "other edges", "wrong cube"):
            for k in ((0,) if cond == "none" else (1, 2)):
                r = res.get((L, cond, k))
                if r:
                    lines.append("  decoder layer %d %-12s %5s | %22.3f | %18.3f" %
                                 (L, cond, "x%d" % k if k else "-", r[0] / r[2], r[1] / r[2]))
        lines.append("")
    print("\n".join(lines), flush=True)
txt = "\n".join(lines)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
