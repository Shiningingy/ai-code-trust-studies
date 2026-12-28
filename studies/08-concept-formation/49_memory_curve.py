"""His memory curve (2026-12-27): "memorize -> find a local rule -> find global rule and the space using is
like increasing rapidly (hard memory) -> increasing or decreasing (local rule find out) -> decreasing to a
spot (global rule found) (-> increasing memory for specific outlier cases)."

Measured on snapshots of one cn-notr training run (S2e_curve_s0_mXXXX.pt, every few minutes). For each
snapshot, on the same worlds:
  - accuracy: shown / inferred (certain, not shown), oracle groups
  - space used by the concept: PCA components for 90% of the variance, participation ratio
  - compressibility: answers kept (same as uncompressed) when the concept is cut to its top k PCA
    directions, k = 64 / 128 / 256 / 400
Prediction (his): space rises, then falls when the rule is found, then rises a little.

usage: python 49_memory_curve.py --glob "E:/alchemy-s08/S2e_curve_s0_m*.pt" --out output/stage_a/step2/49_memory_curve_s0.txt
"""
import argparse
import glob
import importlib
import re

import numpy as np
import torch

import data as D
import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--glob", required=True)
ap.add_argument("--n-fit", type=int, default=2000)
ap.add_argument("--n-test", type=int, default=600)
ap.add_argument("--out", required=True)
args = ap.parse_args()
torch.set_num_threads(6)
rng = np.random.default_rng(4949)


def episode():
    e = D.make_episode(rng, reward_cond="none")
    while len(e["events"]) < 1:
        e = D.make_episode(rng, reward_cond="none")
    return e


fit = [episode() for _ in range(args.n_fit)]
test = [episode() for _ in range(args.n_test)]
W = orc.Worlds()
truth = np.zeros((len(test), 48), np.int64)
group = np.zeros((len(test), 48), np.int64)
for i, e in enumerate(test):
    b = orc.Belief(W)
    shown = set()
    for kind, s, p in e["events"]:
        b.add_experiment(s, p, orc.outcome(e["sigma"], e["pmap"], s, p))
        shown.add(s * 6 + p)
    pr = b.outcome_probs()
    for q in range(48):
        truth[i, q] = e["st"][orc.outcome(e["sigma"], e["pmap"], q // 6, q % 6)]
        group[i, q] = 0 if q in shown else (1 if pr[q].max() > 0.999 else 2)
del W


def concepts(m, eps_):
    out = []
    for a in range(0, len(eps_), 200):
        chunk = eps_[a:a + 200]
        with torch.no_grad():
            z = m(train.probe_tensors(chunk))["z"]
        out += [z[j, len(e["events"])] for j, e in enumerate(chunk)]
    return torch.stack(out)


def answers(m, Z, eps_):
    s = np.repeat(np.arange(8), 6)
    p = np.tile(np.arange(6), 8)
    res = []
    for a in range(0, len(eps_), 100):
        ch = eps_[a:a + 100]
        qs = torch.tensor(np.concatenate([e["st"][s] for e in ch]))
        qp = torch.tensor(np.concatenate([e["pt"][p] for e in ch]))
        with torch.no_grad():
            x = m.q_mlp(torch.cat([m.stone(qs), m.potion(qp)], -1))[:, None]
            zz = Z[a:a + 100].repeat_interleave(48, 0)
            for blk in m.a_blk:
                x = blk(x, zz)
            res.append((m.out(x[:, 0]) @ m.stone.weight.t()).argmax(-1).view(len(ch), 48).numpy())
    return np.concatenate(res)


files = sorted(glob.glob(args.glob), key=lambda f: int(re.search(r"_m(\d+)\.pt$", f).group(1)))
KS = (64, 128, 256, 400)
lines = ["His memory curve: %d snapshots of %s" % (len(files), args.glob),
         "test %d worlds (shown %d, inferred %d, open %d questions); PCA fitted on %d other worlds" % (
             len(test), (group == 0).sum(), (group == 1).sum(), (group == 2).sum(), len(fit)),
         "",
         "%6s | %6s %8s | %6s %6s | %s" % ("min", "shown", "inferred", "PCA90", "PR",
                                          "  ".join("keep@%d" % k for k in KS))]
rows = []
for f in files:
    mins = int(re.search(r"_m(\d+)\.pt$", f).group(1))
    m = build("cn-notr")
    m.load_state_dict(torch.load(f, map_location="cpu"))
    m.eval()
    Zf, Zt = concepts(m, fit), concepts(m, test)
    n, K, d = Zt.shape
    mu = Zf.reshape(len(fit), -1).mean(0)
    Xf = Zf.reshape(len(fit), -1) - mu
    _, sv, Vt = torch.linalg.svd(Xf.double(), full_matrices=False)
    var = (sv ** 2 / (sv ** 2).sum()).numpy()
    pca90 = int(np.searchsorted(np.cumsum(var), 0.9) + 1)
    pr = float(1 / (var ** 2).sum())
    V = Vt.t().float()
    full = answers(m, Zt, test)
    acc = [(full[group == g] == truth[group == g]).mean() for g in (0, 1)]
    Xt = Zt.reshape(n, -1) - mu
    keep = []
    for k in KS:
        P = V[:, :k]
        keep.append((answers(m, (mu + (Xt @ P) @ P.t()).view(n, K, d), test) == full).mean())
    rows.append(dict(min=mins, shown=acc[0], inferred=acc[1], pca90=pca90, pr=pr, keep=keep))
    lines.append("%6d | %6.3f %8.3f | %6d %6.1f | %s" % (mins, acc[0], acc[1], pca90, pr,
                                                       "  ".join("%7.3f" % v for v in keep)))
    print(lines[-1], flush=True)
lines += ["", "PCA90 = components for 90% of the concept's variance (of 1024); PR = participation ratio;",
          "keep@k = share of answers unchanged when the concept is cut to its top k PCA directions.",
          "Minutes map to batches through the run's log (S2e_curve_s0.log)."]
open(args.out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
