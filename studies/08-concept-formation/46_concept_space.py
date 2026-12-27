"""The space of concepts z (his question, 2026-12-27: the world is aggregated in z; can we manipulate it?
are some parts always dependent?). Concept-only network cn-notr; worlds of 12+ experiments, no
rewards, concept after the last event.

a. How many dimensions are used: PCA of the flattened concept (8 x 128 = 1024) over 3000 worlds.
b. Do slots depend on each other: predict each slot from the other 7 with ridge regression
   (held-out R^2), and from one other slot.
c. Editing by vector arithmetic. Worlds A and B share the same symbols. The edit T swaps the tokens of
   two stones (or of two potions) in an episode: the same events, but two symbols trade meaning, which
   is a different world at the token level. delta = z(T A) - z(A). Then z(B) + delta: does the answer
   head now answer like T B? Counted on questions where B and T B differ. Controls: delta from a
   different swap; delta = 0.

usage: python 46_concept_space.py --ckpt E:/alchemy-s08/S2a_cnnotr_s0.pt
"""
import argparse
import importlib

import numpy as np
import torch

import data as D
import oracle as orc
from data import STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--n", type=int, default=3000)
ap.add_argument("--n-edit", type=int, default=400)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
m = build("cn-notr")
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()
rng = np.random.default_rng(4242)
lines = ["The space of concepts: %s" % args.ckpt, ""]


def long_episode():
    e = D.make_episode(rng, reward_cond="none")
    while len(e["events"]) < 12:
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


# ---- a. PCA ----
eps = [long_episode() for _ in range(args.n)]
Z = concepts(eps)
n, K, d = Z.shape
X = Z.reshape(n, -1).numpy().astype(np.float64)
X = X - X.mean(0)
sv = np.linalg.svd(X, compute_uv=False)
var = sv ** 2 / (sv ** 2).sum()
cum = np.cumsum(var)
lines += ["a. PCA of the concept (1024 numbers) over %d worlds" % n,
          "   components for 50%% / 80%% / 90%% / 95%% / 99%% of the variance: %s" % " / ".join(
              str(int(np.searchsorted(cum, q) + 1)) for q in (0.5, 0.8, 0.9, 0.95, 0.99)),
          "   share of the first 10 components: " + " ".join("%.3f" % v for v in var[:10]),
          "   participation ratio (effective dimensions): %.1f" % (1 / (var ** 2).sum())]
for k in range(K):
    Xk = Z[:, k].numpy().astype(np.float64)
    Xk = Xk - Xk.mean(0)
    s = np.linalg.svd(Xk, compute_uv=False) ** 2
    s = s / s.sum()
    lines.append("   slot %d alone: 90%% of its variance in %d of 128 dimensions" % (k, int(np.searchsorted(np.cumsum(s), 0.9) + 1)))


# ---- b. slot dependence ----
def ridge_r2(Xtr, Ytr, Xte, Yte, lam=1.0):
    mx, my = Xtr.mean(0), Ytr.mean(0)
    A = Xtr - mx
    W = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ (Ytr - my))
    P = (Xte - mx) @ W + my
    return 1 - ((Yte - P) ** 2).sum() / ((Yte - Yte.mean(0)) ** 2).sum()


tr, te = slice(0, int(0.8 * n)), slice(int(0.8 * n), n)
Zn = Z.numpy().astype(np.float64)
lines += ["", "b. Predicting one slot from the others (ridge regression, held-out R^2; 1 = fully determined)"]
best_one = []
for k in range(K):
    others = [j for j in range(K) if j != k]
    Xo = Zn[:, others].reshape(n, -1)
    r_all = ridge_r2(Xo[tr], Zn[tr, k], Xo[te], Zn[te, k])
    r_one = max(ridge_r2(Zn[tr, j], Zn[tr, k], Zn[te, j], Zn[te, k]) for j in others)
    lines.append("   slot %d: from the other 7  %.3f   from the best single other slot  %.3f" % (k, r_all, r_one))


# ---- c. editing by arithmetic ----
def answers(z, st, pt):
    qs = torch.tensor([int(st[s]) for s in range(8) for p in range(6)])
    qp = torch.tensor([int(pt[p]) for s in range(8) for p in range(6)])
    with torch.no_grad():
        x = m.q_mlp(torch.cat([m.stone(qs), m.potion(qp)], -1))[:, None]
        zz = z[None].expand(48, -1, -1)
        for blk in m.a_blk:
            x = blk(x, zz)
        return (m.out(x[:, 0]) @ m.stone.weight.t()).argmax(-1).numpy()


def truth_tokens(e, st, pt):
    """Outcome token for each question (stone token st[s], potion token pt[p]) in episode e."""
    s_of = {int(x): k for k, x in enumerate(e["st"])}
    p_of = {int(x): k for k, x in enumerate(e["pt"])}
    out = []
    for s in range(8):
        for p in range(6):
            o = orc.outcome(e["sigma"], e["pmap"], s_of[int(st[s])], p_of[int(pt[p])])
            out.append(int(e["st"][o]))
    return np.array(out)


def swapped(e, kind, i, j):
    e = dict(e)
    key = "st" if kind == "stone" else "pt"
    arr = np.array(e[key]).copy()
    arr[i], arr[j] = arr[j], arr[i]
    e[key] = arr
    return e


res = {}
for kind in ("stone", "potion"):
    c = {"edit": [0, 0, 0], "other swap": [0, 0, 0], "no edit": [0, 0, 0]}
    for _ in range(args.n_edit):
        A = long_episode()
        B = dict(long_episode(), st=A["st"], pt=A["pt"], rt=A["rt"])
        npos = 8 if kind == "stone" else 6
        i, j = rng.choice(npos, 2, replace=False)
        i2, j2 = rng.choice(npos, 2, replace=False)
        while {i2, j2} == {i, j}:
            i2, j2 = rng.choice(npos, 2, replace=False)
        TA, TB, TA2 = swapped(A, kind, i, j), swapped(B, kind, i, j), swapped(A, kind, i2, j2)
        zA, zB, zTA, zTA2 = concepts([A, B, TA, TA2])
        tB, tTB = truth_tokens(B, A["st"], A["pt"]), truth_tokens(TB, A["st"], A["pt"])
        diff = tB != tTB
        if diff.sum() == 0:
            continue
        for name, delta in (("edit", zTA - zA), ("other swap", zTA2 - zA), ("no edit", torch.zeros_like(zA))):
            a = answers(zB + delta, A["st"], A["pt"])
            c[name][0] += diff.sum()
            c[name][1] += (a == tTB)[diff].sum()
            c[name][2] += (a == tB)[diff].sum()
    res[kind] = c
lines += ["", "c. Editing by arithmetic: z(B) + [z(swap A) - z(A)]. Questions where B and swap-B differ (%d world pairs)" % args.n_edit,
          "   %-8s %-12s %14s %14s" % ("swap of", "delta", "= swapped B", "= B unchanged")]
for kind in ("stone", "potion"):
    for name in ("edit", "other swap", "no edit"):
        nn_, a1, a2 = res[kind][name]
        lines.append("   %-8s %-12s %14.3f %14.3f" % (kind, name, a1 / nn_, a2 / nn_))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
