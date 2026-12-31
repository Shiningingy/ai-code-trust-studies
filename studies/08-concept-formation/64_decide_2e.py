"""Round 2E decision (TEACHER_POOL_DESIGN.md draft 2). Writes output/stage_a/ink/decide_2e.txt; per-item exam arrays
tests_teach/items_t1_<tag>.npz.

1. Accuracy, depth>=2 on probe_norew_300 (58's T1 "exam" value; rerun per item here and asserted equal to 58).
   Paired on seed, bootstrap over the probe's episodes (the same draws for every arm and seed), seed mean.
   PRIMARY 2: teach-R - teach-S (gap >= 3 points). Others exploratory.
2. Chain effect (63's T15, big probe): per item, chain = drop(p, m free) - drop(p, m frozen) (drop in the
   probability of the clean answer). Per seed, the two arms' items are intersected on key (episode_g_m_p) and paired;
   bootstrap over the big probe's 2000 episodes (shared draws), seed mean. PRIMARY 1: teach-R - teach-S (gap >= 0.5
   points); premise-specific only if teach-R - teach-Rc also passes. Binary version and over-control (paired, items
   with a valid control only) beside; ratio changed(p free) / changed(p ctrl).
3. Manipulation check: 63's T14a premise share, teach-R above teach-S in all 3 seeds (commit round and exam read).
4. T14b AUROC; T3 margins (58); the -left / -cont comparisons.
Decision rule: same sign in all 3 seeds, 95% CI excludes 0, seed-mean gap at least the stated size. Same sign in 3
seeds happens by chance with probability 1/8 per direction: a passed claim is "suggestive".
"""
import importlib.util
import json
import os

import numpy as np
import torch

import pool_common as C
import ink_common as IC

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "output", "stage_a", "ink")
TT = os.path.join(D, "tests_teach")
SEEDS = [0, 1, 2]
B = 2000
_s = importlib.util.spec_from_file_location("t58", os.path.join(HERE, "58_ink_tests.py"))
T58 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T58)
t58 = json.load(open(os.path.join(D, "tests", "tests.json")))
t63 = json.load(open(os.path.join(TT, "tests_teach.json")))
t63s = json.load(open(os.path.join(TT, "tests_teach_snap7500.json"))) if os.path.exists(os.path.join(TT, "tests_teach_snap7500.json")) else {}
MAIN = ["ink-O-softmax", "teach-RW", "teach-S", "teach-R", "teach-Rc", "teach-H", "ink-S-softmax"]
CONT = ["teach-S-left", "teach-R-left", "teach-Rc-left", "teach-H-left", "teach-S-cont", "teach-R-cont"]
ALL = [a for a in MAIN + CONT if all("%s_s%d" % (a, s) in t58 for s in SEEDS)]
L = ["arms with all 3 seeds in tests.json: %s" % ALL]


def tags(a):
    return ["%s_s%d" % (a, s) for s in SEEDS]


def verdict(pts, lo, hi, gap, primary):
    same = all(x > 0 for x in pts) or all(x < 0 for x in pts)
    excl = lo > 0 or hi < 0
    big = abs(np.mean(pts)) >= gap
    if same and excl and big:
        return "CLAIMED (suggestive: 3 seeds)" if primary else "exploratory: passes the rule"
    return "unresolved (%s)" % ", ".join(n for n, ok in (("signs differ", not same), ("CI includes 0", not excl),
                                                          ("gap < %g" % gap, not big)) if ok)


# ---------------------------------------------------------------- 1 accuracy
probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
infos = [IC.episode_info(e) for e in eps]
rows = IC.build_rows(infos, seed=0)
ep_of_row = np.array([i for i, _, _ in rows])
NE = len(eps)
dev = torch.device("cuda:1")
R = {}
for a in ALL:
    for t in tags(a):
        f = os.path.join(TT, "items_t1_%s.npz" % t)
        if not os.path.exists(f):
            model, kind = T58.load(t, dev)
            res = IC.run_rows(model, eps, infos, rows, dev, kind)
            right, sc, cr, _ = IC.exam_correct(res, infos, rows)
            np.savez_compressed(f, right=right, sc=sc, cr=cr)
        z = np.load(f)
        R[t] = {k: z[k] for k in ("right", "sc", "cr")}
        for key, k in (("depth>=2", 2), ("depth>=3", 3)):
            m = R[t]["sc"] & (R[t]["cr"] >= k)
            assert abs(R[t]["right"][m].mean() - t58[t]["T1/T2"]["exam"][key]) < 1e-9, (t, key)
L.append("per-item exams reproduce 58's T1 for all %d tags" % len(R))
rng = np.random.default_rng(64)
W = np.stack([np.bincount(rng.integers(0, NE, NE), minlength=NE) for _ in range(B)])


def acc_draws(t, k):
    r = R[t]
    m = r["sc"] & (r["cr"] >= k)
    ep = np.broadcast_to(ep_of_row[:, None], m.shape)
    c = np.bincount(ep[m], weights=r["right"][m].astype(float), minlength=NE)
    n = np.bincount(ep[m], minlength=NE).astype(float)
    return c.sum() / n.sum(), (W @ c) / (W @ n)


L.append("")
L.append("1. Exam accuracy, probe_norew_300 (seed mean, per seed); W-only depth>=2 and ink gain beside")
for a in ALL:
    v2 = [acc_draws(t, 2)[0] for t in tags(a)]
    v3 = [acc_draws(t, 3)[0] for t in tags(a)]
    wo = np.mean([t58[t]["T1/T2"]["W only"]["depth>=2"] for t in tags(a)])
    L.append("    %-15s d>=2 %.3f (%s)  d>=3 %.3f  W-only %.3f  gain %+.3f" % (a, np.mean(v2), " ".join("%.3f" % x for x in v2),
                                                                             np.mean(v3), wo, np.mean(v2) - wo))
ACC_PAIRS = [("teach-R", "teach-S", "PRIMARY 2"), ("teach-R", "teach-Rc", "control"), ("teach-Rc", "teach-S", "expl"),
             ("teach-H", "teach-S", "expl"), ("teach-RW", "ink-O-softmax", "pred 5a"), ("teach-S", "teach-RW", "pred 5b"),
             ("teach-S", "ink-S-softmax", "repro"), ("teach-R-left", "teach-S-left", "pred 7"),
             ("teach-R-left", "teach-R-cont", "R lost"), ("teach-S-left", "teach-S-cont", "S lost"),
             ("teach-Rc-left", "teach-S-left", "expl"), ("teach-H-left", "teach-S-left", "expl")]
L.append("  paired differences, depth>=2 (episode bootstrap of the seed mean, %d draws)" % B)
for a, b, lab in ACC_PAIRS:
    if a not in ALL or b not in ALL:
        continue
    pts, dr = [], []
    for s in SEEDS:
        pa, da = acc_draws("%s_s%d" % (a, s), 2)
        pb, db = acc_draws("%s_s%d" % (b, s), 2)
        pts.append(pa - pb)
        dr.append(da - db)
    lo, hi = np.percentile(np.mean(dr, 0), [2.5, 97.5])
    L.append("    %-9s %-14s - %-14s %+.3f [%+.3f, %+.3f]  seeds %s  -> %s" % (
        lab, a, b, np.mean(pts), lo, hi, " ".join("%+.3f" % x for x in pts), verdict(pts, lo, hi, 0.03, lab.startswith("PRIMARY"))))

# ---------------------------------------------------------------- 2 chain (T15)
L.append("")
L.append("2. Chain effect (T15, big probe). Per arm (seed mean): items, drop p free / frozen / ctrl, chain (drop), chain (changed),")
L.append("   over ctrl (drop, valid items), ratio changed free / ctrl")
NB = 2000
rngB = np.random.default_rng(641)
WB = np.stack([np.bincount(rngB.integers(0, NB, NB), minlength=NB) for _ in range(B)])
T15 = {}
for a in ALL:
    for t in tags(a):
        f = os.path.join(TT, "t15_%s.npz" % t)
        if os.path.exists(f):
            z = np.load(f)
            T15[t] = {k: z[k] for k in z.files}
for a in ALL:
    if not all(t in T15 for t in tags(a)):
        continue
    rows_ = []
    for t in tags(a):
        z = T15[t]
        cv = z["ctrl valid"].astype(bool)
        rows_.append((len(z["key"]), z["drop p free"].mean(), z["drop p frozen"].mean(), z["drop p ctrl"][cv].mean(),
                      (z["drop p free"] - z["drop p frozen"]).mean(),
                      (z["changed p free"].astype(float) - z["changed p frozen"]).mean(),
                      (z["drop p free"] - z["drop p ctrl"])[cv].mean(),
                      z["changed p free"][cv].mean() / max(z["changed p ctrl"][cv].mean(), 1e-9)))
    m = np.mean(rows_, 0)
    L.append("    %-15s n %5.0f  drop %.4f / %.4f / %.4f  chain %+.4f  chain(bin) %+.4f  over ctrl %+.4f  ratio %.2f" % ((a,) + tuple(m)))


def chain_pair(a, b, field):
    pts, dr, ns = [], [], []
    for s in SEEDS:
        za, zb = T15["%s_s%d" % (a, s)], T15["%s_s%d" % (b, s)]
        common, ia, ib = np.intersect1d(za["key"], zb["key"], return_indices=True)
        ns.append(len(common))
        if field == "chain":
            va = za["drop p free"][ia] - za["drop p frozen"][ia]
            vb = zb["drop p free"][ib] - zb["drop p frozen"][ib]
            keep = np.ones(len(common), bool)
        elif field == "chain(bin)":
            va = za["changed p free"][ia].astype(float) - za["changed p frozen"][ia]
            vb = zb["changed p free"][ib].astype(float) - zb["changed p frozen"][ib]
            keep = np.ones(len(common), bool)
        else:                                                       # over ctrl, items valid in both
            va = za["drop p free"][ia] - za["drop p ctrl"][ia]
            vb = zb["drop p free"][ib] - zb["drop p ctrl"][ib]
            keep = za["ctrl valid"][ia].astype(bool) & zb["ctrl valid"][ib].astype(bool)
        d = (va - vb)[keep]
        ep = za["episode"][ia][keep]
        c = np.bincount(ep, weights=d, minlength=NB)
        n = np.bincount(ep, minlength=NB).astype(float)
        pts.append(c.sum() / n.sum())
        dr.append((WB @ c) / (WB @ n))
    lo, hi = np.percentile(np.mean(dr, 0), [2.5, 97.5])
    return pts, lo, hi, ns


CH_PAIRS = [("teach-R", "teach-S", "PRIMARY 1"), ("teach-R", "teach-Rc", "premise-spec"), ("teach-Rc", "teach-S", "expl"),
            ("teach-H", "teach-S", "pred 4"), ("teach-S", "ink-O-softmax", "expl"), ("teach-RW", "teach-S", "expl"),
            ("teach-S", "ink-S-softmax", "repro"), ("teach-R-left", "teach-S-left", "pred 7"),
            ("teach-R-left", "teach-R-cont", "R lost"), ("teach-S-left", "teach-S-cont", "S lost")]
L.append("  paired on the items both arms have (intersection per seed), episode bootstrap of the seed mean")
for field, gap in (("chain", 0.005), ("chain(bin)", 0.005), ("over ctrl", 0.005)):
    L.append("  " + field)
    for a, b, lab in CH_PAIRS:
        if not all(t in T15 for t in tags(a) + tags(b)):
            continue
        pts, lo, hi, ns = chain_pair(a, b, field)
        prim = lab in ("PRIMARY 1", "premise-spec") and field == "chain"
        L.append("    %-12s %-14s - %-14s %+.4f [%+.4f, %+.4f]  seeds %s  n %s  -> %s" % (
            lab, a, b, np.mean(pts), lo, hi, " ".join("%+.4f" % x for x in pts), ns, verdict(pts, lo, hi, gap, prim)))

# ---------------------------------------------------------------- 3 manipulation check, T14
L.append("")
L.append("3. T14a premise share (null left out, mass-weighted over hops x heads): commit round | exam read [uniform floor]")
for src, nm in ((t63, "10k / -left / -cont"), (t63s, "7.5k snapshot")):
    if not src:
        continue
    L.append("  " + nm)
    for a in ALL:
        if not all(t in src for t in tags(a)):
            continue
        st = [src[t]["T14"]["step premise share"] for t in tags(a)]
        ex = [src[t]["T14"]["exam premise share"] for t in tags(a)]
        fl = np.mean([src[t]["T14"]["exam premise floor (uniform)"] for t in tags(a)])
        L.append("    %-15s %.3f (%s) | %.3f (%s) [%.3f]" % (a, np.mean(st), " ".join("%.3f" % x for x in st), np.mean(ex),
                                                          " ".join("%.3f" % x for x in ex), fl))
if all(t in t63 for t in tags("teach-R") + tags("teach-S")):
    ok = all(t63["teach-R_s%d" % s]["T14"][k] > t63["teach-S_s%d" % s]["T14"][k] for s in SEEDS
             for k in ("step premise share", "exam premise share"))
    L.append("  manipulation check (teach-R > teach-S, all seeds, both reads): %s" % ("PASSED" if ok else "FAILED"))
L.append("  T14b AUROC on odd probe episodes (depth>=1 / depth>=2): confidence | post-hoc linear | check head")
for a in ALL:
    if not all(t in t63 for t in tags(a)):
        continue
    g = lambda k: np.mean([t63[t]["T14"].get(k, np.nan) for t in tags(a)])
    L.append("    %-15s %.3f / %.3f | %.3f / %.3f | %.3f / %.3f" % (a, g("AUROC conf odd depth>=1"), g("AUROC conf odd depth>=2"),
                                                                g("AUROC posthoc odd depth>=1"), g("AUROC posthoc odd depth>=2"),
                                                                g("AUROC check odd depth>=1"), g("AUROC check odd depth>=2")))

# ---------------------------------------------------------------- 4 T3
L.append("")
L.append("4. T3 'B derive premise' (exploratory): answer changed, target - control, free order (seed mean, per seed)")
for a in ALL:
    m = [t58[t]["T3"]["B derive premise"]["target|free"]["changed"] - t58[t]["T3"]["B derive premise"]["control|free"]["changed"]
         for t in tags(a)]
    L.append("    %-15s %+.3f (%s)" % (a, np.mean(m), " ".join("%+.3f" % x for x in m)))

open(os.path.join(D, "decide_2e.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
