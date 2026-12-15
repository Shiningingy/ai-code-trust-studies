"""Plot: how much attention layer 1 of the decoder puts on START as events arrive, by
question type (mean over the 4 heads; probe set; points with fewer than 200 questions left out).

usage: python 13_plot_start_weight.py --ckpt E:/alchemy-s08/TF_s0.pt
"""
import argparse
import importlib
import os
import pickle

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch

from model_tf import build

train = importlib.import_module("03_train")
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--layer", type=int, default=1)
args = ap.parse_args()
torch.set_num_threads(8)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
m = build("tf")
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()
with torch.no_grad():
    B, T = bt["typ"].shape
    Q = bt["qs"].shape[-1]
    e = m.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    x = torch.cat([m.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
    h = m.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
    q = m.q_mlp(torch.cat([m.stone(bt["qs"]), m.potion(bt["qp"])], -1)).reshape(B, (T + 1) * Q, m.d)
    step = torch.arange(T + 1).repeat_interleave(Q)
    qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
    for li, blk in enumerate(m.dec):
        a, w = blk.att(blk.ln1(q), h, h, attn_mask=qmask, need_weights=True, average_attn_weights=True)
        if li + 1 == args.layer:
            W = w.view(B, T + 1, Q, T + 1)[..., 0].numpy()          # weight on START: (B, T+1, Q)
            break
        q = q + a
        q = q + blk.ff(blk.ln2(q))

kinds = ["recall", "inferred", "unsure, stone seen", "stone not seen yet"]
names = {"recall": "recall (shown)", "inferred": "inference (oracle certain)",
         "unsure, stone seen": "unsure, stone seen", "stone not seen yet": "stone not seen yet"}
colors = {"recall": "#257de0", "inferred": "#f47230", "unsure, stone seen": "#00b894", "stone not seen yet": "#f2a600"}
S = {k: np.zeros(T + 1) for k in kinds}
N = {k: np.zeros(T + 1) for k in kinds}
for i, ep in enumerate(eps):
    shown = set()
    for t in range(1, len(labels[i])):
        kind_e, s_, p_ = ep["events"][t - 1]
        if kind_e == 0:
            shown.add((s_, p_))
        seen = set(np.flatnonzero(labels[i][t]["seen"]))
        po = labels[i][t]["outcome"]
        for qi in range(48):
            s, p = qi // 6, qi % 6
            k = ("recall" if (s, p) in shown else "stone not seen yet" if s not in seen
                 else "inferred" if po[qi].max() == 1 else "unsure, stone seen")
            S[k][t] += W[i, t, qi]
            N[k][t] += 1

TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(8.5, 4.8))
for k in kinds:
    ok = N[k] >= 200
    xs = np.flatnonzero(ok)
    ys = S[k][ok] / N[k][ok]
    ax.plot(xs, ys, color=colors[k], lw=2, marker="o", ms=5, label=names[k])
    dy = {"stone not seen yet": -9, "unsure, stone seen": 7}.get(k, 0)
    if args.layer == 2 and k in ("stone not seen yet", "unsure, stone seen"):
        continue                                   # end labels would sit on the inference line; legend names them
    ax.annotate(names[k], (xs[-1], ys[-1]), xytext=(8, dy), textcoords="offset points", va="center",
                color=TEXT, fontsize=9)
ax.set_xlabel("events shown so far", color=TEXT)
ax.set_ylabel("attention weight on START", color=TEXT)
ax.set_ylim(0, 1.02)
ax.set_xlim(0.5, None)
ax.grid(axis="y", color=GRID, lw=0.8)
ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower left", fontsize=9)
ax.set_title("Attention network, decoder layer %d (mean of 4 heads): weight on START as events arrive"
             % args.layer, loc="left", color=TEXT, fontsize=11)
fig.tight_layout()
out = os.path.join(HERE, "output", "stage_a", "TF_s0", "start_weight_layer%d.png" % args.layer)
fig.savefig(out, dpi=130, facecolor="white", bbox_inches="tight")
print(out)
