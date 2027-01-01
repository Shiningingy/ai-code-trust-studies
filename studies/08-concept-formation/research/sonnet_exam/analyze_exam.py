"""Scores a Claude exam run against the small model on the same items.

Reads runs/<tag>/config.json for the row list (review: the folder may hold other rows) and each row file; answers are
re-parsed from the saved text with run_exam.parse (so a parser fix applies to old runs). Items: scored and closure
depth >= 2 (70_decide_3a's base); rows cut off or refused are excluded and counted. Small model: per-item arrays from
output/stage_a/ink/tests_canvas/items_t1_<tag>.npz (round 3A) on the same items (paired, seed mean).
usage: E:/rocm-gpu/.venv/Scripts/python.exe research/sonnet_exam/analyze_exam.py <tag> [tag2 ...]   (numpy needed)
"""
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
spec = importlib.util.spec_from_file_location("ex", os.path.join(HERE, "run_exam.py"))
EXM = importlib.util.module_from_spec(spec)
spec.loader.exec_module(EXM)
SMALL = {a: ["3a_%s_s%d" % (a, s) for s in (0, 1)] for a in ("c-base", "W-exam", "canvas-exam")}
PRICE = {"claude-sonnet-5-6": (2.0, 10.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-6": (4.0, 20.0),
         "claude-haiku-5-5": (0.10, 0.50)}


def small_right():
    out = {}
    for a, tags in SMALL.items():
        out[a] = [np.load(os.path.join(ROOT, "output/stage_a/ink/tests_canvas/items_t1_%s.npz" % t))["right"] for t in tags]
    return out


def main():
    sm = small_right()
    for tag in sys.argv[1:]:
        d = os.path.join(HERE, "runs", tag)
        cfg = json.load(open(os.path.join(d, "config.json")))
        recs, missing, excl = [], 0, 0
        for r in cfg["rows"]:
            f = os.path.join(d, "row%d.json" % r)
            if not os.path.exists(f):
                missing += 1
                continue
            x = json.load(open(f))
            if x.get("excluded") or x.get("stop_reason") in ("max_tokens", "refusal"):
                excl += 1
                continue
            st = [w for w in EXM.names(x["ep"])[0]]
            x["answers"] = EXM.parse(x["text"], st)
            x["right"] = [a == t for a, t in zip(x["answers"], x["truth"])]
            recs.append(x)
        items = [(x["row"], k) for x in recs for k in range(8) if x["scored"][k] and x["cr"][k] >= 2]
        unparsed = sum(x["answers"][k] is None for x in recs for k in range(8) if x["scored"][k] and x["cr"][k] >= 2)
        byrow = {x["row"]: x for x in recs}
        right = np.array([byrow[r]["right"][k] for r, k in items], float)
        rule = np.array([byrow[r]["rule"][k] for r, k in items])
        nder = np.array([byrow[r]["nder"][k] for r, k in items])
        rows_ix = np.array([r for r, _ in items])
        cols = np.array([k for _, k in items])
        p_in, p_out = PRICE.get(cfg["model"], (np.nan, np.nan))
        tin = sum(x["usage"]["input_tokens"] for x in recs)
        tout = sum(x["usage"]["output_tokens"] for x in recs)
        think = sum((x["usage"].get("output_tokens_details") or {}).get("thinking_tokens") or 0 for x in recs)
        print("=== %s  model %s effort %s  rows %d/%d (missing %d, excluded %d)  items %d  unparsed %d" % (
            tag, cfg["model"], cfg["effort"], len(recs), len(cfg["rows"]), missing, excl, len(items), unparsed))
        print("    tokens in %d out %d (thinking %d)  cost ~$%.2f  mean out/row %.0f" % (
            tin, tout, think, tin / 1e6 * p_in + tout / 1e6 * p_out, tout / max(len(recs), 1)))
        groups = [("ALL d>=2", np.ones(len(items), bool))] + \
                 [(ru, rule == ru) for ru in ("STAYS", "PSTAY", "SIDE", "CNT_S", "CNT_P", "UNDO", "SQUARE", "PAIR")] + \
                 [("SQ+UNDO nder=1", np.isin(rule, ["SQUARE", "UNDO"]) & (nder == 1))]
        print("    %-15s %5s  %7s | %s" % ("group", "n", "Claude", "  ".join("%-12s" % a for a in SMALL)))
        for name, m in groups:
            if not m.any():
                continue
            s = "  ".join("%-12s" % ("%.3f" % np.mean([a[rows_ix[m], cols[m]].mean() for a in sm[k]])) for k in SMALL)
            print("    %-15s %5d  %7.3f | %s" % (name, m.sum(), right[m].mean(), s))


if __name__ == "__main__":
    main()
