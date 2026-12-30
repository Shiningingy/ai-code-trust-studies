"""Round 2A follow-up (2026-12-30, his questions after entry 17): does the pool model hold the cube, and is
derive's chain enough for it? Analysis only, no training. Checkpoints E:/alchemy-s08/pool/<tag>.pt.

A. Is there a cube? (per model round, questions after the last event)
  A1 Implied world on probe_norew_300 (14_cube_tests.py test 1): the 48 answers (most likely of the
     episode's 8 stones) as a move table. Is it a cube (3 potions per stone, 4 stones per potion, every move
     undone, cube graph), and is it the right cube (all 48 right)? Yardstick: copy-only rule (repeat shown
     moves, else "nothing happens").
  A2 World violation (33_world_violation.py, its episodes, seed 3333): square questions in worlds that keep
     Alchemy's surface statistics but are not cubes. Answering the cube completion C where it is wrong =
     applying the cube rule. Reported for model round 1 and the last round.

B. Is derive's chain enough? (probe_norew_300, questions derive reaches in rounds 1..4, last model round)
  Tree(g) = g's derivation tree from derive.closure without g (premises down to shown facts).
  B1 Who each fact may read in the scratch D, applied to all 48 facts at once (each fact's entry in D comes
     from its own readout one round before, so "only the tree" means a world where every fact listens only
     to its own derivation):
       full              unchanged (must equal PoolRounds.rounds: asserted)
       W only            no scratch at all (every round = round 1)
       tree only         keep entries in Tree(g); denominator unchanged (the rest simply removed)
       tree only, renorm same, denominator over the kept entries (the tree gets the whole scratch's weight)
       random only (+renorm)  a random set of the same size outside Tree(g) and g
       all but tree      remove Tree(g), keep the rest
  B2 Corrupt the whole tree: one row per (episode, question g); every entry of Tree(g) in every scratch is
     replaced by its outcome in an alternative world (random sigma', pmap' in which g's answer differs: a
     coherent wrong derivation), or by a random wrong stone (incoherent). Also only the tree's derived steps
     (closure round >= 1; the shown leaves are in W anyway), on questions whose tree has any. Strength: the model's own beta
     for that entry, or beta = 5. Control: the same number of entries outside Tree(g) and g, same
     replacement. Reported: answer right; answer = the alternative world's answer for g (coherent only).

usage: python 56_cube_and_chain.py [--only O_s0,...] [--n-viol 1000]
"""
import argparse
import importlib.util
import json
import os
import sys
import time

import numpy as np
import torch
import torch.nn.functional as F

import oracle as orc
import pool_common as C
from model_pool import PoolRounds

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = "E:/alchemy-s08/pool"
OUT = os.path.join(HERE, "output", "stage_a", "pool", "tests")
SEEDS = {"R0-cut": 3, "O": 3, "S-flat": 2, "S-all": 2, "S-wrong": 3, "S-first": 3}
NF, FS, FP = C.NF, C.FS_IDX, C.FP_IDX


def load(tag, dev):
    arm = tag.rsplit("_s", 1)[0]
    R = 1 if arm == "R0-cut" else 4
    m = PoolRounds(rounds=R, d=128, heads=4, rule="delta", hops=3).to(dev)
    m.load_state_dict(torch.load(os.path.join(CACHE, tag + ".pt"), map_location=dev))
    m.eval()
    return m, R


def cube_props(nxt):
    """Copied from 14_cube_tests.py (that script runs on import). nxt: (8, 6) outcome stone per (stone, potion)."""
    moves = nxt != np.arange(8)[:, None]
    undo = all(any(nxt[nxt[s, p], q] == s for q in range(6)) for s in range(8) for p in range(6) if moves[s, p])
    edges = {tuple(sorted((s, int(nxt[s, p])))) for s in range(8) for p in range(6) if moves[s, p]}
    adj = np.zeros((8, 8), bool)
    for a, b in edges:
        adj[a, b] = adj[b, a] = True
    color, bip = -np.ones(8, int), True
    for s0 in range(8):
        if color[s0] >= 0:
            continue
        color[s0], stack = 0, [s0]
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(adj[u]):
                if color[v] < 0:
                    color[v] = 1 - color[u]
                    stack.append(v)
                elif color[v] == color[u]:
                    bip = False
    graph = len(edges) == 12 and bool((adj.sum(1) == 3).all()) and bip and (color == 0).sum() == 4
    return {"3 per stone": bool((moves.sum(1) == 3).all()), "4 per potion": bool((moves.sum(0) == 4).all()),
            "undone": undo, "cube graph": graph}


# ------------------------------------------------------------------ rounds with masks and overrides
def read_mod(m, M, x, Kf, Vf, bf, keep, renorm):
    """PoolRounds.read_pool with keep (B, g, f) bool: which entries fact g may read (self is always out)."""
    B, Q, _ = x.shape
    if Kf is not None:
        not_self = ~torch.eye(Q, dtype=torch.bool, device=x.device)[None]
        kk = not_self if keep is None else keep & not_self
        if renorm:
            denom = (bf[:, None, :] * kk).sum(-1) + 1.0                         # (B, g)
        else:
            denom = bf.sum(1, keepdim=True) - bf + 1.0
        wf = bf[:, None, None, :] * kk[:, None]                                 # (B, 1, g, f)
    for h in range(m.hops):
        q = F.normalize(m.wq[h](m.ln[h](x)).view(B, Q, m.H, m.dk), dim=-1)
        r = torch.einsum("bhvk,bqhk->bqhv", M, q)
        if Kf is not None:
            sim = torch.einsum("bfhk,bghk->bhgf", Kf, q) * wf
            r = r + torch.einsum("bhgf,bfhv->bghv", sim, Vf) / denom[:, :, None, None]
        x = x + m.wo[h](r.reshape(B, Q, m.H * m.dv))
        x = x + m.ff[h](x)
        for j in range(m.ff_blocks - 1):
            x = x + m.ff_extra[h * (m.ff_blocks - 1) + j](x)
    return x


def rounds_mod(m, M, fs, fp, R, keep=None, renorm=False, ov_tok=None, ov_beta=None, no_scratch=False):
    """Like PoolRounds.rounds. ov_tok (B, Q) stone token >= 0 replaces that entry in every scratch; ov_beta
    (B, Q) its beta (< 0 = keep the model's own). Returns the list of R logits."""
    B, Q = fs.shape
    q0 = m.q_mlp(torch.cat([m.stone(fs), m.potion(fp)], -1))
    Kf = Vf = bf = None
    outs = []
    for r in range(R):
        x = read_mod(m, M, q0, Kf, Vf, bf, keep, renorm)
        lg = torch.einsum("bqd,sd->bqs", m.out(x), m.stone.weight)
        outs.append(lg)
        if r < R - 1 and not no_scratch:
            p = lg.softmax(-1)
            o_emb = p @ m.stone.weight
            b = p.max(-1).values
            if ov_tok is not None:
                mk = ov_tok >= 0
                o_emb = torch.where(mk[..., None], m.stone.weight[ov_tok.clamp(min=0)], o_emb)
                b = torch.where(mk & (ov_beta >= 0), ov_beta.to(b.dtype), b)
            e = m.embed_fact(fs, fp, o_emb)
            Kf = F.normalize(m.wk(e).view(B, Q, m.H, m.dk), dim=-1)
            Vf = m.wv(e).view(B, Q, m.H, m.dv)
            bf = b
    return outs


# ------------------------------------------------------------------ A
def implied_world(P, eps, info, R):
    props = ["3 per stone", "4 per potion", "undone", "cube graph"]
    res = {}
    rows = [("round %d" % (r + 1), r) for r in range(R)] + [("copy-only", None)]
    for name, r in rows:
        acc = {k: 0 for k in props + ["is a cube", "right cube", "fixed: is a cube", "fixed: right cube"]}
        nfix = 0
        for i, e in enumerate(eps):
            if r is None:
                shown = {(s, p): o for s, p, o in info[i]["facts"]}
                nxt = np.array([[shown.get((s, p), s) for p in range(6)] for s in range(8)])
            else:
                nxt = P[i, r][:, e["st"]].argmax(1).reshape(8, 6)
            c = cube_props(nxt)
            for k in props:
                acc[k] += c[k]
            cube, right = all(c.values()), bool((nxt.reshape(-1) == info[i]["truth"]).all())
            acc["is a cube"] += cube
            acc["right cube"] += right
            if info[i]["fixed"]:                 # the evidence fixes all 48 answers (no open question)
                nfix += 1
                acc["fixed: is a cube"] += cube
                acc["fixed: right cube"] += right
        res[name] = {k: v / (nfix if k.startswith("fixed") else len(eps)) for k, v in acc.items()}
        res[name]["fixed episodes"] = nfix
    return res


class RoundAt(torch.nn.Module):
    """33_world_violation's interface: logits (n, T+1, 48, S) with the given model round copied everywhere."""

    def __init__(self, m, r):
        super().__init__()
        self.m, self.r = m, r

    def forward(self, bt):
        dev = next(self.m.parameters()).device
        bt = {k: v.to(dev) for k, v in bt.items()}
        L = (bt["typ"] != C.T51.D.EV_PAD).sum(1)
        _, M = self.m.write_events(bt, cut=L, per_event=False)
        lg = self.m.rounds(M, bt["qs"][:, 0], bt["qp"][:, 0], R=self.r + 1)["logits"][self.r]
        return {"logits": lg[:, None].expand(-1, bt["qs"].shape[1], -1, -1).cpu()}


def load_v33(n):
    argv = sys.argv
    sys.argv = ["33", "--ckpt", "x", "--arch", "x", "--n", str(n)]
    spec = importlib.util.spec_from_file_location("v33", os.path.join(HERE, "33_world_violation.py"))
    V = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(V)
    sys.argv = argv
    rng = np.random.default_rng(3333)
    kinds = ("cube", "cube graph, non-commuting", "other graph")
    data = {k: V.make_eps(rng, k, n) for k in kinds}
    return V, data, {k: V.tensors(v) for k, v in data.items()}


def violation(m, R, V, data, bts):
    out = {}
    for r in sorted({0, R - 1}):
        w = RoundAt(m, r)
        for k in data:
            res = V.evaluate(w, data[k], bts[k])
            row = {"recall": res["recall"][0] / res["recall"][1],
                   "sq right": res["sq_true"][0] / max(res["sq_true"][1], 1)}
            for g in ("c", "u"):
                n = res[g + "_n"]
                row[g] = dict(n=n, cube=res[g + "_cube"] / n, truth=res[g + "_truth"] / n,
                              stays=res[g + "_stays"] / n) if n else None
            out["round %d|%s" % (r + 1, k)] = row
    return out


# ------------------------------------------------------------------ B
def tree_masks(info):
    T = np.stack([f["S"] & ~np.eye(NF, dtype=bool) for f in info])              # (n, g, f)
    return T


def random_masks(T, rng):
    n = T.shape[0]
    Rm = np.zeros_like(T)
    for i in range(n):
        for g in range(NF):
            k = int(T[i, g].sum())
            if k:
                pool = np.flatnonzero(~T[i, g] & (np.arange(NF) != g))
                Rm[i, g, rng.choice(pool, min(k, len(pool)), replace=False)] = True   # big trees: capped
    return Rm


@torch.no_grad()
def b1(m, R, eps, info, dev, rng, chunk=100):
    T = tree_masks(info)
    Rm = random_masks(T, rng)
    eye = np.eye(NF, dtype=bool)[None]
    conds = {"full": dict(), "W only": dict(no_scratch=True),
             "tree only": dict(keep=T), "tree only, renorm": dict(keep=T, renorm=True),
             "random only": dict(keep=Rm), "random only, renorm": dict(keep=Rm, renorm=True),
             "all but tree": dict(keep=~T & ~eye)}
    tok = np.stack([f["tok"] for f in info])
    cr = np.stack([f["cr"] for f in info])
    sel = (cr >= 1) & (cr <= 4)
    res = {}
    for name, kw in conds.items():
        right = np.zeros((len(eps), NF), bool)
        for a in range(0, len(eps), chunk):
            bt = C.probe_tensors(eps[a:a + chunk], dev)
            _, M = m.write_events(bt, cut=bt["cut"], per_event=False)
            kw2 = dict(kw)
            if "keep" in kw2:
                kw2["keep"] = torch.from_numpy(kw2["keep"][a:a + chunk]).to(dev)
            lg = rounds_mod(m, M, bt["fs"], bt["fp"], R, **kw2)[-1]
            if name == "full":
                ref = m.rounds(M, bt["fs"], bt["fp"], R=R)["logits"][-1]
                assert torch.allclose(lg, ref, atol=1e-4), "rounds_mod does not reproduce PoolRounds.rounds"
            right[a:a + chunk] = lg.argmax(-1).cpu().numpy() == tok[a:a + chunk]
        res[name] = {"all": float(right[sel].mean())}
        for d in range(1, 5):
            res[name]["d%d" % d] = float(right[cr == d].mean())
    res["n"] = int(sel.sum())
    res["tree size (mean)"] = float(T.sum(-1)[sel].mean())
    return res


def alt_world(e, g, rng):
    s, p = g // 6, g % 6
    true = orc.outcome(e["sigma"], e["pmap"], s, p)
    while True:
        sg, pm = rng.permutation(8), rng.permutation(6)
        if orc.outcome(sg, pm, s, p) != true:
            return sg, pm


@torch.no_grad()
def b2(m, R, eps, info, dev, rng, chunk=256):
    T = tree_masks(info)
    rows = []                                    # per (episode, g): entry sets to corrupt and replacement tokens
    for i, e in enumerate(eps):
        cr = info[i]["cr"]
        for g in np.flatnonzero((cr >= 1) & (cr <= 4)):
            tree = np.flatnonzero(T[i, g])
            tree_d = tree[cr[tree] >= 1]                                      # derived steps only (not in W)
            pool = np.flatnonzero(~T[i, g] & (np.arange(NF) != g))
            ctrl = rng.choice(pool, min(len(tree), len(pool)), replace=False)   # big trees: capped
            ctrl_d = rng.choice(pool, min(len(tree_d), len(pool)), replace=False)
            sg, pm = alt_world(e, g, rng)
            alt = np.array([orc.outcome(sg, pm, s, p) for s, p in zip(FS, FP)])
            truth = info[i]["truth"]
            rnd = np.array([rng.choice([x for x in range(8) if x != truth[f]]) for f in range(NF)])
            rows.append(dict(i=i, g=g, at=e["st"][alt[g]], altt=e["st"][alt], rndt=e["st"][rnd],
                             changed=float((alt[tree] != truth[tree]).mean()) if len(tree) else 0.0,
                             sets={"none": np.zeros(0, np.int64), "tree": tree, "control": ctrl, "tree derived": tree_d,
                                   "control derived": ctrl_d, "none derived": np.zeros(0, np.int64)}))
    tok = np.stack([f["tok"] for f in info])
    res = {"n": len(rows), "coherent: share of tree entries actually changed": float(np.mean([r["changed"] for r in rows])),
           "n with derived steps": int(sum(len(r["sets"]["tree derived"]) > 0 for r in rows)),
           "largest tree": int(max(len(r["sets"]["tree"]) for r in rows)),
           "control capped": int(sum(len(r["sets"]["control"]) < len(r["sets"]["tree"]) for r in rows))}
    for mode in ("coherent", "random"):
        for where in ("none", "tree", "control", "none derived", "tree derived", "control derived"):
            for bname, bval in (("own beta", -1.0), ("beta 5", 5.0)):
                right = np.zeros(len(rows), bool)
                follow = np.zeros(len(rows), bool)
                for a in range(0, len(rows), chunk):
                    ch = rows[a:a + chunk]
                    idx = [r["i"] for r in ch]
                    bt = C.probe_tensors([eps[i] for i in idx], dev)
                    _, M = m.write_events(bt, cut=bt["cut"], per_event=False)
                    ov = np.full((len(ch), NF), -1, np.int64)
                    for j, r in enumerate(ch):
                        fs_ = r["sets"][where]
                        ov[j, fs_] = (r["altt"] if mode == "coherent" else r["rndt"])[fs_]
                    ovt = torch.from_numpy(ov).to(dev)
                    ovb = torch.full(ovt.shape, bval, device=dev)
                    lg = rounds_mod(m, M, bt["fs"], bt["fp"], R, ov_tok=ovt, ov_beta=ovb)[-1]
                    ans = lg.argmax(-1).cpu().numpy()
                    for j, r in enumerate(ch):
                        right[a + j] = ans[j, r["g"]] == tok[r["i"], r["g"]]
                        follow[a + j] = ans[j, r["g"]] == r["at"]
                key = "%s|%s|%s" % (mode, where, bname)
                use = np.array([len(r["sets"]["tree derived"]) > 0 for r in rows]) if "derived" in where \
                    else np.ones(len(rows), bool)               # derived rows: questions whose tree has derived steps
                res[key] = {"right": float(right[use].mean())}
                if mode == "coherent":
                    res[key]["follows alt"] = float(follow[use].mean())
    return res


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--only", default="")
    pa.add_argument("--n-viol", type=int, default=1000)
    pa.add_argument("--out", default=OUT)
    args = pa.parse_args()
    dev = torch.device(args.device)
    probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
    eps = probe["eps"]
    info = []
    for e, prow in zip(eps, probe["rows"]):
        facts = C.probe_facts(e)
        clo, cr, cv = C.closure_arrays(facts)
        truth = C.probe_truth(e)
        info.append(dict(facts=facts, cr=cr, S=C.steps_matrix(clo), truth=truth, tok=e["st"][truth],
                         fixed=all("open" not in g for g in prow)))
    V, vdata, vbts = load_v33(args.n_viol)
    tags = [t for t in args.only.split(",") if t] or ["%s_s%d" % (a, s) for a, n in SEEDS.items() for s in range(n)]
    path = os.path.join(args.out, "cube_chain.json")
    res = json.load(open(path)) if os.path.exists(path) else {}
    for tag in tags:
        t0 = time.time()
        m, R = load(tag, dev)
        P, _ = C.probe_rounds(m, eps, dev, R=R)
        m.eval()                                 # probe_rounds leaves the model in train mode (review)
        r = {"implied world": implied_world(P, eps, info, R), "violation": violation(m, R, V, vdata, vbts)}
        if R > 1:
            rng = np.random.default_rng(56)
            r["B1 who to read"] = b1(m, R, eps, info, dev, rng)
            r["B2 corrupt tree"] = b2(m, R, eps, info, dev, rng)
        res[tag] = r
        json.dump(res, open(path, "w"), indent=1)
        print(tag, "%.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
