"""Plain accuracy of a trained network on the held-out probe set (300 episodes, all 48
questions after every event), against the true outcome, split by what the oracle can know:
  certain, recall     the question is an experiment already shown
  certain, inferred   not shown, but the rules fix the answer
  unsure              the rules leave more than one outcome possible
Next to each: the best possible score (the oracle picking its most likely outcome) and
the "nothing happens" guess.

usage: python 06_accuracy.py --ckpt E:/alchemy-s08/N32_s0.pt [--ckpt ...] --out file
"""
import argparse
import os
import pickle

import numpy as np
import torch

import oracle as orc
from model_tf import build

HERE = os.path.dirname(os.path.abspath(__file__))
import importlib
train = importlib.import_module("03_train")

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", action="append", required=True)
ap.add_argument("--nodes", type=int, default=32)
ap.add_argument("--arch", action="append", default=None, help="one per --ckpt (spread or tf); default spread")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()

torch.set_num_threads(8)
eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)

# per question: kind, true token index in pool, oracle best-guess hit, nothing-happens hit
meta = []
for i, ep in enumerate(eps):
    shown = set()
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kind, s_, p_ = ep["events"][t - 1]
            if kind == 0:
                shown.add((s_, p_))
        po = lab["outcome"]
        for e in range(48):
            s, p = e // 6, e % 6
            o = orc.outcome(ep["sigma"], ep["pmap"], s, p)
            if po[e].max() == 1:
                k = "certain, recall" if (s, p) in shown else "certain, inferred"
            else:
                k = "unsure"
            meta.append((i, t, e, k, ep["st"][o], float(po[e][o] == po[e].max()) / max((po[e] == po[e].max()).sum(), 1),
                         int(o == s)))
kinds = ["certain, recall", "certain, inferred", "unsure"]
km = np.array([m[3] for m in meta])
oracle_hit = np.array([m[5] for m in meta])
same_hit = np.array([m[6] for m in meta])
true_tok = np.array([m[4] for m in meta])
idx = np.array([(m[0], m[1], m[2]) for m in meta])

lines = ["Accuracy on the held-out probe set (300 episodes, 48 questions after every event; %d questions)" % len(meta), ""]
lines.append("%-20s %7s %7s | %8s %10s" % ("", "n", "share", "oracle", "'nothing'"))
for k in kinds + ["all"]:
    m = km == k if k != "all" else np.ones(len(meta), bool)
    lines.append("%-20s %7d %6.1f%% | %8.3f %10.3f" % (k, m.sum(), 100 * m.mean(), oracle_hit[m].mean(), same_hit[m].mean()))
lines.append("")
archs = args.arch or ["spread"] * len(args.ckpt)
for ck, arch in zip(args.ckpt, archs):
    model = build(arch, args.nodes)
    model.load_state_dict(torch.load(ck, map_location="cpu"))
    model.eval()
    with torch.no_grad():
        pred = model(bt)["logits"].argmax(-1).numpy()          # (n, T+1, 48)
    hit = (pred[idx[:, 0], idx[:, 1], idx[:, 2]] == true_tok).astype(float)
    row = ["%s:" % os.path.basename(ck)]
    for k in kinds + ["all"]:
        m = km == k if k != "all" else np.ones(len(meta), bool)
        row.append("%s %.3f" % (k, hit[m].mean()))
    lines.append("  ".join(row))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
