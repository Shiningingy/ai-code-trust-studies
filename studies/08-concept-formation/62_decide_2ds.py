"""Round 2D-s decision (SLICE_POOL_DESIGN.md draft 2): the pre-registered comparisons and a summary of T13 and T12.
Writes output/stage_a/ink/decide_2ds.txt and, per tag, the per-item exam arrays tests_slice/items_t1_<tag>.npz.

1. Primary outcome: exam accuracy at depth>=2 on probe_norew_300 (58's T1 "exam" value over all scored items, not
   58's "clean depth>=2"; the design quotes 0.921 for softmax, which is this value). 58 stores only the totals, so the exam
   is rerun here (IC.run_rows + IC.exam_correct, as 58's eval_exam) and must reproduce 58's depth>=2 value exactly.
   Decision rule (pre-registered): same sign in all 3 seeds, a 95% CI that excludes 0 from a bootstrap over the
   probe's episodes (the same 300 episodes for every seed; per draw, the seed mean of the paired differences), and
   a seed-mean gap of at least 3 points. Same sign in 3 seeds happens by chance with probability 1/8 per direction
   (1/4 for either direction; the design's "1/4 per direction" was a slip), so a passed claim is "suggestive".
   Secondary comparisons get the same computation but are labelled exploratory.
   Primary: hard-head - ink-S-softmax, hard-head - hard-shared. Secondary (predictions 5, 6): hard-shared - softmax,
   top3-head - hard-head, ink-S-softmax - top3-head.
2. Aggregation test (stated in advance): softmax's lead over hard-head on items with >= 4 direct premises minus its
   lead on items with 3 (T13d items: clean, depth >= 1). Same episode bootstrap.
3. T13 summary (60's tests_slice.json): MI per hop, null mass per head, coverage vs class-matched null, head
   ablation and rotation.
4. T3 margin (58, 'B derive premise', exploratory here) and T12 mediation (59), arm - ink-S-softmax (T12: the item
   sets differ by tag, so the difference uses independent bootstraps per tag); gs per head (design: reported).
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
SL = os.path.join(D, "tests_slice")
FULL = "ink-S-softmax"
ARMS = [FULL, "hard-head", "hard-shared", "top3-head"]
SEEDS = [0, 1, 2]
B = 2000
_s = importlib.util.spec_from_file_location("t60", os.path.join(HERE, "60_slice_tests.py"))
T60 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T60)
T58 = T60.T58
t58 = json.load(open(os.path.join(D, "tests", "tests.json")))
t60 = json.load(open(os.path.join(SL, "tests_slice.json")))
L = []


def tags(a):
    return ["%s_s%d" % (a, s) for s in SEEDS]


# ---------------------------------------------------------------- per-item exam arrays
probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
infos = [IC.episode_info(e) for e in eps]
rows = IC.build_rows(infos, seed=0)
ep_of_row = np.array([i for i, _, _ in rows])
items = T60.items_of(infos, rows)                                      # T13d items: clean, depth >= 1
npr = np.array([len(T60.prem_of(infos[rows[j][0]], g)) for j, g in items])
ep_item = np.array([rows[j][0] for j, _ in items])
dev = torch.device("cuda:1")
R = {}
for a in ARMS:
    for t in tags(a):
        f = os.path.join(SL, "items_t1_%s.npz" % t)
        if not os.path.exists(f):
            model, kind = T58.load(t, dev)
            with torch.no_grad():
                res = IC.run_rows(model, eps, infos, rows, dev, kind)
            right, sc, cr, _ = IC.exam_correct(res, infos, rows)
            np.savez_compressed(f, right=right, sc=sc, cr=cr)
        z = np.load(f)
        right, sc, cr = z["right"].astype(bool), z["sc"].astype(bool), z["cr"]
        for key, k in (("depth>=2", 2), ("depth>=3", 3)):
            m = sc & (cr >= k)
            got, ref = right[m].mean(), t58[t]["T1/T2"]["exam"][key]
            assert abs(got - ref) < 1e-9, (t, key, got, ref)
        item_right = np.array([right[j, list(rows[j][1]).index(g)] for j, g in items])
        R[t] = dict(right=right, sc=sc, cr=cr, item_right=item_right)
L.append("per-item exams reproduce 58's T1 depth>=2 and depth>=3 exactly for all %d tags" % len(R))

NE = len(eps)
rng = np.random.default_rng(62)
W = np.stack([np.bincount(rng.integers(0, NE, NE), minlength=NE) for _ in range(B)])   # (B, episodes) draw counts


def per_ep(right, mask, ep):
    """Per-episode (right count, item count) for the selected items."""
    return (np.bincount(ep[mask], weights=right[mask].astype(float), minlength=NE),
            np.bincount(ep[mask], minlength=NE).astype(float))


def acc_draws(t, k):
    r = R[t]
    m = r["sc"] & (r["cr"] >= k)
    ep = np.broadcast_to(ep_of_row[:, None], m.shape)
    c, n = per_ep(r["right"], m, ep)
    return c.sum() / n.sum(), (W @ c) / (W @ n)


def verdict(d_seeds, lo, hi, primary=True):
    same = all(x > 0 for x in d_seeds) or all(x < 0 for x in d_seeds)
    excl = lo > 0 or hi < 0
    big = abs(np.mean(d_seeds)) >= 0.03
    if same and excl and big:
        return "CLAIMED (suggestive: 3 seeds)" if primary else "exploratory: passes the rule"
    return "unresolved (%s)" % ", ".join(n for n, ok in (("signs differ", not same), ("CI includes 0", not excl),
                                                          ("gap < 3 pts", not big)) if ok)


L.append("")
L.append("1. Exam accuracy, probe_norew_300 (seed mean, per seed)")
for key, k in (("depth>=2", 2), ("depth>=3", 3)):
    L.append("  " + key)
    for a in ARMS:
        v = [acc_draws(t, k)[0] for t in tags(a)]
        L.append("    %-14s %.3f  (%s)" % (a, np.mean(v), " ".join("%.3f" % x for x in v)))
pairs = [("hard-head", FULL, "PRIMARY 1"), ("hard-head", "hard-shared", "PRIMARY 2"), ("hard-shared", FULL, "pred 5"),
         ("top3-head", "hard-head", "pred 6a"), (FULL, "top3-head", "pred 6b")]
for key, k in (("depth>=2", 2), ("depth>=3", 3)):
    L.append("  paired differences, %s (episode bootstrap of the seed mean, %d draws)" % (key, B))
    for a, b, lab in pairs:
        pts, draws = [], []
        for s in SEEDS:
            pa, da = acc_draws("%s_s%d" % (a, s), k)
            pb, db = acc_draws("%s_s%d" % (b, s), k)
            pts.append(pa - pb)
            draws.append(da - db)
        dm = np.mean(draws, 0)
        lo, hi = np.percentile(dm, [2.5, 97.5])
        L.append("    %-9s %-12s - %-14s %+.3f [%+.3f, %+.3f]  seeds %s  -> %s" % (
            lab, a, b, np.mean(pts), lo, hi, " ".join("%+.3f" % x for x in pts),
            verdict(pts, lo, hi, lab.startswith("PRIMARY")) if key == "depth>=2" else "(depth>=3 beside)"))

# ---------------------------------------------------------------- 2 aggregation test
L.append("")
L.append("2. Aggregation test (T13d items: clean, depth>=1): accuracy by direct premises; lead = softmax - arm")
groups = (("1-2", npr <= 2), ("3", npr == 3), (">=4", npr >= 4))
L.append("  items per seed: %s" % {nm: int(m.sum()) for nm, m in groups})
for a in ARMS:
    v = {nm: [R[t]["item_right"][m].mean() for t in tags(a)] for nm, m in groups}
    L.append("    %-14s %s" % (a, "  ".join("%s %.3f" % (nm, np.mean(v[nm])) for nm, _ in groups)))
for a in ARMS[1:]:
    pts, draws = [], []
    for s in SEEDS:
        tf, ta = "%s_s%d" % (FULL, s), "%s_s%d" % (a, s)
        lead = {}
        for nm, m in groups[1:]:
            cf, n = per_ep(R[tf]["item_right"], m, ep_item)
            ca, _ = per_ep(R[ta]["item_right"], m, ep_item)
            lead[nm] = ((cf.sum() - ca.sum()) / n.sum(), (W @ cf - W @ ca) / (W @ n))
        pts.append(lead[">=4"][0] - lead["3"][0])
        draws.append(lead[">=4"][1] - lead["3"][1])
    lo, hi = np.percentile(np.mean(draws, 0), [2.5, 97.5])
    L.append("    lead(>=4) - lead(3), %-12s %+.3f [%+.3f, %+.3f]  seeds %s   (> 0 = pooling explains the loss)" % (
        a, np.mean(pts), lo, hi, " ".join("%+.3f" % x for x in pts)))

# ---------------------------------------------------------------- 3 T13 summary
L.append("")
L.append("3. T13 (60, clean depth>=1 items), seed means")
L.append("  T13a MI bits (head x class, by mass) per hop [floor]; max null mass of any head, any hop")
for a in ARMS:
    s_ = []
    for h in ("hop 0", "hop 1", "hop 2"):
        mi = np.mean([t60[t]["T13"]["T13a"][h]["MI bits"] for t in tags(a)])
        fl = np.mean([t60[t]["T13"]["T13a"][h]["MI floor"] for t in tags(a)])
        s_.append("%s %.2f [%.3f]" % (h, mi, fl))
    nullmax = max(v["mass"]["null"] for t in tags(a) for h in ("hop 0", "hop 1", "hop 2")
                  for v in t60[t]["T13"]["T13a"][h]["per head"].values())
    ent = np.mean([v["entropy bits"] for t in tags(a) for h in ("hop 0", "hop 1", "hop 2")
                   for v in t60[t]["T13"]["T13a"][h]["per head"].values()])
    L.append("    %-14s %s  null max %.3f  mean entropy %.2f bits" % (a, "  ".join(s_), nullmax, ent))
L.append("  T13a class with the largest weight mass for each head at hops 0 and 1 (seed 0/1/2: class and its mass)")
for a in ARMS:
    for h in ("hop 0", "hop 1"):
        cells = []
        for hd in ("head 0", "head 1", "head 2", "head 3"):
            per = []
            for t in tags(a):
                ms = t60[t]["T13"]["T13a"][h]["per head"][hd]["mass"]
                c = max(ms, key=ms.get)
                per.append("%s %.2f" % (c.replace("same ", "s.").replace("answer stone", "ans").replace("neither", "nei"), ms[c]))
            cells.append("%s: %s" % (hd[-1], "/".join(per)))
        L.append("    %-14s %s  %s" % (a, h, " | ".join(cells)))
L.append("  T13b coverage of >= 2 premises: last hop [null] | all hops [null]")
for a in ARMS:
    g = lambda k: np.mean([t60[t]["T13"]["T13b"][k] for t in tags(a)])
    L.append("    %-14s %.3f [%.3f] | %.3f [%.3f]  n %d" % (a, g("last hop"), g("null last hop"), g("all hops"),
                                                          g("null all hops"), t60[tags(a)[0]]["T13"]["T13b"]["n"]))
L.append("  T13c depth>=2 accuracy: intact | one head ablated (0 1 2 3) | rotated (hard-head only)")
for a in ARMS:
    it = np.mean([t60[t]["T13"]["acc depth>=2"] for t in tags(a)])
    ab = [np.mean([t60[t]["T13"]["T13c"]["head %d" % x]["acc depth>=2"] for t in tags(a)]) for x in range(4)]
    rot = [t60[t]["T13"]["T13c"].get("rotated", {}).get("acc depth>=2") for t in tags(a)]
    rs = ("%.3f (%s)" % (np.mean(rot), " ".join("%.3f" % x for x in rot))) if all(x is not None for x in rot) else "-"
    L.append("    %-14s %.3f | %s | %s" % (a, it, " ".join("%.3f" % x for x in ab), rs))
L.append("  T13d accuracy by rule (seed mean)")
rules = sorted(t60[tags(FULL)[0]]["T13"]["T13d"]["by rule"])
L.append("    %-14s %s" % ("", " ".join("%7s" % r_ for r_ in rules)))
for a in ARMS:
    L.append("    %-14s %s" % (a, " ".join("%7.3f" % np.mean([t60[t]["T13"]["T13d"]["by rule"][r_]["acc"] for t in tags(a)])
                                         for r_ in rules)))

# ---------------------------------------------------------------- 4 T3 and T12
L.append("")
L.append("4. T3 'B derive premise' (exploratory here): answer changed, target - control; arm - softmax per seed")
for order in ("frozen", "free"):
    base = [t58[t]["T3"]["B derive premise"]["target|" + order]["changed"] -
            t58[t]["T3"]["B derive premise"]["control|" + order]["changed"] for t in tags(FULL)]
    for a in ARMS:
        m = [t58[t]["T3"]["B derive premise"]["target|" + order]["changed"] -
             t58[t]["T3"]["B derive premise"]["control|" + order]["changed"] for t in tags(a)]
        L.append("    %-6s %-14s margin %+.3f (%s)  - softmax %+.3f" % (order, a, np.mean(m), " ".join("%+.3f" % x for x in m),
                                                                    np.mean(m) - np.mean(base)))
L.append("  T12 mediation (big probe): mediated = p free - p frozen; over ctrl = p free - p ctrl (item bootstrap)")
def t12(tag):
    rng2 = np.random.default_rng([ord(c) for c in tag])          # per tag, reproducible
    f = os.path.join(SL, "t12", "items_%s.npz" % tag)
    if not os.path.exists(f):
        f = os.path.join(D, "tests_cmp", "items_%s.npz" % tag)
    d = np.load(f)
    pf, pz, pc, pcv = d["p free"].astype(float), d["p frozen"].astype(float), d["p ctrl"].astype(float), d["p ctrl valid"]
    n = len(pf)
    out = np.zeros((B, 2))
    for b in range(B):
        i = rng2.integers(0, n, n)
        cv = pcv[i]
        out[b] = (pf[i].mean() - pz[i].mean(), pf[i].mean() - pc[i][cv].mean() if cv.any() else np.nan)
    return np.array([pf.mean() - pz.mean(), pf.mean() - pc[pcv].mean()]), out


st = {}
for a in ARMS:
    try:
        per = [t12(t) for t in tags(a)]
    except FileNotFoundError:
        L.append("    %-14s missing T12 item files" % a)
        continue
    st[a] = per
    pt = np.mean([p[0] for p in per], 0)
    bs = np.mean([p[1] for p in per], 0)
    lo, hi = np.percentile(bs, 2.5, 0), np.percentile(bs, 97.5, 0)
    L.append("    %-14s mediated %+.3f [%+.3f, %+.3f]  over ctrl %+.3f [%+.3f, %+.3f]" % (a, pt[0], lo[0], hi[0], pt[1], lo[1], hi[1]))
if FULL in st:
    L.append("  arm - softmax (seed-mean difference; independent item bootstraps per tag, 95% CI; per-seed points)")
    for a in ARMS[1:]:
        if a not in st:
            continue
        dp = np.stack([p[0] for p in st[a]]) - np.stack([p[0] for p in st[FULL]])
        db = np.nanmean(np.stack([p[1] for p in st[a]]) - np.stack([p[1] for p in st[FULL]]), 0)
        lo, hi = np.nanpercentile(db, 2.5, 0), np.nanpercentile(db, 97.5, 0)
        for k, nm in enumerate(("mediated", "over ctrl")):
            L.append("    %-14s %-9s %+.3f [%+.3f, %+.3f]  seeds %s" % (a, nm, dp[:, k].mean(), lo[k], hi[k],
                                                                     " ".join("%+.3f" % x for x in dp[:, k])))
L.append("")
L.append("5. gs per head (read gain), per seed")
for a in ARMS:
    L.append("    %-14s %s" % (a, "  |  ".join(" ".join("%.2f" % x for x in np.ravel(t60[t]["gs"])) for t in tags(a))))

open(os.path.join(D, "decide_2ds.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
