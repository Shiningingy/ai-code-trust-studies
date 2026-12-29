"""Checks for worlds.py and the generalised derive.closure (run before any transfer run; output kept in
output/stage_a/transfer/tests_worlds.txt).

usage: python tests_worlds.py <path to the derive.py of commit 1dc50b7 (before the n_s / n_a change)>
"""
import importlib.util
import pickle
import sys

import numpy as np

import data as D
import derive
import oracle as orc
import worlds as Wd

out = []
log = lambda *a: (print(*a), out.append(" ".join(str(x) for x in a)))
g = np.random.default_rng(123)

# 1. cube3 = Alchemy semantics: _set_table from oracle (sigma, pmap) equals oracle.outcome everywhere
bad = 0
for _ in range(500):
    sigma, pmap = orc.true_world(g)
    T = Wd._set_table(sigma, pmap, 3)
    bad += sum(T[p, s] != orc.outcome(sigma, pmap, s, p) for s in range(8) for p in range(6))
log("1. cube3 table vs oracle.outcome, 500 worlds x 48: mismatches", bad)
assert bad == 0

# 2. family statistics
for fam in ("cube2", "cube3", "cube4", "scr2", "scr4", "rand2", "rand4", "grid3x3", "grid3x4", "ring5", "ring9"):
    ws = [Wd.make_world(g, fam) for _ in range(200)]
    st = np.mean([(w["table"] == np.arange(w["n_s"])[None]).mean() for w in ws])
    # commuting share over pairs of actions that are not the same action: T_a T_b == T_b T_a on all states
    com = []
    idem = []
    for w in ws:
        T = w["table"]
        na = w["n_a"]
        for x in range(na):
            idem.append(bool((T[x][T[x]] == T[x]).all()))
            for y in range(x + 1, na):
                com.append(bool((T[x][T[y]] == T[y][T[x]]).all()))
    log("2. %-8s states %2d actions %2d stays %.3f idempotent %.3f commuting pairs %.3f" %
        (fam, ws[0]["n_s"], ws[0]["n_a"], st, np.mean(idem), np.mean(com)))
    if fam.startswith(("cube", "scr")):
        assert abs(st - 0.5) < 1e-9 and np.mean(idem) == 1.0

# 3. stage-1 wiring: target at step t = event t + j; nothing valid past the last event
bt, eps = Wd.batch_next(g, "cube4", 64, k=4, repeat_p=0.3)
for i, e in enumerate(eps):
    L = len(e["events"])
    for t in range(bt["qs"].shape[1]):
        for j in range(4):
            if t + j < L:
                assert bt["qmask"][i, t, j]
                assert bt["qs"][i, t, j] == bt["a"][i, t + j] and bt["qp"][i, t, j] == bt["b"][i, t + j]
                assert bt["qy"][i, t, j] == bt["c"][i, t + j]
            else:
                assert not bt["qmask"][i, t, j]
    assert not bt["valid"][i, L:].any()
reps = np.mean([sum(1 for x, ev in enumerate(e["events"]) if ev in e["events"][:x]) / max(len(e["events"]), 1)
                for e in eps if e["events"]])
log("3. batch_next wiring asserts passed (64 cube4 episodes); share of repeated events %.3f; max_exp %d" %
    (reps, eps[0]["max_exp"]))

# 4. teacher batch: targets are true outcomes, steps 0..L valid
bt, eps = Wd.batch_teacher(g, "cube3", 64, max_exp=20, repeat_frac=0.5)
for i, e in enumerate(eps):
    L = len(e["events"])
    assert bt["valid"][i, :L + 1].all() and not bt["valid"][i, L + 1:].any()
    inv_s = {int(t): k for k, t in enumerate(e["st"])}
    inv_p = {int(t): k for k, t in enumerate(e["pt"])}
    for t in range(L + 1):
        for q in range(4):
            s, p = inv_s[int(bt["qs"][i, t, q])], inv_p[int(bt["qp"][i, t, q])]
            assert bt["qy"][i, t, q] == e["st"][e["table"][p, s]]
log("4. batch_teacher targets checked (64 cube3 episodes)")

# 5. derive.closure with defaults = the old derive.closure, on the probe episodes
spec = importlib.util.spec_from_file_location("derive_old", sys.argv[1])
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
peps, _ = pickle.load(open("E:/alchemy-s08/probe_300.pkl", "rb"))
diff = 0
for e in peps:
    facts = [(s, p, orc.outcome(e["sigma"], e["pmap"], s, p)) for k, s, p in e["events"] if k == D.EV_EXP]
    diff += old.closure(facts) != derive.closure(facts)
log("5. derive.closure defaults vs old version on 300 probe episodes: episodes differing", diff)
assert diff == 0

# 6. the rules are sound on set-bit 2- and 4-cubes: every derived fact is true
for fam, ns, na in (("cube2", 4, 4), ("cube4", 16, 8)):
    wrong, n, by = 0, 0, {}
    for _ in range(300):
        e = Wd.make_episode(g, fam, share=0.4)
        facts = [(s, p, int(e["table"][p, s])) for s, p in e["events"]]
        for (s, p), (o, rule, _, _) in derive.closure(facts, n_s=ns, n_a=na).items():
            n += 1
            by[rule] = by.get(rule, 0) + 1
            wrong += o != e["table"][p, s]
    log("6. %s: derived facts %d, wrong %d, by rule %s" % (fam, n, wrong, by))
    assert wrong == 0

open("output/stage_a/transfer/tests_worlds.txt", "w").write("\n".join(out) + "\nALL PASSED\n")
print("ALL PASSED")
