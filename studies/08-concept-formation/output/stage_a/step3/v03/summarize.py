"""Summarise the v0.3 probe runs (run_v03_2026-12-28.sh): mean and range over seeds per config.
Run from the study folder: python output/stage_a/step3/v03/summarize.py"""
import glob
import json
import re
from collections import defaultdict

rows = defaultdict(list)
for f in sorted(glob.glob("output/stage_a/step3/v03/48v03_*.json")):
    tag = re.sub(r"_s\d+$", "", f.split("48v03_")[1][:-5])
    rows[tag].append(json.load(open(f)))
keys = [("recall: prediction", "shown"), ("recall: prediction", "inferred"), ("recall (untrained)", "shown"),
        ("baseline: votes", "shown"), ("baseline: votes", "inferred")]
print("%-20s %5s | %-19s %-19s %-19s %-13s %-13s | %s" % ("config", "seeds", "pred shown", "pred inferred",
                                                         "evoked shown", "votes shown", "votes inf", "reverse err (pred)"))
for tag, js in rows.items():
    cells = []
    for r, g in keys:
        v = [j["summary"][r][g] for j in js if r in j["summary"]]
        if not v:
            cells.append("-")
        elif len(v) == 1:
            cells.append("%.3f" % v[0])
        else:
            cells.append("%.3f (%.3f-%.3f)" % (sum(v) / len(v), min(v), max(v)))
    rv = [j["reverse_errors"].get("recall: prediction") for j in js]
    rv = [x for x in rv if x is not None]
    print("%-20s %5d | %-19s %-19s %-19s %-13s %-13s | %s" % (tag, len(js), *cells,
                                                            "%.3f" % (sum(rv) / len(rv)) if rv else "-"))
