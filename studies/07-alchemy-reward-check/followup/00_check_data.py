"""Checks the episodes before any model sees them.

1. Split: 1,371 train + 165 val chemistries, no overlap, val ids from the paper's file.
2. Oracle (Study 07 rule, appearances and visible moves only, no reward): the answer is
   the one stone in the other half that accepts the same two visible potion colours as
   the start stone. Must reproduce every target appearance.
3. Condition "query-hidden": the answer stone appears in the support with its reward,
   so the reward target is readable from the input.
4. Condition "all-hidden": no reward token anywhere in the input.

Run:  python 00_check_data.py --dm-alchemy-src PATH --val-file PATH
Output: output/00_check_data.txt
"""
import argparse
import collections
import os

import numpy as np

import episodes as ep

HERE = os.path.dirname(os.path.abspath(__file__))


def oracle_answer(s_src, s_pot, s_dst, app, start, potion):
    """Answer stone index from appearances + visible moves, reward not used."""
    parent = list(range(8))

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    for a, b in zip(s_src, s_dst):
        parent[find(a)] = find(b)
    accepts = collections.defaultdict(set)
    for a, p in zip(s_src, s_pot):
        accepts[int(a)].add(int(p))
    cands = [j for j in range(8) if find(j) != find(start) and accepts[j] == accepts[start]]
    return cands


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--dm-alchemy-src", required=True)
    pa.add_argument("--val-file", required=True)
    args = pa.parse_args()
    out = ep.ac.Tee(os.path.join(HERE, "output", "00_check_data.txt"))
    ep.ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)
    chems, tr, va, train_ids, val_ids = ep.load(args.dm_alchemy_src, args.val_file)
    out("val file sha256 checked:", ep.VAL_FILE_SHA256)
    out("chemistries: train %d, val %d, overlap %d" % (
        len(train_ids), len(val_ids), len(set(train_ids) & set(val_ids))))
    out("episodes (chemistry x 3 pairs x 3 conditions): train %d, val %d" % (
        len(tr["cid"]), len(va["cid"])))
    out("val episodes on the pair the paper withheld: %d (165 chemistries x 3 conditions; "
        "x 8 queries = %d)" % (va["paper_pair"].sum(), va["paper_pair"].sum() * 8))
    out("")
    for name, A in (("train", tr), ("val", va)):
        n_q = unique = right = 0
        readable = total_qh = leaks = 0
        for r in range(len(A["cid"])):
            ss, sp, sd = A["s_src"][r], A["s_pot"][r], A["s_dst"][r]
            in_support = set(ss.tolist()) | set(sd.tolist())
            for q in range(8):
                n_q += 1
                c = oracle_answer(ss, sp, sd, A["app"][r], int(A["q_src"][r, q]),
                                  int(A["q_pot"][r, q]))
                unique += len(c) == 1
                right += len(c) == 1 and c[0] == A["q_dst"][r, q]
                if A["cond"][r] == 1:
                    total_qh += 1
                    readable += int(A["q_dst"][r, q]) in in_support
            if A["cond"][r] == 2:
                leaks += int((A["rew_in_support"][r] != ep.HIDDEN).any()
                             or (A["rew_in_query"][r] != ep.HIDDEN).any()
                             or (A["rew_target"][r] != ep.HIDDEN).any())
        out("[%s] queries %d; oracle gives one stone %d; equals target %d" % (
            name, n_q, unique, right))
        out("[%s] query-hidden: answer stone appears in support %d of %d" % (
            name, readable, total_qh))
        out("[%s] all-hidden episodes with any reward token: %d" % (name, leaks))
        conds = collections.Counter(A["cond"].tolist())
        out("[%s] episodes per condition:" % name,
            {ep.CONDITIONS[k]: v for k, v in sorted(conds.items())})
        tgt = collections.Counter(A["rew_target"].ravel().tolist())
        out("[%s] reward-slot targets (0..3 = -3/-1/+1/+15, 4 = _):" % name, dict(sorted(tgt.items())))
        out("")
    out("chance floors (Study 07, 03_withheld_pair.txt): any of 8 stones 1/8 = 0.125; "
        "any stone in the other half 1/4 = 0.25")
    out.close()


if __name__ == "__main__":
    main()
