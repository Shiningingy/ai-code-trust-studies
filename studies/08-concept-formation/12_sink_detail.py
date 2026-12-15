"""Is START the only sink? Per-head attention of the attention network on the probe set.

Decoder (questions looking at events), by question type, per layer and head:
  START      weight on position 0
  rewards    total weight on reward events (useless for an outcome question), next to the
             share of visible positions that are reward events (what uniform attention gives)
  first      weight on the first event (LLMs sink on the first token whatever it is)
  top        largest weight on any single event
Encoder (each event looking at START and earlier events), by event type, per layer and
head: START, itself, rewards (other reward events), top other event.
Steps with no event shown are left out.

usage: python 12_sink_detail.py --ckpt E:/alchemy-s08/TF_s0.pt --out file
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
m = build("tf")
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()

with torch.no_grad():
    B, T = bt["typ"].shape
    Q = bt["qs"].shape[-1]
    e = m.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    x = torch.cat([m.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
    causal = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)
    enc_w = []
    h = x
    for layer in m.enc.layers:                          # norm_first layers, dropout 0
        a, w = layer.self_attn(layer.norm1(h), layer.norm1(h), layer.norm1(h), attn_mask=causal,
                               need_weights=True, average_attn_weights=False)
        h = h + a
        h = h + layer._ff_block(layer.norm2(h))
        enc_w.append(w.numpy())                         # (B, H, T+1, T+1)
    ref = m.enc(x, mask=causal)
    assert torch.allclose(h, ref, atol=1e-4), "re-run of the encoder does not match the model"
    q = m.q_mlp(torch.cat([m.stone(bt["qs"]), m.potion(bt["qp"])], -1)).reshape(B, (T + 1) * Q, m.d)
    step = torch.arange(T + 1).repeat_interleave(Q)
    qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
    dec_w = []
    for blk in m.dec:
        a, w = blk.att(blk.ln1(q), h, h, attn_mask=qmask, need_weights=True, average_attn_weights=False)
        q = q + a
        q = q + blk.ff(blk.ln2(q))
        H = w.shape[1]
        dec_w.append(w.view(B, H, T + 1, Q, T + 1).numpy())

H = dec_w[0].shape[1]
kinds = ["recall", "inferred", "unsure, stone seen", "stone not seen yet"]
D = {k: np.zeros((len(dec_w), H, 4)) for k in kinds}      # START, rewards, first, top
Dn = {k: 0 for k in kinds}
Dshare = {k: 0.0 for k in kinds}
E = {k: np.zeros((len(enc_w), H, 4)) for k in ("experiment", "reward")}   # START, self, rewards, top other
En = {k: 0 for k in E}
for i, ep in enumerate(eps):
    L = len(ep["events"])
    is_rew = np.array([0] + [1 if ev[0] == 1 else 0 for ev in ep["events"]], bool)   # by position
    shown = set()
    for t in range(1, L + 1):
        kind_e, s_, p_ = ep["events"][t - 1]
        if kind_e == 0:
            shown.add((s_, p_))
        # encoder: event at position t
        ek = "experiment" if kind_e == 0 else "reward"
        En[ek] += 1
        for li, w in enumerate(enc_w):
            row = w[i, :, t, :t + 1]                                     # (H, t+1)
            others = row[:, 1:t] if t > 1 else np.zeros((H, 1))
            E[ek][li, :, 0] += row[:, 0]
            E[ek][li, :, 1] += row[:, t]
            E[ek][li, :, 2] += (row[:, :t] * is_rew[:t]).sum(-1)
            E[ek][li, :, 3] += others.max(-1)
        # decoder: questions at step t
        seen = set(np.flatnonzero(labels[i][t]["seen"]))
        po = labels[i][t]["outcome"]
        share = is_rew[1:t + 1].sum() / (t + 1)
        for qi in range(48):
            s, p = qi // 6, qi % 6
            k = ("recall" if (s, p) in shown else "stone not seen yet" if s not in seen
                 else "inferred" if po[qi].max() == 1 else "unsure, stone seen")
            Dn[k] += 1
            Dshare[k] += share
            for li, w in enumerate(dec_w):
                row = w[i, :, t, qi, :t + 1]                             # (H, t+1)
                D[k][li, :, 0] += row[:, 0]
                D[k][li, :, 1] += (row * is_rew[:t + 1]).sum(-1)
                D[k][li, :, 2] += row[:, 1]
                D[k][li, :, 3] += row[:, 1:].max(-1)

lines = ["Per-head attention of %s (probe set, steps >= 1)" % args.ckpt, "",
         "DECODER: questions looking at START + events. Cells: START / rewards / first event / top event", ""]
for k in kinds:
    n = max(Dn[k], 1)
    lines.append("%s  (n=%d; reward events are %.1f%% of visible positions on average)" % (k, Dn[k], 100 * Dshare[k] / n))
    for li in range(len(dec_w)):
        cells = ["h%d %.2f/%.2f/%.2f/%.2f" % ((hh + 1,) + tuple(D[k][li, hh] / n)) for hh in range(H)]
        lines.append("  layer %d: %s" % (li + 1, "   ".join(cells)))
lines += ["", "ENCODER: each event looking at START + earlier events + itself. Cells: START / itself / rewards / top other event", ""]
for k in E:
    n = max(En[k], 1)
    lines.append("%s events (n=%d)" % (k, En[k]))
    for li in range(len(enc_w)):
        cells = ["h%d %.2f/%.2f/%.2f/%.2f" % ((hh + 1,) + tuple(E[k][li, hh] / n)) for hh in range(H)]
        lines.append("  layer %d: %s" % (li + 1, "   ".join(cells)))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
