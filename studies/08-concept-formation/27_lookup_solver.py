"""A hand-written lookup solver: is the network's procedure just "same experiment, same potion,
same stone"? (Study 08, 2026-12-14)

Zili Luo's reading of the inside of the 20-hour network: it converged to directions that look
up the same potion and the same stone elsewhere, and predicts from them (attention look,
25_attention_look.py: head L1H2 = same potion, L1H3 = same experiment / same stone). This
script writes that procedure down as fixed rules, with no cube and no stone coordinates,
and compares it with the network and the oracle on the probe set.

Rules, in levels (each level adds to the one before; rules are applied until nothing new):
  L0 recall      the experiment was shown: give its result
  L1 + same potion, idempotent
                 if potion p moved x -> y, then y + p -> y (a potion never moves a stone
                 it has just produced)
  L2 + partner potion
                 if p moved x -> y and q moved y -> x, q undoes p (its partner); then every
                 move a + p -> b gives b + q -> a and a + q -> a, and the other way round
  L3 + same stone, default
                 not a rule that fixes anything: when no rule applies, answer "the stone
                 stays" (what the network does on its misses in the attention look)
Reward events are ignored (the network gives them almost no attention).

Per question kind (oracle: shown / fixed, not shown / open) and per level: share of
questions the rules close, accuracy, and agreement with the network's top answer. Then the
key comparison: on rule-fixed questions the rules do NOT close, is the network better than
the default? If yes, it does more than these lookups.

usage: python 27_lookup_solver.py --out output/stage_a/inside/27_lookup_solver.txt
"""
import argparse
import importlib
import os
import pickle

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)


def close_rules(facts, level):
    """facts: list of (s, p, o) in episode indices. Returns dict (s, p) -> o fixed by the rules."""
    known = {(s, p): o for s, p, o in facts}
    if level == 0:
        return known
    changed = True
    while changed:
        changed = False
        new = {}
        moves = [(s, p, o) for (s, p), o in known.items() if o != s]
        for s, p, o in moves:                                  # L1: idempotent
            new[(o, p)] = o
        if level >= 2:                                          # L2: partner potions
            partner = {}
            for s, p, o in moves:
                for s2, q, o2 in moves:
                    if s2 == o and o2 == s and q != p:
                        partner[p] = q; partner[q] = p
            for s, p, o in moves:
                q = partner.get(p)
                if q is not None:
                    new[(o, q)] = s
                    new[(s, q)] = s
        for k, v in new.items():
            if k not in known:
                known[k] = v
                changed = True
    return known


eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
with torch.no_grad():
    TOP = model(bt)["logits"].argmax(-1).numpy()                         # (B, T+1, 48) token ids

LEVELS = ["L0 recall", "L1 + same potion", "L2 + partner", "L3 + default stays"]
KINDS = ["shown", "fixed, not shown", "open"]
stat = {(lv, k): {"n": 0, "closed": 0, "acc": 0, "agree": 0} for lv in range(4) for k in KINDS}
net = {k: {"n": 0, "acc": 0} for k in KINDS}
# rule-fixed questions the full rules (L2) do not close: network vs default
gap = {"n": 0, "net": 0, "default": 0, "net_says_stays": 0}
miss = {"n": 0, "solver_same_wrong": 0}            # network's misses on rule-fixed questions
for i, ep in enumerate(eps):
    facts = []
    tok2s = {int(t): s for s, t in enumerate(ep["st"])}
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kd, s_, p_ = ep["events"][t - 1]
            if kd == 0:
                facts.append((s_, p_, orc.outcome(ep["sigma"], ep["pmap"], s_, p_)))
        shown = {(s, p) for s, p, _ in facts}
        po = lab["outcome"]
        K = [close_rules(facts, lv) for lv in (0, 1, 2)]
        for e_ in range(48):
            s, p = divmod(e_, 6)
            kind = "shown" if (s, p) in shown else ("fixed, not shown" if po[e_].max() == 1 else "open")
            truth = orc.outcome(ep["sigma"], ep["pmap"], s, p)
            nt = tok2s.get(int(TOP[i, t, e_]), -1)
            net[kind]["n"] += 1
            ok_net = (nt == truth) if kind != "open" else (po[e_][nt] > 0 if nt >= 0 else False)
            net[kind]["acc"] += ok_net
            for lv in range(4):
                kn = K[min(lv, 2)]
                closed = (s, p) in kn
                ans = kn[(s, p)] if closed else (s if lv == 3 else None)
                st_ = stat[(lv, kind)]
                st_["n"] += 1
                st_["closed"] += closed
                if ans is not None:
                    st_["acc"] += (ans == truth) if kind != "open" else bool(po[e_][ans] > 0)
                    st_["agree"] += ans == nt
            if kind == "fixed, not shown":
                if (s, p) not in K[2]:
                    gap["n"] += 1
                    gap["net"] += nt == truth
                    gap["default"] += s == truth
                    gap["net_says_stays"] += nt == s
                if nt != truth:
                    miss["n"] += 1
                    ans3 = K[2].get((s, p), s)
                    miss["solver_same_wrong"] += ans3 == nt

lines = ["Lookup solver vs the 20-hour network (%s), probe set: %d episodes, all steps" % (os.path.basename(args.ckpt), len(eps)), ""]
lines.append("Network (top answer): " + ", ".join("%s %.3f (n %d)" % (k, net[k]["acc"] / net[k]["n"], net[k]["n"]) for k in KINDS)
             + "   (open: top answer is a possible outcome)")
lines.append("")
lines.append("  %-20s | %-17s | %8s | %8s | %s" % ("rules", "questions", "closed", "accuracy", "same answer as the network"))
for lv in range(4):
    for k in KINDS:
        st_ = stat[(lv, k)]
        acc = st_["acc"] / st_["n"]
        lines.append("  %-20s | %-17s | %8.3f | %8.3f | %.3f" % (LEVELS[lv], k, st_["closed"] / st_["n"], acc, st_["agree"] / st_["n"]))
    lines.append("")
lines.append("  (accuracy counts only answered questions as right; at L0-L2 a question the rules do not close counts as wrong;")
lines.append("   open: right = the answer is a possible outcome)")
lines.append("")
lines.append("Rule-fixed questions that the rules (L2) do not close: %d" % gap["n"])
lines.append("  network right %.3f | default 'stays' right %.3f | network answers 'stays' %.3f"
             % (gap["net"] / gap["n"], gap["default"] / gap["n"], gap["net_says_stays"] / gap["n"]))
lines.append("Network's misses on rule-fixed questions: %d; the solver (L3) gives the same wrong answer on %.3f of them"
             % (miss["n"], miss["solver_same_wrong"] / max(miss["n"], 1)))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
