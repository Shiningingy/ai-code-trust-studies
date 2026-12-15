"""What do the sparse-autoencoder features mean? Second matching pass (Study 08, 2026-12-14).

20_concept_dictionary.py matched features to concepts by AUROC and found none: AUROC
punishes a narrow feature that marks only part of a concept (feature 370 fires almost only
on "shown, and the stone stays", yet scored 0.73 for "shown"). Here a feature MEANS concept c
if, weighted by its activation, c is true when it fires at least --precision of the time
(default 0.9), and c is not common anyway (base rate <= 0.5). The dictionary now also
holds token identity (which stone / potion symbol the question is about, which stone token
is the true answer; the network must carry these, since it answers with a token) and every
AND of two concepts.

Feature kinds:
Each feature gets its most specific meaning (highest lift over the base rate among those
that pass). Token concepts include the network's own top answer ("predicted token"), and
stone-token x potion-token pairs (one particular experiment).
  token        its meaning involves a symbol (a token concept, alone or in a pair)
  role/world   its meaning uses only task concepts (shown, fixed, moves, level, ...)
  unexplained  no concept or pair reaches the precision: candidate unexpected concepts
Uses the SAE saved by 20_concept_dictionary.py.
"""
import argparse
import importlib
import itertools
import os
import pickle

import numpy as np
import torch

import oracle as orc
from data import POTION_POOL, STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--sae", default=r"E:\alchemy-s08\sae_dec1.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--layer", type=int, default=1)
ap.add_argument("--precision", type=float, default=0.9)
ap.add_argument("--out", default=None)
ap.add_argument("--tag", default="", help="suffix for the saved groups file, e.g. _2048")
args = ap.parse_args()
torch.set_num_threads(8)

model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()


class SAE(torch.nn.Module):
    def __init__(self, d, m):
        super().__init__()
        self.enc = torch.nn.Linear(d, m)
        self.dec = torch.nn.Parameter(torch.randn(m, d) / np.sqrt(d))
        self.b = torch.nn.Parameter(torch.zeros(d))

    def codes(self, x):
        return torch.relu(self.enc(x - self.b))


ck = torch.load(args.sae, map_location="cpu", weights_only=False)
m_, d_ = ck["sae"]["dec"].shape
sae = SAE(d_, m_)
sae.load_state_dict(ck["sae"])
mu, sd = ck["mu"], ck["sd"]

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
with torch.no_grad():
    B, T = bt["typ"].shape
    e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
    h = model.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
    q = model.q_mlp(torch.cat([model.stone(bt["qs"]), model.potion(bt["qp"])], -1)).reshape(B, (T + 1) * 48, -1)
    step = torch.arange(T + 1).repeat_interleave(48)
    qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
    for blk in model.dec[:args.layer]:
        q = blk(q, h, qmask)
    S = q.reshape(B, T + 1, 48, -1).numpy()
    TOP = model(bt)["logits"].argmax(-1).numpy()                     # (B, T+1, 48) network's top answer token

TASK = ["shown", "fixed", "inferred", "open", "moves", "stays", "stone seen", "stone unseen", "potion seen",
        "potion unseen", "raises", "lowers", "reward of s shown", "early (<7 events)", "late (13+ events)"] + \
       ["level s = %d" % k for k in range(4)] + ["level out = %d" % k for k in range(4)]
TOK = ["stone token %d" % k for k in range(STONE_POOL)] + ["potion token %d" % k for k in range(POTION_POOL)] + \
      ["answer token %d" % k for k in range(STONE_POOL)] + ["predicted token %d" % k for k in range(STONE_POOL)]
V, rows = [], []
for i, ep in enumerate(eps):
    L = len(ep["events"])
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
        V.append(S[i, t])
        po = labels[i][t]["outcome"]
        for e_ in range(48):
            s, p = divmod(e_, 6)
            o = orc.outcome(ep["sigma"], ep["pmap"], s, p)
            fx, sh, mv = po[e_].max() == 1, (s, p) in shown, o != s
            lv, lo = orc.level(ep["sigma"], s), orc.level(ep["sigma"], o)
            up = int(ep["pmap"][p]) % 2 == 1
            task = [sh, fx, fx and not sh, not fx, mv, not mv, s in s_seen, s not in s_seen, p in p_seen, p not in p_seen,
                    up, not up, s in r_seen, t < 7, t >= 13] + [lv == k for k in range(4)] + [lo == k for k in range(4)]
            rows.append((task, int(ep["st"][s]), int(ep["pt"][p]), int(ep["st"][o]), int(TOP[i, t, e_])))
V = torch.from_numpy((np.concatenate(V).astype(np.float32) - mu) / sd)
with torch.no_grad():
    A = torch.cat([sae.codes(V[k:k + 50000]) for k in range(0, len(V), 50000)]).numpy()
N = len(A)
Ct = np.array([r[0] for r in rows], bool)                                        # (N, task)
st_tok = np.array([r[1] for r in rows]); pt_tok = np.array([r[2] for r in rows]); an_tok = np.array([r[3] for r in rows]); pr_tok = np.array([r[4] for r in rows])
Ck = np.concatenate([st_tok[:, None] == np.arange(STONE_POOL), pt_tok[:, None] == np.arange(POTION_POOL),
                     an_tok[:, None] == np.arange(STONE_POOL), pr_tok[:, None] == np.arange(STONE_POOL)], 1)                # (N, tokens)
freq = (A > 0).mean(0)
live = np.flatnonzero(freq > 1e-3)
Al = A[:, live]
wsum = Al.sum(0)


def precision(Cm):
    """(features, concepts) activation-weighted share of firing on which the concept holds."""
    return (Al.T @ Cm.astype(np.float32)) / wsum[:, None]


# candidates: task singles, token singles, task x task pairs, task x token pairs
cands, names, kinds, base = [], [], [], []
def add(vec, name, kind):
    br = vec.mean()
    if 0 < br <= 0.5:
        cands.append(vec); names.append(name); kinds.append(kind); base.append(br)
for k, n in enumerate(TASK):
    add(Ct[:, k], n, "role/world")
for k, n in enumerate(TOK):
    add(Ck[:, k], n, "token")
for a, b in itertools.combinations(range(len(TASK)), 2):
    add(Ct[:, a] & Ct[:, b], TASK[a] + " & " + TASK[b], "role/world")
for a in range(len(TASK)):
    for b in range(len(TOK)):
        v = Ct[:, a] & Ck[:, b]
        if v.any():
            add(v, TASK[a] + " & " + TOK[b], "token")
for a in range(STONE_POOL):                                          # which experiment, by its two symbols
    for b in range(POTION_POOL):
        v = (st_tok == a) & (pt_tok == b)
        if v.any():
            add(v, "stone token %d & potion token %d" % (a, b), "token")
base = np.array(base)
P = np.zeros((len(live), len(cands)), np.float32)
for c0 in range(0, len(cands), 300):
    P[:, c0:c0 + 300] = precision(np.stack(cands[c0:c0 + 300], 1))
# prefer the simplest meaning: single concepts first, then pairs; within, the highest lift
single = np.array([" & " not in n for n in names])
meaning, kind_of = [], []
for j in range(len(live)):
    ok = P[j] >= args.precision
    if (ok & single).any():
        pick = np.flatnonzero(ok & single)
    elif ok.any():
        pick = np.flatnonzero(ok)
    else:
        meaning.append(None); kind_of.append("unexplained")
        continue
    allok = np.flatnonzero(ok)
    best = allok[np.argmax(P[j, allok] / base[allok])]               # most specific meaning
    meaning.append(best); kind_of.append(kinds[best])
kind_of = np.array(kind_of)
act = Al.sum(0)

lines = ["What do the SAE features mean? %s, decoder layer %d, %d probe vectors" % (os.path.basename(args.ckpt), args.layer, N),
         "A feature means concept c if c holds on >= %.0f%% of its (activation-weighted) firing; c rarer than 50%%." % (100 * args.precision),
         "Dictionary: %d task concepts, %d token concepts, and every AND of two (task x task, task x token): %d candidates" %
         (len(TASK), len(TOK), len(cands)), ""]
lines.append("Live features: %d" % len(live))
for k in ("token", "role/world", "unexplained"):
    m = kind_of == k
    lines.append("  %-12s %4d features, %.3f of all feature activity" % (k, m.sum(), act[m].sum() / act.sum()))
lines.append("")
for k in ("role/world", "unexplained", "token"):
    lines.append("%s features, most active first (frequency; meaning, precision, base rate)" % k)
    shown_n = 0
    for j in np.argsort(-act):
        if kind_of[j] != k:
            continue
        f = live[j]
        if meaning[j] is None:
            top = np.argsort(-(P[j] / base))[:2]
            desc = "closest: " + "; ".join("%s %.2f (base %.2f)" % (names[c], P[j, c], base[c]) for c in top)
        else:
            c = meaning[j]
            desc = "%s  %.2f (base %.3f)" % (names[c], P[j, c], base[c])
        lines.append("  %-5d %6.3f  %s" % (f, freq[f], desc))
        shown_n += 1
        if shown_n >= (40 if k != "token" else 15):
            break
    lines.append("")
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
grp = np.array([("fixed" if (kind_of[j] == "role/world" and names[meaning[j]].startswith("fixed")) else kind_of[j])
                for j in range(len(live))])
np.savez(os.path.join(os.path.dirname(args.out or "."), "21_feature_groups%s.npz" % args.tag), live=live, group=grp)
