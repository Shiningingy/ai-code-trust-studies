"""Step 3 v1.0: score the given-cube local binder (model_bind.py) on shown / inferred / open facts.

Episodes: --split dev = 300 episodes from one generator seeded 7 (tuning; checked to share no world with
the probe set), --split probe = E:/alchemy-s08/probe_300.pkl. Questions: all 48 after the last event.

Groups (primary, after the blind review: v1.0 skips rewards, so groups come from the exact oracle run
WITHOUT rewards): shown / inferred (no-reward oracle certain, > 0.999) / open (scored against the no-reward
oracle's most likely answer). "reward-only" = certain only with rewards (scored against the with-reward
answer), reported apart. Inferred facts are also split by the shallowest derive.py rule that reaches them
(ELIM = certain but no rule reaches it). "unnameable" = the true outcome is a stone token that appeared in
no event and is not the asked token: no one could name it. Abstentions count as wrong; coverage is listed.
CI: episode-level bootstrap (1000) of the seed-mean. Oracle results are cached on E:.

usage: python 50_bind.py --split dev --name bp_r3 --set rule='bp' replay=3 --seeds 0 1 2
"""
import argparse
import json
import os
import pickle
import time

import numpy as np

import data as D
import derive
import model_bind as MB
import oracle as orc

ap = argparse.ArgumentParser()
ap.add_argument("--split", default="dev", choices=("dev", "probe"))
ap.add_argument("--name", required=True)
ap.add_argument("--set", nargs="*", default=[])
ap.add_argument("--seeds", nargs="*", type=int, default=[0, 1, 2])
ap.add_argument("--out", default="output/stage_a/step3/v1")
args = ap.parse_args()

cfg = {}
for kv in args.set:
    k, v = kv.split("=", 1)
    cfg[k] = v.strip("'\"") if isinstance(MB.DEFAULT[k], str) else type(MB.DEFAULT[k])(eval(v))


def world_key(e):
    return (tuple(e["sigma"]), tuple(e["pmap"]), tuple(e["st"]), tuple(e["pt"]))


peps, _ = pickle.load(open("E:/alchemy-s08/probe_300.pkl", "rb"))
if args.split == "probe":
    eps = peps
else:
    g = np.random.default_rng(7)
    eps = [D.make_episode(g) for _ in range(300)]      # one generator: 300 different episodes
    assert not ({world_key(e) for e in eps} & {world_key(e) for e in peps}), "dev overlaps probe"
assert len({world_key(e) for e in eps}) == len(eps), "repeated episodes"

cache = "E:/alchemy-s08/v1_oracle_%s.pkl" % args.split
keys = [world_key(e) + (tuple(e["events"]),) for e in eps]
if os.path.exists(cache):
    blob = pickle.load(open(cache, "rb"))
    assert isinstance(blob, dict) and blob["keys"] == keys, "oracle cache does not match these episodes: delete " + cache
    lab_r, lab_n = blob["lab_r"], blob["lab_n"]
else:
    W = orc.Worlds()
    lab_r, lab_n = [], []
    for e in eps:
        br, bn = orc.Belief(W), orc.Belief(W)
        for k, s, p in e["events"]:
            if k == D.EV_EXP:
                o = orc.outcome(e["sigma"], e["pmap"], s, p)
                br.add_experiment(s, p, o)
                bn.add_experiment(s, p, o)
            else:
                br.add_reward(s, orc.level(e["sigma"], s))
        lab_r.append(br.outcome_probs())
        lab_n.append(bn.outcome_probs())
    pickle.dump({"keys": keys, "lab_r": lab_r, "lab_n": lab_n}, open(cache, "wb"))


def symbolic_preds(e):
    """Votes and last-outcome baselines (copied from 48_reservoir.py)."""
    exps = [(int(e["st"][s]), int(e["pt"][p]), int(e["st"][orc.outcome(e["sigma"], e["pmap"], s, p)]))
            for k, s, p in e["events"] if k == D.EV_EXP]
    votes, last = np.zeros(48, np.int64), np.zeros(48, np.int64)
    for x in range(48):
        A, B = int(e["st"][x // 6]), int(e["pt"][x % 6])
        cnt = np.zeros(D.STONE_POOL)
        for sa, pb, o in exps:
            cnt[o] += (sa == A) + (pb == B)
        best = np.flatnonzero(cnt == cnt.max())
        votes[x] = A if (cnt.max() == 0 or A in best) else int(best[0])
        last[x] = exps[-1][2] if exps else A
    return votes, last


RULE_GROUPS = ["inf: " + r for r in derive.RULES[1:]] + ["inf: ELIM"]
GROUPS = ["shown", "inferred", "open", "reward-only"] + RULE_GROUPS

# per episode: question -> (groups, truth token, nameable)
qinfo = []
for i, e in enumerate(eps):
    facts = [(s, p, orc.outcome(e["sigma"], e["pmap"], s, p)) for k, s, p in e["events"] if k == D.EV_EXP]
    shown = {s * 6 + p for s, p, _ in facts}
    clo = derive.closure(facts)
    ev_toks = {int(e["st"][s]) for s, _, _ in facts} | {int(e["st"][o]) for _, _, o in facts}
    rows = []
    for x in range(48):
        s, p = x // 6, x % 6
        if x in shown:
            gs, top = ["shown"], int(lab_n[i][x].argmax())
        elif lab_n[i][x].max() > 0.999:
            r = clo[(s, p)][1] if (s, p) in clo else "ELIM"
            gs, top = ["inferred", "inf: " + r], int(lab_n[i][x].argmax())
        elif lab_r[i][x].max() > 0.999:
            gs, top = ["reward-only"], int(lab_r[i][x].argmax())
        else:
            gs, top = ["open"], int(lab_n[i][x].argmax())
        tt = int(e["st"][top])
        dist = None
        if gs == ["open"]:                       # credit = oracle probability of the answer (ties not arbitrary)
            dist = {int(e["st"][j]): float(lab_n[i][x][j]) for j in range(8)}
        rows.append((gs, tt, tt in ev_toks or tt == int(e["st"][s]), dist))
    qinfo.append(rows)

t0 = time.time()
# per seed, per episode, per group: [correct, count, answered]
per = {}
cons, ent, conv = [], [], []
for seed in args.seeds:
    Bd = MB.Binder(cfg, seed)
    arr = np.zeros((len(eps), len(GROUPS), 3))
    nc, en, cv = 0, [], []
    for i, e in enumerate(eps):
        evs, changes = Bd.run_episode(e, i)
        nc += Bd.consistent(evs)
        en.append(Bd.entropy_seen())
        cv.append(changes)
        for x in range(48):
            gs, tt, _, dist = qinfo[i][x]
            ans, _sc = Bd.answer(int(e["st"][x // 6]), int(e["pt"][x % 6]))
            ok = dist.get(ans, 0.0) if dist is not None else float(ans == tt)
            for gname in gs:
                j = GROUPS.index(gname)
                arr[i, j] += (ok, 1, int(ans is not None))
    per[seed] = arr
    cons.append(nc / len(eps))
    ent.append(float(np.mean(en)))
    npass = len(cv[0])
    conv.append([float(np.mean([c[r] for c in cv])) for r in range(npass)])

tot = sum(per.values())                                   # summed over seeds
counts = tot[:, :, 1].sum(0) / len(args.seeds)
acc_seed = {s: per[s][:, :, 0].sum(0) / np.maximum(per[s][:, :, 1].sum(0), 1) for s in args.seeds}
mean = tot[:, :, 0].sum(0) / np.maximum(tot[:, :, 1].sum(0), 1)
cover = tot[:, :, 2].sum(0) / np.maximum(tot[:, :, 1].sum(0), 1)
bg = np.random.default_rng(0)
boot = []
for _ in range(1000):
    idx = bg.integers(0, len(eps), len(eps))
    t = tot[idx]
    boot.append(t[:, :, 0].sum(0) / np.maximum(t[:, :, 1].sum(0), 1))
lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)

base_names = ("baseline: votes", "baseline: last outcome", "always 'stays'")
base = {n: np.zeros((len(GROUPS), 2)) for n in base_names}
unname = np.zeros(len(GROUPS))
for i, e in enumerate(eps):
    v, l = symbolic_preds(e)
    for x in range(48):
        gs, tt, nameable, dist = qinfo[i][x]
        pv = {"baseline: votes": v[x], "baseline: last outcome": l[x], "always 'stays'": int(e["st"][x // 6])}
        for gname in gs:
            j = GROUPS.index(gname)
            unname[j] += not nameable
            for n in base_names:
                ok = dist.get(int(pv[n]), 0.0) if dist is not None else float(pv[n] == tt)
                base[n][j] += (ok, 1)

cfg_full = dict(MB.DEFAULT, **cfg)
show = [g for g in GROUPS if counts[GROUPS.index(g)] > 0]
W_ = 14
log = ["Step 3 v1.0 given-cube binder: split %s, name %s, seeds %s" % (args.split, args.name, args.seeds),
       "cfg %s" % cfg_full,
       "groups from the oracle WITHOUT rewards (reward-only: certain only with rewards)",
       "%-24s" % "questions" + "".join("%*s" % (W_, g) for g in show),
       "%-24s" % "count" + "".join("%*d" % (W_, counts[GROUPS.index(g)]) for g in show),
       "%-24s" % "unnameable" + "".join("%*d" % (W_, unname[GROUPS.index(g)]) for g in show),
       "%-24s" % "ceiling (nameable)" + "".join("%*.3f" % (W_, 1 - unname[GROUPS.index(g)] / max(counts[GROUPS.index(g)], 1)) for g in show),
       "open = expected accuracy under the no-reward oracle's distribution; others = exact match"]
for s in args.seeds:
    log.append("%-24s" % ("binder seed %d" % s) + "".join("%*.3f" % (W_, acc_seed[s][GROUPS.index(g)]) for g in show))
log.append("%-24s" % "binder mean" + "".join("%*.3f" % (W_, mean[GROUPS.index(g)]) for g in show))
log.append("%-24s" % "  95% CI (episodes)" + "".join("%*s" % (W_, "%.3f-%.3f" % (lo[GROUPS.index(g)], hi[GROUPS.index(g)])) for g in show))
log.append("%-24s" % "  coverage (answered)" + "".join("%*.3f" % (W_, cover[GROUPS.index(g)]) for g in show))
for n in base_names:
    log.append("%-24s" % n + "".join("%*.3f" % (W_, base[n][GROUPS.index(g), 0] / max(base[n][GROUPS.index(g), 1], 1)) for g in show))
log.insert(1, "CONSISTENT WORLD (hard decode reproduces every shown event; with decim this decides inferred) per seed: %s"
           % ["%.3f" % c for c in cons])
log.append("mean entropy of seen stone columns (bits, max %.1f) per seed: %s" % (np.log2(1 << cfg_full["n_axes"]), ["%.2f" % x for x in ent]))
log.append("mean max message change per pass (seed %d): %s" % (args.seeds[0], ["%.3f" % x for x in conv[0]]))
log.append("time %.1f s" % (time.time() - t0))
print("\n".join(log))
os.makedirs(args.out, exist_ok=True)
stem = os.path.join(args.out, "50_%s_%s" % (args.split, args.name))
open(stem + ".txt", "w").write("\n".join(log) + "\n")
G = lambda a: {g: float(a[GROUPS.index(g)]) for g in GROUPS}
json.dump({"cfg": cfg_full, "split": args.split, "seeds": args.seeds, "mean": G(mean), "ci_lo": G(lo), "ci_hi": G(hi),
           "per_seed": {s: G(acc_seed[s]) for s in args.seeds}, "coverage": G(cover), "counts": G(counts),
           "unnameable": G(unname), "consistent": cons, "entropy": ent, "change_per_pass": conv,
           "baselines": {n: G(base[n][:, 0] / np.maximum(base[n][:, 1], 1)) for n in base_names}},
          open(stem + ".json", "w"), indent=1)
