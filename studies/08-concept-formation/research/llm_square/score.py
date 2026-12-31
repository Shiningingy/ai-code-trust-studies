"""Score solver outputs against code-checked answers. Writes scores.txt."""
import json
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(HERE, "puzzles.json")))
S = json.load(open(os.path.join(HERE, "solver_outputs.json")))
CONDS = ["min", "shuf", "k4", "k10", "derive"]

tab = defaultdict(lambda: [0, 0, 0])  # correct, abstain, total
rows = []
for p in P:
    a, conf = S[p["solver"]]["answers"][p["pid"]]
    ok = a == p["answer"]
    abst = "cannot" in a.lower()
    key = (p["group"], p["cond"])
    tab[key][0] += ok
    tab[key][1] += abst
    tab[key][2] += 1
    kind = "correct" if ok else ("abstain" if abst else
            "answered D" if a == p["D"] else
            "answered A" if a == p["A"] else
            "answered B" if a == p["B"] else
            "stone only in extra facts" if a not in " ".join(p["premises"]) else "other premise stone")
    rows.append(f"{p['solver']} {p['pid']} {p['group']:7s} {p['cond']:6s} ans={p['answer']} got={a} conf={conf} {kind}")

out = ["group    " + "  ".join(f"{c:>7s}" for c in CONDS) + "    all"]
for g in ["known", "unknown"]:
    cells = []
    tc = tt = 0
    for c in CONDS:
        k, ab, t = tab[(g, c)]
        cells.append(f"{k}/{t}".rjust(7))
        tc += k
        tt += t
    out.append(f"{g:8s} " + "  ".join(cells) + f"  {tc}/{tt}")
out.append("")
out += rows
txt = "\n".join(out)
open(os.path.join(HERE, "scores.txt"), "w").write(txt)
print(txt)
