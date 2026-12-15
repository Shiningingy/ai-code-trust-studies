"""What does each encoder layer-1 head select? (Study 08, 2026-12-14)

30_head_knockout.py found that encoder layer 1 head 1 alone carries nearly all the chaining
(3+-fact answers 0.85 -> 0.49 without it). Zili Luo's earlier question: across all events,
what does a head attend to? Here, for every experiment event j in the probe set (as the
attending position) and every position it can see (START, earlier events, itself), the
relation of the seen event i to event j is labelled, and each head's attention is summed per
relation over all events.

Relations (not exclusive; an event can have several):
  START, itself
  reverses          i is the reverse move of j (i: y + q -> x, j: x + p -> y)
  feeds in          i's result is j's start stone (chains into j)
  continues         i starts from j's result stone
  same potion       i used j's potion
  partner potion    i's potion acts on the same hidden axis in the other direction (true
                    latent, not visible to the network)
  same start stone, same result stone
  shares a stone    any stone of i is a stone of j
  reward: j's stone a reward event about j's start or result stone
  reward: other     any other reward event
  unrelated         an experiment sharing no stone and no potion with j
Per head and relation: the mean attention mass on such events, the mass uniform attention
would give (share of visible positions with that relation), and their ratio (lift).
Separately for events where the stone moved and where nothing happened.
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
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--layer", type=int, default=1)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
B, T = bt["typ"].shape
model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
causal = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)
with torch.no_grad():
    e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
    for l, layer in enumerate(model.enc.layers):
        if l == args.layer - 1:
            xn = layer.norm1(x)
            _, Wt = layer.self_attn(xn, xn, xn, attn_mask=causal, need_weights=True, average_attn_weights=False)
            Wt = Wt.numpy()                                                   # (B, H, T+1, T+1)
            break
        x = layer(x, src_mask=causal)
H = Wt.shape[1]

REL = ["START", "itself", "reverses", "feeds in", "continues", "same potion", "partner potion", "same start stone",
       "same result stone", "shares a stone", "reward: j's stone", "reward: other", "unrelated"]
acc = {mv: {"mass": np.zeros((H, len(REL))), "unif": np.zeros(len(REL)), "n": 0} for mv in ("moved", "stayed")}
for i, ep in enumerate(eps):
    ev = []
    for kd, s, p in ep["events"]:
        if kd == 0:
            ev.append(("x", s, p, orc.outcome(ep["sigma"], ep["pmap"], s, p)))
        else:
            ev.append(("r", s, None, None))
    for j, (kj, sj, pj, oj) in enumerate(ev):
        if kj != "x":
            continue
        pos_j = j + 1
        mv = "moved" if oj != sj else "stayed"
        axis_j, dir_j = int(ep["pmap"][pj]) // 2, int(ep["pmap"][pj]) % 2
        M = np.zeros((pos_j + 1, len(REL)), bool)                            # visible positions 0..pos_j
        M[0, 0] = True
        M[pos_j, 1] = True
        for k in range(j):
            ki, si, pi, oi = ev[k]
            r = M[k + 1]
            if ki == "r":
                r[10 if si in (sj, oj) else 11] = True
                continue
            r[2] = si == oj and oi == sj and si != oi
            r[3] = oi == sj
            r[4] = si == oj
            r[5] = pi == pj
            r[6] = int(ep["pmap"][pi]) // 2 == axis_j and int(ep["pmap"][pi]) % 2 != dir_j
            r[7] = si == sj
            r[8] = oi == oj
            r[9] = bool({si, oi} & {sj, oj})
            r[12] = not r[9] and pi != pj
        w = Wt[i, :, pos_j, :pos_j + 1]                                       # (H, visible)
        a = acc[mv]
        a["mass"] += w @ M.astype(float)
        a["unif"] += M.mean(0)
        a["n"] += 1

lines = ["What do encoder layer-%d heads select? %s, probe set (%d episodes); attending position = an experiment event"
         % (args.layer, os.path.basename(args.ckpt), B), "",
         "Cell: mean attention mass on events with that relation (lift over uniform attention in brackets)."]
for mv in ("moved", "stayed"):
    a = acc[mv]
    n = a["n"]
    lines.append("")
    lines.append("Events where the stone %s (%d events). Uniform-attention mass per relation in the last column." % (mv, n))
    lines.append("  %-18s | %s | %s" % ("relation", " | ".join("%13s" % ("H%d" % h) for h in range(H)), "uniform"))
    for r, name in enumerate(REL):
        u = a["unif"][r] / n
        cells = []
        for h in range(H):
            m = a["mass"][h, r] / n
            cells.append("%6.3f (%4.1fx)" % (m, m / u) if u > 0 else "%6.3f (  - )" % m)
        lines.append("  %-18s | %s | %.3f" % (name, " | ".join(cells), u))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
