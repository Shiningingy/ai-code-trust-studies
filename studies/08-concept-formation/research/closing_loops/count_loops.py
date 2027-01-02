"""How often does a training episode of the round-3A models show a closed loop? (Allen's question, 2027-01-01)

Episodes are drawn with the training generator itself (worlds.make_episode, fam cube3, max_exp 20, as
57_ink_train.make_batch via worlds.batch_teacher). Only the shown experiments count; moves = shown experiments whose
outcome differs from the stone. Three kinds of closing, from weakest to strictest:
  two-cycle   x + p -> y and y + q -> x both shown (a move and its undo: evidence for UNDO)
  face        all 4 edges of one cube face shown as moves, each in either direction (a closed loop as a drawing)
  commute     A + p1 -> B, B + p2 -> C, A + p2 -> D, D + p1 -> C all shown (two routes that meet: direct evidence
              for the square rule)
Training size: 10000 batches x 128 episodes per model (run_canvas_queue.py: --batches 10000; 57_ink_train --bs
default 128).
Usage: python count_loops.py [n_episodes] [seed]
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import worlds as W  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 0
TRAIN_EPISODES = 10000 * 128


def faces_of(T):
    """The 6 faces of the cube as sets of 4 stones: 4-cycles of the undirected move graph."""
    na, ns = T.shape
    nb = {s: set() for s in range(ns)}
    for p in range(na):
        for s in range(ns):
            if T[p, s] != s:
                nb[s].add(int(T[p, s]))
    faces = set()
    for a in range(ns):
        for b in nb[a]:
            for d in nb[a]:
                if b < d:
                    for c in nb[b] & nb[d]:
                        if c != a:
                            faces.add(frozenset((a, b, c, d)))
    assert len(faces) == 6, len(faces)
    return faces


def count(ep):
    T = ep["table"]
    moves = {(s, p): int(T[p, s]) for s, p in ep["events"] if T[p, s] != s}
    edges = {frozenset((s, o)) for (s, _p), o in moves.items()}
    two = sum(1 for (s, p), o in moves.items() for (s2, q), o2 in moves.items() if s2 == o and o2 == s and p < q)
    face = sum(1 for f in faces_of(T) if sum(1 for e in edges if e <= f) == 4)
    com = 0
    for (A, p1), B in moves.items():
        for (A2, p2), D in moves.items():
            if A2 == A and p2 > p1:
                C = moves.get((B, p2))
                if C is not None and C != A and moves.get((D, p1)) == C:
                    com += 1
    return len(ep["events"]), len(moves), two, face, com


def main():
    rng = np.random.default_rng(SEED)
    R = np.array([count(W.make_episode(rng, "cube3", 0.4, 0.0, 20)) for _ in range(N)])
    L, M, two, face, com = R.T
    print("episodes simulated %d (seed %d); shown experiments per episode mean %.2f, moves mean %.2f" % (
        N, SEED, L.mean(), M.mean()))
    for name, x in (("two-cycle", two), ("face", face), ("commute", com)):
        share = (x > 0).mean()
        print("%-10s episodes with >=1: %.4f (about %d of %d training episodes); mean count %.4f" % (
            name, share, round(share * TRAIN_EPISODES), TRAIN_EPISODES, x.mean()))
    print("by number of shown experiments (share of episodes with >=1 face / commute / two-cycle):")
    for lo, hi in ((0, 5), (6, 10), (11, 15), (16, 20)):
        m = (L >= lo) & (L <= hi)
        print("  L %2d-%2d  n %6d  face %.4f  commute %.4f  two-cycle %.4f" % (
            lo, hi, m.sum(), (face[m] > 0).mean(), (com[m] > 0).mean(), (two[m] > 0).mean()))


if __name__ == "__main__":
    main()
