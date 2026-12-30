"""Tables for 56_cube_and_chain.py: cube_chain.json -> cube_chain.txt (means over seeds, range in brackets)."""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
res = json.load(open(os.path.join(HERE, "cube_chain.json")))
ARMS = ["R0-cut", "O", "S-flat", "S-all", "S-wrong", "S-first"]


def agg(arm, get):
    v = []
    for t, r in res.items():
        if t.rsplit("_s", 1)[0] == arm:
            try:
                x = get(r)
            except (KeyError, TypeError):
                x = None
            if x is not None:
                v.append(x)
    if not v:
        return "%-17s" % "-"
    return "%.3f [%.2f-%.2f]" % (np.mean(v), min(v), max(v))


L = ["56_cube_and_chain.py results. Probe probe_norew_300 (300 episodes; 120 with every answer fixed by the evidence).", ""]
L += ["A1 implied world: the 48 answers as a move table", "%-8s %-7s %-17s %-17s %-17s %-17s" % (
    "arm", "round", "is a cube", "right cube", "fixed: is a cube", "fixed: right cube")]
for arm in ARMS:
    for rn in ["round 1", "round 4"]:
        if arm == "R0-cut" and rn == "round 4":
            continue
        L.append("%-8s %-7s %s %s %s %s" % (arm, rn, *[agg(arm, lambda r, k=k: r["implied world"][rn][k]) for k in
                                                        ["is a cube", "right cube", "fixed: is a cube", "fixed: right cube"]]))
cp = next(iter(res.values()))["implied world"]["copy-only"]
L.append("copy-only rule: is a cube %.3f, right cube %.3f, fixed: is a cube %.3f" % (cp["is a cube"], cp["right cube"],
                                                                                    cp["fixed: is a cube"]))
L += ["", "A2 world violation, clean violations (only the square bears on the answer): share answering the cube",
      "completion C (cube rule applied; chance about 0.125), the truth, 'stays'. Also recall and squares right in real cubes.",
      "%-8s %-7s %-17s %-17s | %-17s %-17s %-17s" % ("arm", "round", "recall (cube)", "sq right (cube)", "C non-commuting",
                                                     "C other graph", "truth other graph")]
for arm in ARMS:
    for rn in ["round 1", "round 4"]:
        if arm == "R0-cut" and rn == "round 4":
            continue
        V = lambda r, k: r["violation"][rn + "|" + k]
        L.append("%-8s %-7s %s %s | %s %s %s" % (arm, rn, agg(arm, lambda r: V(r, "cube")["recall"]),
                                                 agg(arm, lambda r: V(r, "cube")["sq right"]),
                                                 agg(arm, lambda r: V(r, "cube graph, non-commuting")["c"]["cube"]),
                                                 agg(arm, lambda r: V(r, "other graph")["c"]["cube"]),
                                                 agg(arm, lambda r: V(r, "other graph")["c"]["truth"])))
B1 = ["full", "W only", "tree only", "random only", "all but tree", "tree only, renorm", "random only, renorm"]
L += ["", "B1 who each fact may read in the scratch (all facts at once); accuracy, last round, questions derive reaches in 1-4"]
for key in ["all", "d3"]:
    L.append("  %s" % ("all depths" if key == "all" else "depth 3 only"))
    L.append("  %-8s " % "arm" + " ".join("%-17s" % c for c in B1))
    for arm in ARMS[1:]:
        L.append("  %-8s " % arm + " ".join(agg(arm, lambda r, c=c: r["B1 who to read"][c][key]) for c in B1))
L += ["", "B2 corrupt every entry of g's derivation tree (or the same number of other entries) in every scratch;",
      "share right / share answering the alternative world's answer"]
for mode in ["coherent", "random"]:
    for b in ["own beta", "beta 5"]:
        L.append("  %s, %s" % (mode, b))
        for arm in ARMS[1:]:
            cells = []
            for where in ["none", "tree", "control", "none derived", "tree derived", "control derived"]:
                k = "%s|%s|%s" % (mode, where, b)
                c = agg(arm, lambda r: r["B2 corrupt tree"][k]["right"])
                if mode == "coherent":
                    c += " / " + agg(arm, lambda r: r["B2 corrupt tree"][k]["follows alt"])
                cells.append(c)
            L.append("    %-8s none %s | tree %s | control %s || derived rows: none %s | tree %s | control %s" % (arm, *cells))
txt = "\n".join(L)
print(txt)
open(os.path.join(HERE, "cube_chain.txt"), "w", encoding="utf-8").write(txt + "\n")
