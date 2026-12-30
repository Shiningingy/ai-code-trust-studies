"""Round 2A tests (POOL_PROCESS_DESIGN.md, draft 3) on probe_norew_300, rounds after the last event. Nothing is
chosen on the probe. Checkpoints: E:/alchemy-s08/pool/<arm>_s<seed>.pt (54_pool_train.py).

T1 answers      probe groups (51_transfer) after every model round.
T2 chain        accuracy per closure round d (derive's smallest depth) and per rule, after every model round;
                per d the model round reaching half of the gain from round 1 to round R; share of answers that
                change per round. Being right before round d is not evidence against a chain (3 hops per read).
T3 steering     (test time, no training; arms with rounds only)
                fix: a question A whose final answer is wrong while derive reaches it (closure round 1..R);
                  its first wrong premise f (pool_common.first_wrong over A's steps, A itself excluded),
                  wrong first at model round r; the correct value of f is written into D for round r + 1
                  ("one-shot") or for every round from r + 1 ("every round"), with beta = the arm's median
                  self-write strength (median max probability of the readouts that are written).
                matched control: for the same question A, the correct value of another fact g of the same
                  episode is written the same way: g is also wrong at round r (and due), has the same kind
                  (shown / derived) and the same closure round as f, and is not a step of A (nor A). Paired per
                  question; steer = right-rate(fix) - right-rate(control), per kind and mode. (The strictly
                  crossed design, A's fix = B's control, left 5 pairs of 435 fixable questions on a trial
                  checkpoint, so the design's matched-control reading is used; decided before any result.)
                negative control: questions answered right whose steps are all right when due; one derived
                  premise f is corrupted (every round from its closure round on) with a value o' for which
                  derive.closure(shown + (f, o')) gives the question another answer a'. Rates: answer becomes a'
                  ("follows"), stays right, other. Crossed against corrupting a derived fact of the episode that
                  is not a step of the question, with a wrong value (generic disruption).
T3b first error his iterative test: for each question of T3's fix set, fix its first wrong step (persistently, as
                "every round"), rerun, find the next first wrong step among the unfixed steps, up to 5 fixes, until
                the final answer is right. Contrast: fix the last wrong step instead (the wrong premise with the
                largest closure round, written from the round where it first went wrong). Reported: right after
                k fixes, mean fixes when solved, stuck (every premise right or fixed, the answer still wrong), too late (the wrong step is only wrong at the last round), and
                the cascade rate: of the other steps wrong before a fix, the share right after it untouched.
T4 working      right answer, wrong working (his calculus case), among questions the closure reaches by closure
                round 4 with at least one premise (the same set in every arm): right at the last round while some
                premise is wrong (a) at the last round, (b) at some round where it is due (the last round counts
                as due). Premise ablation (53_premise_ablation items) on the final answers,
                dependence for all right answers and split into wrong working (b) vs right working.
T5 unknown      AUROC separating inferred (oracle-certain, not shown) from open questions, per round, with
                max probability, -entropy, amplitude ||(W + D) q|| (last hop and mean over hops).
T6 asking       experiments chosen by the network until the oracle is certain (8 worlds left; cap 30), from an
                empty episode, on the probe worlds: highest entropy and lowest amplitude at the last round;
                yardsticks random order and oracle most-unsure on the same worlds (seed 0).

usage: python 55_pool_tests.py [--device cuda:1] [--only O_s0,...] [--skip-asking]
output: output/stage_a/pool/tests/tests.json, tables.txt
"""
import argparse
import importlib.util
import json
import os
import sys
import time

import numpy as np
import torch
from scipy.stats import rankdata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import derive
import oracle as orc
import data as D
import pool_common as C
from model_pool import PoolRounds, FinalAtEnd

spec = importlib.util.spec_from_file_location("m53", os.path.join(HERE, "53_premise_ablation.py"))
M53 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M53)

CACHE = "E:/alchemy-s08/pool"
OUT = os.path.join(HERE, "output", "stage_a", "pool", "tests")
SEEDS = {"R0-cut": 3, "O": 3, "S-flat": 2, "S-all": 2, "S-wrong": 3, "S-first": 3}
NF = C.NF


# ------------------------------------------------------------------ probe structure (model-independent)
def probe_info(probe):
    info = []
    for i, e in enumerate(probe["eps"]):
        facts = C.probe_facts(e)
        clo, cr, cv = C.closure_arrays(facts)
        rule = np.array([clo[(s, p)][1] if (s, p) in clo else "" for s, p in zip(C.FS_IDX, C.FP_IDX)])
        info.append(dict(facts=facts, clo=clo, cr=cr, cv=cv, S=C.steps_matrix(clo), truth=C.probe_truth(e),
                         tok=e["st"][C.probe_truth(e)], rule=rule, rows=probe["rows"][i]))
    return info


def auroc(pos, neg):
    if len(pos) == 0 or len(neg) == 0:
        return None
    r = rankdata(np.concatenate([pos, neg]))
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def wrong_of(P, info):
    """(n, R, 48) bool: readout argmax is not the true stone token."""
    tok = np.stack([f["tok"] for f in info])
    return P.argmax(-1) != tok[:, None, :]


# ------------------------------------------------------------------ T2
def t2_chain(P, info):
    W = wrong_of(P, info)
    R = P.shape[1]
    res = {"by_closure_round": {}, "by_rule": {}, "changed": [float((P[:, r].argmax(-1) != P[:, r - 1].argmax(-1)).mean())
                                                             for r in range(1, R)]}
    cr = np.stack([f["cr"] for f in info])
    rule = np.stack([f["rule"] for f in info])
    elim = np.stack([[("inf: ELIM" in g) for g in f["rows"]] for f in info])
    for d in range(1, 9):
        m = cr == d
        if m.sum() == 0:
            continue
        acc = [float((~W[:, r][m]).mean()) for r in range(R)]
        gain = acc[-1] - acc[0]
        half = next((r + 1 for r in range(R) if acc[r] - acc[0] >= 0.5 * gain), None) if gain > 0.01 else None
        res["by_closure_round"][str(d)] = dict(n=int(m.sum()), acc=acc, gain=gain, half_round=half)
    for ru in M53.RULES:
        for d in ("all", "1", "2", "3", "4"):
            m = (rule == ru) & ((cr >= 1) if d == "all" else (cr == int(d)))
            if m.sum() >= 20:
                res["by_rule"]["%s d%s" % (ru, d)] = dict(n=int(m.sum()), acc=[float((~W[:, r][m]).mean()) for r in range(R)])
    m = elim
    res["ELIM"] = dict(n=int(m.sum()), acc=[float((~W[:, r][m]).mean()) for r in range(R)])
    return res


# ------------------------------------------------------------------ T3 / T3b helpers
def median_beta(P):
    return float(np.median(P[:, :-1].max(-1))) if P.shape[1] > 1 else 1.0


def first_premise(S_row, cr, wrong, q, exclude=()):
    """First wrong step among q's steps other than q (and other than exclude). wrong: (R, 48). Returns (f, r) or
    None."""
    R = wrong.shape[0]
    m = S_row.copy()
    m[q] = False
    for x in exclude:
        m[x] = False
    best = None
    for f in np.flatnonzero(m):
        rs = [r for r in range(R) if wrong[r, f] and r + 1 >= cr[f]]
        if rs:
            k = (rs[0], cr[f], f)
            if best is None or k < best:
                best = k
    return None if best is None else (int(best[2]), int(best[0]))


def last_premise(S_row, cr, wrong, q, exclude=()):
    R = wrong.shape[0]
    m = S_row.copy()
    m[q] = False
    for x in exclude:
        m[x] = False
    best = None
    for f in np.flatnonzero(m):
        rs = [r for r in range(R) if wrong[r, f] and r + 1 >= cr[f]]
        if rs:
            k = (cr[f], -rs[0], f)
            if best is None or k > best:
                best = k
    return None if best is None else (int(best[2]), int(-best[1]))


def run_rows(model, eps, rows, R, dev):
    """rows: list of (episode index, {fact: (token, beta, first round index, every_round)}). Returns P."""
    n = len(rows)
    if n == 0:
        return np.zeros((0, R, NF, D.STONE_POOL), np.float32)
    ov_tok = np.full((n, R, NF), -1, np.int64)
    ov_beta = np.zeros((n, R, NF), np.float32)
    for j, (i, fx) in enumerate(rows):
        for f, (tok, b, r0, every) in fx.items():
            for r in (range(r0, R) if every else [r0]):
                ov_tok[j, r, f] = tok
                ov_beta[j, r, f] = b
    P, _ = C.probe_rounds(model, [eps[i] for i, _ in rows], dev, R=R, ov=(ov_tok, ov_beta), chunk=200)
    return P


def t3_steer(model, probe, info, P, R, dev, rng):
    eps = probe["eps"]
    W = wrong_of(P, info)
    b_fix = median_beta(P)
    res = {"beta_fix": b_fix}
    # candidates
    cands = []                         # (i, A, f, r, kind, cround f)
    n_wrong_reached = n_prem_right = n_late = 0
    for i, f_ in enumerate(info):
        cr = f_["cr"]
        for A in np.flatnonzero((cr >= 1) & (cr <= R)):
            if not W[i, R - 1, A]:
                continue
            n_wrong_reached += 1
            fr = first_premise(f_["S"][A], cr, W[i], A)
            if fr is None:
                n_prem_right += 1
                continue
            f, r = fr
            if r + 1 > R - 1:
                n_late += 1
                continue
            cands.append((i, int(A), f, r, "shown" if cr[f] == 0 else "derived", int(cr[f])))
    res["counts"] = dict(final_wrong_reached=n_wrong_reached, premises_all_right=n_prem_right,
                         wrong_only_at_last_round=n_late, fixable=len(cands))
    # matched controls
    pairs = []
    for c in cands:
        i, A, f, r, kind, crf = c
        cr = info[i]["cr"]
        pool = [g for g in range(NF) if g != A and g != f and not info[i]["S"][A][g] and cr[g] == crf
                and W[i, r, g] and r + 1 >= cr[g]]
        if pool:
            pairs.append((c, int(rng.choice(pool))))
    res["pairs"] = len(pairs)
    for mode, every in (("one-shot", False), ("every round", True)):
        rows = []
        for (i, A, f, r, kind, crf), g in pairs:
            st, tr = eps[i]["st"], info[i]["truth"]
            rows.append((i, {f: (int(st[tr[f]]), b_fix, r + 1, every)}))
            rows.append((i, {g: (int(st[tr[g]]), b_fix, r + 1, every)}))
        Pf = run_rows(model, eps, rows, R, dev)
        ok = Pf[:, R - 1].argmax(-1) if rows else None
        out = {}
        for kind in ("shown", "derived", "all"):
            fix, ctl = [], []
            for j, ((i, A, f, r, k, crf), g) in enumerate(pairs):
                if kind != "all" and k != kind:
                    continue
                t = info[i]["tok"][A]
                fix.append(ok[2 * j, A] == t)
                ctl.append(ok[2 * j + 1, A] == t)
            out[kind] = dict(n=len(fix), fix=float(np.mean(fix)) if fix else None,
                             control=float(np.mean(ctl)) if ctl else None,
                             steer=float(np.mean(fix) - np.mean(ctl)) if fix else None)
        res[mode] = out
    # negative control
    rows, meta = [], []
    for i, f_ in enumerate(info):
        cr = f_["cr"]
        shown = [(s, p, o) for s, p, o in f_["facts"]]
        for A in np.flatnonzero((cr >= 2) & (cr <= R)):
            if W[i, R - 1, A]:
                continue
            steps = np.flatnonzero(f_["S"][A])
            if any(W[i, r, f] for f in steps for r in range(R) if r + 1 >= cr[f]):
                continue
            prem = [f for f in steps if f != A and cr[f] >= 1 and max(cr[f], 1) <= R - 1]
            others = [g for g in np.flatnonzero((cr >= 1) & (cr <= R - 1)) if not f_["S"][A][g] and g != A]
            if not prem or not others:
                continue
            f = int(rng.choice(prem))
            hit = None
            for o2 in rng.permutation(8):
                if o2 == f_["truth"][f]:
                    continue
                clo2 = derive.closure(shown + [(f // 6, f % 6, int(o2))])
                a2 = clo2.get((A // 6, A % 6))
                if a2 is not None and a2[0] != f_["truth"][A]:
                    hit = (int(o2), int(a2[0]))
                    break
            if hit is None:
                continue
            g = int(rng.choice(others))
            og = int(rng.choice([o for o in range(8) if o != f_["truth"][g]]))
            st = eps[i]["st"]
            rows.append((i, {f: (int(st[hit[0]]), b_fix, max(cr[f], 1), True)}))
            rows.append((i, {g: (int(st[og]), b_fix, max(cr[g], 1), True)}))
            meta.append((i, int(A), int(st[hit[1]])))
    Pn = run_rows(model, eps, rows, R, dev)
    ans = Pn[:, R - 1].argmax(-1) if len(rows) else np.zeros((0, NF), int)
    fol, stay, other, cstay = [], [], [], []
    for j, (i, A, a2tok) in enumerate(meta):
        t = info[i]["tok"][A]
        a = ans[2 * j, A]
        fol.append(a == a2tok); stay.append(a == t); other.append(a != a2tok and a != t)
        cstay.append(ans[2 * j + 1, A] == t)
    res["negative"] = dict(n=len(meta), follows=float(np.mean(fol)) if fol else None,
                           stays_right=float(np.mean(stay)) if stay else None,
                           other=float(np.mean(other)) if other else None,
                           control_stays_right=float(np.mean(cstay)) if cstay else None)
    return res, cands


def t3b_first_error(model, probe, info, P, R, dev, cands, which):
    eps = probe["eps"]
    b_fix = median_beta(P)
    pick = first_premise if which == "first" else last_premise
    W0 = wrong_of(P, info)
    items = [dict(i=c[0], A=c[1], fixed={}, solved_at=None, end=None) for c in cands]
    cascade_num = cascade_den = 0
    Wcur = {k: W0[it["i"]] for k, it in enumerate(items)}
    right_after = []
    for k_fix in range(1, 6):
        rows, idx, before = [], [], []
        for k, it in enumerate(items):
            if it["solved_at"] is not None or it["end"] is not None:
                continue
            i, A = it["i"], it["A"]
            fr = pick(info[i]["S"][A], info[i]["cr"], Wcur[k], A, exclude=tuple(it["fixed"]))
            if fr is None:
                it["end"] = "stuck"
                continue
            f, r = fr
            if r + 1 > R - 1:
                it["end"] = "too late"
                continue
            tok = int(eps[i]["st"][info[i]["truth"][f]])
            it["fixed"][f] = (tok, b_fix, r + 1, True)
            wr_before = [g for g in np.flatnonzero(info[i]["S"][A]) if g != A and g not in it["fixed"]
                         and any(Wcur[k][rr, g] and rr + 1 >= info[i]["cr"][g] for rr in range(R))]
            rows.append((i, dict(it["fixed"]))); idx.append(k); before.append(wr_before)
        if not rows:
            right_after.append(float(np.mean([it["solved_at"] is not None for it in items])) if items else None)
            continue
        Pk = run_rows(model, eps, rows, R, dev)
        Wk = Pk.argmax(-1) != np.stack([info[rows[j][0]]["tok"] for j in range(len(rows))])[:, None, :]
        for j, k in enumerate(idx):
            it = items[k]
            Wcur[k] = Wk[j]
            i = it["i"]
            for g in before[j]:
                cascade_den += 1
                cascade_num += int(not any(Wk[j][rr, g] and rr + 1 >= info[i]["cr"][g] for rr in range(R)))
            if not Wk[j][R - 1, it["A"]]:
                it["solved_at"] = k_fix
        right_after.append(float(np.mean([it["solved_at"] is not None for it in items])) if items else None)
    solved = [it["solved_at"] for it in items if it["solved_at"] is not None]
    return dict(n=len(items), right_after_k=right_after,
                mean_fixes_when_solved=float(np.mean(solved)) if solved else None,
                stuck=float(np.mean([it["end"] == "stuck" for it in items])) if items else None,
                too_late=float(np.mean([it["end"] == "too late" for it in items])) if items else None,
                cascade_rate=cascade_num / cascade_den if cascade_den else None, cascade_n=cascade_den)


# ------------------------------------------------------------------ T4
def wrong_working(P, info, R, RQ=4):
    """Per question (i, x) the closure reaches by round RQ (the same set in every arm, also R0-cut) with at least
    one premise: (right at the last round, a premise wrong at the last round, a premise wrong at some round where
    it is due; the last round counts as due for every fact, so with R = 1 the two coincide)."""
    W = wrong_of(P, info)
    out = {}
    for i, f_ in enumerate(info):
        cr = f_["cr"]
        for A in np.flatnonzero((cr >= 1) & (cr <= RQ)):
            prem = [f for f in np.flatnonzero(f_["S"][A]) if f != A]
            if not prem:
                continue
            out[(i, int(A))] = (not W[i, R - 1, A], any(W[i, R - 1, f] for f in prem),
                                any(W[i, r, f] for f in prem for r in range(R) if r + 1 >= cr[f] or r == R - 1))
    return out


def t4_working(model, probe, info, P, R, dev, items):
    ww = wrong_working(P, info, R)
    right = [v for v in ww.values() if v[0]]
    res = dict(n_questions=len(ww), right=len(right),
               right_wrong_at_R=float(np.mean([v[1] for v in right])) if right else None,
               right_wrong_when_due=float(np.mean([v[2] for v in right])) if right else None,
               wrong_wrong_when_due=float(np.mean([v[2] for v in ww.values() if not v[0]])) if len(right) < len(ww) else None)
    fn = M53.neural(FinalAtEnd(model, R=R), dev)
    rows = M53.score(fn, probe, items)
    res["ablation"] = {}
    for name, a, c, key in (("SUB", "abls", "ctls", "main_s"), ("DEL", "abl", "ctlr", "main_d")):
        base = [(it, r) for it, r in zip(items, rows) if r[key]]
        allr = M53.agg([r for _, r in base], a, c)
        rr = [(it, r) for it, r in base if r["af"] == r["tok"] and (it["i"], it["x"]) in ww]
        bad = [r for it, r in rr if ww[(it["i"], it["x"])][2]]
        good = [r for it, r in rr if not ww[(it["i"], it["x"])][2]]
        res["ablation"][name] = dict(all=dict(n=allr["n"], dependence=allr["dependence"], ideal=allr["ideal"]) if allr else None,
                                     right_wrong_working=M53.agg(bad, a, c) if bad else dict(n=0),
                                     right_right_working=M53.agg(good, a, c) if good else dict(n=0))
        for k in ("right_wrong_working", "right_right_working"):
            v = res["ablation"][name][k]
            res["ablation"][name][k] = dict(n=v["n"], dependence=v.get("dependence"))
    return res


# ------------------------------------------------------------------ T5
def touch_count(info):
    """(n, 48): shown experiments involving the asked stone (as stone or outcome) plus those using the asked
    potion: a trivial 'how much was written about this pair' baseline for the amplitude."""
    out = np.zeros((len(info), NF))
    for i, f_ in enumerate(info):
        for x in range(NF):
            s, p = divmod(x, 6)
            out[i, x] = sum((a == s or o == s) for a, _, o in f_["facts"]) + sum(q == p for _, q, _ in f_["facts"])
    return out


def t5_unknown(P, A, info):
    rows = [f["rows"] for f in info]
    K = np.array([[("inferred" in g) for g in r] for r in rows])
    O = np.array([[("open" in g) for g in r] for r in rows])
    tc = touch_count(info)
    nev = np.array([len(f["facts"]) for f in info])[:, None].repeat(NF, 1)
    res = {"baseline touch count": auroc(tc[K], tc[O]), "baseline episode length": auroc(nev[K], nev[O])}
    for r in range(P.shape[1]):
        pr = P[:, r]
        conf = dict(maxp=pr.max(-1), neg_entropy=(pr * np.log(np.clip(pr, 1e-12, 1))).sum(-1),
                    amp_last=A[:, r, :, -1], amp_mean=A[:, r].mean(-1))
        res["round %d" % (r + 1)] = {k: auroc(v[K], v[O]) for k, v in conf.items()}
        # within strata of the same episode length and touch count (pooled AUROC weighted by pairs)
        for k in ("maxp", "amp_last"):
            num = den = 0.0
            v = conf[k]
            for L_ in np.unique(nev):
                for c in np.unique(tc):
                    m = (nev == L_) & (tc == c)
                    a = auroc(v[K & m], v[O & m])
                    if a is not None:
                        w = (K & m).sum() * (O & m).sum()
                        num += a * w; den += w
            res["round %d" % (r + 1)][k + " stratified"] = num / den if den else None
        res["round %d" % (r + 1)]["amp_last mean inferred/open"] = [float(conf["amp_last"][K].mean()),
                                                                     float(conf["amp_last"][O].mean())]
    return res


# ------------------------------------------------------------------ T6
def t6_asking(model, probe, R, dev, strategies, W, cap=30, seed=0):
    eps = probe["eps"]
    res = {}
    for name in strategies:
        rng = np.random.default_rng(seed)
        bel = [orc.Belief(W) for _ in eps]
        events = [[] for _ in eps]
        tried = [set() for _ in eps]
        count = [None] * len(eps)
        for step in range(cap + 1):
            live = [i for i in range(len(eps)) if count[i] is None and bel[i].n_alive > 8]
            for i in range(len(eps)):
                if count[i] is None and bel[i].n_alive <= 8:
                    count[i] = len(events[i])
            if not live or step == cap:
                break
            if name in ("entropy", "amplitude"):
                sub = [dict(eps[i], events=list(events[i])) for i in live]
                P, A = C.probe_rounds(model, sub, dev, R=R, chunk=300)
                if name == "entropy":
                    score = -(P[:, -1] * np.log(np.clip(P[:, -1], 1e-12, 1))).sum(-1)
                else:
                    score = -A[:, -1, :, -1]
            for j, i in enumerate(live):
                if name == "random":
                    e = int(rng.choice([x for x in range(NF) if x not in tried[i]]))
                elif name == "oracle":
                    h = orc.entropy_bits(bel[i].outcome_probs())
                    h[list(tried[i])] = -1
                    e = int(rng.choice(np.flatnonzero(h == h.max())))
                else:
                    h = score[j].copy()
                    h[list(tried[i])] = -np.inf
                    e = int(rng.choice(np.flatnonzero(h >= h.max() - 1e-9)))
                s, p = divmod(e, 6)
                tried[i].add(e)
                events[i].append((D.EV_EXP, s, p))
                bel[i].add_experiment(s, p, orc.outcome(eps[i]["sigma"], eps[i]["pmap"], s, p))
        done = [c for c in count if c is not None]
        res[name] = dict(mean=float(np.mean(done)) if done else None, not_done=sum(c is None for c in count))
    return res


# ------------------------------------------------------------------ main
def load(tag, dev):
    arm = tag.rsplit("_s", 1)[0]
    R = 1 if arm == "R0-cut" else 4
    m = PoolRounds(rounds=R, d=128, heads=4, rule="delta", hops=3).to(dev)
    m.load_state_dict(torch.load(os.path.join(CACHE, tag + ".pt"), map_location=dev))
    m.eval()
    return m, R


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--only", default="")
    pa.add_argument("--skip-asking", action="store_true")
    pa.add_argument("--out", default=OUT)
    args = pa.parse_args()
    dev = torch.device(args.device)
    os.makedirs(args.out, exist_ok=True)
    probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
    info = probe_info(probe)
    items = M53.build_items(probe)["items"]
    tags = [t for t in args.only.split(",") if t] or ["%s_s%d" % (a, s) for a, n in SEEDS.items() for s in range(n)]
    path = os.path.join(args.out, "tests.json")
    res = json.load(open(path)) if os.path.exists(path) else {}
    W = None if args.skip_asking else orc.Worlds()
    if not args.skip_asking and "yardsticks" not in res:
        res["yardsticks"] = t6_asking(None, probe, 1, dev, ["random", "oracle"], W)
        print("yardsticks", res["yardsticks"], flush=True)
    for tag in tags:
        if not os.path.exists(os.path.join(CACHE, tag + ".pt")):
            print("missing", tag, flush=True)
            continue
        t0 = time.time()
        model, R = load(tag, dev)
        rng = np.random.default_rng(7)
        P, A = C.probe_rounds(model, probe["eps"], dev, R=R)
        r = {"T1": C.eval_rounds(model, probe, dev, R=R), "T2": t2_chain(P, info), "T5": t5_unknown(P, A, info),
             "T4": t4_working(model, probe, info, P, R, dev, items)}
        if R > 1:
            r["T3"], cands = t3_steer(model, probe, info, P, R, dev, rng)
            r["T3b first"] = t3b_first_error(model, probe, info, P, R, dev, cands, "first")
            r["T3b last"] = t3b_first_error(model, probe, info, P, R, dev, cands, "last")
        if not args.skip_asking:
            r["T6"] = t6_asking(model, probe, R, dev, ["entropy", "amplitude"], W)
        res[tag] = r
        json.dump(res, open(path, "w"), indent=1)
        print("%s done in %.0f s" % (tag, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
