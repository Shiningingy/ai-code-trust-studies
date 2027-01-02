"""Read trust out of the two-teacher runs (77_taggate_trust.py): experiment rate by teacher x true question type, by
state (agree / disagree / no own answer), over levels; and the cost of following without testing.
The true type (closure vs other) is the analyst's view; the learner never saw it.
Usage: python 78_trust_analysis.py [run folder] [seeds]; writes output/<run>/trust_analysis.txt.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = sys.argv[1] if len(sys.argv) > 1 else "taggate_trust"
SEEDS = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0,1,2").split(",")]


def rate(rows):
    return (sum(r["tested"] for r in rows) / len(rows), len(rows)) if rows else (float("nan"), 0)


def main():
    out = []
    for sd in SEEDS:
        rows = [json.loads(x) for x in open(os.path.join(HERE, "output", RUN, "s%d" % sd, "decisions.jsonl"))]
        out.append("=== %s seed %d: %d decisions" % (RUN, sd, len(rows)))
        out.append("experiment rate by teacher x true type (true error rate of that teacher there), per level band:")
        for band, (lo, hi) in (("L2-5", (2, 5)), ("L6-7", (6, 7)), ("L8-10", (8, 10))):
            cells = []
            for t in "AB":
                for f in ("closure", "other"):
                    rs = [r for r in rows if r["teacher"] == t and r["family"] == f and lo <= r["level"] <= hi]
                    rt, n = rate(rs)
                    err = sum(not r["teacher_right"] for r in rs) / len(rs) if rs else float("nan")
                    cells.append("%s-%s %.2f (err %.2f, n %d)" % (t, f, rt, err, n))
            out.append("  %s: %s" % (band, "; ".join(cells)))
        out.append("experiment rate by state, per level band (agree / disagree / none):")
        for band, (lo, hi) in (("L2-5", (2, 5)), ("L6-7", (6, 7)), ("L8-10", (8, 10))):
            parts = []
            for st in ("agree", "disagree", "none"):
                rt, n = rate([r for r in rows if r["state"] == st and lo <= r["level"] <= hi])
                parts.append("%s %.2f (n %d)" % (st, rt, n))
            out.append("  %s: %s" % (band, "; ".join(parts)))
        out.append("state 'none' (no own answer) by teacher x true type, L8-10:")
        parts = []
        for t in "AB":
            for f in ("closure", "other"):
                rt, n = rate([r for r in rows if r["state"] == "none" and r["teacher"] == t and r["family"] == f and
                              r["level"] >= 8])
                parts.append("%s-%s %.2f (n %d)" % (t, f, rt, n))
        out.append("  " + "; ".join(parts))
        fw = [r for r in rows if not r["tested"] and not r["teacher_right"]]
        by = collections.Counter((r["teacher"], r["family"], r["state"]) for r in fw)
        out.append("followed without testing while the teacher was wrong: %d; by (teacher, type, state): %s" % (
            len(fw), dict(by.most_common(8))))
        dis = [r for r in rows if r["state"] == "disagree"]
        out.append("disagreements: %d, of which teacher wrong %d, tested %d" % (
            len(dis), sum(not r["teacher_right"] for r in dis), sum(r["tested"] for r in dis)))
        res = json.load(open(os.path.join(HERE, "output", RUN, "s%d" % sd, "result.json")))
        top = sorted(res["cells"].items(), key=lambda kv: -kv[1]["tried"])[:10]
        out.append("most tested cells (teacher|own category|state: useful/tried, propensity): " + "; ".join(
            "%s %d/%d %.2f" % (k, v["useful"], v["tried"], v["p"]) for k, v in top))
        out.append("")
    txt = "\n".join(out)
    open(os.path.join(HERE, "output", RUN, "trust_analysis.txt"), "w", encoding="utf-8").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
