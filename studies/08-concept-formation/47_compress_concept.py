"""Can the concept be collapsed to fewer dimensions? (his question, 2026-12-27: "can we somehow collapse
the dimension? as seems even if we only using totally 400 dims its totally enough.")

Script 46 found that 90% of the concept's variance sits in about 420 of 1024 directions. Variance is not
the same as what the answer head uses, so this tests it directly, on the frozen concept-only network:

1. Fit PCA on the concept z (8 x 128 = 1024 numbers, after the last event) of 3000 worlds.
2. On 1000 other worlds, keep only the top k components (z -> mean + projection onto k directions),
   feed that to the unchanged answer head, and score all 48 questions.
3. Control: a random k-dimensional subspace through the same mean.

Questions are split by the oracle (Belief over all 4.8M worlds): shown (the experiment was seen),
inferred (not shown, but the answer is certain), open (not certain). For open questions there is no
single right answer, so the score is agreement with the uncompressed concept's answer.
Also reported: how many bits the episode has revealed about the world (log2 4,838,400 - log2 alive),
as a rough size of what the concept must hold.

usage: python 47_compress_concept.py --ckpt E:/alchemy-s08/S2a_cnnotr_s0.pt --out output/stage_a/step2/47_compress_cnnotr_s0.txt
"""
import argparse
import importlib

import numpy as np
import torch

import data as D
import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--n-fit", type=int, default=3000)
ap.add_argument("--n-test", type=int, default=1000)
ap.add_argument("--out", required=True)
args = ap.parse_args()
torch.set_num_threads(6)
m = build("cn-notr")
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()
rng = np.random.default_rng(4747)


def episode():
    e = D.make_episode(rng, reward_cond="none")
    while len(e["events"]) < 1:
        e = D.make_episode(rng, reward_cond="none")
    return e


def concepts(eps_):
    out = []
    for a in range(0, len(eps_), 200):
        chunk = eps_[a:a + 200]
        with torch.no_grad():
            z = m(train.probe_tensors(chunk))["z"]
        out += [z[j, len(e["events"])] for j, e in enumerate(chunk)]
    return torch.stack(out)                                           # (n, K, d)


def answers(Z, eps_):
    """Answer tokens (n, 48) from concepts Z (n, K, d)."""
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


fit = [episode() for _ in range(args.n_fit)]
test = [episode() for _ in range(args.n_test)]
Zf = concepts(fit)
Zt = concepts(test)
n, K, d = Zt.shape
mu = Zf.reshape(len(fit), -1).mean(0)
Xf = Zf.reshape(len(fit), -1) - mu
_, _, Vt = torch.linalg.svd(Xf.double(), full_matrices=False)
V = Vt.t().float()                                                    # (1024, 1024) columns = components
Xt = Zt.reshape(n, -1) - mu

# oracle groups and truth
W = orc.Worlds()
truth = np.zeros((n, 48), np.int64)
group = np.zeros((n, 48), np.int64)                                   # 0 shown, 1 inferred, 2 open
bits = []
for i, e in enumerate(test):
    b = orc.Belief(W)
    shown = set()
    for kind, s, p in e["events"]:
        o = orc.outcome(e["sigma"], e["pmap"], s, p)
        b.add_experiment(s, p, o)
        shown.add(s * 6 + p)
    pr = b.outcome_probs()
    bits.append(np.log2(W.n) - np.log2(b.n_alive))
    for q in range(48):
        truth[i, q] = e["st"][orc.outcome(e["sigma"], e["pmap"], q // 6, q % 6)]
        group[i, q] = 0 if q in shown else (1 if pr[q].max() > 0.999 else 2)

full = answers(Zt, test)
names = ["shown", "inferred", "open"]


def score(ans):
    row = []
    for g in range(3):
        mk = group == g
        row.append((ans[mk] == truth[mk]).mean() if g < 2 else (ans[mk] == full[mk]).mean())
    row.append((ans == full).mean())
    return row


lines = ["Collapsing the concept: %s" % args.ckpt,
         "fit %d worlds, test %d worlds, episodes of 1-20 experiments, no rewards" % (len(fit), n),
         "questions: shown %d, inferred %d, open %d" % tuple(int((group == g).sum()) for g in range(3)),
         "bits revealed about the world per episode: mean %.1f, median %.1f (of %.1f)" % (
             np.mean(bits), np.median(bits), np.log2(W.n)),
         "",
         "shown / inferred = right vs truth; open = same as uncompressed; all = same as uncompressed",
         "%6s | %-34s | %-34s" % ("k", "PCA top k: shown inferred open all", "random k: shown inferred open all")]
r0 = score(full)
lines.append("%6s | %s" % ("full", "  ".join("%.3f" % v for v in r0)))
g = torch.Generator().manual_seed(7)
for k in (4, 8, 16, 32, 64, 96, 128, 192, 256, 400, 512, 768):
    P = V[:, :k]
    a_pca = answers((mu + (Xt @ P) @ P.t()).view(n, K, d), test)
    Q, _ = torch.linalg.qr(torch.randn(K * d, k, generator=g))
    a_rnd = answers((mu + (Xt @ Q) @ Q.t()).view(n, K, d), test)
    lines.append("%6d | %-34s | %-34s" % (k, "  ".join("%.3f" % v for v in score(a_pca)),
                                          "  ".join("%.3f" % v for v in score(a_rnd))))
    print(lines[-1], flush=True)
lines.append("mean only (k=0): " + "  ".join("%.3f" % v for v in score(answers(mu.expand(n, -1).reshape(n, K, d), test))))
open(args.out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
