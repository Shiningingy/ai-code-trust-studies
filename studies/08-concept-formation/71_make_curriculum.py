"""Build the teaching curriculum (curriculum.py, CURRICULUM.md): a small training set, levels 1-10 in order, and a
separate test set per level.

Writes to E:/alchemy-s08/curriculum/: train.jsonl (entries in level order, shuffled within a level), test.jsonl
(TEST_PER_LEVEL per level, worlds not in train), samples.txt (one readable entry per level), stats.txt (also copied
to output/curriculum_stats.txt in the repo).
Usage: python 71_make_curriculum.py [train_seed] [test_seed]
"""
import collections
import json
import os
import shutil
import sys
import time

import numpy as np

import curriculum as CU

OUT = "E:/alchemy-s08/curriculum"
TEST_PER_LEVEL = 200
HERE = os.path.dirname(os.path.abspath(__file__))


def table_key(e):
    """Worlds with the same outcome table are the same world (review: compare tables, not (sigma, pmap))."""
    _sg, _pm, T = CU.world_from(e["meta"]["sigma"], e["meta"]["pmap"])
    return T.tobytes()


def build(rng, lab, sizes, avoid=frozenset()):
    rows, tries = [], collections.Counter()
    for level, n in enumerate(sizes, start=1):
        got = []
        while len(got) < n:
            tries[level] += 1
            e = CU.make(rng, level, lab)
            if e is None:
                continue
            key = table_key(e)
            if key in avoid:
                continue
            got.append(e)
        rows += got
    return rows, tries


def stats(rows, tries, title):
    out = [title]
    by = collections.defaultdict(list)
    for r in rows:
        by[r["level"]].append(r)
    for level in sorted(by):
        rs = by[level]
        qs = [q for r in rs for q in r["meta"]["answers"]]
        kinds = collections.Counter(q["kind"] for q in qs)
        rules = collections.Counter(q["rule"] for q in qs if q["kind"] == "derived")
        depth = collections.Counter(q["depth"] for q in qs if q["kind"] == "derived")
        nf = np.array([len(r["input"]["facts"]) for r in rs])
        nmov = np.array([sum(1 for s, _p, o in r["input"]["facts"] if o != s) for r in rs])
        stay_pos = np.array([[a["truth"] == q[0] for q, a in zip(r["input"]["questions"], r["meta"]["answers"])]
                             for r in rs]).mean(0)
        out.append("L%-2d %-38s n %4d  accepted %4.0f%%  facts %2d-%2d (moves %2d-%2d)" % (
            level, CU.NAMES[level], len(rs), 100 * len(rs) / tries[level], nf.min(), nf.max(), nmov.min(), nmov.max()))
        out.append("     kinds %s" % dict(sorted(kinds.items())))
        out.append("     derived rules %s" % dict(rules.most_common()))
        out.append("     derived depth %s" % dict(sorted(depth.items())))
        out.append("     share 'stays' by question position %s" % " ".join("%.2f" % x for x in stay_pos))
    return out


def main():
    train_seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    test_seed = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    lab = CU.Labeller()
    train, ttr = build(np.random.default_rng(train_seed), lab, CU.SIZES)
    seen = frozenset(table_key(e) for e in train)
    test, tte = build(np.random.default_rng(test_seed), lab, [TEST_PER_LEVEL] * 10, avoid=seen)
    rng = np.random.default_rng(train_seed + 1000)
    for name, rows in (("train", train), ("test", test)):
        order = []
        for level in range(1, 11):
            idx = [i for i, r in enumerate(rows) if r["level"] == level]
            order += [idx[i] for i in rng.permutation(len(idx))]
        with open(os.path.join(OUT, name + ".jsonl"), "w", encoding="utf-8") as f:
            for i in order:
                f.write(json.dumps(rows[i]) + "\n")
    with open(os.path.join(OUT, "samples.txt"), "w", encoding="utf-8") as f:
        for level in range(1, 11):
            f.write(CU.render(next(r for r in train if r["level"] == level)) + "\n\n")
    lines = ["Curriculum built %s, train seed %d, test seed %d, %.0f s" % (
        time.strftime("%Y-%m-%d %H:%M"), train_seed, test_seed, time.time() - t0)]
    lines += stats(train, ttr, "== train (%d entries) ==" % len(train))
    lines += stats(test, tte, "== test (%d entries) ==" % len(test))
    txt = "\n".join(lines) + "\n"
    open(os.path.join(OUT, "stats.txt"), "w", encoding="utf-8").write(txt)
    os.makedirs(os.path.join(HERE, "output"), exist_ok=True)
    shutil.copy(os.path.join(OUT, "stats.txt"), os.path.join(HERE, "output", "curriculum_stats.txt"))
    shutil.copy(os.path.join(OUT, "samples.txt"), os.path.join(HERE, "output", "curriculum_samples.txt"))
    print(txt)


if __name__ == "__main__":
    main()
