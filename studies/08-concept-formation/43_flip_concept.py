"""Flip the concept (his question, 2026-12-27), concept-only network cn-notr.

a. Negate: z -> -z, and z -> 2*mean - z (flip around the average concept). Answer accuracy per question
   group, and how often the answer is "the asked stone stays".
b. Swap in another world's concept. 300 worlds of 12+ experiments, concept after the last event:
     other world, same symbols   e3 shares e1's symbols but has a different chemistry: ask e1's 48
                                 questions with e3's concept. Do the answers follow e3's world or e1's?
     same world, new symbols     e2 is e1 with redrawn symbols: ask e1's questions (e1's tokens) with e2's
                                 concept. A symbol-free concept would still answer e1's world correctly.

usage: python 43_flip_concept.py --ckpt E:/alchemy-s08/S2a_cnnotr_s0.pt
"""
import argparse
import collections
import importlib
import pickle

import numpy as np
import torch

import data as D
import derive as DV
import explain_data as XD
import oracle as orc
from data import STONE_POOL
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


def answer_tok(zr, qs, qp):
    with torch.no_grad():
        x = m.q_mlp(torch.cat([m.stone(qs), m.potion(qp)], -1))[:, None]
        for blk in m.a_blk:
            x = blk(x, zr)
        return (m.out(x[:, 0]) @ m.stone.weight.t()).argmax(-1).numpy()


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
zmean = Z.reshape(-1, K, d).mean(0)
lines = ["Flipping the concept: %s" % args.ckpt, "",
         "a. Negated concept: answer accuracy (open: a possible outcome) / share answering 'the asked stone stays'",
         "   %-10s %18s %18s %18s" % ("group", "normal", "-z", "2*mean - z")]
for g in G4:
    items = [groups[g][j] for j in rng.permutation(len(groups[g]))[:args.n]]
    zr = torch.stack([Z[i, t] for i, t, _, _ in items])
    qs = torch.tensor([int(eps[i]["st"][s]) for i, _, s, _ in items])
    qp = torch.tensor([int(eps[i]["pt"][p]) for i, _, _, p in items])
    cells = []
    for zz in (zr, -zr, 2 * zmean - zr):
        tok = answer_tok(zz, qs, qp)
        ok = stay = 0
        for j, (i, t, s, p) in enumerate(items):
            t2i = {int(x): k for k, x in enumerate(eps[i]["st"])}
            a = t2i.get(int(tok[j]))
            po = labels[i][t]["outcome"][s * 6 + p]
            ok += (a is not None and po[a] > 0) if po.max() < 1 else a == orc.outcome(eps[i]["sigma"], eps[i]["pmap"], s, p)
            stay += a == s
        cells.append("%8.3f / %5.3f" % (ok / len(items), stay / len(items)))
    lines.append("   %-10s %18s %18s %18s" % ((g,) + tuple(cells)))

# b. swap in another world's concept
srng = np.random.default_rng(1357)


def long_episode():
    e = D.make_episode(srng, reward_cond="none")
    while len(e["events"]) < 12:
        e = D.make_episode(srng, reward_cond="none")
    return e


def concept(e):
    with torch.no_grad():
        return m(train.probe_tensors([e]))["z"][0, len(e["events"])]


c = collections.Counter()
for _ in range(300):
    e1 = long_episode()
    e2 = dict(e1, st=srng.choice(STONE_POOL, 8, replace=False), pt=srng.choice(16, 6, replace=False))
    e3 = dict(long_episode(), st=e1["st"], pt=e1["pt"], rt=e1["rt"])
    z1, z2, z3 = concept(e1), concept(e2), concept(e3)
    qs = torch.tensor([int(e1["st"][s]) for s in range(8) for p in range(6)])
    qp = torch.tensor([int(e1["pt"][p]) for s in range(8) for p in range(6)])
    t1 = np.array([int(e1["st"][orc.outcome(e1["sigma"], e1["pmap"], s, p)]) for s in range(8) for p in range(6)])
    t3 = np.array([int(e1["st"][orc.outcome(e3["sigma"], e3["pmap"], s, p)]) for s in range(8) for p in range(6)])
    stay = qs.numpy()
    diff = t1 != t3                                     # questions where the two worlds disagree
    for name, zz in (("own concept", z1), ("other world, same symbols", z3), ("same world, new symbols", z2)):
        tok = answer_tok(zz[None].expand(48, -1, -1), qs, qp)
        c[name, "n"] += diff.sum()
        c[name, "e1"] += (tok == t1)[diff].sum()
        c[name, "e3"] += (tok == t3)[diff].sum()
        c[name, "stay"] += (tok == stay)[diff].sum()
        c[name, "all48 e1"] += (tok == t1).mean()
lines += ["", "b. Another world's concept, e1's 48 questions (300 worlds, after the last event). Counted on the",
          "   questions where e1's and e3's worlds give different outcomes:",
          "   %-28s %14s %14s %14s %16s" % ("concept used", "= e1's truth", "= e3's truth", "'stays'", "all 48: = e1")]
for name in ("own concept", "other world, same symbols", "same world, new symbols"):
    n = c[name, "n"]
    lines.append("   %-28s %14.3f %14.3f %14.3f %16.3f" % (name, c[name, "e1"] / n, c[name, "e3"] / n, c[name, "stay"] / n, c[name, "all48 e1"] / 300))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
