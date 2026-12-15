"""Is START an attention sink? (attention network only)

For every question in the probe set (300 episodes, all 48 questions after every event,
step 0 left out because START is then the only thing visible), read the decoder's
cross-attention weights (mean over the 4 heads) and report, by question type:
  on START          weight on position 0 ("nothing shown yet")
  on the match      recall questions only: weight on the event that is the question itself
  top event         the largest weight on any single event
Question types: recall (shown) / inferred (oracle certain, not shown) /
unsure, stone seen / stone not seen yet.
Prediction if START is a sink: high for "stone not seen yet", low for recall.

usage: python 08_sink_check.py --ckpt E:/alchemy-s08/TF_s0.pt --out file
"""
import argparse
import importlib
import pickle

import numpy as np
import torch

from model_tf import build

train = importlib.import_module("03_train")

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()

torch.set_num_threads(8)
eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()


@torch.no_grad()
def decoder_weights(m, bt):
    """Re-run the forward pass, keeping the decoder's attention weights per layer."""
    B, T = bt["typ"].shape
    Q = bt["qs"].shape[-1]
    e = m.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    x = torch.cat([m.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
    causal = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)
    h = m.enc(x, mask=causal)
    q = m.q_mlp(torch.cat([m.stone(bt["qs"]), m.potion(bt["qp"])], -1)).reshape(B, (T + 1) * Q, m.d)
    step = torch.arange(T + 1).repeat_interleave(Q)
    qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
    ws = []
    for blk in m.dec:
        a, w = blk.att(blk.ln1(q), h, h, attn_mask=qmask, need_weights=True, average_attn_weights=True)
        q = q + a
        q = q + blk.ff(blk.ln2(q))
        ws.append(w.view(B, T + 1, Q, T + 1).numpy())
    return ws


ws = decoder_weights(model, bt)
kinds = ["recall", "inferred", "unsure, stone seen", "stone not seen yet"]
acc = {k: {"n": 0, "start": np.zeros(len(ws)), "match": np.zeros(len(ws)), "top": np.zeros(len(ws))} for k in kinds}
for i, ep in enumerate(eps):
    shown = {}
    for t in range(1, len(labels[i])):
        kind_e, s_, p_ = ep["events"][t - 1]
        if kind_e == 0:
            shown.setdefault((s_, p_), t)                    # position of the event = t
        seen = set(np.flatnonzero(labels[i][t]["seen"]))     # stones in any event so far
        po = labels[i][t]["outcome"]
        for e in range(48):
            s, p = e // 6, e % 6
            if (s, p) in shown:
                k = "recall"
            elif s not in seen:
                k = "stone not seen yet"
            elif po[e].max() == 1:
                k = "inferred"
            else:
                k = "unsure, stone seen"
            a = acc[k]
            a["n"] += 1
            for L, w in enumerate(ws):
                row = w[i, t, e, :t + 1]
                a["start"][L] += row[0]
                a["top"][L] += row[1:].max()
                if k == "recall":
                    a["match"][L] += row[shown[(s, p)]]

lines = ["Sink check: decoder cross-attention of %s on the probe set (steps >= 1)" % args.ckpt, ""]
lines.append("%-20s %8s | %s" % ("question type", "n", " | ".join("layer %d: START  match  top-event" % (L + 1) for L in range(len(ws)))))
for k in kinds:
    a = acc[k]
    n = max(a["n"], 1)
    cells = []
    for L in range(len(ws)):
        match = "%5.3f" % (a["match"][L] / n) if k == "recall" else "    -"
        cells.append("        %5.3f  %s  %5.3f   " % (a["start"][L] / n, match, a["top"][L] / n))
    lines.append("%-20s %8d | %s" % (k, a["n"], " | ".join(cells)))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
