"""Shared helpers for round 2A (54_pool_train.py, 55_pool_tests.py): fact tensors, closure arrays, per-round probe
evaluation. Facts are indexed x = s * 6 + p (stone s, potion p, episode indices), as in the probe set."""
import importlib.util
import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import derive
import oracle as orc

_spec = importlib.util.spec_from_file_location("t51", os.path.join(HERE, "51_transfer.py"))
T51 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T51)

FS_IDX = np.repeat(np.arange(8), 6)
FP_IDX = np.tile(np.arange(6), 8)
NF = 48


def closure_arrays(facts):
    """facts: list of (s, p, o) shown. Returns (clo dict, cround (48,) int: closure round, 0 = shown,
    -1 = not reached; cval (48,) int: derived outcome stone or -1)."""
    clo = derive.closure(facts)
    cr = np.full(NF, -1, np.int64)
    cv = np.full(NF, -1, np.int64)
    for (s, p), (o, rule, prem, rnd) in clo.items():
        cr[s * 6 + p] = rnd
        cv[s * 6 + p] = o
    return clo, cr, cv


def steps_matrix(clo):
    """S[g, f] = True iff fact f is a step of g's derivation (its premises, expanded down to shown facts, and g
    itself). Rows of facts the closure does not reach are all False."""
    memo = {}

    def anc(k):
        if k not in memo:
            out = {k}
            for pk in clo[k][2]:
                out |= anc(pk)
            memo[k] = out
        return memo[k]

    S = np.zeros((NF, NF), bool)
    for (s, p) in clo:
        for (s2, p2) in anc((s, p)):
            S[s * 6 + p, s2 * 6 + p2] = True
    return S


def first_wrong(S, cr, wrong):
    """His first-wrong-step rule. wrong: (R, 48) bool readout wrong at 0-indexed model round r. A step f can be
    wrong at round r only once it is due, r + 1 >= its closure round. For each question g reached by the
    closure (round <= R), the first wrong step = the wrong (f, r) with the smallest r, then the smallest
    closure round (shallowest), then the smallest index. Returns (sel (R, 48) bool: the union of first wrong
    steps; first (48,) int: f of g's first wrong step or -1; first_r (48,) int)."""
    R = wrong.shape[0]
    rr = np.arange(R)[:, None]
    due = (cr[None, :] >= 0) & (rr + 1 >= cr[None, :])
    w = wrong & due
    BIG = 10 ** 9
    key_r = np.where(w, rr, BIG).min(0)                                          # first wrong round per f
    key = np.where(key_r < BIG, key_r * 10000 + np.maximum(cr, 0) * 100 + np.arange(NF), BIG)
    sel = np.zeros((R, NF), bool)
    first = np.full(NF, -1, np.int64)
    first_r = np.full(NF, -1, np.int64)
    for g in np.flatnonzero((cr >= 0) & (cr <= R)):
        kk = np.where(S[g], key, BIG)
        f = int(kk.argmin())
        if kk[f] < BIG:
            first[g], first_r[g] = f, int(key_r[f])
            sel[key_r[f], f] = True
    return sel, first, first_r


def probe_tensors(eps, dev):
    bt = T51.probe_batch(eps)
    bt["cut"] = np.array([len(e["events"]) for e in eps], np.int64)
    bt["fs"] = np.stack([e["st"][FS_IDX] for e in eps])
    bt["fp"] = np.stack([e["pt"][FP_IDX] for e in eps])
    return {k: torch.from_numpy(v).to(dev) for k, v in bt.items()}


def probe_facts(e, events=None):
    ev = e["events"] if events is None else events
    return [(s, p, orc.outcome(e["sigma"], e["pmap"], s, p)) for _, s, p in ev]


def probe_truth(e):
    return np.array([orc.outcome(e["sigma"], e["pmap"], s, p) for s, p in zip(FS_IDX, FP_IDX)], np.int64)


@torch.no_grad()
def probe_rounds(model, eps, dev, R=None, chunk=100, ov=None):
    """Probabilities per round after the last event: (n, R, 48, 24) float32, amplitudes (n, R, 48, hops).
    ov: optional (ov_tok, ov_beta) numpy arrays (n, R, 48)."""
    model.eval()
    P, A = [], []
    for a in range(0, len(eps), chunk):
        ch = eps[a:a + chunk]
        bt = probe_tensors(ch, dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        kw = {}
        if ov is not None:
            kw = dict(ov_tok=torch.from_numpy(ov[0][a:a + chunk]).to(dev),
                      ov_beta=torch.from_numpy(ov[1][a:a + chunk]).float().to(dev))
        out = model.rounds(M, bt["fs"], bt["fp"], R=R, **kw)
        P.append(torch.stack([l.float().softmax(-1) for l in out["logits"]], 1).cpu().numpy())
        A.append(out["amp"].float().cpu().numpy())
    model.train()
    return np.concatenate(P), np.concatenate(A)


def eval_rounds(model, probe, dev, R=None):
    """Probe groups as 51_transfer.eval_alchemy, after every model round; plus the share of answers that
    change from the previous round and the mean amplitude (last hop) on inferred / open questions."""
    eps = probe["eps"]
    P, A = probe_rounds(model, eps, dev, R=R)
    Rn = P.shape[1]
    ans = P.argmax(-1)                                                           # (n, R, 48)
    res = []
    for r in range(Rn):
        acc = {g: [0.0, 0] for g in T51.GROUPS}
        amp = {"inferred": [], "open": [], "shown": []}
        for i, e in enumerate(eps):
            lab, rows = probe["labs"][i], probe["rows"][i]
            tok2idx = {int(t): k for k, t in enumerate(e["st"])}
            for x in range(NF):
                pred = int(ans[i, r, x])
                for g in rows[x]:
                    if g == "open":
                        ok = float(lab[x][tok2idx[pred]]) if pred in tok2idx else 0.0
                    else:
                        ok = float(tok2idx.get(pred, -1) == int(lab[x].argmax()))
                    acc[g][0] += ok
                    acc[g][1] += 1
                    if g in amp:
                        amp[g].append(float(A[i, r, x, -1]))
        row = {g: (v[0] / v[1] if v[1] else None) for g, v in acc.items()}
        row["changed"] = float((ans[:, r] != ans[:, r - 1]).mean()) if r else None
        row["amp"] = {g: float(np.mean(v)) for g, v in amp.items()}
        res.append(row)
    return res
