"""Do the answer head and the translator pull the concept z in opposite directions? (a hypothesis he
brought, 2026-12-27: on the 61% of certain answers the rules can't reach, the translator's target is
NOPROOF, the same token as for open questions, so its gradient on z may fight the answer head's.)

For step-2a networks with a translator (cn), at initialisation (same seed as training) and trained:
per question, the gradient on that question's z of
  direct      the answer head's loss (true outcome)
  translator  the translator's loss on its training target, split into
                - the first token (proof line vs NOPROOF)
                - the answer token after EQ
                - all tokens
Cosine between the direct gradient and each translator gradient, per question group. Strongly negative
on 'elim' and not elsewhere would support the hypothesis.

usage: python 45_grad_conflict.py --ckpt E:/alchemy-s08/S2a_cn_s0.pt --seed 0
"""
import argparse
import collections
import importlib
import pickle

import numpy as np
import torch
import torch.nn.functional as F

import derive as DV
import explain_data as XD
import oracle as orc
from data import STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--n", type=int, default=600)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
eps, labels = pickle.load(open(args.probe, "rb"))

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
            groups[g].append((i, t, s, p, known))
rng = np.random.default_rng(8)
for g in groups:
    groups[g] = [groups[g][j] for j in rng.permutation(len(groups[g]))[:args.n]]


def analyse(m, label):
    m.eval()
    with torch.no_grad():
        Z = m(train.probe_tensors(eps))["z"]
    lines = ["  %s" % label, "    %-8s | %8s %8s %8s | %s" % ("group", "1st tok", "answer", "all", "share of questions with cosine < 0 (all tokens)")]
    for g in ("shown", "reached", "elim", "open"):
        items = groups[g]
        zr = torch.stack([Z[i, t] for i, t, _, _, _ in items]).clone().requires_grad_(True)
        qs = torch.tensor([int(eps[i]["st"][s]) for i, _, s, _, _ in items])
        qp = torch.tensor([int(eps[i]["pt"][p]) for i, _, _, p, _ in items])
        y = torch.tensor([int(eps[i]["st"][orc.outcome(eps[i]["sigma"], eps[i]["pmap"], s, p)]) for i, _, s, p, _ in items])
        # direct head
        x = m.q_mlp(torch.cat([m.stone(qs), m.potion(qp)], -1))[:, None]
        for blk in m.a_blk:
            x = blk(x, zr)
        ld = F.cross_entropy(m.out(x[:, 0]) @ m.stone.weight.t(), y, reduction="sum")
        gd = torch.autograd.grad(ld, zr)[0].flatten(1)
        # translator, teacher forcing on its training target
        seqs = [[int(eps[i]["st"][s]), STONE_POOL + int(eps[i]["pt"][p]), XD.tok("BOS")] + XD.target(eps[i], kn, s, p)
                for i, t, s, p, kn in items]
        L = max(len(q) for q in seqs) - 1
        inp = torch.full((len(seqs), L), XD.tok("EOS"))
        tgt = torch.full((len(seqs), L), XD.tok("EOS"))
        m_first = torch.zeros((len(seqs), L), dtype=torch.bool)
        m_ans = torch.zeros_like(m_first)
        m_all = torch.zeros_like(m_first)
        for j, q in enumerate(seqs):
            n = len(q) - 1
            inp[j, :n], tgt[j, :n] = torch.tensor(q[:-1]), torch.tensor(q[1:])
            m_all[j, 2:n] = True
            m_first[j, 2] = True
            m_ans[j, q.index(XD.tok("EQ"))] = True          # position whose next token is the answer
        cos = {}
        for name, mk in (("first", m_first), ("ans", m_ans), ("all", m_all)):
            lg = m.decode_logits(zr, inp)
            lt = F.cross_entropy(lg[mk], tgt[mk], reduction="sum")
            gt = torch.autograd.grad(lt, zr)[0].flatten(1)
            cos[name] = F.cosine_similarity(gd, gt, dim=1)
        lines.append("    %-8s | %8.3f %8.3f %8.3f | %.2f" % (g, cos["first"].mean(), cos["ans"].mean(), cos["all"].mean(),
                                                         (cos["all"] < 0).float().mean()))
    return lines


out = ["Gradient on z: cosine between the answer head's loss and the translator's loss (mean over questions)", ""]
torch.manual_seed(args.seed)
m0 = build("cn")
out += analyse(m0, "at initialisation (torch seed %d)" % args.seed)
m1 = build("cn")
m1.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
out += analyse(m1, "trained: %s" % args.ckpt)
txt = "\n".join(out)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
