"""Summarise round 1 of the indirect-concept study (run_transfer_2026-12-28.sh).

Reads output/stage_a/transfer/<tag>/metrics.jsonl and prints:
  A. stage 1 end: zero-shot Alchemy per arm (no Alchemy seen), plus data seen
  B. stage 1 gate on cube2/cube4 rules (last row)
  C. stage 2 curves at the snapshot points, plus area under the curve
  D. P0 (no stage 1) to 50k: steps needed to reach each arm's 10k level
Mean and min..max over seeds 0-2.
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ["P0", "Prand", "Pgraph", "Pscr", "Pcube"]
SEEDS = [0, 1, 2]
SNAPS = [0, 100, 250, 500, 1000, 2000, 5000, 10000]
KEYS = ["shown", "inferred", "open", "lookup-unclosed", "inf: STAYS", "inf: UNDO", "inf: PSTAY",
        "inf: SQUARE", "inf: SIDE", "inf: PAIR", "inf: ELIM", "inf: CNT_S"]


def load(tag):
    p = os.path.join(HERE, tag, "metrics.jsonl")
    if not os.path.exists(p):
        return None
    return {r["batch"]: r for r in (json.loads(l) for l in open(p))}


def ms(vals):
    v = np.array([x for x in vals if x is not None], float)
    if len(v) == 0:
        return "   -   "
    return "%.3f [%.3f-%.3f]" % (v.mean(), v.min(), v.max())


def short(k):
    return k.replace("inf: ", "")


out = []
P = out.append

P("A. Stage 1 end (40k steps), zero-shot Alchemy: the model has never seen an Alchemy episode")
P("%-8s" % "arm" + "".join("%-22s" % short(k) for k in KEYS))
for a in ARMS[1:]:
    rows = [load("%s_s%d" % (a, s)) for s in SEEDS]
    last = [r[max(r)] for r in rows]
    P("%-8s" % a + "".join("%-22s" % ms([x["alchemy"][k] for x in last]) for k in KEYS))
rows = [load("P0_s%d_post" % s) for s in SEEDS]
P("%-8s" % "init" + "".join("%-22s" % ms([r[0]["alchemy"][k] for r in rows]) for k in KEYS))
P("")
P("Data seen in stage 1 (seed 0): events / targets, millions")
for a in ARMS[1:]:
    r = load("%s_s0" % a)
    l = r[max(r)]
    P("  %-7s events %.1fM  targets %.1fM  minutes %.0f" % (a, l["events_seen"] / 1e6, l["targets_seen"] / 1e6, l["minutes"]))
P("")
P("Stage 1 own-task next-event accuracy at 40k (new pairs / repeats), seed mean")
for a in ARMS[1:]:
    rows = [load("%s_s%d" % (a, s)) for s in SEEDS]
    last = [r[max(r)] for r in rows]
    fams = last[0]["next"].keys()
    P("  %-7s " % a + "  ".join("%s %.3f/%.3f" % (f, np.mean([x["next"][f]["new"] for x in last]),
                                                   np.mean([x["next"][f]["repeat"] for x in last])) for f in fams))
P("")

P("B. Stage 1 gate (cube2/cube4 rule questions, last row), seed mean; 'stays' = always-stay baseline")
for a in ARMS[1:]:
    rows = [load("%s_s%d" % (a, s)) for s in SEEDS]
    last = []
    for r in rows:
        g = [b for b in sorted(r) if "gate" in r[b]]
        last.append(r[g[-1]]["gate"])
    for w in last[0]:
        P("  %-7s %-6s " % (a, w) + " ".join("%s %.2f(%.2f,n%d)" % (rk, np.mean([x[w][rk]["acc"] for x in last]),
                                                                    last[0][w][rk]["stays"], last[0][w][rk]["n"])
                                              for rk in last[0][w]))
P("")

P("C. Stage 2 (Alchemy post-training, no rewards, teacher questions): curves at snapshots")
AUCK = ["inferred", "lookup-unclosed", "inf: SIDE", "inf: ELIM", "inf: SQUARE", "inf: UNDO", "inf: PAIR", "open"]
for k in AUCK:
    P("  -- %s" % k)
    P("  %-7s" % "arm" + "".join("%-22s" % ("b%d" % b) for b in SNAPS) + "AUC(log-steps 100..10k)")
    for a in ARMS:
        rows = [load("%s_s%d_post" % (a, s)) for s in SEEDS]
        cells = [ms([r[b]["alchemy"][k] for r in rows]) for b in SNAPS]
        x = np.log10(SNAPS[1:])
        auc = [np.trapezoid([r[b]["alchemy"][k] for b in SNAPS[1:]], x) / (x[-1] - x[0]) for r in rows]
        P("  %-7s" % a + "".join("%-22s" % c for c in cells) + ms(auc))
P("")

P("D. P0 to 50k: inferred / lookup-unclosed / ELIM / SIDE at later steps")
rows = [load("P0_s%d_post" % s) for s in SEEDS]
for b in [10000, 20000, 30000, 40000, 50000]:
    P("  b%-6d " % b + "  ".join("%s %s" % (short(k), ms([r[b]["alchemy"][k] for r in rows]))
                                 for k in ["inferred", "lookup-unclosed", "inf: ELIM", "inf: SIDE", "open"]))
P("  steps P0 needs to reach each arm's 10k 'inferred' (seed mean of P0 curve):")
p0 = {b: np.mean([r[b]["alchemy"]["inferred"] for r in rows]) for b in sorted(rows[0])}
for a in ARMS[1:]:
    tgt = np.mean([load("%s_s%d_post" % (a, s))[10000]["alchemy"]["inferred"] for s in SEEDS])
    hit = [b for b in sorted(p0) if p0[b] >= tgt]
    P("    %-7s target %.3f -> P0 reaches at %s" % (a, tgt, hit[0] if hit else "never by 50k (P0 max %.3f)" % max(p0.values())))

txt = "\n".join(out)
print(txt)
open(os.path.join(HERE, "summary_round1.txt"), "w").write(txt + "\n")
