"""One head at a time: which heads does each kind of reasoning need? (Study 08, 2026-12-14)

29_weight_compare.py found that the 20-hour network's heads changed very unequally in
training; encoder layer 2 head 2 changed most (211x its start). 28_encoder_mixing.py found
that chaining beyond two facts happens in the encoder. Here every one of the 20 heads
(12 encoder, 8 decoder) is removed on its own, by zeroing its columns of the attention
output projection (its contribution to the layer is then exactly zero; zero-ablation, so
later layers see an input they never saw in training), and every probe question is rerun.

Accuracy by how many shown experiments fix the answer (labels cached by 28_encoder_mixing.py):
shown / 1 fact / 2 facts / 3+ facts / + rewards / open (top answer possible).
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
ap.add_argument("--labels", default=r"E:\alchemy-s08\miss_depth_labels.npz")
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
B, T = bt["typ"].shape
K = np.load(args.labels, allow_pickle=True)["K"]
real = np.zeros((B, T + 1, 48), bool)
truth = np.zeros((B, T + 1, 48), int)
poss = np.zeros((B, T + 1, 48, 24), bool)
for i, ep in enumerate(eps):
    real[i, :len(labels[i])] = True
    for e in range(48):
        truth[i, :, e] = ep["st"][orc.outcome(ep["sigma"], ep["pmap"], e // 6, e % 6)]
    for t, lab in enumerate(labels[i]):
        poss[i, t][:, ep["st"]] = lab["outcome"] > 0

model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
H, dh = 4, 32
KS = [("shown", "shown"), ("d1", "1 fact"), ("d2", "2 facts"), ("d3", "3+ facts"), ("rew", "+rewards"), ("open", "open")]


@torch.no_grad()
def score():
    tp = model(bt)["logits"].argmax(-1).numpy()
    r = []
    for k, _ in KS:
        m = real & (K == k)
        r.append(np.take_along_axis(poss, tp[..., None], -1)[..., 0][m].mean() if k == "open" else (tp[m] == truth[m]).mean())
    return r, tp


base, top0 = score()
lines = ["One head removed at a time. %s, probe set (%d episodes)" % (os.path.basename(args.ckpt), B), "",
         "  %-12s | %s | %s" % ("removed", " | ".join("%8s" % n for _, n in KS), "same answer as unedited"),
         "  %-12s | %s | %.3f" % ("none", " | ".join("%8.3f" % v for v in base), 1.0)]
heads = [("enc L%d H%d" % (l + 1, h), model.enc.layers[l].self_attn.out_proj, h) for l in range(3) for h in range(H)] + \
        [("dec L%d H%d" % (l + 1, h), model.dec[l].att.out_proj, h) for l in range(2) for h in range(H)]
rows = []
for name, proj, h in heads:
    keep = proj.weight.data[:, h * dh:(h + 1) * dh].clone()
    proj.weight.data[:, h * dh:(h + 1) * dh] = 0
    r, tp = score()
    proj.weight.data[:, h * dh:(h + 1) * dh] = keep
    agree = (tp[real] == top0[real]).mean()
    rows.append((name, r, agree))
    lines.append("  %-12s | %s | %.3f" % (name, " | ".join("%8.3f" % v for v in r), agree))
    print(lines[-1], flush=True)
lines.append("  (open: top answer is a possible outcome)")
lines.append("")
lines.append("Largest drops per kind (head: accuracy, change from none):")
for j, (k, n) in enumerate(KS):
    top3 = sorted(rows, key=lambda x: x[1][j])[:3]
    lines.append("  %-9s " % n + "; ".join("%s %.3f (%+.3f)" % (nm, r[j], r[j] - base[j]) for nm, r, _ in top3))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
