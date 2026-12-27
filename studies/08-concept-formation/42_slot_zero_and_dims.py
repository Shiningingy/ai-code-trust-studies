"""Follow-up to 41_slot_look.py (his questions, 2026-12-27):
  a. one slot set to ZERO instead of its mean: answer accuracy per question group
  b. one of the 128 dimensions replaced by its mean in all 8 slots at once: which dimensions matter?
     (also: the same with a random direction instead of a dimension, as a check that dimensions are
     not special)

usage: python 42_slot_zero_and_dims.py --ckpt E:/alchemy-s08/S2a_cnnotr_s0.pt
"""
import argparse
import collections
import importlib
import pickle

import numpy as np
import torch

import derive as DV
import explain_data as XD
import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--n", type=int, default=1500)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
eps, labels = pickle.load(open(args.probe, "rb"))
m = build("cn-notr")
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()
with torch.no_grad():
    Z = m(train.probe_tensors(eps))["z"]
K, d = Z.shape[2], Z.shape[3]
G4 = ("shown", "reached", "elim", "open")

groups = collections.defaultdict(list)
for i, ep in enumerate(eps):
    for t in range(1, len(ep["events"]) + 1):
        facts = XD.facts_after(ep, t)
        shown = {(s, p) for s, p, _ in facts}
        known = DV.closure(facts)
        po = labels[i][t]["outcome"]
        for e in range(48):
            s, p = divmod(e, 6)
            if (s, p) in shown:
                g = "shown"
            elif po[e].max() < 1:
                g = "open"
            elif (s, p) in known and len(DV.proof(known, (s, p))) <= XD.MAX_LINES:
                g = "reached"
            else:
                g = "elim"
            groups[g].append((i, t, s, p))
rng = np.random.default_rng(5)
data = {}
for g in G4:
    items = [groups[g][j] for j in rng.permutation(len(groups[g]))[:args.n]]
    zr = torch.stack([Z[i, t] for i, t, _, _ in items])
    qs = torch.tensor([int(eps[i]["st"][s]) for i, _, s, _ in items])
    qp = torch.tensor([int(eps[i]["pt"][p]) for i, _, _, p in items])
    ok = []
    for i, t, s, p in items:
        po = labels[i][t]["outcome"][s * 6 + p]
        st = eps[i]["st"]
        ok.append([(po[k] > 0) if po.max() < 1 else (k == orc.outcome(eps[i]["sigma"], eps[i]["pmap"], s, p)) for k in range(8)])
    tok2idx = [{int(x): k for k, x in enumerate(eps[i]["st"])} for i, _, _, _ in items]
    data[g] = (zr, qs, qp, np.array(ok), tok2idx)


def acc(g, zr):
    _, qs, qp, ok, t2i = data[g]
    with torch.no_grad():
        x = m.q_mlp(torch.cat([m.stone(qs), m.potion(qp)], -1))[:, None]
        for blk in m.a_blk:
            x = blk(x, zr)
        tok = (m.out(x[:, 0]) @ m.stone.weight.t()).argmax(-1).numpy()
    return np.mean([ok[j, t2i[j][int(tk)]] if int(tk) in t2i[j] else False for j, tk in enumerate(tok)])


lines = ["Slot zero vs mean, and single dimensions: %s" % args.ckpt, ""]
base = {g: acc(g, data[g][0]) for g in G4}
zmean = Z.reshape(-1, K, d).mean(0)
lines += ["a. One slot knocked out: by its mean (as in 41) and by zero", "   %-12s" % "" + "".join("%17s" % g for g in G4),
          "   %-12s" % "" + "".join("%17s" % "mean    zero" for _ in G4),
          "   %-12s" % "none" + "".join("%17.3f" % base[g] for g in G4)]
for k in range(K):
    row = []
    for g in G4:
        zm, zz = data[g][0].clone(), data[g][0].clone()
        zm[:, k] = zmean[k]
        zz[:, k] = 0
        row.append("%11.3f %5.3f" % (acc(g, zm), acc(g, zz)))
    lines.append("   slot %-7d" % k + "".join("%17s" % r for r in row))
lines.append("   all slots zero  " + "".join("%17.3f" % acc(g, torch.zeros_like(data[g][0])) for g in G4))

# b. one dimension (in all slots) replaced by its mean
dmean = Z.reshape(-1, d).mean(0)
drop = {g: [] for g in G4}
for j in range(d):
    for g in G4:
        z = data[g][0].clone()
        z[..., j] = dmean[j]
        drop[g].append(base[g] - acc(g, z))
# random directions: remove the component along a random unit vector (replace it by its mean)
rdrop = {g: [] for g in G4}
gen = torch.Generator().manual_seed(0)
for _ in range(128):
    u = torch.randn(d, generator=gen)
    u = u / u.norm()
    mu = (Z.reshape(-1, d) @ u).mean()
    for g in G4:
        z = data[g][0].clone()
        z = z - ((z @ u) - mu)[..., None] * u
        rdrop[g].append(base[g] - acc(g, z))
lines += ["", "b. One of the 128 dimensions replaced by its mean in all 8 slots: accuracy drop",
          "   %-10s %8s %8s %8s %8s %8s | random directions: mean  max" % ("group", "mean", "median", "max", "dims>1pt", "dims>5pt")]
for g in G4:
    a, r = np.array(drop[g]), np.array(rdrop[g])
    lines.append("   %-10s %8.4f %8.4f %8.4f %8d %8d | %26.4f %5.4f" % (g, a.mean(), np.median(a), a.max(), (a > 0.01).sum(), (a > 0.05).sum(), r.mean(), r.max()))
top = np.argsort(-np.array(drop["shown"]) - np.array(drop["reached"]))[:8]
lines += ["   dimensions that matter most (shown + reached drop): " + ", ".join("d%d (%.3f / %.3f)" % (j, drop["shown"][j], drop["reached"][j]) for j in top)]
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
