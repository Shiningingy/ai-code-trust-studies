"""Round 2C tests (STEP_POOL_DESIGN.md draft 3 + its review). Inference only. Checkpoints E:/alchemy-s08/ink/<tag>.pt.

Probes: probe_norew_300 (T1, T2, T5) and a larger probe of 2000 episodes (seed 991, truth and derive only; T3, T4,
T7, T8). Test split: ink_common.build_rows (every non-shown fact an exam question once, 8 per pass).

T1 accuracy: exam by closure depth (primary: depth >= 2, beside it depth >= 3), T51 groups, W-only exam read,
   primary on "clean" exam facts (no other exam fact of the pass in their derivation tree), written values by write
   round, writes per round, ECE of the written readouts (confidence = top-1 probability at write time).
   Also the share of the exam read's gate weight on the fact's derivation tree vs the tree's share of entries.
T2 order (ink and pencil-th only): Spearman(write round, closure depth) over written non-shown facts reached by
   derive; chain-valid share: written facts whose direct derive premises were written earlier (shown = round 0).
T3 does a step matter? Items: scored exam facts g (closure depth >= 1), up to --n3 per arm. Targets: A = the written
   non-shown entry with the largest exam-read gate weight for g; B = the written non-shown direct derive premise of g
   with the largest weight (if any). Corruption: a random wrong stone of the episode, the entry keeping its own beta.
   Control: a random written non-shown entry outside g's tree, written in the same round as the target (else any
   round). Order frozen (clean write rounds) and free. Measured: g's answer changed, right -> wrong, and the share of
   later writes (written after the target's round) whose token changed.
T4 his first-wrong-step correction. Items: wrong scored exam answers with a wrong written non-shown entry in the
   derivation tree. Rules: earliest (write round, then closure depth, then index), random, last (largest write round).
   Up to 3 fixes (the chosen entry set to the truth; next pick from the rerun's wrong tree entries); frozen and free.
   Measured: right after k fixes; cascade = other wrong tree entries right after the first fix without being touched.
T7 where is the wrong turn? Items: wrong scored exam answers to questions derive reaches (closure round >= 1; a
   wrong answer to an open question is not a reasoning error), up to --n7. Each written non-shown step of the pass is
   flipped alone to its recorded 2nd choice (null: a random stone outside its top 2), order free, own beta. Reported:
   share of items one flip fixes (2nd choice vs null); fix rate per flip by flip kind (corrective: a wrong step set
   to its 2nd choice = the truth; breaking: a right step set wrong; wrong to another wrong), by write-round tercile within the pass, by
   inside / outside the tree, by gap (top-1 minus top-2) tercile; of fixing flips, the share where the flipped step
   went wrong -> right vs right -> wrong; coverage: the truth among the top 3 at wrong written steps.
   Soft arms (ink-soft, pencil, pencil-th): any override also turns the blended entry into a one-hot token (code
   review), so T7 adds the "own" null (the step's own top-1 as a token); T3's control is hardened the same way.
   pencil and pencil-th record the branch (top 3) at the last round, ink arms at the write round.
T8 going back, from T7's single-flip outcomes (each try reverts the previous). Orders over the written non-shown
   steps: earliest (write round, ties: smallest gap), hesitant (smallest gap), last (largest write round, ties:
   smallest gap), random (3 draws), null (random step + random stone, 3 draws). Up to 10 tries, stop when right
   (truth used only to stop and score): success and mean tries. Confidence stop instead of the truth: stop at the
   first try whose exam confidence >= the median confidence of right clean answers; share stopped and right among
   them. AUROC of the clean exam confidence, right vs wrong.
T5 traces: three passes for ink-S_s0 (text file).

usage: python 58_ink_tests.py [--only tags] [--snap] (--snap = the 5k snapshots, T3/T4/T7/T8 only)
"""
import argparse
import json
import os
import pickle
import time

import numpy as np
import torch
from scipy.stats import rankdata, spearmanr

import data as D
import ink_common as IC
import pool_common as C
from model_ink import ARMS, build_ink

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("INK_CACHE", "E:/alchemy-s08/ink")
OUT = os.path.join(HERE, "output", "stage_a", "ink", "tests")
SEEDS = 2
NF = C.NF


def load(tag, dev, snap=False):
    arm = tag.rsplit("_s", 1)[0]
    m = build_ink(arm).to(dev)
    f = os.path.join(CACHE, tag + (("_b%06d.pt" % int(os.environ.get("INK_SNAP", "5000"))) if snap else ".pt"))   # 2E: INK_SNAP=7500
    m.load_state_dict(torch.load(f, map_location=dev))
    m.eval()
    return m, ARMS[arm]


def big_probe(n=2000, seed=991):
    path = os.path.join(CACHE, "probe_big_%d_s%d.pkl" % (n, seed))
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    g = np.random.default_rng(seed)
    eps = [D.make_episode(g, reward_cond="none") for _ in range(n)]
    pickle.dump(eps, open(path, "wb"))
    return eps


def auroc(pos, neg):
    if len(pos) == 0 or len(neg) == 0:
        return None
    r = rankdata(np.concatenate([pos, neg]))
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def ece(conf, ok, bins=10):
    e, n = 0.0, len(conf)
    for a in range(bins):
        m = (conf >= a / bins) & (conf < (a + 1) / bins + (1e-9 if a == bins - 1 else 0))
        if m.any():
            e += m.sum() / n * abs(conf[m].mean() - ok[m].mean())
    return float(e)


# ------------------------------------------------------------------ T1, T2
def t1_t2(model, kind, eps, infos, rows, groups, dev):
    out = {"exam": IC.eval_exam(model, eps, infos, rows, dev, kind, rows_group=groups),
           "W only": IC.eval_exam(model, eps, infos, rows, dev, kind, no_ink=True)}
    res = IC.run_rows(model, eps, infos, rows, dev, kind, want=True)
    right, sc, cr, fidx = IC.exam_correct(res, infos, rows)
    clean = np.zeros_like(sc)
    tree_w, tree_share = [], []
    for j, (i, ex, scored) in enumerate(rows):
        exs = set(ex.tolist())
        S = infos[i]["S"]
        wr = res["wround"][j]
        avail = (wr >= 0)
        for q, g in enumerate(ex):
            tree = S[g].copy()
            tree[g] = False
            clean[j, q] = not any(f in exs for f in np.flatnonzero(tree))
            if scored[q] and cr[j, q] >= 1:
                w = res["weights"][j, g].copy()
                w[~avail] = 0
                tot = w.sum()
                if tot > 0 and (tree & avail).any():
                    tree_w.append(w[tree & avail].sum() / tot)
                    tree_share.append((tree & avail).sum() / max(avail.sum() - 0, 1))
    m = sc & clean & (cr >= 2)
    out["clean depth>=2"] = float(right[m].mean()) if m.any() else None
    out["share clean (depth>=2)"] = float((sc & clean & (cr >= 2)).sum() / max((sc & (cr >= 2)).sum(), 1))
    out["tree gate share"] = float(np.mean(tree_w)) if tree_w else None
    out["tree entry share"] = float(np.mean(tree_share)) if tree_share else None
    # written values by round, writes per round, ECE
    by_round, per_round, confs, oks = {}, np.zeros(11), [], []
    for j, (i, ex, scored) in enumerate(rows):
        wr, tk = res["wround"][j], res["tok"][j]
        for f in np.flatnonzero(wr >= 1):
            ok = tk[f] == infos[i]["tok"][f]
            a = by_round.setdefault(int(wr[f]), [0, 0])
            a[0] += ok
            a[1] += 1
            per_round[wr[f]] += 1
            confs.append(res["top_p"][j, f, 0])
            oks.append(ok)
    out["written acc by round"] = {t: a[0] / a[1] for t, a in sorted(by_round.items())}
    out["writes per round (per pass)"] = (per_round / len(rows)).tolist()
    out["ECE written"] = ece(np.array(confs), np.array(oks, float))
    if kind["mode"] != "pencil":
        xs, ys, valid, tot = [], [], 0, 0
        for j, (i, ex, scored) in enumerate(rows):
            wr = res["wround"][j]
            crf = infos[i]["cr"]
            clo = infos[i]["clo"]
            for f in np.flatnonzero((wr >= 1) & (crf >= 1)):
                xs.append(wr[f]); ys.append(crf[f])
                prem = [s * 6 + p for s, p in clo[(f // 6, f % 6)][2]]
                tot += 1
                valid += all(wr[pf] >= 0 and wr[pf] < wr[f] for pf in prem)
        out["T2 spearman(write round, depth)"] = float(spearmanr(xs, ys)[0]) if len(xs) > 2 else None
        out["T2 chain-valid share"] = valid / max(tot, 1)
        out["T2 n"] = tot
    return out


# ------------------------------------------------------------------ helpers for interventions
def rerun(model, kind, eps, infos, rows, dev, base_rows, ov_tok, frozen, clean):
    """base_rows: row indices into rows; ov_tok (n, 48). frozen: use clean write rounds."""
    rr = [rows[k] for k in base_rows]
    ovr = None
    if frozen and kind["mode"] != "pencil":
        ovr = np.stack([clean["wround"][k] for k in base_rows]).astype(np.int64)
    return IC.run_rows(model, eps, infos, rr, dev, kind, ov_tok=ov_tok.astype(np.int64), ov_round=ovr)


def wrong_stone(rng, e, cur_tok, avoid=()):
    cands = [t for t in e["st"] if t != cur_tok and t not in avoid]
    return int(rng.choice(cands))


# ------------------------------------------------------------------ T3
def t3(model, kind, eps, infos, rows, dev, clean, rng, n3):
    right, sc, cr, fidx = IC.exam_correct(clean, infos, rows)
    items = [(j, q) for j in range(len(rows)) for q in range(8) if sc[j, q] and cr[j, q] >= 1]
    items = [items[k] for k in rng.permutation(len(items))[:n3]]
    out = {}
    for target in ("A most-gated", "B derive premise"):
        sel = []
        for j, q in items:
            i, ex, _ = rows[j]
            g = ex[q]
            wr, W = clean["wround"][j], clean["weights"][j, g]
            cand = np.flatnonzero(wr >= 1)
            if target.startswith("B"):
                prem = [s * 6 + p for s, p in infos[i]["clo"].get((g // 6, g % 6), (0, 0, []))[2]] \
                    if (g // 6, g % 6) in infos[i]["clo"] else []
                cand = np.array([f for f in cand if f in prem], int)
            if len(cand) == 0:
                continue
            f = int(cand[np.argmax(W[cand])])
            tree = infos[i]["S"][g]
            pool = [h for h in np.flatnonzero(wr >= 1) if not tree[h] and h != g and h != f]
            same = [h for h in pool if wr[h] == wr[f]]
            if not pool:
                continue
            c = int(rng.choice(same if same else pool))
            sel.append((j, q, g, f, c))
        if not sel:
            out[target] = {"n": 0}
            continue
        res_t = {"n": len(sel)}
        for who in ("target", "control"):
            ov = np.full((len(sel), NF), -1, np.int64)
            for k, (j, q, g, f, c) in enumerate(sel):
                h = f if who == "target" else c
                ov[k, h] = wrong_stone(rng, eps[rows[j][0]], clean["tok"][j][h])
            for frozen in (True, False):
                if kind["mode"] == "pencil" and frozen:
                    continue
                r = rerun(model, kind, eps, infos, rows, dev, [s[0] for s in sel], ov, frozen, clean)
                ch, rw, spread = [], [], []
                for k, (j, q, g, f, c) in enumerate(sel):
                    h = f if who == "target" else c
                    a0 = clean["exam_p"][j, g].argmax()
                    a1 = r["exam_p"][k, g].argmax()
                    truth = infos[rows[j][0]]["tok"][g]
                    ch.append(a0 != a1)
                    rw.append(a0 == truth and a1 != truth)
                    later = np.flatnonzero(clean["wround"][j] > clean["wround"][j][h])
                    if len(later):
                        spread.append(float((r["tok"][k][later] != clean["tok"][j][later]).mean()))
                res_t["%s|%s" % (who, "frozen" if frozen else "free")] = dict(
                    changed=float(np.mean(ch)), right_to_wrong=float(np.mean(rw)),
                    later_changed=float(np.mean(spread)) if spread else None)
        out[target] = res_t
    return out


# ------------------------------------------------------------------ T4
def t4(model, kind, eps, infos, rows, dev, clean, rng):
    right, sc, cr, fidx = IC.exam_correct(clean, infos, rows)
    items = []
    for j in range(len(rows)):
        i, ex, _ = rows[j]
        for q in range(8):
            if not sc[j, q] or right[j, q]:
                continue
            g = ex[q]
            tree = infos[i]["S"][g].copy()
            tree[g] = False
            wr, tk = clean["wround"][j], clean["tok"][j]
            wrong = [f for f in np.flatnonzero(tree & (wr >= 1)) if tk[f] != infos[i]["tok"][f]]
            if wrong:
                items.append((j, q, g))
    out = {"n": len(items)}
    if not items:
        return out

    def pick(rule, j, g, state_tok, fixed):
        i = rows[j][0]
        tree = infos[i]["S"][g].copy()
        tree[g] = False
        wr = clean["wround"][j]
        wrong = [f for f in np.flatnonzero(tree & (wr >= 1)) if state_tok[f] != infos[i]["tok"][f] and f not in fixed]
        if not wrong:
            return None
        if rule == "earliest":
            return min(wrong, key=lambda f: (wr[f], infos[i]["cr"][f], f))
        if rule == "last":
            return max(wrong, key=lambda f: (wr[f], -infos[i]["cr"][f], -f))
        return int(rng.choice(wrong))

    for rule in ("earliest", "random", "last"):
        for frozen in (True, False):
            if kind["mode"] == "pencil" and frozen:
                continue
            ov = np.full((len(items), NF), -1, np.int64)
            fixed = [set() for _ in items]
            toks = [clean["tok"][j].copy() for j, q, g in items]
            init_wrong = []
            for k, (j, q, g) in enumerate(items):
                i = rows[j][0]
                tree = infos[i]["S"][g].copy(); tree[g] = False
                init_wrong.append([f for f in np.flatnonzero(tree & (clean["wround"][j] >= 1))
                                   if clean["tok"][j][f] != infos[i]["tok"][f]])
            right_k, cascade = [], []
            for step in range(3):
                for k, (j, q, g) in enumerate(items):
                    f = pick(rule, j, g, toks[k], fixed[k])
                    if f is not None:
                        ov[k, f] = infos[rows[j][0]]["tok"][f]
                        fixed[k].add(f)
                r = rerun(model, kind, eps, infos, rows, dev, [it[0] for it in items], ov, frozen, clean)
                ok = []
                for k, (j, q, g) in enumerate(items):
                    toks[k] = r["tok"][k]
                    ok.append(r["exam_p"][k, g].argmax() == infos[rows[j][0]]["tok"][g])
                    if step == 0:
                        others = [f for f in init_wrong[k] if f not in fixed[k]]
                        if others:
                            cascade.append(float(np.mean([r["tok"][k][f] == infos[rows[j][0]]["tok"][f]
                                                          for f in others])))
                right_k.append(float(np.mean(ok)))
            out["%s|%s" % (rule, "frozen" if frozen else "free")] = dict(
                right_after=right_k, cascade=float(np.mean(cascade)) if cascade else None, n_cascade=len(cascade))
    return out


# ------------------------------------------------------------------ T7, T8
def t7_t8(model, kind, eps, infos, rows, dev, clean, rng, n7):
    right, sc, cr, fidx = IC.exam_correct(clean, infos, rows)
    conf_clean = np.array([[clean["exam_p"][j, rows[j][1][q]].max() for q in range(8)] for j in range(len(rows))])
    out = {"AUROC exam confidence (right vs wrong)": auroc(conf_clean[sc & right], conf_clean[sc & ~right])}
    tau = float(np.median(conf_clean[sc & right]))
    # only questions derive reaches (closure round >= 1): a wrong answer to an open question is not a reasoning error
    items = [(j, q) for j in range(len(rows)) for q in range(8) if sc[j, q] and not right[j, q] and cr[j, q] >= 1]
    out["n wrong reachable (all)"] = len(items)
    items = [items[k] for k in rng.permutation(len(items))[:n7]]
    out["n"] = len(items)
    flips, meta = [], []                                     # one row copy per (item, step, kind)
    soft = kind["ink"] == "soft"                             # soft arms: an override also hardens the entry, so
    #                                                          "own" (its own top-1 as a token) is the hardening-only null
    for it, (j, q) in enumerate(items):
        i = rows[j][0]
        wr = clean["wround"][j]
        for f in np.flatnonzero(wr >= 1):
            t1, t2 = clean["top_tok"][j, f, 0], clean["top_tok"][j, f, 1]
            kinds_ = ("second", "null", "own") if soft else ("second", "null")
            for fk in kinds_:
                tok = int(t2) if fk == "second" else (int(t1) if fk == "own" else
                                                       wrong_stone(rng, eps[i], int(t1), avoid=(int(t2),)))
                flips.append((j, f, tok))
                meta.append((it, f, fk))
    ov = np.full((len(flips), NF), -1, np.int64)
    for k, (j, f, tok) in enumerate(flips):
        ov[k, f] = tok
    r = rerun(model, kind, eps, infos, rows, dev, [x[0] for x in flips], ov, False, clean)
    fix = {}                                                 # (it, f, fk) -> (fixed, exam conf)
    for k, (it, f, fk) in enumerate(meta):
        j, q = items[it]
        g = rows[j][1][q]
        a = r["exam_p"][k, g]
        fix[(it, f, fk)] = (a.argmax() == infos[rows[j][0]]["tok"][g], float(a.max()))
    one = {"second": [], "null": [], "own": []}
    rate = {}
    wr2r, r2w, cover, cover_n, cover_r, cover_rn = 0, 0, 0, 0, 0, 0
    for it, (j, q) in enumerate(items):
        i, ex, _ = rows[j]
        g = ex[q]
        wr = clean["wround"][j]
        steps = np.flatnonzero(wr >= 1)
        order = steps[np.argsort(wr[steps], kind="stable")]
        rank = {f: k / max(len(order) - 1, 1) for k, f in enumerate(order)}
        gap = {f: clean["top_p"][j, f, 0] - clean["top_p"][j, f, 1] for f in steps}
        tree = infos[i]["S"][g]
        for fk in (("second", "null", "own") if soft else ("second", "null")):
            one[fk].append(any(fix[(it, f, fk)][0] for f in steps))
        for f in steps:
            ok = fix[(it, f, "second")][0]
            pos = "early" if rank[f] < 1 / 3 else ("middle" if rank[f] < 2 / 3 else "late")
            step_right = clean["tok"][j][f] == infos[i]["tok"][f]
            fkind = "breaking (right step made wrong)" if step_right else (
                "corrective (wrong step made right)" if clean["top_tok"][j, f, 1] == infos[i]["tok"][f]
                else "wrong to another wrong")
            for key in ("pos " + pos, "tree " + ("in" if tree[f] else "out"),
                        "gap " + ("small" if gap[f] < 0.2 else ("mid" if gap[f] < 0.6 else "large")), "flip " + fkind):
                a = rate.setdefault(key, [0, 0])
                a[0] += ok
                a[1] += 1
            if ok:
                was_right = clean["tok"][j][f] == infos[i]["tok"][f]
                r2w += was_right
                wr2r += (not was_right) and clean["top_tok"][j, f, 1] == infos[i]["tok"][f]
            if clean["tok"][j][f] != infos[i]["tok"][f]:
                cover_n += 1
                cover += infos[i]["tok"][f] in clean["top_tok"][j, f, :3]
                if infos[i]["cr"][f] >= 1:
                    cover_rn += 1
                    cover_r += infos[i]["tok"][f] in clean["top_tok"][j, f, :3]
    nfix = sum(v[0] for k, v in rate.items() if k.startswith("pos "))
    out["T7 one flip fixes (2nd choice)"] = float(np.mean(one["second"])) if items else None
    out["T7 one flip fixes (null)"] = float(np.mean(one["null"])) if items else None
    if soft:
        out["T7 one flip fixes (own token, hardening only)"] = float(np.mean(one["own"])) if items else None
    out["T7 fix rate per flip"] = {k: v[0] / v[1] for k, v in sorted(rate.items())}
    out["T7 fixing flips: wrong->right share"] = wr2r / max(nfix, 1)
    out["T7 fixing flips: right->wrong share"] = r2w / max(nfix, 1)
    out["T7 truth in top3 at wrong steps"] = cover / max(cover_n, 1)
    out["T7 wrong steps"] = cover_n
    out["T7 truth in top3 at wrong reachable steps"] = cover_r / max(cover_rn, 1)
    out["T7 wrong reachable steps"] = cover_rn
    # T8 from single flips
    res8 = {}
    for strat in ("earliest", "hesitant", "last", "random", "null"):
        draws = 3 if strat in ("random", "null") else 1
        succ, tries, cstop, cright = [], [], [], []
        for d in range(draws):
            for it, (j, q) in enumerate(items):
                wr = clean["wround"][j]
                steps = list(np.flatnonzero(wr >= 1))
                gap = {f: clean["top_p"][j, f, 0] - clean["top_p"][j, f, 1] for f in steps}
                if strat == "earliest":
                    order = sorted(steps, key=lambda f: (wr[f], gap[f]))
                elif strat == "hesitant":
                    order = sorted(steps, key=lambda f: gap[f])
                elif strat == "last":
                    order = sorted(steps, key=lambda f: (-wr[f], gap[f]))
                else:
                    order = list(rng.permutation(steps))
                fk = "null" if strat == "null" else "second"
                order = order[:10]
                hit = next((k for k, f in enumerate(order) if fix[(it, f, fk)][0]), None)
                succ.append(hit is not None)
                if hit is not None:
                    tries.append(hit + 1)
                cs = next((k for k, f in enumerate(order) if fix[(it, f, fk)][1] >= tau), None)
                cstop.append(cs is not None)
                if cs is not None:
                    cright.append(fix[(it, order[cs], fk)][0])
        res8[strat] = dict(success=float(np.mean(succ)), mean_tries=float(np.mean(tries)) if tries else None,
                           conf_stop_share=float(np.mean(cstop)), conf_stop_right=float(np.mean(cright)) if cright else None)
    out["T8"] = res8
    out["T8 tau"] = tau
    return out


# ------------------------------------------------------------------ T5
def t5(model, kind, eps, infos, rows, dev, path, n=3):
    # three different episodes with at least 10 shown facts, their first pass
    pick, seen = [], set()
    for j, (i, ex, scored) in enumerate(rows):
        if i not in seen and infos[i]["shown"].sum() >= 10:
            pick.append(j)
            seen.add(i)
        if len(pick) == n:
            break
    rows = [rows[j] for j in pick]
    res = IC.run_rows(model, eps, infos, rows, dev, kind, want=True)
    lines = []
    for j in range(len(rows)):
        i, ex, scored = rows[j]
        inf = infos[i]
        e = eps[i]
        lines.append("=== episode %d, %d shown, exam facts %s" % (i, int(inf["shown"].sum()), ex.tolist()))
        wr = res["wround"][j]
        name = lambda f: "s%d+p%d" % (f // 6, f % 6)
        st = {int(t): k for k, t in enumerate(e["st"])}
        for t in range(0, 11):
            fs_ = np.flatnonzero(wr == t)
            if len(fs_) == 0:
                continue
            parts = []
            for f in fs_:
                if t == 0:
                    parts.append("%s->s%d" % (name(f), st.get(int(res["tok"][j][f]), -1)))
                else:
                    t1, t2 = res["top_tok"][j, f, :2]
                    p1, p2 = res["top_p"][j, f, :2]
                    ok = "ok" if res["tok"][j][f] == inf["tok"][f] else "WRONG"
                    parts.append("%s->s%d(%.2f; 2nd s%d %.2f; d%d %s)" % (name(f), st.get(int(t1), -1), p1,
                                                                        st.get(int(t2), -1), p2, inf["cr"][f], ok))
            lines.append("round %2d: %s" % (t, ", ".join(parts)))
        for q, g in enumerate(ex):
            w = res["weights"][j, g]
            top = np.argsort(-w)[:3]
            a = res["exam_p"][j, g].argmax()
            lines.append("exam %s depth %d -> s%d %s | gated most from %s" % (
                name(g), inf["cr"][g], st.get(int(a), -1), "ok" if a == inf["tok"][g] else "WRONG",
                ", ".join("%s(%.2f%s)" % (name(f), w[f], ",tree" if inf["S"][g][f] else "") for f in top)))
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--only", default="")
    pa.add_argument("--snap", action="store_true")
    pa.add_argument("--n3", type=int, default=3000)
    pa.add_argument("--n7", type=int, default=400)
    pa.add_argument("--out", default=OUT)
    args = pa.parse_args()
    dev = torch.device(args.device)
    os.makedirs(args.out, exist_ok=True)
    probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
    eps3 = probe["eps"]
    inf3 = [IC.episode_info(e) for e in eps3]
    rows3 = IC.build_rows(inf3, seed=0)
    epsB = big_probe()
    infB = [IC.episode_info(e) for e in epsB]
    rowsB = IC.build_rows(infB, seed=0)
    tags = [t for t in args.only.split(",") if t] or ["%s_s%d" % (a, s) for s in range(SEEDS) for a in ARMS]
    path = os.path.join(args.out, "tests_snap.json" if args.snap else "tests.json")
    res = json.load(open(path)) if os.path.exists(path) else {}
    for tag in tags:
        f = os.path.join(CACHE, tag + (("_b%06d.pt" % int(os.environ.get("INK_SNAP", "5000"))) if args.snap else ".pt"))
        if not os.path.exists(f):
            print("missing", tag, flush=True)
            continue
        t0 = time.time()
        model, kind = load(tag, dev, args.snap)
        rng = np.random.default_rng(58)
        r = {}
        if not args.snap:
            r["T1/T2"] = t1_t2(model, kind, eps3, inf3, rows3, probe["rows"], dev)
            if tag == "ink-S_s0":
                t5(model, kind, eps3, inf3, rows3, dev, os.path.join(args.out, "trace_ink-S_s0.txt"))
        clean = IC.run_rows(model, epsB, infB, rowsB, dev, kind, want=True)
        r["big exam"] = {k: v for k, v in IC.eval_exam(model, epsB, infB, rowsB, dev, kind).items()}
        r["T3"] = t3(model, kind, epsB, infB, rowsB, dev, clean, rng, args.n3)
        r["T4"] = t4(model, kind, epsB, infB, rowsB, dev, clean, rng)
        r["T7/T8"] = t7_t8(model, kind, epsB, infB, rowsB, dev, clean, rng, args.n7)
        res[tag] = r
        json.dump(res, open(path, "w"), indent=1, default=float)
        print(tag, "%.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
