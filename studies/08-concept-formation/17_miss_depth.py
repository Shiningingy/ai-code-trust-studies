"""Where does the network miss? Local rules vs chaining (Study 08, 2026-12-14).

Zili Luo's reading of the 20-hour network: it knows the task as good local rules plus a
way of chaining them, not as one cube. If so, its misses on rule-fixed questions should
pile up where the answer needs several shown experiments combined.

Every rule-fixed question that was not shown ("inferred" in test 1) is labelled by the
fewest shown experiments that already fix its answer:
  1 fact      one shown experiment is enough (e.g. A+p -> B moved, so B+p -> B)
  2 facts     no single experiment, but some pair of them is enough
  3+ facts    only three or more experiments together fix it
  + rewards   the experiments alone do not fix it; reward events are needed too
"Fix" is checked exactly over all 4,838,400 worlds. Relabelling stones and potions changes
nothing, so each (facts, question) pattern is computed once in canonical labels and cached.

Per checkpoint and label: accuracy, confidence, loss on the true outcome, share of misses.
Also where the network's extra loss over the oracle sits (shown / inferred by label / open),
which says how much of the training signal asks for chaining at all.

usage: python 17_miss_depth.py --ckpt E:/alchemy-s08/TF_s0.pt --ckpt ... --out file
"""
import argparse
import importlib
import itertools
import os
import pickle
import time

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", action="append", required=True)
ap.add_argument("--arch", action="append", default=None, help="one per --ckpt; default tf")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()

torch.set_num_threads(6)
t0 = time.time()
eps, labels = pickle.load(open(args.probe, "rb"))
W = orc.Worlds()
print("worlds built %.0fs" % (time.time() - t0), flush=True)
COL = [W.table[:, e] for e in range(48)]          # contiguous columns, faster filtering
COL = [np.ascontiguousarray(c) for c in COL]

cache = {}


def canon(facts, s, p):
    """Relabel stones and potions in order of first appearance (facts, then the question)."""
    sm, pm = {}, {}
    for a, b, c in facts:
        for x in (a, c):
            sm.setdefault(x, len(sm))
        pm.setdefault(b, len(pm))
    sm.setdefault(s, len(sm))
    pm.setdefault(p, len(pm))
    return tuple((sm[a], pm[b], sm[c]) for a, b, c in facts), (sm[s], pm[p])


def fixed_by(facts, s, p):
    key = canon(facts, s, p)
    r = cache.get(key)
    if r is None:
        cf, (cs, cp) = key
        m = None
        for a, b, c in cf:
            hit = COL[a * 6 + b] == c
            m = hit if m is None else (m & hit)
        out = COL[cs * 6 + cp][m]
        r = bool((out == out[0]).all())
        cache[key] = r
    return r


# ---- label every question -------------------------------------------------------------
rows = []           # (i, t, e, kind)  kind: shown / d1 / d2 / d3 / rew / open
for i, ep in enumerate(eps):
    facts = []
    b = orc.Belief(W)                      # experiments only
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kind, s_, p_ = ep["events"][t - 1]
            if kind == 0:
                o_ = orc.outcome(ep["sigma"], ep["pmap"], s_, p_)
                facts.append((s_, p_, o_))
                b.add_experiment(s_, p_, o_)
        shown = {(a, c) for a, c, _ in facts}
        po_exp = b.outcome_probs() if facts else None
        for e in range(48):
            s, p = divmod(e, 6)
            if (s, p) in shown:
                k = "shown"
            elif lab["outcome"][e].max() < 1:
                k = "open"
            elif po_exp is None or po_exp[e].max() < 1:
                k = "rew"
            elif any(fixed_by([f], s, p) for f in facts):
                k = "d1"
            elif any(fixed_by([f, g], s, p) for f, g in itertools.combinations(facts, 2)):
                k = "d2"
            else:
                k = "d3"
            rows.append((i, t, e, k))
    if i % 50 == 49:
        print("labelled %d episodes, %d patterns cached, %.0fs" % (i + 1, len(cache), time.time() - t0), flush=True)

I = np.array([r[0] for r in rows]); Tt = np.array([r[1] for r in rows]); E = np.array([r[2] for r in rows])
K = np.array([r[3] for r in rows])
O = np.array([orc.outcome(eps[i]["sigma"], eps[i]["pmap"], e // 6, e % 6) for i, e in zip(I, E)])
PO = np.array([labels[i][t]["outcome"][e] for i, t, e in zip(I, Tt, E)])
ST = np.stack([ep["st"] for ep in eps])
nll_or = -np.log(np.clip(PO[np.arange(len(K)), O], 1e-12, 1))

KINDS = [("shown", "shown"), ("d1", "inferred, 1 fact"), ("d2", "inferred, 2 facts"),
         ("d3", "inferred, 3+ facts"), ("rew", "inferred, + rewards"), ("open", "open")]
lines = ["Where does the network miss? (probe set, %d episodes, %d questions)" % (len(eps), len(K)), "",
         "questions per label: " + ", ".join("%s %d" % (n, (K == k).sum()) for k, n in KINDS), ""]

bt = train.probe_tensors(eps)
for ck, arch in zip(args.ckpt, args.arch or ["tf"] * len(args.ckpt)):
    model = build(arch)
    model.load_state_dict(torch.load(ck, map_location="cpu"))
    model.eval()
    with torch.no_grad():
        prob = model(bt)["logits"].softmax(-1).numpy()
    pq = prob[I, Tt, E]
    true_tok = ST[I, O]
    hit = pq.argmax(1) == true_tok
    conf = pq.max(1)
    nll = -np.log(np.clip(pq[np.arange(len(K)), true_tok], 1e-12, 1))
    excess = nll - nll_or
    inf = np.isin(K, ["d1", "d2", "d3", "rew"])
    lines.append(os.path.basename(ck))
    lines.append("  %-20s %7s  %6s %6s %7s  %13s  %15s" % ("label", "n", "acc", "conf", "loss", "share of", "share of extra"))
    lines.append("  %-20s %7s  %6s %6s %7s  %13s  %15s" % ("", "", "", "", "", "inferred miss", "loss vs oracle"))
    for k, n in KINDS:
        m = K == k
        if not m.any():
            continue
        sm = "%.3f" % ((~hit & m).sum() / max(1, (~hit & inf).sum())) if k in ("d1", "d2", "d3", "rew") else ""
        lines.append("  %-20s %7d  %6.3f %6.3f %7.3f  %13s  %15.3f" %
                     (n, m.sum(), hit[m].mean(), conf[m].mean(), nll[m].mean(), sm, excess[m].sum() / excess.sum()))
    lines.append("  mean extra loss per question over the oracle: %.3f" % excess.mean())
    lines.append("")
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
