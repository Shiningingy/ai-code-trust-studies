"""Does a network apply the cube rule, or only look facts up? (Study 08, 2026-12-24)

Handoff M2.1 (commutativity probe + topology-violation stress test), no training.

Probe episodes come from three kinds of world, all with Alchemy's surface statistics: 8 stones,
6 potions in 3 partner pairs, each potion moving 4 stones and leaving 4, each stone moved by
exactly 3 potions, every move undone by the partner potion.
  cube           the real Alchemy world (control)
  cube graph,    the stones joined by moves still form a cube, but the 3 potion pairs split
  non-commuting  its 12 edges differently, so "potion 1 then 2" and "2 then 1" need not meet
  other graph    3 random disjoint pairings of the 8 stones: a 3-regular graph that is not a cube
Each pairing edge gets a random direction (which partner moves which way), like the cube's sides.

Square question, asked after all events: shown A -p1-> B, B -p2-> C and A -p2-> D (all three
real moves, p2 not p1 or its partner), and (D, p1) not shown. The cube rule says D -p1-> C.
  In cube worlds that is the truth.
  In the other worlds it is often false; those questions ("violations") show whether the
  network answers with the cube completion C (it applies the cube rule) or not.
Also recall (a shown experiment asked again), as a check that lookup still works in odd worlds.
Rewards are left out (their levels are defined only on the cube). The network's answer is its
most likely stone among the episode's 8.

Run: python 33_world_violation.py --ckpt X.pt --arch fw-delta [--ckpt ... --arch ...]
"""
import argparse
import itertools
import os

import numpy as np
import torch

import data as D
import oracle as orc
from model_tf import build

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", action="append", required=True)
ap.add_argument("--arch", action="append", required=True)
ap.add_argument("--n", type=int, default=1000, help="episodes per kind of world")
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(6)

Q3_EDGES = [(u, u ^ (1 << a)) for u in range(8) for a in range(3) if u < u ^ (1 << a)]


def perfect_matchings(edges):
    """All perfect matchings of 8 vertices using the given edges."""
    edges = [tuple(sorted(e)) for e in edges]
    out = []

    def rec(left, chosen):
        if not left:
            out.append(frozenset(chosen))
            return
        u = min(left)
        for e in edges:
            if u in e and e[0] in left and e[1] in left:
                rec(left - set(e), chosen + [e])
    rec(set(range(8)), [])
    return out


ALL_EDGES = list(itertools.combinations(range(8), 2))
PM_ALL = perfect_matchings(ALL_EDGES)           # 105
PM_Q3 = perfect_matchings(Q3_EDGES)             # 9
STANDARD = {frozenset(tuple(sorted((u, u ^ (1 << a)))) for u in range(8)) for a in range(3)}


def factorisations(pms):
    """All sets of 3 pairwise disjoint perfect matchings."""
    res = []
    for x, y, z in itertools.combinations(range(len(pms)), 3):
        a, b, c = pms[x], pms[y], pms[z]
        if not (a & b) and not (a & c) and not (b & c):
            res.append((a, b, c))
    return res


def is_cube_graph(mats):
    adj = {u: set() for u in range(8)}
    for m in mats:
        for u, v in m:
            adj[u].add(v)
            adj[v].add(u)
    # cube graph = bipartite 4+4, 3-regular, every pair of same-side vertices shares 0 or 2 neighbours
    color = {0: 0}
    stack = [0]
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if v not in color:
                color[v] = 1 - color[u]
                stack.append(v)
            elif color[v] == color[u]:
                return False
    if len(color) < 8:
        return False
    for u, v in itertools.combinations(range(8), 2):
        if color[u] == color[v] and len(adj[u] & adj[v]) not in (0, 2):
            return False
    return True


def commutes(mats):
    f = [{} for _ in mats]
    for a, m in enumerate(mats):
        for u, v in m:
            f[a][u], f[a][v] = v, u
    return all(f[a][f[b][s]] == f[b][f[a][s]] for s in range(8) for a in range(3) for b in range(3))


FACT_Q3 = factorisations(PM_Q3)
FACT_TWIST = [m for m in FACT_Q3 if set(m) != STANDARD]
FACT_OTHER = [m for m in factorisations(PM_ALL) if not is_cube_graph(m)]
assert FACT_TWIST and all(not commutes(m) for m in FACT_TWIST), "no non-commuting cube factorisation found"


def world_table(rng, kind):
    """(8, 6) outcome stone per (stone, potion). Off the cube, each pairing edge gets a random
    direction (which end the pair's "+" potion moves), shared by both potions of the pair."""
    if kind == "cube":
        sigma, pmap = orc.true_world(rng)
        return np.array([[orc.outcome(sigma, pmap, s, p) for p in range(6)] for s in range(8)])
    pool = FACT_TWIST if kind == "cube graph, non-commuting" else FACT_OTHER
    mats = pool[int(rng.integers(len(pool)))]
    relabel = rng.permutation(8)
    pots = rng.permutation(6)
    sides = [{} for _ in range(3)]
    for a in range(3):
        for u, v in mats[a]:
            if rng.random() < 0.5:
                sides[a][u], sides[a][v] = 0, 1
            else:
                sides[a][u], sides[a][v] = 1, 0
    nxt = np.tile(np.arange(8)[:, None], (1, 6))
    for p in range(6):
        a, d = divmod(int(pots[p]), 2)
        for u, v in mats[a]:
            for x, y in ((u, v), (v, u)):
                if sides[a][x] != d:
                    nxt[relabel[x], p] = relabel[y]
    return nxt


def check_stats(nxt):
    moves = nxt != np.arange(8)[:, None]
    assert (moves.sum(1) == 3).all() and (moves.sum(0) == 4).all()
    for s in range(8):
        for p in range(6):
            if moves[s, p]:
                assert any(nxt[nxt[s, p], q] == s for q in range(6) if q != p)


def make_eps(rng, kind, n):
    eps = []
    for _ in range(n):
        nxt = world_table(rng, kind)
        check_stats(nxt)
        n_exp = int(rng.integers(10, D.MAX_EXP + 1))
        exps = rng.permutation(48)[:n_exp]
        events = [(int(e) // 6, int(e) % 6) for e in exps]
        eps.append({"nxt": nxt, "events": events, "st": rng.choice(D.STONE_POOL, 8, replace=False),
                    "pt": rng.choice(D.POTION_POOL, 6, replace=False)})
    return eps


def tensors(eps):
    n, T = len(eps), max(len(e["events"]) for e in eps)
    typ = np.full((n, T), D.EV_PAD)
    a = np.zeros((n, T), np.int64)
    b = np.zeros((n, T), np.int64)
    c = np.zeros((n, T), np.int64)
    qs = np.zeros((n, T + 1, 48), np.int64)
    qp = np.zeros((n, T + 1, 48), np.int64)
    s_ = np.repeat(np.arange(8), 6)
    p_ = np.tile(np.arange(6), 8)
    for i, ep in enumerate(eps):
        for t, (s, p) in enumerate(ep["events"]):
            typ[i, t], a[i, t], b[i, t], c[i, t] = D.EV_EXP, ep["st"][s], ep["pt"][p], ep["st"][ep["nxt"][s, p]]
        qs[i], qp[i] = ep["st"][s_], ep["pt"][p_]
    return {k: torch.from_numpy(v) for k, v in dict(typ=typ, a=a, b=b, c=c, qs=qs, qp=qp).items()}


def squares(ep):
    """Square questions at the end of the episode: list of (D, p1, C)."""
    nxt = ep["nxt"]
    shown = {(s, p): int(nxt[s, p]) for s, p in ep["events"]}
    partner = {}
    for p in range(6):                               # partner = the potion that undoes p's moves
        for q in range(6):
            if q != p and all(nxt[nxt[s, p], q] == s for s in range(8) if nxt[s, p] != s):
                partner[p] = q
    out = set()
    for (A, p1), B in shown.items():
        if B == A:
            continue
        for p2 in range(6):
            if p2 in (p1, partner.get(p1)):
                continue
            C, Dd = shown.get((B, p2)), shown.get((A, p2))
            if C is None or Dd is None or C == B or Dd == A or (Dd, p1) in shown:
                continue
            undo = any(v == Dd and s != Dd and q == partner.get(p1) for (s, q), v in shown.items())
            out.add((Dd, p1, C, undo))
    return sorted(out)


def evaluate(model, eps, bt):
    model.eval()
    with torch.no_grad():
        logits = model(bt)["logits"]
    r = {"recall": [0, 0], "sq_true": [0, 0]}
    for g in ("u", "c"):                             # u = undo of the truth also shown; c = clean (only the square)
        r.update({g + "_cube": 0, g + "_truth": 0, g + "_stays": 0, g + "_n": 0})
    for i, ep in enumerate(eps):
        T = len(ep["events"])
        ans = logits[i, T][:, ep["st"]].argmax(1).numpy().reshape(8, 6)   # (stone, potion) -> stone index
        for s, p in ep["events"]:
            r["recall"][0] += ans[s, p] == ep["nxt"][s, p]
            r["recall"][1] += 1
        for Dd, p1, C, undo in squares(ep):
            truth = ep["nxt"][Dd, p1]
            if truth == C:
                r["sq_true"][0] += ans[Dd, p1] == C
                r["sq_true"][1] += 1
            else:
                g = "u" if undo else "c"
                r[g + "_cube"] += ans[Dd, p1] == C
                r[g + "_truth"] += ans[Dd, p1] == truth
                r[g + "_stays"] += ans[Dd, p1] == Dd
                r[g + "_n"] += 1
    return r


def main():
    kinds = ("cube", "cube graph, non-commuting", "other graph")
    rng = np.random.default_rng(3333)
    data = {k: make_eps(rng, k, args.n) for k in kinds}
    bts = {k: tensors(v) for k, v in data.items()}
    lines = ["World-violation test, %d episodes per kind (10-20 experiments, no rewards), questions after the last event" % args.n,
             "factorisations available: cube graph non-commuting %d, other graph %d" % (len(FACT_TWIST), len(FACT_OTHER)), ""]
    for k in kinds:
        n_sq = sum(len(squares(e)) for e in data[k])
        v = [(e, q) for e in data[k] for q in squares(e) if e["nxt"][q[0], q[1]] != q[2]]
        n_c = sum(1 for e, q in v if not q[3])
        n_st = sum(1 for e, q in v if not q[3] and e["nxt"][q[0], q[1]] == q[0])
        lines.append("  %-27s square questions %5d; cube completion wrong %5d, of which clean (no undo shown) %5d"
                     " (truth = 'stays' in %d)" % (k, n_sq, len(v), n_c, n_st))
    lines += ["", "%-24s %-27s %7s %9s | %-26s | %-26s" % ("network", "world", "recall", "sq right",
              "violations, clean: n C tr st", "violations, undo shown: n C tr st")]
    for ck, arch in zip(args.ckpt, args.arch):
        m = build(arch)
        m.load_state_dict(torch.load(ck, map_location="cpu"))
        name = os.path.basename(ck)[:-3]
        for k in kinds:
            r = evaluate(m, data[k], bts[k])
            def grp(g):
                n = r[g + "_n"]
                if not n:
                    return "%-26s" % "-"
                return "%4d %.3f %.3f %.3f    " % (n, r[g + "_cube"] / n, r[g + "_truth"] / n, r[g + "_stays"] / n)
            lines.append("%-24s %-27s %7.3f %9s | %s | %s" % (
                name, k, r["recall"][0] / r["recall"][1],
                "%.3f" % (r["sq_true"][0] / r["sq_true"][1]) if r["sq_true"][1] else "-", grp("c"), grp("u")))
        lines.append("")
    lines += ["recall    shown experiments asked again (lookup)",
              "sq right  square questions where the cube completion C is also the truth: share answered C",
              "violations  square questions where C is wrong: n, then the share answering C (cube rule applied),",
              "            the truth (tr), or 'stays' (st, the question's own stone). 'Clean' = the reverse move into D",
              "            by p1's partner was not shown, so only the square bears on the answer; 'undo shown' = lookup",
              "            of that reverse move gives the truth"]
    txt = "\n".join(lines)
    print(txt)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(txt + "\n")


if __name__ == "__main__":
    main()
