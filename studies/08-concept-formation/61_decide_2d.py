"""Round 2D decision (COMPRESS_POOL_DESIGN.md draft 2): the pre-registered comparisons, from 58's tests.json, 59's
tests_cmp.json and items_<tag>.npz. Writes output/stage_a/ink/decide_2d.txt.

1. Accuracy (T1, probe_norew_300): per-seed paired differences between arms at depth>=2 / >=3, and a normal-approx
   95% CI of the seed-mean difference (binomial variance per arm and seed, arms treated as independent: conservative,
   since the items are the same for every arm).
2. Sequential test (T3 'B derive premise': answer changed, target minus control; frozen and free order; T4: earliest
   minus random, right after one fix). Decision (pre-registered): the per-seed margin difference vs full > 0 in all 3
   seeds AND a 95% CI that excludes 0. Deviation: the design asked for a bootstrap over items, but 58 does not save
   T3/T4 item arrays; the CI here is the conservative binomial normal approximation (pooled seeds).
3. Mediation (T12, big probe): answer changed when p is corrupted with m free, with m frozen at its clean token, and
   for p's control; mediated = free - frozen; share = (free - frozen) / free; effect over control = free - ctrl.
   Bootstrap over items within each seed (2000 draws), seed-mean; arm minus full.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "output", "stage_a", "ink")
FULL = "ink-S-softmax"
ARMS = [FULL, "cmp-win", "cmp", "cmp-open", "cmp-open-mixed", "cmp-open-rule"]
SEEDS = [0, 1, 2]
t58 = json.load(open(os.path.join(D, "tests", "tests.json")))
t59 = json.load(open(os.path.join(D, "tests_cmp", "tests_cmp.json")))
L = []


def ci_str(m, se):
    return "%+.3f [%+.3f, %+.3f]%s" % (m, m - 1.96 * se, m + 1.96 * se, " *" if abs(m) > 1.96 * se else "")


# ---------------------------------------------------------------- 1 accuracy
def acc(tag, key):
    r = t58[tag]["T1/T2"]
    return r["exam"][key], r["exam"].get("n " + key) or r["exam"].get("n")


L.append("1. Accuracy, probe_norew_300 (seed mean; per-seed differences s0 s1 s2; CI conservative, '*' = excludes 0)")
nkey = {}
for key in ("depth>=2", "depth>=3"):
    L.append("  " + key)
    for a in ARMS:
        v = [t58["%s_s%d" % (a, s)]["T1/T2"]["exam"][key] for s in SEEDS]
        L.append("    %-15s %.3f  (%s)" % (a, np.mean(v), " ".join("%.3f" % x for x in v)))
pairs = [("cmp-win", FULL), ("cmp", FULL), ("cmp-open", FULL), ("cmp-open-mixed", FULL), ("cmp-open-rule", FULL),
         ("cmp", "cmp-win"), ("cmp-open", "cmp"), ("cmp-open-mixed", "cmp-open"), ("cmp-open-rule", "cmp-open")]


def _counts():
    """Scored exam items by depth on probe_norew_300 (the same rows for every arm, ink_common.build_rows seed 0)."""
    import pool_common as C
    import ink_common as IC
    probe = C.T51.build_probe(os.path.join("E:/alchemy-s08", "transfer", "probe_norew_300.pkl"))
    infos = [IC.episode_info(e) for e in probe["eps"]]
    cr = np.concatenate([infos[i]["cr"][ex][sc] for i, ex, sc in IC.build_rows(infos, seed=0)])
    return {"depth>=2": int((cr >= 2).sum()), "depth>=3": int((cr >= 3).sum())}


NCOUNT = _counts()
L.insert(0, "items per seed: %s" % NCOUNT)


def n_items(tag, key):
    return NCOUNT[key]


for key in ("depth>=2", "depth>=3"):
    L.append("  paired, " + key)
    for a, b in pairs:
        d = [t58["%s_s%d" % (a, s)]["T1/T2"]["exam"][key] - t58["%s_s%d" % (b, s)]["T1/T2"]["exam"][key] for s in SEEDS]
        # binomial variance needs n; T1 stores the overall n; depth>=2 is a subset: use the item count from 'clean'
        var = 0.0
        ok = True
        for s in SEEDS:
            for t in (a, b):
                p = t58["%s_s%d" % (t, s)]["T1/T2"]["exam"][key]
                n = n_items("%s_s%d" % (t, s), key)
                if n is None:
                    ok = False
                    break
                var += p * (1 - p) / n
        se = np.sqrt(var) / len(SEEDS) if ok else float("nan")
        sign = "all +" if all(x > 0 for x in d) else ("all -" if all(x < 0 for x in d) else "mixed")
        L.append("    %-15s - %-15s %s   seeds %s  %s" % (a, b, ci_str(np.mean(d), se) if ok else "%+.3f" % np.mean(d),
                                                         " ".join("%+.3f" % x for x in d), sign))

# ---------------------------------------------------------------- 2 sequential (T3, T4)
L.append("")
L.append("2. Sequential test. T3 'B derive premise': answer changed, target - control (margin); arm - full per seed")
for order in ("frozen", "free"):
    L.append("  order " + order)
    marg = {}
    for a in ARMS:
        m, var = [], 0.0
        for s in SEEDS:
            r = t58["%s_s%d" % (a, s)]["T3"]["B derive premise"]
            n = r["n"]
            pt, pc = r["target|" + order]["changed"], r["control|" + order]["changed"]
            m.append(pt - pc)
            var += (pt * (1 - pt) + pc * (1 - pc)) / n
        marg[a] = (m, var)
        ratio = [t58["%s_s%d" % (a, s)]["T3"]["B derive premise"]["target|" + order]["changed"] /
                 max(t58["%s_s%d" % (a, s)]["T3"]["B derive premise"]["control|" + order]["changed"], 1e-9) for s in SEEDS]
        L.append("    %-15s margin %.3f (%s)  ratio %.2f  n %s" % (a, np.mean(m), " ".join("%+.3f" % x for x in m), np.mean(ratio),
                                                               [t58["%s_s%d" % (a, s)]["T3"]["B derive premise"]["n"] for s in SEEDS]))
    for a in ARMS[1:]:
        d = [x - y for x, y in zip(marg[a][0], marg[FULL][0])]
        se = np.sqrt(marg[a][1] + marg[FULL][1]) / len(SEEDS)
        verdict = "MORE SEQUENTIAL" if all(x > 0 for x in d) and np.mean(d) > 1.96 * se else "not shown"
        L.append("    %-15s - full: %s  seeds %s  -> %s" % (a, ci_str(np.mean(d), se), " ".join("%+.3f" % x for x in d), verdict))
L.append("  T4: right after one fix, earliest - random (frozen / free)")
for a in ARMS:
    v = {o: [t58["%s_s%d" % (a, s)]["T4"]["earliest|" + o]["right_after"][0] - t58["%s_s%d" % (a, s)]["T4"]["random|" + o]["right_after"][0]
             for s in SEEDS] for o in ("frozen", "free")}
    n = [t58["%s_s%d" % (a, s)]["T4"]["n"] for s in SEEDS]
    L.append("    %-15s frozen %+.3f (%s)  free %+.3f (%s)  n %s" % (a, np.mean(v["frozen"]), " ".join("%+.3f" % x for x in v["frozen"]),
                                                                 np.mean(v["free"]), " ".join("%+.3f" % x for x in v["free"]), n))

# ---------------------------------------------------------------- 3 mediation (T12)
L.append("")
L.append("3. Mediation T12 (big probe): answer changed; mediated = p free - p frozen; share = mediated / p free;")
L.append("   over ctrl = p free - p ctrl. Bootstrap over items within seed (2000), seed mean, 95% CI.")
rng = np.random.default_rng(61)


def boot_stats(tag, B=2000):
    d = np.load(os.path.join(D, "tests_cmp", "items_%s.npz" % tag))
    pf, pz, pc, pcv = d["p free"].astype(float), d["p frozen"].astype(float), d["p ctrl"].astype(float), d["p ctrl valid"]
    n = len(pf)
    out = np.zeros((B, 3))
    for b in range(B):
        i = rng.integers(0, n, n)
        f, z = pf[i].mean(), pz[i].mean()
        cv = pcv[i]
        c = pc[i][cv].mean() if cv.any() else np.nan
        out[b] = (f - z, (f - z) / f if f > 0 else np.nan, f - c)
    point = (pf.mean() - pz.mean(), (pf.mean() - pz.mean()) / pf.mean() if pf.mean() > 0 else np.nan,
             pf.mean() - pc[pcv].mean())
    return np.array(point), out, n


stats = {}
for a in ARMS:
    per = [boot_stats("%s_s%d" % (a, s)) for s in SEEDS if os.path.exists(os.path.join(D, "tests_cmp", "items_%s_s%d.npz" % (a, s)))]
    if len(per) < len(SEEDS):
        L.append("    %-15s missing item files" % a)
        continue
    pt = np.mean([p[0] for p in per], 0)
    bs = np.nanmean(np.stack([p[1] for p in per]), 0)
    stats[a] = (np.stack([p[0] for p in per]), np.stack([p[1] for p in per]))
    lo, hi = np.nanpercentile(bs, 2.5, 0), np.nanpercentile(bs, 97.5, 0)
    L.append("    %-15s mediated %+.3f [%+.3f, %+.3f]  share %.2f [%.2f, %.2f]  over ctrl %+.3f [%+.3f, %+.3f]  n %s" % (
        a, pt[0], lo[0], hi[0], pt[1], lo[1], hi[1], pt[2], lo[2], hi[2], [p[2] for p in per]))
if FULL in stats:
    L.append("  arm - full (seed-mean difference, bootstrap 95% CI; per-seed point differences)")
    for a in ARMS[1:]:
        if a not in stats:
            continue
        dp = stats[a][0] - stats[FULL][0]                        # (seeds, 3)
        db = np.nanmean(stats[a][1] - stats[FULL][1], 0)         # (B, 3)
        lo, hi = np.nanpercentile(db, 2.5, 0), np.nanpercentile(db, 97.5, 0)
        for k, nm in enumerate(("mediated", "share", "over ctrl")):
            L.append("    %-15s %-9s %+.3f [%+.3f, %+.3f]  seeds %s" % (a, nm, dp[:, k].mean(), lo[k], hi[k],
                                                                    " ".join("%+.3f" % x for x in dp[:, k])))

open(os.path.join(D, "decide_2d.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
