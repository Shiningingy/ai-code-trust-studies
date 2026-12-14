"""Concept dictionary + sparse autoencoder: known and unexpected concepts (Study 08, 2026-12-14).

Zili Luo's concept-space idea, steps 1-2 (PLAN.md, 2026-12-14):
  1. a hand-made dictionary of concepts the task has (below);
  2. map the network's inner vectors onto it; what the dictionary does not explain is a
     candidate unexpected concept.
Step 2 uses a sparse autoencoder (SAE): it rewrites each inner vector as a few active
features out of many, learned without any labels. Each feature is then matched against
every dictionary concept; a feature that matches none is "unexpected".

Inner vectors: the decoder state of a question "stone s + potion p" after decoder layer 1
(where the causal edit, 19_causal_edit.py, found the cube code). SAE trained on fresh
episodes, features matched on the labelled probe set.

Dictionary (per question at step t; symbols are redrawn every episode, so concepts are
about roles and the world, never about tokens):
  shown          this experiment was already shown
  fixed          the oracle knows the answer (shown or inferred)
  inferred       fixed but not shown
  open           not fixed
  moves          the potion really moves the stone (true world)
  moves & fixed, stays & fixed
  stone seen     stone s took part in an event so far
  potion seen    potion p was used so far
  raises         potion p pushes towards the +1 side (moving raises the reward level)
  on p's side    stone s already sits on the side potion p pushes to (= stays)
  level s = k    reward level of stone s (its corner's number of +1 coordinates), k = 0..3
  level out = k  reward level of the true outcome
  reward of s shown   a reward event for stone s was shown
  early / late   fewer than 7 events / 13 or more
Match score of feature f with concept c: AUROC of f's activation for c vs not c, folded so
0.5 = unrelated, 1 = perfect. A feature is explained if its best score is >= 0.85.
"""
import argparse
import importlib
import os
import pickle
import time

import numpy as np
import torch
from scipy.stats import rankdata

import data as D
import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--layer", type=int, default=1, help="decoder layer whose output is read (1 or 2)")
ap.add_argument("--train-eps", type=int, default=4000)
ap.add_argument("--feats", type=int, default=1024)
ap.add_argument("--l1", type=float, action="append", default=None)
ap.add_argument("--threshold", type=float, default=0.85)
ap.add_argument("--out", default=None)
ap.add_argument("--tag", default="", help="suffix for the saved SAE and feature files, e.g. _2048 (default: none)")
ap.add_argument("--seed", type=int, default=0)
args = ap.parse_args()
l1s = args.l1 or [1.0, 3.0, 10.0]
torch.set_num_threads(8)
torch.manual_seed(args.seed)
t0 = time.time()

model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()


@torch.no_grad()
def dec_states(eps):
    """Yields (states (n, T+1, 48, d) after decoder layer args.layer, event counts), 100 episodes at a time."""
    for c in range(0, len(eps), 100):
        bt = train.probe_tensors(eps[c:c + 100])
        B, T = bt["typ"].shape
        e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
        h = model.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
        q = model.q_mlp(torch.cat([model.stone(bt["qs"]), model.potion(bt["qp"])], -1)).reshape(B, (T + 1) * 48, -1)
        step = torch.arange(T + 1).repeat_interleave(48)
        qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
        for blk in model.dec[:args.layer]:
            q = blk(q, h, qmask)
        yield q.reshape(B, T + 1, 48, -1).numpy(), [len(ep["events"]) for ep in eps[c:c + 100]]


# ---------- SAE training data: fresh episodes, 8 random questions per real step ----------
rng = np.random.default_rng(123)
tr_eps = [D.make_episode(rng) for _ in range(args.train_eps)]
X = []
for arr, lens in dec_states(tr_eps):
    for b, L in enumerate(lens):
        for t in range(L + 1):
            X.append(arr[b, t, rng.choice(48, 8, replace=False)])
X = np.concatenate(X).astype(np.float32)
mu, sd = X.mean(0), X.std() + 1e-6
X = torch.from_numpy((X - mu) / sd)
print("SAE training vectors %d (%.0fs)" % (len(X), time.time() - t0), flush=True)


class SAE(torch.nn.Module):
    def __init__(self, d, m):
        super().__init__()
        self.enc = torch.nn.Linear(d, m)
        self.dec = torch.nn.Parameter(torch.randn(m, d) / np.sqrt(d))
        self.b = torch.nn.Parameter(torch.zeros(d))

    def codes(self, x):
        return torch.relu(self.enc(x - self.b))

    def forward(self, x):
        a = self.codes(x)
        Wd = self.dec / self.dec.norm(dim=1, keepdim=True)
        return a @ Wd + self.b, a


def fit(l1, epochs=12):
    sae = SAE(X.shape[1], args.feats)
    opt = torch.optim.Adam(sae.parameters(), lr=1e-3)
    perm_rng = torch.Generator().manual_seed(args.seed)
    for ep in range(epochs):
        for idx in torch.randperm(len(X), generator=perm_rng).split(1024):
            x = X[idx]
            xh, a = sae(x)
            loss = ((xh - x) ** 2).sum(1).mean() + l1 * a.sum(1).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
    with torch.no_grad():
        xh, a = sae(X[:50000])
        fvu = ((xh - X[:50000]) ** 2).sum() / ((X[:50000] - X[:50000].mean(0)) ** 2).sum()
        l0 = (a > 0).float().sum(1).mean()
        live = ((a > 0).float().mean(0) > 1e-3).sum()
    return sae, float(fvu), float(l0), int(live)


lines = ["Concept dictionary + sparse autoencoder on %s, decoder layer %d" % (os.path.basename(args.ckpt), args.layer), "",
         "SAE: %d features, trained on %d vectors from %d fresh episodes" % (args.feats, len(X), args.train_eps), ""]
fits = []
for l1 in l1s:
    sae, fvu, l0, live = fit(l1)
    fits.append((l1, sae, fvu, l0, live))
    lines.append("  L1 %-5g  unexplained variance %.3f  active features per vector %.1f  live features %d" % (l1, fvu, l0, live))
    print(lines[-1], "(%.0fs)" % (time.time() - t0), flush=True)
# keep the sparsest fit that still explains >= 85% of the variance
ok = [f for f in fits if f[2] <= 0.15]
l1, sae, fvu, l0, live = min(ok, key=lambda f: f[3]) if ok else min(fits, key=lambda f: f[2])
lines += ["  used: L1 %g" % l1, ""]

# ---------- probe set: vectors and dictionary labels ----------
eps, labels = pickle.load(open(args.probe, "rb"))
V, C = [], {}
names = ["shown", "fixed", "inferred", "open", "moves", "moves & fixed", "stays & fixed", "stone seen", "potion seen",
         "raises", "reward of s shown", "early (<7 events)", "late (13+ events)"] + \
        ["level s = %d" % k for k in range(4)] + ["level out = %d" % k for k in range(4)]
for n in names:
    C[n] = []
chunks = dec_states(eps)
i = 0
for arr, lens in chunks:
    for b, L in enumerate(lens):
        ep = eps[i]
        shown, s_seen, p_seen, r_seen = set(), set(), set(), set()
        for t in range(L + 1):
            if t > 0:
                kind, s_, p_ = ep["events"][t - 1]
                s_seen.add(s_)
                if kind == 0:
                    shown.add((s_, p_))
                    p_seen.add(p_)
                    s_seen.add(orc.outcome(ep["sigma"], ep["pmap"], s_, p_))
                else:
                    r_seen.add(s_)
            V.append(arr[b, t])
            po = labels[i][t]["outcome"]
            for e in range(48):
                s, p = divmod(e, 6)
                o = orc.outcome(ep["sigma"], ep["pmap"], s, p)
                fx = po[e].max() == 1
                sh = (s, p) in shown
                mv = o != s
                lv, lo = orc.level(ep["sigma"], s), orc.level(ep["sigma"], o)
                vals = [sh, fx, fx and not sh, not fx, mv, mv and fx, (not mv) and fx, s in s_seen, p in p_seen,
                        int(ep["pmap"][p]) % 2 == 1, s in r_seen, t < 7, t >= 13] + \
                       [lv == k for k in range(4)] + [lo == k for k in range(4)]
                for n, v in zip(names, vals):
                    C[n].append(v)
        i += 1
V = torch.from_numpy(((np.concatenate(V).astype(np.float32)) - mu) / sd)
C = {n: np.array(v) for n, v in C.items()}
with torch.no_grad():
    A = torch.cat([sae.codes(V[k:k + 50000]) for k in range(0, len(V), 50000)]).numpy()
freq = (A > 0).mean(0)
live_f = np.flatnonzero(freq > 1e-3)
print("probe vectors %d, live features %d (%.0fs)" % (len(V), len(live_f), time.time() - t0), flush=True)

# AUROC of every live feature for every concept
score = np.zeros((len(live_f), len(names)))
for j, f in enumerate(live_f):
    r = rankdata(A[:, f])
    for k, n in enumerate(names):
        pos = C[n]
        npos, nneg = pos.sum(), (~pos).sum()
        if npos == 0 or nneg == 0:
            score[j, k] = 0.5
            continue
        au = (r[pos].sum() - npos * (npos + 1) / 2) / (npos * nneg)
        score[j, k] = max(au, 1 - au)
best = score.max(1)
arg = score.argmax(1)
expl = best >= args.threshold
lines.append("Live features (active on >= 0.1%% of probe vectors): %d" % len(live_f))
lines.append("  explained by a dictionary concept (best match >= %.2f): %d" % (args.threshold, expl.sum()))
lines.append("  unexplained (candidate unexpected concepts): %d" % (~expl).sum())
lines.append("  share of all feature activity in unexplained features: %.3f" %
             (A[:, live_f[~expl]].sum() / A[:, live_f].sum()))
lines.append("")
lines.append("Per concept: best-matching feature and how many features match it (>= %.2f)" % args.threshold)
for k, n in enumerate(names):
    lines.append("  %-20s best %.3f   features %d" % (n, score[:, k].max(), (arg[expl] == k).sum()))
lines.append("")
lines.append("Unexplained features, most active first: frequency, best match (concept), and what is true when it fires")
lines.append("  %-5s %6s %-28s | %s" % ("feat", "freq", "best match", "share of firing vectors that are: shown / fixed / moves / late / stone seen / level s 0,1,2,3"))
order = np.argsort(-A[:, live_f].sum(0))
shown_n = 0
for j in order:
    if expl[j]:
        continue
    f = live_f[j]
    on = A[:, f] > 0
    w = A[on, f]
    def sh(n):
        return (C[n][on] * w).sum() / w.sum()
    lines.append("  %-5d %6.3f %-28s | %.2f / %.2f / %.2f / %.2f / %.2f / %.2f,%.2f,%.2f,%.2f" %
                 (f, freq[f], "%.3f (%s)" % (best[j], names[arg[j]]), sh("shown"), sh("fixed"), sh("moves"),
                  sh("late (13+ events)"), sh("stone seen"), sh("level s = 0"), sh("level s = 1"), sh("level s = 2"), sh("level s = 3")))
    shown_n += 1
    if shown_n >= 25:
        break
lines.append("")
lines.append("Base rates on the probe set: " + ", ".join("%s %.2f" % (n, C[n].mean()) for n in
                                                       ("shown", "fixed", "moves", "late (13+ events)", "stone seen")))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
np.savez_compressed(os.path.join(os.path.dirname(args.out or "."), "20_sae_features%s.npz" % args.tag),
                    live=live_f, score=score, names=np.array(names), freq=freq)
torch.save({"sae": sae.state_dict(), "mu": mu, "sd": sd, "l1": l1}, r"E:\alchemy-s08\sae_dec%d%s.pt" % (args.layer, args.tag))
