"""Why does SQUARE fail? (exploratory, his question after entry 22c, 2026-12-31)

His point: a solver that draws every condition on the cube is not hurt by the order of the conditions, and more
conditions do not stop it: it still finds the face. So:
A. order: shuffle the order of the trials in the episode (3 random orders per item); natural run (no overrides).
   A drawing solver: no change. Also, in the clean run, accuracy by where the premise trials sit in the episode.
B. more conditions: keep g's premises (shown ones as trials; derived ones fixed to the arm's clean token and beta,
   as in 67) plus k other shown facts (trials and pool entries), k = 0, 2, 4, 8, all; every other derived entry
   removed. The k facts are nested (one random order of the other shown facts per item). A drawing solver: flat.
   Review control ("natural pool"): the same kept trials, with every derived entry the kept facts allow written
   naturally (training always has a complete pool; the first B conditions left holes).
C. clean-run failures: accuracy by whether a derived premise was written wrong, and by episode length; causal test:
   the clean run with the derived premises fixed to their true token (beta 1).
Items: those of 67_premise_mask.py (depth >= 2, one derivation, every premise in the pool); reported for SQUARE,
UNDO, PAIR (move answers). Output: output/stage_a/ink/square_failures.txt.
"""
import os

import numpy as np
import torch

_src = open("67_premise_mask.py").read()
exec(compile(_src[:_src.index("W = np.stack(")], "67_head", "exec"))   # items, rows, infos, eps, IC, T58, NEVER, dev

OUT = "output/stage_a/ink"
ARMS = ["ink-S-softmax", "top3-head", "hard-head"]
KS = [0, 2, 4, 8, "all"]
rule_it = np.array([it[5] for it in items])
jj = [it[0] for it in items]
gg = np.array([it[2] for it in items])
tok_g = np.array([infos[rows[it[0]][0]]["tok"][it[2]] for it in items])


@torch.no_grad()
def run_eps(model, kind, elist, ilist, rlist, ov_round=None, ov_tok=None, ov_beta=None):
    out = []
    for a in range(0, len(rlist), 256):
        rr = [(n - a, ex, sc) for n, ex, sc in rlist[a:a + 256]]
        bt, exam, shown, stok = IC.row_tensors(elist[a:a + 256], ilist[a:a + 256], rr, dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        kw = {}
        for nm, v, dt in (("ov_round", ov_round, torch.long), ("ov_tok", ov_tok, torch.long),
                          ("ov_beta", ov_beta, torch.float)):
            if v is not None:
                kw[nm] = torch.from_numpy(v[a:a + 256]).to(dev, dt)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"], **kw)
        out.append(r["exam"].float().softmax(-1).cpu().numpy())
    P = np.concatenate(out)
    return P[np.arange(len(rlist)), gg].argmax(-1) == tok_g


# A: shuffled orders
SHUF = []
for perm_seed in range(3):
    el, il = [], []
    for n, it in enumerate(items):
        i = rows[it[0]][0]
        ev = list(eps[i]["events"])
        order = np.random.default_rng([perm_seed, n]).permutation(len(ev))
        e = dict(eps[i], events=[ev[k] for k in order])
        el.append(e)
        il.append(IC.episode_info(e))
        assert (il[-1]["tok"] == infos[i]["tok"]).all() and (il[-1]["shown"] == infos[i]["shown"]).all()
    SHUF.append((el, il))
rl = [(n, rows[it[0]][1], rows[it[0]][2]) for n, it in enumerate(items)]
# position of the premise trials in the clean episode (last premise trial / number of trials), shown premises only
pos = np.full(len(items), np.nan)
nev = np.zeros(len(items), int)
for n, it in enumerate(items):
    ev = eps[rows[it[0]][0]]["events"]
    nev[n] = len(ev)
    idx = [k for k, x in enumerate(ev) if x[1] * 6 + x[2] in it[3]]
    if idx:
        pos[n] = (max(idx) + 1) / len(ev)

# B: nested other shown facts per item
OTHER = []
n_oth = np.zeros(len(items), int)
for n, it in enumerate(items):
    inf = infos[rows[it[0]][0]]
    oth = [f for f in np.flatnonzero(inf["shown"]) if f not in it[3]]
    OTHER.append(list(np.random.default_rng([7, n]).permutation(oth)))
    n_oth[n] = len(oth)

L = ["Exploratory (his question after 22c). Items of 67 (%d; SQUARE %d, UNDO %d, PAIR %d). Accuracy on g, seed mean "
     "(per seed)." % (len(items), (rule_it == "SQUARE").sum(), (rule_it == "UNDO").sum(), (rule_it == "PAIR").sum()), ""]
for a in ARMS:
    acc = {}
    rightprem = []
    for s in SEEDS:
        model, kind = T58.load("%s_s%d" % (a, s), dev)
        cf = IC.run_rows(model, eps, infos, rows, dev, kind)
        clean_right = cf["exam_p"][jj, gg].argmax(-1) == tok_g
        acc.setdefault("clean", []).append(clean_right)
        for p_i, (el, il) in enumerate(SHUF):
            acc.setdefault("shuffled order %d" % p_i, []).append(run_eps(model, kind, el, il, rl))
        wr, ctok, cbeta = cf["wround"][jj], cf["tok"][jj], cf["beta"][jj]
        rp = np.ones(len(items), bool)
        for k in KS:
            el, il = [], []
            ovr = np.full((len(items), NF), NEVER, np.int64)
            ftok = np.full((len(items), NF), -1, np.int64)
            fbeta = np.full((len(items), NF), -1.0)
            for n, it in enumerate(items):
                i = rows[it[0]][0]
                inf = infos[i]
                keep = set(int(q) for q in it[3]) | set(int(f) for f in (OTHER[n] if k == "all" else OTHER[n][:k]))
                e = dict(eps[i], events=[x for x in eps[i]["events"] if x[1] * 6 + x[2] in keep])
                el.append(e)
                il.append(IC.episode_info(e))
                for q in it[3]:
                    if not inf["shown"][q]:
                        ovr[n, q] = wr[n, q]
                        ftok[n, q] = ctok[n, q]
                        fbeta[n, q] = cbeta[n, q]
                        if k == 0:
                            rp[n] &= ctok[n, q] == inf["tok"][q]
            acc.setdefault("premises + %s other shown" % k, []).append(
                run_eps(model, kind, el, il, rl, ovr, ftok, fbeta))
            # review control: same kept trials, but every derived entry the kept facts allow is written naturally
            # (no ov_round); only the derived premises' token and beta stay fixed, so the pool looks complete
            acc.setdefault("premises + %s other, natural pool" % k, []).append(
                run_eps(model, kind, el, il, rl, None, ftok, fbeta))
        rightprem.append(rp)
        # causal test (review): clean run, derived premises fixed to their TRUE token with beta 1 (write rounds frozen)
        ovc = np.where(wr >= 1, wr, NEVER).astype(np.int64)
        ttok = np.full((len(items), NF), -1, np.int64)
        tbeta = np.full((len(items), NF), -1.0)
        for n, it in enumerate(items):
            inf = infos[rows[it[0]][0]]
            for q in it[3]:
                if not inf["shown"][q]:
                    ttok[n, q] = inf["tok"][q]
                    tbeta[n, q] = 1.0
        el0 = [eps[rows[it[0]][0]] for it in items]
        il0 = [infos[rows[it[0]][0]] for it in items]
        acc.setdefault("clean, derived premises set right", []).append(run_eps(model, kind, el0, il0, rl, ovc, ttok, tbeta))
        del model
        torch.cuda.empty_cache()
    L.append(a)
    for ru in ("SQUARE", "UNDO", "PAIR"):
        m = rule_it == ru
        L.append("  %s (n %d)" % (ru, m.sum()))
        for k, v in acc.items():
            per = [x[m].mean() for x in v]
            L.append("    %-36s %.3f (%s)" % (k, np.mean(per), " ".join("%.3f" % x for x in per)))
        L.append("    items with fewer than 8 other shown facts (k=8 = all for them): %d" % (m & (n_oth < 8)).sum())
        L.append("    with the derived premises right only (per seed):")
        for k, v in acc.items():
            if k.startswith("premises +"):
                per = [v[s][m & rightprem[s]].mean() for s in range(len(SEEDS))]
                L.append("      %-34s %.3f (%s)" % (k, np.mean(per), " ".join("%.3f" % x for x in per)))
        # C: clean failures
        cl = acc["clean"]
        dw = [m & ~rightprem[s] for s in range(len(SEEDS))]
        fx = acc["clean, derived premises set right"]
        L.append("    causal: items with a derived premise written wrong, clean %.3f -> premises set right %.3f" % (
            np.mean([cl[s][dw[s]].mean() if dw[s].any() else np.nan for s in range(len(SEEDS))]),
            np.mean([fx[s][dw[s]].mean() if dw[s].any() else np.nan for s in range(len(SEEDS))])))
        L.append("    clean, a derived premise written wrong: %.3f (share of items %.2f) | all right: %.3f" % (
            np.mean([cl[s][dw[s]].mean() if dw[s].any() else np.nan for s in range(len(SEEDS))]),
            np.mean([dw[s][m].mean() for s in range(len(SEEDS))]),
            np.mean([cl[s][m & rightprem[s]].mean() for s in range(len(SEEDS))])))
        for lab, sel in (("trials <= 10", nev <= 10), ("trials 11-14", (nev > 10) & (nev <= 14)), ("trials > 14", nev > 14)):
            mm = m & sel
            if mm.sum() >= 10:
                L.append("    clean, %-12s n %3d  %.3f" % (lab, mm.sum(), np.mean([cl[s][mm].mean() for s in range(len(SEEDS))])))
        for lab, sel in (("last premise trial in first third", pos <= 1 / 3),
                         ("middle third", (pos > 1 / 3) & (pos <= 2 / 3)), ("last third", pos > 2 / 3)):
            mm = m & sel
            if mm.sum() >= 10:
                L.append("    clean, %-34s n %3d  %.3f" % (lab, mm.sum(), np.mean([cl[s][mm].mean() for s in range(len(SEEDS))])))
    L.append("")
open(os.path.join(OUT, "square_failures.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
