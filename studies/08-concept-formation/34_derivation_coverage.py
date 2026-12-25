"""How much of the oracle's certainty can the derivation grammar (derive.py) explain? (Study 08 step 2a-0)

No network. On the probe set, after every event, every question the oracle is certain of but that
was not shown: does the rule closure reach it, is the derived answer the truth (soundness; must be
1.000), does the written proof pass the checker (must be 1.000), and how long are proofs.

usage: python 34_derivation_coverage.py --out output/stage_a/step2/34_derivation_coverage.txt
"""
import argparse
import collections
import os
import pickle

import numpy as np

import derive as DV
import oracle as orc

ap = argparse.ArgumentParser()
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()

eps, labels = pickle.load(open(args.probe, "rb"))
n = collections.Counter()
by_bin = collections.defaultdict(collections.Counter)
lengths = collections.Counter()
rule_use = collections.Counter()
examples = []
BINS = ((1, 3), (4, 6), (7, 9), (10, 12), (13, 16), (17, 28))
for i, ep in enumerate(eps):
    facts = []
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kd, s_, p_ = ep["events"][t - 1]
            if kd == 0:
                facts.append((s_, p_, orc.outcome(ep["sigma"], ep["pmap"], s_, p_)))
        if t == 0:
            continue
        shown = {(s, p): o for s, p, o in facts}
        known = DV.closure(facts)
        b = next(f"{lo}-{hi}" for lo, hi in BINS if lo <= t <= hi)
        po = lab["outcome"]
        for e in range(48):
            s, p = divmod(e, 6)
            if (s, p) in shown or po[e].max() < 1:
                if (s, p) in known and (s, p) not in shown:
                    n["derived but oracle unsure (must be 0)"] += 1
                continue
            truth = orc.outcome(ep["sigma"], ep["pmap"], s, p)
            n["certain, not shown"] += 1
            by_bin[b]["n"] += 1
            if (s, p) not in known:
                continue
            n["reached"] += 1
            by_bin[b]["reached"] += 1
            n["sound"] += known[(s, p)][0] == truth
            lines = DV.proof(known, (s, p))
            ok, _ = DV.check(lines, shown, truth)
            n["proof valid"] += ok
            lengths[min(len(lines), 13)] += 1
            if len(lines) <= 12:
                n["proof <= 12 lines"] += 1
                by_bin[b]["le8"] += 1
            for ln in lines:
                rule_use[ln[3]] += 1
            if len(examples) < 6 and len(lines) >= 4 and i % 7 == 0:
                examples.append((i, t, s, p, lines))

N = n["certain, not shown"]
L = ["Derivation grammar coverage on the probe set (%d episodes, questions after events 1+)" % len(eps), "",
     "questions the oracle is certain of, not shown: %d" % N,
     "  reached by the rules:          %.3f" % (n["reached"] / N),
     "  reached with a proof <= 12 lines: %.3f   (the rest become ELIM)" % (n["proof <= 12 lines"] / N),
     "  derived answer = truth:        %.3f of reached (must be 1.000)" % (n["sound"] / max(n["reached"], 1)),
     "  proof passes the checker:      %.3f of reached (must be 1.000)" % (n["proof valid"] / max(n["reached"], 1)),
     "  derived where the oracle is unsure: %d (must be 0)" % n["derived but oracle unsure (must be 0)"], "",
     "by events shown:  n  reached  proof<=12"]
for lo, hi in BINS:
    c = by_bin[f"{lo}-{hi}"]
    if c["n"]:
        L.append("  %5s  %6d  %.3f  %.3f" % (f"{lo}-{hi}", c["n"], c["reached"] / c["n"], c["le8"] / c["n"]))
L += ["", "proof length (lines): " + ", ".join("%s%d: %d" % ("" if k < 13 else ">=", k, v) for k, v in sorted(lengths.items())),
      "rule use in proofs: " + ", ".join("%s %d" % (r, rule_use[r]) for r in DV.RULES), "", "examples (episode stone/potion indices):"]
for i, t, s, p, lines in examples:
    L.append("  episode %d after %d events, question ? p%d s%d" % (i, t, p, s))
    for a, b_, c, r in lines:
        L.append("      p%d,s%d -> s%d   (%s)" % (b_, a, c, r))
txt = "\n".join(L)
print(txt)
if args.out:
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
