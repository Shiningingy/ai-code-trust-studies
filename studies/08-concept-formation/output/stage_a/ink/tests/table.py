"""Tables for 58_ink_tests.py: tests.json (+ tests_snap.json) -> tables.txt. Mean over seeds, [min-max]."""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ["pencil-O", "ink-O", "pencil-S", "pencil-th-S", "ink-soft-S", "ink-S", "ink-S-softmax", "ink-S-sig5",  # sig5: exploratory, added after the results
        "cmp-win", "cmp", "cmp-open", "cmp-open-mixed", "cmp-open-rule",                        # round 2D
        "hard-head", "hard-shared", "top3-head"]                                                  # round 2D-s


def agg(res, arm, get, fmt="%.3f"):
    v = []
    for t, r in res.items():
        if t.rsplit("_s", 1)[0] == arm:
            try:
                x = get(r)
            except (KeyError, TypeError, IndexError):
                x = None
            if x is not None:
                v.append(x)
    if not v:
        return "%-19s" % "-"
    if len(v) == 1:
        return ("%-19s" % (fmt % v[0]))
    return "%-19s" % ((fmt + " [" + fmt + "-" + fmt + "]") % (np.mean(v), min(v), max(v)))


def seeds(res, arm):
    return sorted(int(t.rsplit("_s", 1)[1]) for t in res if t.rsplit("_s", 1)[0] == arm)


def tables(res, label, full=True):
    L = ["", "=" * 20 + " " + label + " " + "=" * 20, "seeds per arm: " + ", ".join(
        "%s %s" % (a, seeds(res, a)) for a in ARMS)]
    if full:
        L += ["", "T1 exam accuracy, probe_norew_300 (primary: depth>=2)",
              "%-14s %-19s %-19s %-19s %-19s %-19s" % ("arm", "depth>=2", "depth>=3", "W-only depth>=2",
                                                     "clean depth>=2", "ELIM (T51)")]
        for a in ARMS:
            L.append("%-14s %s %s %s %s %s" % (a, agg(res, a, lambda r: r["T1/T2"]["exam"]["depth>=2"]),
                                               agg(res, a, lambda r: r["T1/T2"]["exam"]["depth>=3"]),
                                               agg(res, a, lambda r: r["T1/T2"]["W only"]["depth>=2"]),
                                               agg(res, a, lambda r: r["T1/T2"]["clean depth>=2"]),
                                               agg(res, a, lambda r: r["T1/T2"]["exam"].get("T51 inf: ELIM"))))
        L += ["", "%-14s %-19s %-19s %-19s %-19s %-19s" % ("arm", "inferred(derive)", "open (T51, hit)",
                                                         "written acc", "ECE written", "tree gate/entry")]
        for a in ARMS:
            L.append("%-14s %s %s %s %s %s / %s" % (
                a, agg(res, a, lambda r: r["T1/T2"]["exam"]["inferred(derive)"]),
                agg(res, a, lambda r: r["T1/T2"]["exam"].get("T51 open")),
                agg(res, a, lambda r: r["T1/T2"]["exam"]["written acc"]),
                agg(res, a, lambda r: r["T1/T2"]["ECE written"]),
                agg(res, a, lambda r: r["T1/T2"]["tree gate share"]).strip(),
                agg(res, a, lambda r: r["T1/T2"]["tree entry share"]).strip()))
        L += ["", "writes per round 0..10 (per pass, seed mean) and written accuracy by round"]
        for a in ARMS:
            w = [r["T1/T2"]["writes per round (per pass)"] for t, r in res.items() if t.rsplit("_s", 1)[0] == a]
            ac = [r["T1/T2"]["written acc by round"] for t, r in res.items() if t.rsplit("_s", 1)[0] == a]
            if w:
                L.append("%-14s writes %s" % (a, " ".join("%.1f" % x for x in np.mean(w, 0))))
                keys = sorted({k for d in ac for k in d}, key=int)
                L.append("%-14s acc    %s" % ("", " ".join("r%s:%.2f" % (k, np.mean([d[k] for d in ac if k in d]))
                                                         for k in keys)))
        L += ["", "T2 order (ink / pencil-th): Spearman(write round, depth), chain-valid share"]
        for a in ARMS:
            L.append("%-14s %s %s" % (a, agg(res, a, lambda r: r["T1/T2"].get("T2 spearman(write round, depth)")),
                                      agg(res, a, lambda r: r["T1/T2"].get("T2 chain-valid share"))))
    L += ["", "big probe exam depth>=2: " + "; ".join("%s %s" % (a, agg(res, a, lambda r: r["big exam"]["depth>=2"]).strip())
                                                    for a in ARMS)]
    L += ["", "T3 does a step matter? (exam answer changed | later writes changed), corrupted target vs control"]
    for tg in ("A most-gated", "B derive premise"):
        L.append("  " + tg)
        for a in ARMS:
            cells = []
            for who in ("target", "control"):
                for fr in ("frozen", "free"):
                    k = "%s|%s" % (who, fr)
                    cells.append("%s %s: %s | %s" % (who[:4], fr[:3], agg(res, a, lambda r: r["T3"][tg][k]["changed"]).strip(),
                                                    agg(res, a, lambda r: r["T3"][tg][k]["later_changed"]).strip()))
            L.append("    %-14s n %s  %s" % (a, agg(res, a, lambda r: r["T3"][tg]["n"], "%d").strip(), "; ".join(cells)))
    L += ["", "T4 his first-wrong-step correction: right after 1/2/3 fixes; cascade (free order unless noted)"]
    for a in ARMS:
        L.append("  %-14s n %s" % (a, agg(res, a, lambda r: r["T4"]["n"], "%d").strip()))
        for rule in ("earliest", "random", "last"):
            for fr in ("frozen", "free"):
                k = "%s|%s" % (rule, fr)
                L.append("      %-16s %s / %s / %s  cascade %s" % (
                    k, agg(res, a, lambda r: r["T4"][k]["right_after"][0]).strip(),
                    agg(res, a, lambda r: r["T4"][k]["right_after"][1]).strip(),
                    agg(res, a, lambda r: r["T4"][k]["right_after"][2]).strip(),
                    agg(res, a, lambda r: r["T4"][k]["cascade"]).strip()))
    L += ["", "T7 where is the wrong turn? (wrong exam answers; single flips)"]
    keys = ["T7 one flip fixes (2nd choice)", "T7 one flip fixes (null)", "T7 one flip fixes (own token, hardening only)",
            "T7 fixing flips: wrong->right share", "T7 fixing flips: right->wrong share", "T7 truth in top3 at wrong steps",
            "T7 truth in top3 at wrong reachable steps"]
    for a in ARMS:
        L.append("  %-14s n %s" % (a, agg(res, a, lambda r: r["T7/T8"]["n"], "%d").strip()))
        for k in keys:
            L.append("      %-48s %s" % (k[3:], agg(res, a, lambda r, k=k: r["T7/T8"].get(k)).strip()))
        rk = ["flip corrective (wrong step made right)", "flip breaking (right step made wrong)",
              "flip wrong to another wrong", "pos early", "pos middle", "pos late", "tree in", "tree out",
              "gap small", "gap mid", "gap large"]
        L.append("      fix rate per flip: " + "  ".join("%s %s" % (k, agg(res, a, lambda r, k=k: r["T7/T8"]["T7 fix rate per flip"][k], "%.4f").strip()) for k in rk))
    L += ["", "T8 going back: success within 10 tries / mean tries | stop on confidence: share stopped, right when stopped"]
    for a in ARMS:
        L.append("  %-14s AUROC conf %s" % (a, agg(res, a, lambda r: r["T7/T8"]["AUROC exam confidence (right vs wrong)"]).strip()))
        for st in ("earliest", "hesitant", "last", "random", "null"):
            L.append("      %-10s %s / %s | %s, %s" % (
                st, agg(res, a, lambda r: r["T7/T8"]["T8"][st]["success"]).strip(),
                agg(res, a, lambda r: r["T7/T8"]["T8"][st]["mean_tries"], "%.2f").strip(),
                agg(res, a, lambda r: r["T7/T8"]["T8"][st]["conf_stop_share"]).strip(),
                agg(res, a, lambda r: r["T7/T8"]["T8"][st]["conf_stop_right"]).strip()))
    return L


L = ["58_ink_tests.py results (round 2C). Mean over seeds [min-max]."]
p = os.path.join(HERE, "tests.json")
if os.path.exists(p):
    L += tables(json.load(open(p)), "final checkpoints (10k steps)")
p = os.path.join(HERE, "tests_snap.json")
if os.path.exists(p):
    L += tables(json.load(open(p)), "5k snapshots (T3/T4/T7/T8 only)", full=False)
txt = "\n".join(L)
print(txt)
open(os.path.join(HERE, "tables.txt"), "w", encoding="utf-8").write(txt + "\n")
