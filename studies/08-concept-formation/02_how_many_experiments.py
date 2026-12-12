"""How many experiments until the structure is fully known (no reward)?

"Fully known" = every one of the 48 experiments has a determined outcome (only the 8
worlds that differ by axis flips remain). Three ways of choosing experiments:
  random      all 48 experiments in random order (as in 01_oracle_check.py)
  valid-only  only the 24 experiments that move a stone, in random order (like the
              paper's support sets, which list moves only); "nothing happens" never shown.
              Not a strategy an experimenter could follow: choosing only working moves
              uses knowledge of the true world, so it is a reference, not a competitor
  greedy      always the experiment whose outcome is most uncertain (highest entropy
              of the oracle's outcome distribution; since the outcome is fixed by the
              world, this is the expected information gain); ties broken at random
A lower bound on the average: 19.2 bits must be learned (log2 4,838,400 - log2 8) and
one experiment gives at most 3 bits on average (8 possible outcomes), so no strategy
that chooses without seeing the world can average fewer than 19.2 / 3 = 6.4. Single
episodes can need fewer: an unlikely outcome carries more than 3 bits.

Run:  python 02_how_many_experiments.py [--episodes 100]
Output: output/02_how_many_experiments.txt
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


def steps_to_known(W, sigma, pmap, strategy, rng, p0):
    b = orc.Belief(W)
    tried = set()
    exps = [(s, p) for s in range(8) for p in range(6)]
    if strategy == "valid-only":
        exps = [(s, p) for s, p in exps if orc.outcome(sigma, pmap, s, p) != s]
    order = [exps[i] for i in rng.permutation(len(exps))]
    n = 0
    probs = p0
    while True:
        if (probs.max(1) == 1).all():
            return n
        if strategy == "greedy":
            h = orc.entropy_bits(probs)
            h[list(tried)] = -1
            best = np.flatnonzero(h == h.max())
            e = int(rng.choice(best))
            s, p = divmod(e, 6)
        else:
            if n >= len(order):
                return None
            s, p = order[n]
        tried.add(s * 6 + p)
        b.add_experiment(s, p, orc.outcome(sigma, pmap, s, p))
        n += 1
        probs = b.outcome_probs()


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--episodes", type=int, default=100)
    args = pa.parse_args()
    out = ac.Tee(os.path.join(HERE, "output", "02_how_many_experiments.txt"))
    out("script: 02_how_many_experiments.py | numpy:", np.__version__)
    W = orc.Worlds()
    p0 = orc.Belief(W).outcome_probs()       # step 0 is the same for every episode
    bits = np.log2(W.n) - 3
    out("worlds:", W.n, "| bits to learn: %.2f (log2 worlds - log2 8); no strategy can AVERAGE fewer than"
        " %.2f experiments (at most 3 bits each on average); single episodes can need fewer" % (bits, bits / 3))
    out("valid-only is a reference, not a strategy: choosing only working moves uses knowledge of the world")
    out("")
    rng = np.random.default_rng(0)
    worlds = [orc.true_world(rng) for _ in range(args.episodes)]
    for strategy in ("random", "valid-only", "greedy"):
        t0 = time.time()
        res = [steps_to_known(W, sg, pm, strategy, rng, p0) for sg, pm in worlds]
        r = np.array([x for x in res if x is not None])
        vals, cnt = np.unique(r, return_counts=True)
        out("%-10s episodes %d, never fully known %d | experiments needed: mean %.2f, min %d, median %.0f, max %d | %s | %.0f s" % (
            strategy, len(res), sum(x is None for x in res), r.mean(), r.min(), np.median(r), r.max(),
            {int(v): int(c) for v, c in zip(vals, cnt)}, time.time() - t0))
    out.close()


if __name__ == "__main__":
    main()
