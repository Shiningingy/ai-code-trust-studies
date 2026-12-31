"""Does the model answer SQUARE the way a person draws it? (exploratory, his question after entry 22b, 2026-12-31)

His account: place the three entries A+p1->B, B+p2->C, A+p2->D on the cube, see that D->C is parallel to A->B, answer
D+p1 = C. If the model does that, the answer needs those three entries and little else.

Per scored exam fact g at closure depth >= 2 with exactly one derivation (n_der = 1, 65_rule_alts.py), on
probe_norew_300, four runs with every scratch write round frozen to the arm's clean run:
- clean: nothing removed (must reproduce 58's T1 right/wrong for g);
- minus premises: g's direct premises (derive.closure's kept derivation) removed from the pool (a shown premise is
  not given; a scratch premise is never written), so no read, at any round or at the exam, can see them;
- minus control: the same number of other pool entries removed, each matched to one premise on status (shown /
  scratch) and, where possible, on its relation to g (shares g's stone / shares g's potion / neither); drawn outside
  g's derivation tree; per-item rng;
- only premises: every pool entry removed except g's premises (sufficiency; far from the training distribution).
Removed shown entries stay in the event memory M (the trials) in the pool-only conditions; the '+trials' conditions
also delete those trials from the episode (508 of 510 items have a shown premise, so pool-only removal leaves the
information in M). 'fixed': the derived premises keep the token AND confidence (beta) the arm wrote in its clean run
(ov_tok, ov_beta). Revised after blind review (2026-12-31): the first 'fixed' condition did not delete the trials
(a naming bug), beta was not fixed, and the closure-based ideal missed ELIM inferences; an oracle ideal is added.
Items whose premises are not all in the pool (a premise that is another exam fact of the same pass) are left out.
Output: output/stage_a/ink/premise_mask.txt.
"""
import os

import numpy as np
import torch

import ink_common as IC
import pool_common as C

T58 = __import__("58_ink_tests")
OUT = "output/stage_a/ink"
TT = os.path.join(OUT, "tests_teach")
SEEDS = (0, 1, 2)
ARMS = [("ink-S-softmax", "tests_slice"), ("teach-S", "tests_teach"), ("teach-R", "tests_teach"),
        ("top3-head", "tests_slice"), ("hard-head", "tests_slice")]
NF = C.NF
NEVER = 99

probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
infos = [IC.episode_info(e) for e in eps]
rows = IC.build_rows(infos, seed=0)
ra = np.load(os.path.join(TT, "rule_alts_items.npz"))
nder, rule_arr = ra["nder"], ra["rule"]
dev = torch.device("cuda:1")
NE = len(eps)


def ancestors(clo, key):
    out, st = set(), [key]
    while st:
        k = st.pop()
        for q in clo[k][2]:
            if q not in out:
                out.add(q)
                st.append(q)
    return out


def rel(g, f):
    gs, gp = divmod(g, 6)
    fs, fp = divmod(f, 6)
    return 0 if fs == gs else (1 if fp == gp else 2)


# items: (row j, slot c, g, premises idx, control idx, rule)
items = []
for j, (i, ex, scored) in enumerate(rows):
    inf = infos[i]
    for c, g in enumerate(ex):
        if not scored[c] or inf["cr"][g] < 2 or nder[j, c] != 1:
            continue
        s, p = divmod(int(g), 6)
        prem = [a * 6 + b for a, b in inf["clo"][(s, p)][2]]
        if any(q in ex for q in prem):                                # a premise is an exam fact of this pass
            continue
        tree = {a * 6 + b for a, b in ancestors(inf["clo"], (s, p))} | {int(g)}
        rng = np.random.default_rng([i, j, int(g)])
        pool = [f for f in range(NF) if f not in ex and f not in tree and inf["cr"][f] >= 0]
        ctrl, used = [], set()
        for q in prem:
            sq = inf["shown"][q]
            cand = [f for f in pool if f not in used and inf["shown"][f] == sq and rel(g, f) == rel(g, q)]
            if not cand:
                cand = [f for f in pool if f not in used and inf["shown"][f] == sq]
            if not cand:
                ctrl = None
                break
            f = int(rng.choice(cand))
            used.add(f)
            ctrl.append(f)
        if ctrl is None:
            continue
        items.append((j, c, int(g), prem, ctrl, str(rule_arr[j, c])))

irows = [rows[it[0]] for it in items]
n_it = len(items)


@torch.no_grad()
def run(model, kind, rws, ov_round, remove, trials=False, ov_tok=None, ov_beta=None):
    """remove: (n, 48) bool pool entries to take out (shown ones are not given; scratch ones never written).
    trials=True also deletes, from the episode, every event (trial) that shows a removed fact, so the event memory M
    no longer holds it either (the episode is rebuilt per item)."""
    if trials:
        e_mod, i_mod, r_mod = [], [], []
        for n, (i, ex, scored) in enumerate(rws):
            rm = set(np.flatnonzero(remove[n] & infos[i]["shown"]).tolist())
            e = dict(eps[i], events=[ev for ev in eps[i]["events"] if ev[1] * 6 + ev[2] not in rm])
            inf = IC.episode_info(e)
            assert (inf["tok"] == infos[i]["tok"]).all() and not (inf["shown"] & remove[n]).any()
            e_mod.append(e); i_mod.append(inf); r_mod.append((n, ex, scored))
    out = []
    for a in range(0, len(rws), 256):
        if trials:
            bt, exam, shown, stok = IC.row_tensors(e_mod, i_mod, r_mod[a:a + 256], dev)
        else:
            bt, exam, shown, stok = IC.row_tensors(eps, infos, rws[a:a + 256], dev)
        rm = torch.from_numpy(remove[a:a + 256]).to(dev)
        shown = shown & ~rm
        stok = torch.where(shown, stok, torch.full_like(stok, -1))
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        kw = {} if ov_tok is None else {"ov_tok": torch.from_numpy(ov_tok[a:a + 256]).to(dev)}
        if ov_beta is not None:
            kw["ov_beta"] = torch.from_numpy(ov_beta[a:a + 256]).float().to(dev)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"],
                        ov_round=torch.from_numpy(ov_round[a:a + 256]).to(dev), **kw)
        out.append(r["exam"].float().softmax(-1).cpu().numpy())
    return np.concatenate(out)


W = np.stack([np.bincount(np.random.default_rng(1000 + b).integers(0, NE, NE), minlength=NE) for b in range(2000)])
ep_it = np.array([rows[it[0]][0] for it in items])
rule_it = np.array([it[5] for it in items])
MOVE = np.isin(rule_it, ["SQUARE", "UNDO", "PAIR"])
CONDS = ["clean", "minus premises", "minus control", "minus premises+trials", "minus control+trials",
         "only premises+trials", "only premises (M full), fixed", "only premises+trials, fixed"]
TRIALS = {"clean": False, "minus premises": False, "minus control": False, "minus premises+trials": True,
          "minus control+trials": True, "only premises+trials": True, "only premises (M full), fixed": False,
          "only premises+trials, fixed": True}
POOL = {"minus premises+trials": "minus premises", "minus control+trials": "minus control",
        "only premises+trials": "only premises", "only premises (M full), fixed": "only premises",
        "only premises+trials, fixed": "only premises"}
FIXED = {k: k.endswith("fixed") for k in CONDS}
L = ["Exploratory (his question after entry 22b). probe_norew_300, scored exam facts at depth >= 2 with one derivation",
     "and every premise in the pool: %d items (%s)." % (n_it, ", ".join("%s %d" % (r, (rule_it == r).sum())
                                                                     for r in sorted(set(rule_it)))),
     "Only move-answer rules (SQUARE, UNDO, PAIR) can show computing: a stays answer is won by a default guess.",
     "Accuracy on g, seed mean (per seed in brackets).", ""]

# ideal: the oracle (every world consistent with the trials left), certain = one outcome left for g
import oracle as orc
Wo = orc.Worlds()
IDEAL = {}
for cond in ("minus premises+trials", "minus control+trials", "only premises+trials (derived given true)"):
    ok = []
    for (j, c, gf, prem, ctrl, ru) in items:
        i = rows[j][0]
        e, inf = eps[i], infos[i]
        b = orc.Belief(Wo)
        if cond.startswith("only"):
            for q in prem:                                            # shown and derived premises, true values
                b.add_experiment(q // 6, q % 6, int(inf["truth"][q]))
        else:
            rm = set(prem if cond.startswith("minus premises") else ctrl)
            for k, s_, p_ in e["events"]:
                if s_ * 6 + p_ not in rm:
                    b.add_experiment(s_, p_, orc.outcome(e["sigma"], e["pmap"], s_, p_))
        ok.append(b.outcome_probs()[gf].max() > 0.999)
    IDEAL[cond] = np.array(ok)
del Wo
L.append("Oracle ideal: share of items whose answer is still certain from what is left")
for ru in ["SQUARE", "UNDO", "PAIR"]:
    m = rule_it == ru
    L.append("  %-7s " % ru + "  ".join("%s %.2f" % (k, v[m].mean()) for k, v in IDEAL.items()))
L.append("")
for a, src in ARMS:
    res = {k: [] for k in CONDS}
    fixok = []
    for s in SEEDS:
        model, kind = T58.load("%s_s%d" % (a, s), dev)
        clean_full = IC.run_rows(model, eps, infos, rows, dev, kind)
        jj = [it[0] for it in items]
        wr = clean_full["wround"][jj]
        ovr = np.where(wr >= 1, wr, NEVER).astype(np.int64)        # frozen write rounds; shown/exam entries unaffected
        rem = {k: np.zeros((n_it, NF), bool) for k in ["minus premises", "minus control", "only premises"]}
        ovs = {k: ovr.copy() for k in ["clean", "minus premises", "minus control", "only premises"]}
        rem["clean"] = np.zeros((n_it, NF), bool)
        for n, (j, c, g, prem, ctrl, ru) in enumerate(items):
            for k, sel in (("minus premises", prem), ("minus control", ctrl)):
                rem[k][n, sel] = True
                ovs[k][n, sel] = NEVER
            keep = np.zeros(NF, bool)
            keep[prem] = True
            rem["only premises"][n] = ~keep
            ovs["only premises"][n, ~keep] = NEVER
        for k, b in POOL.items():
            rem[k], ovs[k] = rem[b], ovs[b]
        ctok, cbeta = clean_full["tok"][jj], clean_full["beta"][jj]
        fix_tok = np.full((n_it, NF), -1, np.int64)
        fix_beta = np.full((n_it, NF), -1.0)
        ok_it = np.ones(n_it, bool)
        for n, it in enumerate(items):
            inf = infos[rows[it[0]][0]]
            for q in it[3]:
                if not inf["shown"][q]:
                    fix_tok[n, q] = ctok[n, q]
                    fix_beta[n, q] = cbeta[n, q]
                    ok_it[n] &= ctok[n, q] == inf["tok"][q]
        fixok.append(ok_it)
        right_t1 = np.load(os.path.join(OUT, src, "items_t1_%s_s%d.npz" % (a, s)))["right"]
        tok = np.array([infos[rows[it[0]][0]]["tok"][it[2]] for it in items])
        for k in CONDS:
            P = run(model, kind, irows, ovs[k], rem[k], TRIALS[k], fix_tok if FIXED[k] else None,
                    fix_beta if FIXED[k] else None)
            pg = P[np.arange(n_it), [it[2] for it in items]]
            right = pg.argmax(-1) == tok
            if k == "clean":
                assert (right == right_t1[jj, [it[1] for it in items]]).all(), (a, s)
            res[k].append(right)
        del model
        torch.cuda.empty_cache()
    L.append(a)
    for ru in ["SQUARE", "UNDO", "PAIR", "move rules"]:
        m = MOVE if ru == "move rules" else rule_it == ru
        L.append("  %-10s n %3d" % (ru, m.sum()))
        for k in CONDS:
            per = [r[m].mean() for r in res[k]]
            L.append("    %-32s %.3f (%s)" % (k, np.mean(per), " ".join("%.3f" % x for x in per)))
        for tag, kp, kc in (("pool only", "minus premises", "minus control"),
                            ("pool+trials", "minus premises+trials", "minus control+trials")):
            d = [(res[kc][s][m].astype(float) - res[kp][s][m]) for s in range(3)]
            boots = np.mean([(W[:, ep_it[m]] * x).sum(1) / np.maximum(W[:, ep_it[m]].sum(1), 1) for x in d], 0)
            lo, hi = np.percentile(boots, [2.5, 97.5])
            L.append("    extra drop, premises vs control (%s): %+.3f [%+.3f, %+.3f] seeds %s" % (
                tag, np.mean([x.mean() for x in d]), lo, hi, " ".join("%+.3f" % x.mean() for x in d)))
        k = "only premises+trials, fixed"
        share = np.mean([f[m].mean() for f in fixok])
        a_ok = np.mean([res[k][s][m & fixok[s]].mean() for s in range(3)])
        a_bad = np.mean([res[k][s][m & ~fixok[s]].mean() if (m & ~fixok[s]).any() else np.nan for s in range(3)])
        L.append("    fixed derived premises all right on %.2f of items; '%s' accuracy when all right %.3f, "
                 "otherwise %.3f" % (share, k, a_ok, a_bad))
    stays = ~MOVE
    L.append("  stays rules (default guess wins; not evidence of computing) n %d: " % stays.sum() +
             " | ".join("%s %.3f" % (k, np.mean([r[stays].mean() for r in res[k]])) for k in CONDS))
    L.append("")
open(os.path.join(OUT, "premise_mask.txt"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
