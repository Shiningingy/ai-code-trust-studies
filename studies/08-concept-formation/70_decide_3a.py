"""Round 3A decision (CANVAS_DRAFT_DESIGN.md, draft 4 + "As built"). Inference only, CPU by default.
Writes output/stage_a/ink/decide_3a.txt and per-item exam arrays output/stage_a/ink/tests_canvas/items_t1_<tag>.npz.

Items: probe_norew_300, ink_common.build_rows(seed 0), scored exam facts at closure depth >= 2 (the base of 65).
rule / n_der per item from 65's saved arrays (tests_teach/rule_alts_items.npz; same probe, same rows, asserted).
Primaries (pre-registered with 3 seeds; Allen cut the round to 2 seeds on 2026-12-31):
  1. SQUARE + UNDO, n_der = 1: canvas-exam - W-exam.
  2. SQUARE + UNDO, n_der = 1: canvas-exam - scrambled-exam.
  3. inferred accuracy overall (scored, closure depth >= 1, as "inferred" in ink_common.eval_exam): canvas - c-base;
     the canvas must not cost accuracy (a non-inferiority question).
Rules used here (blind review, 2027-01-01): primaries 1-2 pass when every available seed is positive and the 95%
episode-bootstrap CI of the seed mean lies above 0. No gap size was pre-registered. Two seeds agree in sign by chance
half the time, so a pass is weak evidence. Primary 3: no non-inferiority margin was pre-registered, so the script
reports the CI's lower bound and says "costs accuracy" only if the whole CI lies below 0.
usage: python 70_decide_3a.py [--device cpu]
"""
import argparse
import importlib.util
import os
import re

import numpy as np
import torch

import ink_common as IC
import pool_common as C

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "output", "stage_a", "ink")
TC = os.path.join(D, "tests_canvas")
ARMS = ["c-base", "canvas", "W-exam", "canvas-exam", "scrambled-exam"]
B = 2000
CACHE = "E:/alchemy-s08/ink"                                          # 57_ink_train.py's default --cache-dir
_s = importlib.util.spec_from_file_location("t58", os.path.join(HERE, "58_ink_tests.py"))
T58 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T58)


def finished(tag):
    f = os.path.join(D, tag + ".log")
    return os.path.exists(f) and any(l.startswith("done %s " % tag) for l in open(f))


def log_exam(tag):
    """depth>=2 of the last 'batch' line of the training log (the probe eval at batch 10000)."""
    last = [l for l in open(os.path.join(D, tag + ".log")) if l.startswith("batch")][-1]
    return float(re.search(r"d>=2 ([0-9.]+)", last).group(1))


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cpu")
    args = pa.parse_args()
    dev = torch.device(args.device)
    os.makedirs(TC, exist_ok=True)
    probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
    eps = probe["eps"]
    infos = [IC.episode_info(e) for e in eps]
    rows = IC.build_rows(infos, seed=0)
    ep_of_row = np.array([i for i, _, _ in rows])
    NE = len(eps)
    z65 = np.load(os.path.join(D, "tests_teach", "rule_alts_items.npz"))
    rule, nder = z65["rule"], z65["nder"]
    assert rule.shape == (len(rows), 8)
    L = []
    R = {}
    for a in ARMS:
        for s in (0, 1):
            t = "3a_%s_s%d" % (a, s)
            if not finished(t):
                L.append("not finished (left out): %s" % t)
                continue
            f = os.path.join(TC, "items_t1_%s.npz" % t)
            if os.path.exists(f) and os.path.getmtime(f) < os.path.getmtime(os.path.join(CACHE, t + ".pt")):
                os.remove(f)                                          # stale: the checkpoint is newer (review)
            if not os.path.exists(f):
                model = T58.build_ink(a).to(dev)                  # tags carry a "3a_" prefix; 58's load() cannot parse them
                model.load_state_dict(torch.load(os.path.join(CACHE, t + ".pt"), map_location=dev))
                model.eval()
                kind = T58.ARMS[a]
                with torch.no_grad():
                    res = IC.run_rows(model, eps, infos, rows, dev, kind)
                right, sc, cr, _ = IC.exam_correct(res, infos, rows)
                np.savez_compressed(f, right=right, sc=sc, cr=cr)
                print("items", t, flush=True)
            zz = np.load(f)
            R[t] = {k: zz[k] for k in ("right", "sc", "cr")}
            m = R[t]["sc"] & (R[t]["cr"] >= 2)
            acc = R[t]["right"][m].mean()
            assert abs(acc - log_exam(t)) <= 5e-4 + 1e-9, (t, acc, log_exam(t))   # log rounds to 3 decimals
            L.append("%-22s depth>=2 %.4f (training log %.3f)" % (t, acc, log_exam(t)))
    t0 = next(iter(R))
    sc, cr = R[t0]["sc"], R[t0]["cr"]
    for t in R:
        assert (R[t]["sc"] == sc).all() and (R[t]["cr"] == cr).all()
    base = sc & (cr >= 2)
    assert ((rule != "") == (cr >= 1)).all()                          # full alignment with 65's rows (review)
    inferred = sc & (cr >= 1)
    ep = np.broadcast_to(ep_of_row[:, None], base.shape)
    rng = np.random.default_rng(70)
    W = np.stack([np.bincount(rng.integers(0, NE, NE), minlength=NE) for _ in range(B)])

    def seeds(a):
        return [s for s in (0, 1) if "3a_%s_s%d" % (a, s) in R]

    def acc(a, m):
        return [R["3a_%s_s%d" % (a, s)]["right"][m].mean() for s in seeds(a)]

    def gap(a, b, m):
        ss = [s for s in seeds(a) if s in seeds(b)]
        pts, dr = [], []
        e = ep[m]
        n = np.bincount(e, minlength=NE).astype(float)
        for s in ss:
            d = R["3a_%s_s%d" % (a, s)]["right"][m].astype(float) - R["3a_%s_s%d" % (b, s)]["right"][m]
            c = np.bincount(e, weights=d, minlength=NE)
            pts.append(c.sum() / n.sum())
            dr.append((W @ c) / np.maximum(W @ n, 1))
        lo, hi = np.percentile(np.mean(dr, 0), [2.5, 97.5])
        return pts, lo, hi, ss, m.sum(), len(np.unique(e))

    def line(a, b, m, lab, primary=False):
        pts, lo, hi, ss, n, ne = gap(a, b, m)
        same = all(x > 0 for x in pts) or all(x < 0 for x in pts)
        excl = lo > 0 or hi < 0
        if primary == "noninf":
            v = ("costs accuracy (CI below 0)" if hi < 0 else "no cost detected (CI lower bound %+.3f; no margin pre-registered)" % lo)
        elif primary:
            pos = all(x > 0 for x in pts) and lo > 0
            neg = all(x < 0 for x in pts) and hi < 0
            v = ("PASSES (weak: %d seed%s)" % (len(ss), "s" if len(ss) > 1 else "")) if pos else \
                "FAILS: opposite direction" if neg else \
                "unresolved (%s)" % ", ".join(w for w, bad in (("signs differ", not same), ("CI includes 0", not excl)) if bad)
        if primary:
            v += "" if len(ss) == 2 else "  [seed 1 missing]"
        else:
            v = ""
        return "  %-46s %+.3f [%+.3f, %+.3f]  seeds %s  n %d (%d ep)  %s" % (
            lab, np.mean(pts), lo, hi, " ".join("s%d %+.3f" % (s, x) for s, x in zip(ss, pts)), n, ne, v)

    SQU = base & np.isin(rule, ["SQUARE", "UNDO"]) & (nder == 1)
    OTH = base & ~np.isin(rule, ["SQUARE", "UNDO", "PAIR"]) & (nder == 1)
    L += ["", "Items: scored exam facts, depth >= 2: %d; SQUARE+UNDO with n_der = 1: %d; other rules (not PAIR) n_der = 1: %d"
          % (base.sum(), SQU.sum(), OTH.sum()),
          "", "PRIMARIES (gap = first - second; episode bootstrap of the seed mean, %d draws)" % B,
          line("canvas-exam", "W-exam", SQU, "1. SQ+UNDO n_der=1: canvas-exam - W-exam", True),
          line("canvas-exam", "scrambled-exam", SQU, "2. SQ+UNDO n_der=1: canvas-exam - scrambled", True),
          line("canvas", "c-base", inferred, "3. inferred (depth>=1): canvas - c-base", "noninf"),
          "", "Secondary / checks",
          line("canvas", "c-base", SQU, "SQ+UNDO n_der=1: canvas - c-base"),
          line("canvas", "c-base", base, "all depth>=2: canvas - c-base"),
          line("canvas-exam", "W-exam", OTH, "other rules n_der=1: canvas-exam - W-exam"),
          line("canvas-exam", "scrambled-exam", OTH, "other rules n_der=1: canvas-exam - scrambled"),
          line("scrambled-exam", "W-exam", SQU, "SQ+UNDO n_der=1: scrambled - W-exam"),
          line("canvas-exam", "W-exam", base, "all depth>=2: canvas-exam - W-exam"),
          line("canvas-exam", "scrambled-exam", base, "all depth>=2: canvas-exam - scrambled"),
          line("scrambled-exam", "W-exam", base, "all depth>=2: scrambled - W-exam"),
          "", "Accuracy per rule, depth >= 2 (seed mean; per seed in brackets)"]
    for ru in ("STAYS", "PSTAY", "SIDE", "CNT_S", "CNT_P", "UNDO", "SQUARE", "PAIR"):
        m = base & (rule == ru)
        if not m.any():
            continue
        L.append("  %-7s n %4d | " % (ru, m.sum()) + "  ".join(
            "%s %.3f (%s)" % (a, np.mean(acc(a, m)), " ".join("%.3f" % x for x in acc(a, m))) for a in ARMS))
    m = SQU
    L.append("  SQ+UNDO n_der=1 n %4d | " % m.sum() + "  ".join(
        "%s %.3f (%s)" % (a, np.mean(acc(a, m)), " ".join("%.3f" % x for x in acc(a, m))) for a in ARMS))
    open(os.path.join(D, "decide_3a.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
