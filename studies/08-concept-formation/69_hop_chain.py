"""Does hop 2 depend on what hop 1 found? (exploratory, entry 22e, his go after the LLM-solver comparison)

The LLM solvers all chained: each lookup keyed on the stone found in the step before (find what produced D, then
the base stone's other move, then the fourth corner). The network's exam read has 3 hops; each hop's query is built
from x after the earlier hops, so chaining is possible in principle.
1. Causal, at the exam read only (model_ink.read_ink test hooks; what every hop reads is still added to x):
   - q2: hop 2 forms its query from the read's input, ignoring hop 1 (off-distribution for wq[1]; blind review);
   - swap2 / swap23: hop 2 (and 3) form their query from x with hop 1's contribution replaced by hop 1's
     contribution for the same fact in another episode (an in-distribution but wrong hop-1 result; review control).
   Accuracy, answers changed, and, because move items are less confident, answers changed among items the clean
   model got right at matched clean confidence (move vs stays).
2. Per-hop pool attention on SQUARE items (clean exam read, mean over heads, all seeds): mean mass per entry for
   each entry class, against the uniform share 1 / (written entries other than g). Classes (truth-based, disjoint,
   in this order): the three premises (A+p2->D "produces D", A+p1->B "parallel edge", B+p2->C "holds C"); D's other
   moves (subject D, outcome not D); other entries with outcome D; other entries with potion p1; the rest.
   Shown premises are also in the event memory M, read without attention weights.
Items: those of 67_premise_mask.py. Output: output/stage_a/ink/hop_chain.txt. Revised after blind review.
"""
import os

import numpy as np
import torch

_src = open("67_premise_mask.py").read()
exec(compile(_src[:_src.index("W = np.stack(")], "67_head", "exec"))   # items, rows, infos, eps, IC, T58, dev, ...

OUT = "output/stage_a/ink"
ARMS = ["ink-S-softmax", "top3-head", "hard-head"]
VARIANTS = [("clean", (), ()), ("q2", (1,), ()), ("swap2", (), (1,)), ("swap23", (), (1, 2))]
rule_it = np.array([it[5] for it in items])
jj = np.array([it[0] for it in items])
gg = np.array([it[2] for it in items])
tok_g = np.array([infos[rows[it[0]][0]]["tok"][it[2]] for it in items])
MOVE = np.isin(rule_it, ["SQUARE", "UNDO", "PAIR"])
sq = np.flatnonzero(rule_it == "SQUARE")
CLS = ["produces D: A+p2->D", "parallel edge: A+p1->B", "holds C: B+p2->C", "D's other moves",
       "other entries with outcome D", "other entries with potion p1", "rest"]


def classes(n):
    """Per entry f: class index (or -1 for g itself / not an entry class)."""
    it = items[n]
    inf = infos[rows[it[0]][0]]
    g = it[2]
    D, p1 = divmod(g, 6)
    prem = it[3]                                                           # [(A,p1), (B,p2), (A,p2)]
    c = np.full(NF, 6)
    for f in range(NF):
        s_, p_ = divmod(f, 6)
        o_ = inf["truth"][f]
        if f == g:
            c[f] = -1
        elif f == prem[2]:
            c[f] = 0
        elif f == prem[0]:
            c[f] = 1
        elif f == prem[1]:
            c[f] = 2
        elif s_ == D and o_ != D:
            c[f] = 3
        elif o_ == D:
            c[f] = 4
        elif p_ == p1:
            c[f] = 5
    return c


CL = np.stack([classes(n) for n in sq])


@torch.no_grad()
def hop_weights(model, kind, rws):
    """Per-hop exam-read weights (n, hops, g, f), mean over heads; and the written mask (n, f)."""
    out, wr = [], []
    for a in range(0, len(rws), 128):
        bt, exam, shown, stok = IC.row_tensors(eps, infos, rws[a:a + 128], dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"], want=True)
        out.append(torch.stack(r["weights"], 1).mean(2).cpu().numpy())          # (b, hops, g, f)
        wr.append((r["tok"] >= 0).cpu().numpy())
    return np.concatenate(out), np.concatenate(wr)


L = ["Exploratory (entry 22e). Items of 67 (%d; SQUARE %d, UNDO %d, PAIR %d). Seed mean (per seed)."
     % (len(items), len(sq), (rule_it == "UNDO").sum(), (rule_it == "PAIR").sum()), ""]
for a in ARMS:
    ans = {v[0]: [] for v in VARIANTS}
    conf = []
    masses = []
    for s in SEEDS:
        model, kind = T58.load("%s_s%d" % (a, s), dev)
        for name, qs, qw in VARIANTS:
            model.qstart, model.qswap = qs, qw
            res = IC.run_rows(model, eps, infos, rows, dev, kind)
            pg = res["exam_p"][jj, gg]
            ans[name].append(pg.argmax(-1))
            if name == "clean":
                conf.append(pg.max(-1))
        model.qstart, model.qswap = (), ()
        Wh, wrm = hop_weights(model, kind, [rows[jj[n]] for n in sq])
        hops = Wh.shape[1]
        ms = np.full((len(sq), hops, len(CLS)), np.nan)
        uni = np.zeros(len(sq))
        for k, n in enumerate(sq):
            avail = wrm[k].copy()
            avail[gg[n]] = False
            uni[k] = 1 / avail.sum()
            for c in range(len(CLS)):
                sel = (CL[k] == c) & avail
                if sel.any():
                    ms[k, :, c] = Wh[k, :, gg[n], sel].mean(0)
        masses.append((ms, uni))
        del model
        torch.cuda.empty_cache()
    L.append(a)
    L.append("  1. accuracy | answers changed vs clean")
    for name, m in (("SQUARE", rule_it == "SQUARE"), ("UNDO", rule_it == "UNDO"), ("PAIR", rule_it == "PAIR"),
                    ("stays rules", ~MOVE)):
        parts = []
        for v in VARIANTS:
            ac = [(ans[v[0]][s] == tok_g)[m].mean() for s in range(len(SEEDS))]
            ch = [(ans[v[0]][s] != ans["clean"][s])[m].mean() for s in range(len(SEEDS))]
            parts.append("%s %.3f (%s) chg %.2f" % (v[0], np.mean(ac), " ".join("%.2f" % x for x in ac), np.mean(ch)))
        L.append("    %-11s n %3d  %s" % (name, m.sum(), " | ".join(parts)))
    L.append("  answers changed among clean-right items, by clean confidence: move vs stays (per seed)")
    for v in VARIANTS[1:]:
        for lo, hi in ((0.5, 0.9), (0.9, 0.99), (0.99, 1.01)):
            cells = []
            for s in range(len(SEEDS)):
                ok = (ans["clean"][s] == tok_g) & (conf[s] >= lo) & (conf[s] < hi)
                fm = (ans[v[0]][s] != ans["clean"][s])[ok & MOVE]
                fs = (ans[v[0]][s] != ans["clean"][s])[ok & ~MOVE]
                cells.append("%s/%s (n %d/%d)" % ("%.2f" % fm.mean() if len(fm) >= 10 else "-",
                                                  "%.2f" % fs.mean() if len(fs) >= 10 else "-", len(fm), len(fs)))
            L.append("    %-7s conf %.2f-%.2f  %s" % (v[0], lo, min(hi, 1), "  ".join(cells)))
    L.append("  2. SQUARE, clean exam read: mean mass per entry, as a multiple of the uniform share (seed mean)")
    for c, cname in enumerate(CLS):
        vals = []
        for h in range(3):
            r_ = [np.nanmean(ms[:, h, c] / uni) for ms, uni in masses]
            vals.append("hop%d %.2f (%s)" % (h + 1, np.mean(r_), " ".join("%.2f" % x for x in r_)))
        L.append("    %-30s %s" % (cname, "  ".join(vals)))
    L.append("    uniform share per entry: %.3f" % np.mean([1 / u.mean() for _, u in masses]) if False else
             "    uniform share per entry (mean): %.3f" % np.mean([u.mean() for _, u in masses]))
    L.append("")
open(os.path.join(OUT, "hop_chain.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
