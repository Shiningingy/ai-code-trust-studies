"""Tables for round 2A from tests.json (55_pool_tests.py) and the training logs. Seed means (sd over seeds when
there are 3); steering counts pooled over seeds. usage: python table.py > tables.txt"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.dirname(HERE)
R = json.load(open(os.path.join(HERE, "tests.json")))
ARMS = ["R0-cut", "O", "S-flat", "S-all", "S-wrong", "S-first"]
tags = {a: sorted(k for k in R if k.rsplit("_s", 1)[0] == a) for a in ARMS}


def ms(vals, f="%.3f"):
    v = [x for x in vals if x is not None]
    if not v:
        return "  -  "
    if len(v) >= 3:
        return (f + "±%.2f") % (np.mean(v), np.std(v, ddof=1))
    return f % np.mean(v)


def get(d, *ks):
    for k in ks:
        if d is None:
            return None
        d = d[k] if isinstance(d, dict) and k in d else (d[k] if isinstance(d, list) and isinstance(k, int) and k < len(d) else None)
    return d


print("ROUND 2A RESULTS (probe_norew_300, rounds after the last event; seeds: %s)\n" %
      ", ".join("%s %d" % (a, len(t)) for a, t in tags.items()))
print("T1 ANSWERS per model round (1 = plain read)")
for g in ("inferred", "lookup-unclosed", "inf: ELIM", "open", "shown"):
    print("  %s" % g)
    for a in ARMS:
        nr = len(R[tags[a][0]]["T1"])
        print("    %-8s " % a + "  ".join("r%d %s" % (r + 1, ms([R[t]["T1"][r][g] for t in tags[a]])) for r in range(nr)))
print("  share of answers changing from the previous round")
for a in ARMS[1:]:
    print("    %-8s " % a + "  ".join("r%d %s" % (r + 2, ms([R[t]["T2"]["changed"][r] for t in tags[a]])) for r in range(3)))
print("  rule groups at the last round")
rules = ["inf: STAYS", "inf: UNDO", "inf: PSTAY", "inf: SQUARE", "inf: CNT_S", "inf: CNT_P", "inf: SIDE", "inf: PAIR"]
print("    %-8s " % "" + " ".join("%11s" % r[5:] for r in rules))
for a in ARMS:
    print("    %-8s " % a + " ".join("%11s" % ms([R[t]["T1"][-1][r] for t in tags[a]]) for r in rules))

print("\nT2 CHAIN OR SETTLING: accuracy by closure round d, model round 1 -> 4; half = model round reaching half the gain")
for d in ("1", "2", "3", "4", "5"):
    n = get(R[tags["O"][0]], "T2", "by_closure_round", d, "n")
    print("  d = %s (n %s per seed)" % (d, n))
    for a in ARMS:
        acc = [[get(R[t], "T2", "by_closure_round", d, "acc", r) for t in tags[a]] for r in range(4 if a != "R0-cut" else 1)]
        half = [get(R[t], "T2", "by_closure_round", d, "half_round") for t in tags[a]]
        print("    %-8s " % a + "  ".join(ms(x) for x in acc) + ("   half %s" % half if a != "R0-cut" else ""))
print("  ELIM (oracle-certain, no rule)")
for a in ARMS:
    nr = 4 if a != "R0-cut" else 1
    print("    %-8s " % a + "  ".join(ms([R[t]["T2"]["ELIM"]["acc"][r] for t in tags[a]]) for r in range(nr)))

print("\nT3 STEERING (test time): write the correct value of the first wrong premise; matched control = another wrong fact")
print("   of the same kind and closure round, not a step of the question. n pooled over seeds; rates pooled.")
for a in ARMS[1:]:
    c = [R[t]["T3"]["counts"] for t in tags[a]]
    print("  %-8s final-wrong reached %d | premises all right %d | fixable %d | pairs %d | beta_fix %s" % (
        a, sum(x["final_wrong_reached"] for x in c), sum(x["premises_all_right"] for x in c), sum(x["fixable"] for x in c),
        sum(R[t]["T3"]["pairs"] for t in tags[a]), ms([R[t]["T3"]["beta_fix"] for t in tags[a]], "%.2f")))
    for mode in ("one-shot", "every round"):
        parts = []
        for kind in ("shown", "derived"):
            xs = [R[t]["T3"][mode][kind] for t in tags[a]]
            n = sum(x["n"] for x in xs)
            if n:
                fx = sum(x["fix"] * x["n"] for x in xs if x["n"]) / n
                ct = sum(x["control"] * x["n"] for x in xs if x["n"]) / n
                parts.append("%s n %d fix %.3f ctl %.3f steer %+.3f" % (kind, n, fx, ct, fx - ct))
        print("      %-11s %s" % (mode, " | ".join(parts)))
    ng = [R[t]["T3"]["negative"] for t in tags[a]]
    n = sum(x["n"] for x in ng)
    if n:
        w = lambda k: sum(x[k] * x["n"] for x in ng if x["n"]) / n
        print("      negative    n %d: follows the corrupted step %.3f, stays right %.3f, other %.3f | control (unrelated fact corrupted) stays right %.3f"
              % (n, w("follows"), w("stays_right"), w("other"), w("control_stays_right")))

print("\nT3b FIRST-ERROR ITERATIVE (his test): right after k = 1..5 fixes; stuck = all premises right or fixed, answer wrong")
for a in ARMS[1:]:
    for which in ("first", "last"):
        xs = [R[t]["T3b " + which] for t in tags[a]]
        n = sum(x["n"] for x in xs)
        ra = [sum(x["right_after_k"][k] * x["n"] for x in xs if x["n"]) / n for k in range(5)] if n else []
        cn = sum(x["cascade_n"] for x in xs)
        cr = sum((x["cascade_rate"] or 0) * x["cascade_n"] for x in xs) / cn if cn else None
        st = sum((x["stuck"] or 0) * x["n"] for x in xs) / n if n else None
        tl = sum((x["too_late"] or 0) * x["n"] for x in xs) / n if n else None
        print("  %-8s %-5s n %4d right after k %s | stuck %.3f too late %.3f | cascade %s (n %d)" % (
            a, which, n, " ".join("%.3f" % v for v in ra), st or 0, tl or 0, "%.3f" % cr if cr is not None else "-", cn))

print("\nT4 RIGHT ANSWER, WRONG WORKING (questions the closure reaches by round 4 with a premise; same set in every arm)")
for a in ARMS:
    xs = [R[t]["T4"] for t in tags[a]]
    print("  %-8s right %s | of right: premise wrong at last round %s, wrong when due %s | of wrong: wrong when due %s" % (
        a, ms([x["right"] / x["n_questions"] for x in xs]), ms([x["right_wrong_at_R"] for x in xs]),
        ms([x["right_wrong_when_due"] for x in xs]), ms([x["wrong_wrong_when_due"] for x in xs])))
print("  premise dependence of the final answers (53 items; ideal SUB %.2f, DEL %.2f)" % (
    R[tags["O"][0]]["T4"]["ablation"]["SUB"]["all"]["ideal"], R[tags["O"][0]]["T4"]["ablation"]["DEL"]["all"]["ideal"]))
for a in ARMS:
    s = []
    for nm in ("SUB", "DEL"):
        ab = [R[t]["T4"]["ablation"][nm] for t in tags[a]]
        s.append("%s all %s | right+wrong working %s (n %d) | right+right working %s (n %d)" % (
            nm, ms([x["all"]["dependence"] for x in ab]), ms([x["right_wrong_working"]["dependence"] for x in ab]),
            sum(x["right_wrong_working"]["n"] for x in ab), ms([x["right_right_working"]["dependence"] for x in ab]),
            sum(x["right_right_working"]["n"] for x in ab)))
    print("  %-8s %s\n  %-8s %s" % (a, s[0], "", s[1]))

print("\nT5 KNOWING IT DOES NOT KNOW: AUROC inferred vs open (stratified = within the same episode length and touch count)")
t0 = R[tags["O"][0]]["T5"]
print("  baselines: touch count %.3f, episode length %.3f" % (t0["baseline touch count"], t0["baseline episode length"]))
for a in ARMS:
    for rk in (["round 1"] if a == "R0-cut" else ["round 1", "round 4"]):
        x = [R[t]["T5"][rk] for t in tags[a]]
        print("  %-8s %-7s maxp %s -entropy %s amp %s | stratified maxp %s amp %s" % (
            a, rk, ms([v["maxp"] for v in x]), ms([v["neg_entropy"] for v in x]), ms([v["amp_last"] for v in x]),
            ms([v["maxp stratified"] for v in x]), ms([v["amp_last stratified"] for v in x])))

if "yardsticks" in R:
    print("\nT6 ASKING: experiments until the oracle is certain (random %.2f, oracle most-unsure %.2f, floor 6.4 from step 2)" % (
        R["yardsticks"]["random"]["mean"], R["yardsticks"]["oracle"]["mean"]))
    for a in ARMS:
        x = [R[t]["T6"] for t in tags[a]]
        print("  %-8s highest entropy %s | lowest amplitude %s" % (
            a, ms([v["entropy"]["mean"] for v in x], "%.2f"), ms([v["amplitude"]["mean"] for v in x], "%.2f")))

print("\nTRAINING: round-loss targets per episode at the end (last 200 batches): active (shown facts among them) / due")
for a in ARMS[2:]:
    for t in tags[a]:
        rows = [json.loads(l) for l in open(os.path.join(POOL, t, "metrics.jsonl"))]
        last = rows[-1]
        mid = next((r for r in rows if r["batch"] == 2000), None)
        sh = last.get("active_shown")
        msh = mid.get("active_shown") if mid else None
        print("  %-12s b2000 active %s shown %s | b20000 active %s shown %s due %s" % (
            t, "/".join("%.2f" % v for v in mid["active"]) if mid and "active" in mid else "-",
            "/".join("%.2f" % v for v in msh) if msh else "-",
            "/".join("%.2f" % v for v in last["active"]), "/".join("%.2f" % v for v in sh) if sh else "(not logged)",
            "/".join("%.1f" % v for v in last["due"])))
