"""The translator as a second answer pathway. For step-2a networks with a translator, per question group:

  direct      the answer head's top answer
  free        the translator writes its own account, then "EQ answer": the answer after its own lines
  immediate   the translator is given "NOPROOF EQ" at once (a form it was trained on): answer with no lines
  given proof the rule engine's proof is fed in, then "EQ": answer after correct lines (reached only)
  given edit  the same proof with the LAST line's result stone changed to a wrong stone: does the answer
              follow the written line (copies it) or stay with the truth?

If "free" or "given proof" beat "immediate", the written lines are used on the way to the answer.

usage: python 39_translator_as_answer.py --ckpt E:/alchemy-s08/S2a_cn_s0.pt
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
from data import STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--n", type=int, default=800)
args = ap.parse_args()
torch.set_num_threads(8)
rng = np.random.default_rng(97)
eps, labels = pickle.load(open(args.probe, "rb"))
model = build("cn")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
with torch.no_grad():
    out = model(train.probe_tensors(eps))
Z, LOG = out["z"], out["logits"]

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


def next_tok(z, seq):
    with torch.no_grad():
        return int(model.decode_logits(z[None], torch.tensor([seq]))[0, -1].argmax())


def line_ids(ep, lines):
    ids = []
    for a, b, c, r in lines:
        ids += [int(ep["st"][a]), STONE_POOL + int(ep["pt"][b]), int(ep["st"][c]), XD.tok(r)]
    return ids


print("%s" % args.ckpt)
print("  %-8s %5s | %7s %7s %9s %11s | %s" % ("group", "n", "direct", "free", "immediate", "given proof",
                                              "given edit: follows line / truth"))
for g in ("shown", "reached", "elim", "open"):
    items = [groups[g][j] for j in rng.permutation(len(groups[g]))[:args.n]]
    c = collections.Counter()
    for i, t, s, p in items:
        ep = eps[i]
        s_of = {int(x): k for k, x in enumerate(ep["st"])}
        truth = orc.outcome(ep["sigma"], ep["pmap"], s, p)
        po = labels[i][t]["outcome"][s * 6 + p]
        ok = (lambda a: a is not None and po[a] > 0) if g == "open" else (lambda a: a == truth)
        z = Z[i, t]
        head = [int(ep["st"][s]), STONE_POOL + int(ep["pt"][p]), XD.tok("BOS")]
        c["direct"] += ok(s_of.get(int(LOG[i, t, s * 6 + p].argmax())))
        gen = model.generate(z[None], torch.tensor([head[0]]), torch.tensor([int(ep["pt"][p])]))[0].tolist()
        if XD.tok("EOS") in gen:
            gen = gen[:gen.index(XD.tok("EOS"))]
        c["free"] += ok(XD.parse(gen, ep)[2])
        c["immediate"] += ok(s_of.get(next_tok(z, head + [XD.tok("NOPROOF"), XD.tok("EQ")])))
        if g == "reached":
            lines = DV.proof(DV.closure(XD.facts_after(ep, t)), (s, p))
            c["given"] += ok(s_of.get(next_tok(z, head + line_ids(ep, lines) + [XD.tok("EQ")])))
            a, b, cc, r = lines[-1]
            wrong = int(rng.choice([k for k in range(8) if k != cc]))
            ans = s_of.get(next_tok(z, head + line_ids(ep, lines[:-1] + [(a, b, wrong, r)]) + [XD.tok("EQ")]))
            c["edit follows"] += ans == wrong
            c["edit truth"] += ans == truth
    n = len(items)
    giv = "%11.3f" % (c["given"] / n) if g == "reached" else "%11s" % "-"
    ed = "%.3f / %.3f" % (c["edit follows"] / n, c["edit truth"] / n) if g == "reached" else "-"
    print("  %-8s %5d | %7.3f %7.3f %9.3f %s | %s" % (g, n, c["direct"] / n, c["free"] / n, c["immediate"] / n, giv, ed))
print("  (open: share of answers that are a possible outcome)")
