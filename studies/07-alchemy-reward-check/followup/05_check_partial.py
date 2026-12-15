"""Checks the "partial" reward condition before training on it.

1. Look-alike groups match Study 07 (03_withheld_pair.txt: 288 pictures of 16
   look-alikes, 8 reward layouts each).
2. Every validation and training label is re-derived a second way: by brute force over
   the look-alike chemistries themselves (not the stored layouts), keeping those whose
   rewards agree with every visible reward, and asking whether they agree on the answer's.
3. How the three query kinds (visible / inferable / unknowable) are spread.

Run:  python 05_check_partial.py --dm-alchemy-src PATH --val-file PATH
Output: output/05_check_partial.txt
"""
import argparse
import collections
import os

import numpy as np

import episodes as ep

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--dm-alchemy-src", required=True)
    pa.add_argument("--val-file", required=True)
    args = pa.parse_args()
    out = ep.ac.Tee(os.path.join(HERE, "output", "05_check_partial.txt"))
    ep.ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)
    chems, tr, va, _, _ = ep.load(args.dm_alchemy_src, args.val_file, partial=True)
    _, stats = ep.reward_layouts(chems)
    out("look-alike groups (chemistry x pair, rewards hidden):", stats)
    out("Study 07 for comparison: 288 pictures of 16 look-alikes, 8 reward layouts each")
    out("")
    by_id = {c.cid: c for c in chems}
    groups = collections.defaultdict(list)
    for c in chems:
        for pair in range(3):
            groups[ep.picture_key(c, pair)].append(c)
    for name, A in (("val", va), ("train (first draw of masks)", tr)):
        rows = np.where(A["cond"] == 3)[0]
        kinds = collections.Counter()
        by_h = collections.defaultdict(collections.Counter)
        disagree = 0
        for r in rows:
            c = by_id[int(A["cid"][r])]
            pair = int(A["pair"][r])
            shown = {c.appearance[i]: int(A["rew_in_support"][r, i]) for i in range(8)
                     if A["rew_in_support"][r, i] != ep.HIDDEN}
            alive = [c2 for c2 in groups[ep.picture_key(c, pair)]
                     if all(c2.level[c2.appearance.index(a)] == v for a, v in shown.items())]
            for q in range(8):
                a_ans = c.appearance[int(A["q_dst"][r, q])]
                vals = {c2.level[c2.appearance.index(a_ans)] for c2 in alive}
                brute = vals.pop() if len(vals) == 1 else ep.HIDDEN
                disagree += int(brute != A["rew_target"][r, q])
                k = ep.KINDS[A["q_kind"][r, q]]
                kinds[k] += 1
                by_h[int(A["n_hidden"][r])][k] += 1
        out("[%s] partial episodes %d, queries %d" % (name, len(rows), 8 * len(rows)))
        out("[%s] labels that disagree with the brute-force check: %d" % (name, disagree))
        out("[%s] query kinds:" % name, dict(kinds))
        out("[%s] by number of stones hidden:" % name)
        for h in sorted(by_h):
            out("    %d hidden: %s" % (h, dict(by_h[h])))
        out("")
    out.close()


if __name__ == "__main__":
    main()
