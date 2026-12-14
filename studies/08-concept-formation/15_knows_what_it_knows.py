"""Test 1: does the network know WHEN it knows, the way the cube's rules say?

Never trained to say "unknown" (decision 4), so its confidence is read, not taught.
Every question after every event of the probe set is split by the oracle into
  shown      the experiment was already shown (recall)
  inferred   not shown, but the cube's rules fix the answer
  open       more than one outcome still possible
A network that only remembers is unsure on both "inferred" and "open"; one that uses the
cube's rules is sure on "inferred" and unsure on "open". On open questions the oracle also
knows WHICH outcomes are still possible: a network that knows the cube's remaining
possibilities puts its probability on exactly those.

Measures per checkpoint:
  accuracy and mean confidence (top probability) per kind
  AUROC: how well its confidence alone separates inferred (sure) from open questions
         (0.5 = no better than chance, 1.0 = perfectly)
  open questions: probability inside the oracle's possible outcomes (uniform over the
         episode's 8 stones would put k/8 there), top answer inside them, and distance
         to the oracle's distribution (TV)

usage: python 15_knows_what_it_knows.py --ckpt untrained --ckpt E:/alchemy-s08/TF_s0.pt ... --out file
"""
import argparse
import importlib
import os
import pickle

import numpy as np
import torch
from scipy.stats import rankdata

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", action="append", required=True,
                help="a .pt state dict, 'untrained', or 'stayrule' (half on 'nothing happens', rest even)")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()

torch.set_num_threads(4)
eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)

# per question: episode, step, experiment, kind, true outcome stone, oracle distribution (8,)
I, Tt, E, K, O, PO = [], [], [], [], [], []
for i, ep in enumerate(eps):
    shown = set()
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kind, s_, p_ = ep["events"][t - 1]
            if kind == 0:
                shown.add((s_, p_))
        for e in range(48):
            s, p = divmod(e, 6)
            po = lab["outcome"][e]
            I.append(i); Tt.append(t); E.append(e)
            K.append("shown" if (s, p) in shown else "inferred" if po.max() == 1 else "open")
            O.append(orc.outcome(ep["sigma"], ep["pmap"], s, p))
            PO.append(po)
I, Tt, E, O, PO = map(np.array, (I, Tt, E, O, PO))
K = np.array(K)
ST = np.stack([eps[i]["st"] for i in range(len(eps))])     # (n, 8) token of each episode stone


def auroc(pos, neg):
    r = rankdata(np.concatenate([pos, neg]))
    return (r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


lines = ["Test 1: does it know when it knows? (probe set, %d episodes, %d questions)" % (len(eps), len(K)), ""]
lines.append("questions: shown %d, inferred %d, open %d" % tuple((K == k).sum() for k in ("shown", "inferred", "open")))
op = K == "open"
k_poss = (PO[op] > 0).sum(1)
lines.append("open questions: %.2f possible outcomes on average; uniform over the 8 stones would put %.3f inside them; "
             "the oracle's own top answer is right %.3f" % (k_poss.mean(), (k_poss / 8).mean(),
                                                          (PO[op].max(1) == PO[op][np.arange(op.sum()), O[op]]).mean()))
lines.append("")
hdr = ("%-26s | %-13s %-13s %-13s | %6s | %-26s %6s" %
       ("checkpoint", "shown", "inferred", "open", "AUROC", "open: mass in / top in", "TV"))
lines += [hdr, "%-26s | %-13s %-13s %-13s | %6s |" % ("", "acc / conf", "acc / conf", "acc / conf", "inf/op"), "-" * len(hdr)]
by_k = {}
for ck in args.ckpt:
    if ck == "stayrule":                                        # lazy baseline, no network: half on
        pq = np.zeros((len(K), int(ST.max()) + 1))              # "nothing happens", rest spread evenly
        np.put_along_axis(pq, ST[I], 0.5 / 7, 1)               # over the episode's other 7 stones,
        pq[np.arange(len(K)), ST[I, E // 6]] = 0.5             # the same for shown questions too
    else:
        model = build("tf")
        if ck != "untrained":
            model.load_state_dict(torch.load(ck, map_location="cpu"))
        model.eval()
        with torch.no_grad():
            prob = model(bt)["logits"].softmax(-1).numpy()      # (n, T+1, 48, POOL)
        pq = prob[I, Tt, E]                                     # (N, POOL)
    pm = np.take_along_axis(pq, ST[I], 1)                       # (N, 8) prob on each episode stone
    conf = pq.max(1)
    hit = pq.argmax(1) == ST[I, O]
    cells = []
    for k in ("shown", "inferred", "open"):
        m = K == k
        cells.append("%.3f / %.3f" % (hit[m].mean(), conf[m].mean()))
    au = auroc(conf[K == "inferred"], conf[op])
    poss = PO[op] > 0
    mass_in = (pm[op] * poss).sum(1)
    top_in = poss[np.arange(op.sum()), pm[op].argmax(1)] & (pm[op].max(1) >= pq[op].max(1) - 1e-12)
    leak = 1 - pm[op].sum(1)
    tv = 0.5 * (np.abs(pm[op] - PO[op]).sum(1) + leak)
    name = ck if ck in ("untrained", "stayrule") else os.path.basename(ck)
    lines.append("%-26s | %-13s %-13s %-13s | %6.3f | %.3f / %.3f %13s %6.3f" %
                 (name, cells[0], cells[1], cells[2], au, mass_in.mean(), top_in.mean(), "", tv.mean()))
    # open questions by how many outcomes are still possible; probability renormalised over the
    # episode's 8 stones, so mass on tokens outside the episode does not count against it
    pm8 = pm[op] / pm[op].sum(1, keepdims=True)
    in8 = (pm8 * poss).sum(1)
    top8 = poss[np.arange(op.sum()), pm8.argmax(1)]
    for lo, hi in ((2, 2), (3, 4), (5, 8)):
        m = (k_poss >= lo) & (k_poss <= hi)
        by_k.setdefault(name, []).append("%d-%d possible (n %6d, even spread %.3f): mass inside %.3f, top answer inside %.3f"
                                         % (lo, hi, m.sum(), (k_poss[m] / 8).mean(), in8[m].mean(), top8[m].mean()))
lines += ["", "Open questions by number of possible outcomes (renormalised over the episode's 8 stones):"]
for name, rows in by_k.items():
    lines.append(name)
    lines += ["  " + r for r in rows]
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
