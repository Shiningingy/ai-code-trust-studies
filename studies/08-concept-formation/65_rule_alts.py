"""Round 2E follow-up (exploratory, not pre-registered; asked for after the 2E results, 2026-12-31).

Question: the accuracy lost by narrowing the read (2D-s hard-head / top3-head) and by the premise teacher (2E teach-R,
teach-Rc) sits in the same rules (SQUARE, UNDO, PAIR). Is that because those facts have more alternative
derivations, so that "the textbook's premises" (derive.closure keeps ONE derivation per fact) are a narrower target
there?

Per scored exam item on probe_norew_300 (the items of 58's T1, rows from ink_common.build_rows seed 0):
- rule: the rule of derive.closure's kept derivation;
- n_alt: the number of distinct (rule, premise set) instances that derive the fact from facts known BEFORE its
  closure round (no circularity), counting every witness the rules allow (all partner witnesses, all SIDE
  witnesses, all SQUARE corners), not only the first one derive.closure keeps;
- n_union: the number of distinct premise facts over all those instances; n_canon: premises of the kept one.
Then accuracy per rule and per n_alt bin, for 2E and 2D-s arms, from the saved per-item arrays (tests_teach/,
tests_slice/). Output: output/stage_a/ink/rule_alts.txt and tests_teach/rule_alts_items.npz.
"""
import itertools
import os

import numpy as np

import derive
import ink_common as IC
import pool_common as C

OUT = "output/stage_a/ink"
TT, TS = os.path.join(OUT, "tests_teach"), os.path.join(OUT, "tests_slice")
SEEDS = (0, 1, 2)


def instances(known, n_s=8, n_a=6):
    """All rule instances available from `known` ((s, p) -> (o, ...)). Returns dict key -> set((rule, frozenset prem))
    and dict key -> set(outcomes) (for a soundness check)."""
    inst, outs_of = {}, {}

    def add(key, o, rule, prem, core=None):
        prem = frozenset(prem)
        if key in prem:
            return
        inst.setdefault(key, set()).add((rule, prem, prem if core is None else core))
        outs_of.setdefault(key, set()).add(o)

    moves = [(s, p, v[0]) for (s, p), v in known.items() if v[0] != s]
    mv = {(s, p): o for s, p, o in moves}
    for s, p, o in moves:                                            # STAYS
        add((o, p), o, "STAYS", [(s, p)])
    wit = {}                                                         # partner witnesses p -> [(q, f1, f2)]
    for s, p, o in moves:
        for s2, q, o2 in moves:
            if q != p and s2 == o and o2 == s:
                wit.setdefault(p, []).append((q, (s, p), (s2, q)))
    for s, p, o in moves:                                            # UNDO, PSTAY
        for q, f1, f2 in wit.get(p, []):
            prem = {(s, p), f1, f2}
            add((o, q), s, "UNDO", prem, ((s, p), q))          # one derivation per (move, partner potion);
            add((s, q), s, "PSTAY", prem, ((s, p), q))         # witnesses of the partnership are evidence
    by_stone = {}
    for s, p, o in moves:
        by_stone.setdefault(s, []).append((p, o))
    for A, outs in by_stone.items():                                 # SQUARE
        for p1, B in outs:
            for p2, D in outs:
                if p2 == p1:
                    continue
                Cc = mv.get((B, p2))
                if Cc is not None and Cc != B:
                    add((D, p1), Cc, "SQUARE", [(A, p1), (B, p2), (A, p2)])
    for s, outs in by_stone.items():                                 # CNT_S
        if len(outs) >= n_a // 2:
            for comb in itertools.combinations(outs, n_a // 2):
                ps = {p for p, _ in comb}
                for r in range(n_a):
                    if r not in ps and all(r != p for p, _ in outs):
                        add((s, r), s, "CNT_S", [(s, p) for p in ps])
    by_potion = {}
    for s, p, o in moves:
        by_potion.setdefault(p, []).append(s)
    for p, ss in by_potion.items():                                  # CNT_P
        if len(ss) >= n_s // 2:
            for comb in itertools.combinations(ss, n_s // 2):
                for x in range(n_s):
                    if x not in ss:
                        add((x, p), x, "CNT_P", [(s, p) for s in comb])

    def not_partner_all(p, r):
        res = []
        for x, outs in by_stone.items():
            ps = {q for q, _ in outs}
            if p in ps and r in ps:
                res.append([(x, p), (x, r)])
        for a, b in ((p, r), (r, p)):
            for q, f1, f2 in wit.get(a, []):
                if q != b:
                    res.append([f1, f2])
        return res
    stays = [(s, p) for (s, p), v in known.items() if v[0] == s]
    for A, p in stays:                                               # SIDE
        for r, Cc in by_stone.get(A, []):
            if r != p:
                for npe in not_partner_all(p, r):
                    add((Cc, p), Cc, "SIDE", [(A, p), (A, r)] + list(npe), ((A, p), (A, r)))
    for p in range(n_a):                                             # PAIR
        R = [y for y in range(n_s) if known.get((y, p), (None,))[0] == y]
        if len(R) != n_s // 2:
            continue
        movers = [x for x in range(n_s) if x not in R]
        done = {x: mv[(x, p)] for x in movers if (x, p) in mv}
        free_m = [x for x in movers if x not in done]
        free_t = [y for y in R if y not in done.values()]
        if len(free_m) == 1 and len(free_t) == 1:
            add((free_m[0], p), free_t[0], "PAIR", [(y, p) for y in R] + [(x, p) for x in done])
    return inst, outs_of


def fact_alts(facts):
    clo = derive.closure(facts)
    if not clo:
        return {}
    rmax = max(v[3] for v in clo.values())
    info = {}
    for r in range(1, rmax + 1):
        before = {k: v for k, v in clo.items() if v[3] < r}
        inst, outs = instances(before)
        for k, v in clo.items():
            if v[3] != r:
                continue
            I = inst.get(k, set())
            assert (v[1], frozenset(v[2])) in {(ru, p) for ru, p, _ in I}, (k, v)   # the kept derivation is among them
            assert outs[k] == {v[0]}, (k, v, outs[k])                  # every instance agrees on the outcome
            ders = {(ru, c) for ru, _, c in I}
            info[k[0] * 6 + k[1]] = (v[1], len(ders), len(I), len(set(v[2])), len({ru for ru, _, _ in I}))
        for k in inst:                                                 # converse (review): nothing over-fires
            if k not in before:
                assert clo[k][3] == r, (k, clo[k], r)
    return info


probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
infos = [IC.episode_info(e) for e in eps]
rows = IC.build_rows(infos, seed=0)
alts = [fact_alts(inf["facts"]) for inf in infos]
n = len(rows)
rule = np.full((n, 8), "", dtype=object)
nalt = np.zeros((n, 8), int)
nevi = np.zeros((n, 8), int)
ep_item = np.zeros((n, 8), int)
ncan = np.zeros((n, 8), int)
nrul = np.zeros((n, 8), int)
for j, (i, ex, _) in enumerate(rows):
    for c, f in enumerate(ex):
        if f in alts[i]:
            rule[j, c], nalt[j, c], nevi[j, c], ncan[j, c], nrul[j, c] = alts[i][f]
        ep_item[j, c] = i

ARMS = [("teach-S", TT), ("teach-R", TT), ("teach-Rc", TT), ("teach-R-left", TT), ("teach-S-left", TT),
        ("ink-S-softmax", TS), ("top3-head", TS), ("hard-head", TS), ("hard-shared", TS)]
R = {}
for a, d in ARMS:
    R[a] = []
    for s in SEEDS:
        z = np.load(os.path.join(d, "items_t1_%s_s%d.npz" % (a, s)))
        R[a].append(z["right"])
        if a != ARMS[0][0] or s:
            assert (z["cr"] == cr0).all() and (z["sc"] == sc0).all(), (a, s)
        cr0, sc0 = z["cr"], z["sc"]
sc, cr = sc0, cr0
for j, (i, ex, scored) in enumerate(rows):                          # alignment with the rebuilt rows (review)
    assert (cr[j] == infos[i]["cr"][ex]).all() and (sc[j] == scored).all()
base = sc & (cr >= 2)
NE = len(eps)
rng = np.random.default_rng(0)
W = np.stack([np.bincount(rng.integers(0, NE, NE), minlength=NE) for _ in range(2000)])   # episode bootstrap
L = ["Exploratory (asked for after 2E). probe_norew_300, scored exam items at closure depth >= 2: %d items." % base.sum(),
     "rule = the rule of the derivation derive.closure keeps = the FIRST rule in its code order that fires (STAYS, UNDO,",
     "  PSTAY, SQUARE, CNT_S, CNT_P, SIDE, PAIR); 'multi' = share of items another rule also derives.",
     "n_der = distinct one-step derivations from facts known before the fact's closure round: (rule, core premises),",
     "  where several witnesses of the same partnership (UNDO, PSTAY) or of 'not partners' (SIDE) count once;",
     "  n_evid = the same with every witness counted (the first version's n_alt; blind review: it counts evidence).",
     "Accuracy = seed mean of each arm's per-item right/wrong (the arrays behind 58's T1).",
     "CI = episode bootstrap of the seed mean (2000 draws, the same draws for every seed and comparison).", ""]


def acc(a, m):
    return np.mean([r[m].mean() for r in R[a]]) if m.any() else float("nan")


def gap_ci(a, b, m):
    e = ep_item[m]
    g, boots = [], []
    for s in range(len(SEEDS)):
        d = R[a][s][m].astype(float) - R[b][s][m].astype(float)
        g.append(d.mean())
        w = W[:, e]
        boots.append((w * d).sum(1) / np.maximum(w.sum(1), 1))
    bm = np.mean(boots, 0)
    lo, hi = np.percentile(bm, [2.5, 97.5])
    return np.mean(g), lo, hi, g, m.sum(), len(np.unique(e))


def fmt(a, b, m, lab):
    if m.sum() < 15:
        return "   %-40s n %d (too few)" % (lab, m.sum())
    g, lo, hi, gs, nn, ne = gap_ci(a, b, m)
    return "   %-40s %+.3f [%+.3f, %+.3f]  seeds %s  n %d (%d episodes)" % (
        lab, g, lo, hi, " ".join("%+.3f" % x for x in gs), nn, ne)


L.append("1. Per rule (depth >= 2): items, mean n_der, mean n_evid, share with n_der = 1, multi")
L.append("   %-7s %5s %6s %7s %6s %6s | " % ("rule", "n", "n_der", "n_evid", "der=1", "multi") +
         " ".join("%9s" % a[:9] for a, _ in ARMS))
for ru in ("STAYS", "PSTAY", "SIDE", "CNT_S", "CNT_P", "UNDO", "SQUARE", "PAIR"):
    m = base & (rule == ru)
    if not m.any():
        continue
    L.append("   %-7s %5d %6.2f %7.2f %6.2f %6.2f | " % (ru, m.sum(), nalt[m].mean(), nevi[m].mean(), (nalt[m] == 1).mean(),
                                                       (nrul[m] > 1).mean()) + " ".join("%9.3f" % acc(a, m) for a, _ in ARMS))
L.append("")
REL = np.isin(rule, ["UNDO", "SQUARE", "PAIR"])
PAIRS = (("teach-R", "teach-S"), ("teach-Rc", "teach-S"), ("teach-R-left", "teach-S-left"),
         ("top3-head", "ink-S-softmax"), ("hard-head", "ink-S-softmax"), ("hard-shared", "ink-S-softmax"))
L.append("2. Rule type with the number of derivations held fixed: items with exactly one derivation (n_der = 1),")
L.append("   relational rules (UNDO, SQUARE, PAIR) vs the rest; gap = arm - baseline")
for a, b in PAIRS:
    L.append(fmt(a, b, base & (nalt == 1) & REL, "%s - %s, n_der=1, relational" % (a, b)))
    L.append(fmt(a, b, base & (nalt == 1) & ~REL, "%s - %s, n_der=1, other rules" % (a, b)))
L.append("")
L.append("3. Number of derivations within a rule (n_der 1 vs 2+), where both bins have >= 15 items")
for ru in ("UNDO", "SQUARE", "PSTAY", "SIDE"):
    m1, m2 = base & (rule == ru) & (nalt == 1), base & (rule == ru) & (nalt >= 2)
    if m1.sum() < 15 or m2.sum() < 15:
        L.append("   %s: n_der=1 n %d, n_der>=2 n %d (skipped)" % (ru, m1.sum(), m2.sum()))
        continue
    for a, b in PAIRS:
        L.append(fmt(a, b, m1, "%s %s - %s, n_der=1" % (ru, a, b)))
        L.append(fmt(a, b, m2, "%s %s - %s, n_der>=2" % (ru, a, b)))
L.append("")

open(os.path.join(OUT, "rule_alts.txt"), "w").write("\n".join(L) + "\n")
np.savez_compressed(os.path.join(TT, "rule_alts_items.npz"), rule=rule.astype(str), nder=nalt, nevid=nevi, ncan=ncan,
                    nrul=nrul)
print("\n".join(L))
