"""Exports the small model's exam (probe_norew_300, ink_common.build_rows seed 0, the rows behind 58's T1 and 70's
decision) as JSON for the Claude API runs: per row the episode's shown facts (stone index, potion index, outcome
index), the 8 exam facts with their true outcomes, scored flag, closure depth, and 65's rule / n_der labels.
Also checks that every episode is a standard cube world (each potion sets one coordinate bit), so the rules paragraph
given to the LLM is true of it. Run with the study venv: E:/rocm-gpu/.venv/Scripts/python.exe research/sonnet_exam/export_exam.py
"""
import itertools
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.getcwd())
import ink_common as IC  # noqa: E402
import pool_common as C  # noqa: E402

probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
infos = [IC.episode_info(e) for e in eps]
rows = IC.build_rows(infos, seed=0)
z = np.load("output/stage_a/ink/tests_teach/rule_alts_items.npz")
rule, nder = z["rule"], z["nder"]
assert rule.shape == (len(rows), 8)
corners = list(itertools.product([0, 1], repeat=3))
out_eps, n_cube = [], 0
for i, inf in enumerate(infos):
    T = inf["truth"].reshape(8, 6)                       # T[s, p] = outcome stone
    ok = False                                            # is there a corner assignment + potion (axis, value) map?
    for perm in itertools.permutations(range(8)):
        pos = [corners[perm[s]] for s in range(8)]
        good = True
        used = []
        for p in range(6):
            fits = [(a, v) for a in range(3) for v in (0, 1)
                    if all(pos[T[s, p]] == tuple(v if k == a else pos[s][k] for k in range(3)) for s in range(8))]
            if len(fits) != 1:
                good = False
                break
            used.append(fits[0])
        if good and len(set(used)) == 6:                  # each (axis, value) used by exactly one potion, as RULES says
            ok = True
            break
    n_cube += ok
    out_eps.append(dict(facts=[[int(s), int(p), int(o)] for s, p, o in inf["facts"]], truth=[int(x) for x in inf["truth"]]))
out_rows = []
for j, (i, ex, scored) in enumerate(rows):
    out_rows.append(dict(row=j, ep=int(i), exam=[int(f) for f in ex], scored=[bool(x) for x in scored],
                         cr=[int(infos[i]["cr"][f]) for f in ex], rule=[str(x) for x in rule[j]], nder=[int(x) for x in nder[j]]))
json.dump(dict(source="probe_norew_300, ink_common.build_rows(seed=0); rule/nder from 65_rule_alts (rule_alts_items.npz)",
               episodes=out_eps, rows=out_rows), open("research/sonnet_exam/exam_rows.json", "w"), separators=(",", ":"))
assert n_cube == len(eps), n_cube
print("episodes", len(eps), "cube worlds", n_cube, "rows", len(rows),
      "scored", sum(sum(r["scored"]) for r in out_rows),
      "scored depth>=2", sum(s and c >= 2 for r in out_rows for s, c in zip(r["scored"], r["cr"])))
