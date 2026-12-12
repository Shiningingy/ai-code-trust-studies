"""Checks the arbitrary-symbol oracle and measures its cost.

1. Build: number of worlds, memory, time.
2. Against dm_alchemy: each of the 1,536 complete chemistries (stone index and potion
   colour index used as symbols) is revealed in full. All 48 experiments must leave
   exactly 8 worlds (the cube's axis flips change no transition), and adding all 8
   reward symbols must leave exactly 1, whose reward levels equal the chemistry's.
3. Random episodes: the 48 experiments of a random world revealed one at a time in
   random order (and, in a second set, the 8 stones' reward symbols mixed in at random
   times). After each step: worlds left, and the share of experiments, potion partners,
   stone distances and reward levels that are determined. The true world must survive.
   Time per step is recorded.

Run:  python 01_oracle_check.py --dm-alchemy-src PATH [--episodes 100]
Output: output/01_oracle_check.txt
"""
import argparse
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "07-alchemy-reward-check"))
import alchemy_common as ac  # noqa: E402
import oracle as orc  # noqa: E402


def stats(b):
    op = b.outcome_probs()
    pp = b.partner_probs()
    dp = b.distance_probs()
    lp = b.level_probs()
    iu = np.triu_indices(8, 1)
    lev = b.W.level_sigma[b.W.sigma_index(b.idx)]
    same = np.stack([(lev[:, s] == lev[:, t]).mean() for s, t in zip(*iu)])
    return {
        "same_level_determined": float(((same == 0) | (same == 1)).mean()),
        "log2_worlds": float(np.log2(b.n_alive)),
        "exp_determined": float((op.max(1) == 1).mean()),
        "partner_determined": float((pp.max(1) == 1).mean()),
        "distance_determined": float((dp[iu].max(-1) == 1).mean()),
        "level_determined": float((lp.max(1) == 1).mean()),
    }


def run_episodes(W, n, with_reward, rng, out):
    steps = 48 + (8 if with_reward else 0)
    acc = {k: np.zeros(steps + 1) for k in
           ("log2_worlds", "exp_determined", "partner_determined", "distance_determined", "level_determined",
            "same_level_determined")}
    t_filter, t_stats, true_lost = [], [], 0
    final_alive = []
    for _ in range(n):
        sigma, pmap = orc.true_world(rng)
        events = [("e", s, p) for s in range(8) for p in range(6)]
        if with_reward:
            rsym = rng.permutation(4)                 # reward symbol of each level
            events += [("r", s, None) for s in range(8)]
        order = rng.permutation(len(events))
        b = orc.Belief(W)
        st = stats(b)
        for k in acc:
            acc[k][0] += st[k]
        for i, j in enumerate(order, 1):
            kind, s, p = events[j]
            t0 = time.time()
            if kind == "e":
                b.add_experiment(s, p, orc.outcome(sigma, pmap, s, p))
            else:
                b.add_reward(s, int(rsym[orc.level(sigma, s)]))
            t_filter.append(time.time() - t0)
            t0 = time.time()
            st = stats(b)
            t_stats.append(time.time() - t0)
            for k in acc:
                acc[k][i] += st[k]
            # the true world must still be there: its sigma and pi (in canonical axis order)
        sg = W.sigma[W.sigma_index(b.idx)]
        pk = W.pi[W.pi_index(b.idx)]
        # true world up to an axis relabelling: same transitions for every experiment
        tt = np.array([orc.outcome(sigma, pmap, s, p) for s in range(8) for p in range(6)])
        alive_tables = W.table[b.idx]
        true_lost += int(not (alive_tables == tt).all(1).any())
        final_alive.append(b.n_alive)
    for k in acc:
        acc[k] /= n
    out("  episodes %d; true world lost: %d; worlds left after everything: %s" % (
        n, true_lost, sorted(set(final_alive))))
    out("  time per step: filter mean %.4f s (max %.3f), all statistics mean %.4f s (max %.3f)" % (
        np.mean(t_filter), np.max(t_filter), np.mean(t_stats), np.max(t_stats)))
    out("  step | log2 worlds | experiments det. | partners det. | distances det. | same-level det. | level det.")
    show = list(range(0, 13)) + list(range(14, steps + 1, 4))
    if steps not in show:
        show.append(steps)
    for i in show:
        out("  %4d | %11.2f | %16.3f | %13.3f | %14.3f | %15.3f | %10.3f" % (
            i, acc["log2_worlds"][i], acc["exp_determined"][i], acc["partner_determined"][i],
            acc["distance_determined"][i], acc["same_level_determined"][i], acc["level_determined"][i]))


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--dm-alchemy-src", required=True)
    pa.add_argument("--episodes", type=int, default=100)
    args = pa.parse_args()
    out = ac.Tee(os.path.join(HERE, "output", "01_oracle_check.txt"))
    ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)

    t0 = time.time()
    W = orc.Worlds()
    out("worlds: %d (40,320 stone placements x %d potion maps); outcome table %.0f MB; built in %.1f s" % (
        W.n, W.n_pi, W.table.nbytes / 2**20, time.time() - t0))
    out("")

    out("== Against dm_alchemy: 1,536 complete chemistries revealed in full ==")
    chems, _ = ac.enumerate_complete_chemistries(args.dm_alchemy_src)
    t0 = time.time()
    after_exp, after_rew, level_ok = [], [], 0
    for c in chems:
        move = {(s, p): d for s, p, d in c.moves}
        b = orc.Belief(W)
        for s in range(8):
            for p in range(6):
                b.add_experiment(s, p, move.get((s, p), s))
        after_exp.append(b.n_alive)
        for s in range(8):
            b.add_reward(s, int(c.level[s]))
        after_rew.append(b.n_alive)
        levs = {tuple(W.level_sigma[W.sigma_index(i)]) for i in b.idx}
        true = tuple(int(x) for x in c.level)
        level_ok += int(levs == {true, tuple(3 - x for x in true)})
    out("  worlds left after all 48 experiments: %s" % {int(k): int(v) for k, v in zip(*np.unique(after_exp, return_counts=True))})
    out("  worlds left after also all 8 reward symbols: %s" % {int(k): int(v) for k, v in zip(*np.unique(after_rew, return_counts=True))})
    out("  remaining worlds' reward levels = the chemistry's levels and their reversal (3 - level): %d of %d"
        % (level_ok, len(chems)))
    out("  (reward symbols are arbitrary, and reversing the cube end to end keeps every transition and")
    out("   every same-level group, so which end is -3 and which is +15 cannot be derived from structure)")
    out("  (%.1f s)" % (time.time() - t0))
    out("")

    rng = np.random.default_rng(0)
    out("== Random worlds, experiments revealed one at a time, no reward ==")
    run_episodes(W, args.episodes, False, rng, out)
    out("")
    out("== Random worlds, experiments and the 8 reward symbols mixed in random order ==")
    run_episodes(W, args.episodes, True, rng, out)
    out.close()


if __name__ == "__main__":
    main()
