"""Round 2E follow-up (exploratory, asked for after 2E): what kind of wrong answer?

65_rule_alts.py found that, with the number of derivations held at one, the narrowed arms lose only on UNDO, SQUARE
and PAIR. Those are exactly the rules whose answer is a MOVE (the stone goes to another stone); every other rule's
answer is STAYS (the result is the query stone itself). Two readings:
- binding: the model fails to tie entries through a shared stone;
- copy: the answer is another stone's symbol, which must be read out of an entry, while a stays answer can be given
  as "same as the query" without reading any stone out.
Wrong answers separate them. Per wrong answer at closure depth >= 2 on probe_norew_300 (58's T1 items):
- move items: said the query stone itself (answered "stays"); a premise's result (the outcome of one of the kept
  derivation's premises: a stone that was read, but the wrong one); another legal neighbour of the query stone;
  another stone; not a stone symbol;
- stays items: a neighbour; another stone; not a stone symbol.
Output: output/stage_a/ink/error_type.txt.
"""
import os

import numpy as np
import torch

import ink_common as IC
import pool_common as C

T58 = __import__("58_ink_tests")
OUT = "output/stage_a/ink"
SEEDS = (0, 1, 2)
ARMS = ["teach-S", "teach-R", "teach-Rc", "ink-S-softmax", "top3-head", "hard-head"]

probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
infos = [IC.episode_info(e) for e in eps]
rows = IC.build_rows(infos, seed=0)
dev = torch.device("cuda:1")

# per item: is move, query stone token, premise-result tokens, neighbour tokens, stone tokens
items = []
for j, (i, ex, scored) in enumerate(rows):
    inf, e = infos[i], eps[i]
    st = np.asarray(e["st"])
    for c, f in enumerate(ex):
        if not scored[c] or inf["cr"][f] < 2:
            continue
        s, p = divmod(int(f), 6)
        o = int(inf["truth"][f])
        prem = inf["clo"][(s, p)][2]
        prem_res = {int(st[int(inf["truth"][a * 6 + b])]) for a, b in prem}
        rule_of = inf["clo"][(s, p)][1]
        neigh = {int(st[int(inf["truth"][s * 6 + q])]) for q in range(6)} - {int(st[s])}
        items.append((j, c, o != s, int(st[s]), int(st[o]), prem_res, neigh, set(int(x) for x in st), rule_of))

CATS_M = ["said stays (query stone)", "a premise's result", "other neighbour", "other stone", "not a stone"]
CATS_S = ["a neighbour", "other stone", "not a stone"]
L = ["Exploratory. Wrong answers at closure depth >= 2, probe_norew_300; shares of the wrong answers, seed mean.",
     "move items: %d, stays items: %d" % (sum(x[2] for x in items), sum(not x[2] for x in items)), ""]
# chance: a wrong answer drawn uniformly from the 7 other stone symbols, same category order
ch = np.zeros(len(CATS_M))
for j, c, mv, qtok, otok, prem_res, neigh, stones, ru in items:
    if not mv:
        continue
    for t in stones - {otok}:
        k = 0 if t == qtok else (1 if t in prem_res else (2 if t in neigh else 3))
        ch[k] += 1 / 7
ch /= ch.sum()
L.append("chance (uniform over the 7 wrong stones), move items: " +
         "; ".join("%s %.2f" % (k, v) for k, v in zip(CATS_M, ch)))
L.append("")
res_tab = {}
ANS = {}
for a in ARMS:
    acc_m, acc_s, cm, cs, nwm, nws = [], [], [], [], [], []
    for s in SEEDS:
        model, kind = T58.load("%s_s%d" % (a, s), dev)
        res = IC.run_rows(model, eps, infos, rows, dev, kind)
        ans = res["exam_p"].argmax(-1)
        ANS[(a, s)] = ans
        km, ks = np.zeros(len(CATS_M)), np.zeros(len(CATS_S))
        rm, rs_ = [], []
        for j, c, mv, qtok, otok, prem_res, neigh, stones, ru in items:
            f = rows[j][1][c]
            t = int(ans[j, f])
            right = t == otok
            (rm if mv else rs_).append(right)
            if right:
                continue
            if mv:
                if t == qtok:
                    km[0] += 1
                elif t in prem_res:
                    km[1] += 1
                elif t in neigh:
                    km[2] += 1
                elif t in stones:
                    km[3] += 1
                else:
                    km[4] += 1
            else:
                ks[0 if t in neigh else (1 if t in stones else 2)] += 1
        acc_m.append(np.mean(rm)); acc_s.append(np.mean(rs_))
        cm.append(km / max(km.sum(), 1)); cs.append(ks / max(ks.sum(), 1)); nwm.append(km.sum()); nws.append(ks.sum())
        del model
        torch.cuda.empty_cache()
    L.append("%-14s accuracy move %.3f (%s) | stays %.3f (%s)" % (a, np.mean(acc_m), " ".join("%.3f" % x for x in acc_m),
                                                                 np.mean(acc_s), " ".join("%.3f" % x for x in acc_s)))
    L.append("   wrong on move items (n/seed %s): " % " ".join("%d" % x for x in nwm) +
             "; ".join("%s %.2f" % (k, v) for k, v in zip(CATS_M, np.mean(cm, 0))))
    L.append("   wrong on stays items (n/seed %s): " % " ".join("%d" % x for x in nws) +
             "; ".join("%s %.2f" % (k, v) for k, v in zip(CATS_S, np.mean(cs, 0))))

# review (2026-12-31): on UNDO and SQUARE the query stone is itself a premise's result, so "said stays" and "copied a
# premise's result" cannot be told apart there; only PAIR separates them. Per rule, with flags that may overlap:
# q = the query stone, pr = a premise's result other than the query stone, nb = another neighbour (not q, not pr),
# ot = any other stone. Chance = uniform over the 7 wrong stones, same flags.
L.append("")
L.append("Per rule, move items (flags: q = query stone; pr = a premise's result other than the query stone; nb = other")
L.append("neighbour; ot = other stone); share of wrong answers, seed mean; chance in brackets; n wrong per seed")


def flags(t, qtok, prem_res, neigh):
    if t == qtok:
        return 0
    if t in prem_res:
        return 1
    if t in neigh:
        return 2
    return 3


for ru in ("UNDO", "SQUARE", "PAIR"):
    its = [x for x in items if x[2] and x[8] == ru]
    ch = np.zeros(4)
    for j, c, mv, qtok, otok, prem_res, neigh, stones, _ in its:
        for t in stones - {otok}:
            ch[flags(t, qtok, prem_res, neigh)] += 1 / 7
    ch /= ch.sum()
    qpr = np.mean([qtok in prem_res for _, _, _, qtok, _, prem_res, _, _, _ in its])
    L.append("  %s (%d items; query stone is also a premise's result in %.0f%%) chance q %.2f pr %.2f nb %.2f ot %.2f" % (
        ru, len(its), 100 * qpr, *ch))
    for a in ARMS:
        sh, nw = [], []
        for s in SEEDS:
            ans = ANS[(a, s)]
            k = np.zeros(4)
            for j, c, mv, qtok, otok, prem_res, neigh, stones, _ in its:
                t = int(ans[j, rows[j][1][c]])
                if t != otok:
                    k[flags(t, qtok, prem_res, neigh) if t in stones else 3] += 1
            sh.append(k / max(k.sum(), 1)); nw.append(int(k.sum()))
        L.append("    %-14s q %.2f pr %.2f nb %.2f ot %.2f   n %s" % (a, *np.mean(sh, 0), " ".join(map(str, nw))))
# stays-item chance (review): a wrong answer drawn among the 7 other stones is a neighbour with chance 3/7
L.append("stays items: chance that a wrong answer is a neighbour = 3/7 = 0.43")
open(os.path.join(OUT, "error_type.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
