"""Dose check for T3 (added after the main tests, 2026-12-30): one written entry at the median strength is about
1.8% of the scratch matrix's weight (sum of beta about 34 over 48 facts), so T3 is rerun with the fix / corruption
strength beta in {median, 5, 34}. Same items and controls as 55_pool_tests.t3_steer (same rng seed 7).
usage: python dose.py > dose.txt"""
import importlib.util, json, os, sys
import numpy as np, torch
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("m55", os.path.join(ROOT, "55_pool_tests.py"))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
import pool_common as C
dev = torch.device("cuda:1")
probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
info = M.probe_info(probe)
orig = M.median_beta
res = {}
for arm, n in M.SEEDS.items():
    if arm == "R0-cut":
        continue
    for s in range(n):
        tag = "%s_s%d" % (arm, s)
        model, R = M.load(tag, dev)
        P, _ = C.probe_rounds(model, probe["eps"], dev, R=R)
        for dose in ("median", 5.0, 34.0):
            M.median_beta = orig if dose == "median" else (lambda P, d=dose: d)
            r, _ = M.t3_steer(model, probe, info, P, R, dev, np.random.default_rng(7))
            res.setdefault(arm, {}).setdefault(str(dose), []).append(r)
json.dump(res, open(os.path.join(HERE, "dose.json"), "w"), indent=1)
print("T3 dose check: n pooled over seeds; steer = fix - matched control (derived premises, every round);")
print("negative = a right answer's derived premise corrupted every round\n")
for arm, d in res.items():
    for dose, rs in d.items():
        xs = [r["every round"]["all"] for r in rs]; n = sum(x["n"] for x in xs)
        fx = sum(x["fix"] * x["n"] for x in xs if x["n"]) / n if n else float("nan")
        ct = sum(x["control"] * x["n"] for x in xs if x["n"]) / n if n else float("nan")
        ng = [r["negative"] for r in rs]; nn = sum(x["n"] for x in ng)
        w = lambda k: sum(x[k] * x["n"] for x in ng if x["n"]) / nn
        print("%-8s beta %-6s fix n %3d fix %.3f ctl %.3f steer %+.3f | negative n %d follows %.3f stays right %.3f other %.3f; unrelated-corruption control stays right %.3f"
              % (arm, dose, n, fx, ct, fx - ct, nn, w("follows"), w("stays_right"), w("other"), w("control_stays_right")))
