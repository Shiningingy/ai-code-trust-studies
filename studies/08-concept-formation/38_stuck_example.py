"""One probe episode, a few questions: what the direct answer head says (top 2 with probability) and what
the translator writes, for step-2a seed 0 (answer head stuck) and seed 1 (trained), side by side.

usage: python 38_stuck_example.py [--episode N]
"""
import argparse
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
ap.add_argument("--episode", type=int, default=None)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
args = ap.parse_args()
torch.set_num_threads(8)
eps, labels = pickle.load(open(args.probe, "rb"))

nets = {}
for tag in ("S2a_cn_s0", "S2a_cn_s1"):
    m = build("cn")
    m.load_state_dict(torch.load(r"E:\alchemy-s08\%s.pt" % tag, map_location="cpu"))
    nets[tag] = m.eval()

# an episode with 6-8 experiments, no rewards, so the example stays short
rng = np.random.default_rng(11)
cands = [i for i, ep in enumerate(eps) if 6 <= len(ep["events"]) <= 8 and all(k == 0 for k, _, _ in ep["events"])]
i = args.episode if args.episode is not None else cands[int(rng.integers(len(cands)))]
ep = eps[i]
t = len(ep["events"])
facts = XD.facts_after(ep, t)
shown = {(s, p): o for s, p, o in facts}
known = DV.closure(facts)
po_all = labels[i][t]["outcome"]

print("Probe episode %d, %d experiments shown:" % (i, t))
for s, p, o in facts:
    print("   p%d,s%d -> s%d" % (p, s, o))

# questions: 2 shown, 2 reached by the rules (longest proofs first), 1 open
qs_shown = list(shown)[:2]
reach = sorted([k for k in known if k not in shown and len(DV.proof(known, k)) <= XD.MAX_LINES],
               key=lambda k: -len(DV.proof(known, k)))[:2]
opn = [divmod(e, 6) for e in range(48) if po_all[e].max() < 1][:1]
questions = [("shown", q) for q in qs_shown] + [("reached", q) for q in reach] + [("open", q) for q in opn]

bt = train.probe_tensors([ep])
s_of = {int(x): k for k, x in enumerate(ep["st"])}
for g, (s, p) in questions:
    truth = orc.outcome(ep["sigma"], ep["pmap"], s, p)
    po = po_all[s * 6 + p]
    tr = ("s%d" % truth) if g != "open" else "open: " + ", ".join("s%d %.2f" % (k, po[k]) for k in np.argsort(-po)[:3] if po[k] > 0)
    print("\n[%s] ? p%d,s%d   truth %s" % (g, p, s, tr))
    for tag, m in nets.items():
        with torch.no_grad():
            out = m(bt)
            pr = torch.softmax(out["logits"][0, t, s * 6 + p], -1).numpy()
            z = out["z"][0, t][None]
            gen = m.generate(z, torch.tensor([int(ep["st"][s])]), torch.tensor([int(ep["pt"][p])]))[0].tolist()
        top = np.argsort(-pr)[:2]
        direct = "  ".join("%s %.2f" % ("s%d" % s_of[k] if k in s_of else "tok%d" % k, pr[k]) for k in top)
        if XD.tok("EOS") in gen:
            gen = gen[:gen.index(XD.tok("EOS"))]
        kind, ln, ans = XD.parse(gen, ep)
        print("   %-10s direct answer: %-22s translator: %s" % (tag[-2:], direct, XD.show(kind, ln, ans, s, p).split("  ->  ", 1)[-1]))
