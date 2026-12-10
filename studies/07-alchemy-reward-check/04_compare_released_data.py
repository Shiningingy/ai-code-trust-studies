"""Step 4. Does my set of complete chemistries equal the one in the later paper's data?

Reads train / validation JSON files released with arXiv 2511.19328 (downloaded
separately; they are only read, none of that repository's code is run), counts their
episodes, and replays every support and query line of every episode on my own
chemistry with the same id. A line "stone potions -> stone" passes when applying
those potions to that stone in my chemistry ends on that stone.

Run:  python 04_compare_released_data.py --data-dir DIR [--dm-alchemy-src PATH]
Output: output/04_released_data.txt
"""
import argparse
import collections
import hashlib
import io
import json
import os
import re
import tarfile

import alchemy_common as ac

HERE = os.path.dirname(os.path.abspath(__file__))

# (label, train file, validation file) inside --data-dir
DATASETS = [
    ("withheld potion pair (held-out, 4 edges)", "heldout_train.json", "heldout_val.json"),
    ("decomposition, 2-hop support", "decomp_train_shop2.json.tar.gz",
     "decomp_val_shop2.json.tar.gz"),
    ("composition, 2-hop query", "comp_train_qhop2.json", "comp_val_qhop2.json"),
]

THEIR_COLOUR = {"RED": 0, "GREEN": 1, "ORANGE": 2, "YELLOW": 3, "PINK": 4, "CYAN": 5}
LINE = re.compile(r"^(\{[^}]*\}) (.+) -> (\{[^}]*\})$")
SUM_REWARD = (-3, -1, 1, 3)  # their JSON writes the latent sum, so the top stone is 3


def their_token(app, level):
    names = [ac.FEATURE_VALUE_NAMES[f][v] for f, v in enumerate(app)]
    return "{color: %s, size: %s, roundness: %s, reward: %d}" % (
        names[0], names[1], names[2], SUM_REWARD[level])


def load_json(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    digest = hashlib.sha256(raw).hexdigest()
    if path.endswith(".tar.gz"):
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
            members = [m for m in tar.getmembers() if m.isfile()]
            assert len(members) == 1, [m.name for m in members]
            raw = tar.extractfile(members[0]).read()
    return json.loads(raw), digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--dm-alchemy-src", default=ac.DEFAULT_SRC)
    args = parser.parse_args()
    out = ac.Tee(os.path.join(HERE, "output", "04_released_data.txt"))
    ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)

    chems, _ = ac.enumerate_complete_chemistries(args.dm_alchemy_src)
    by_id = {c.cid: c for c in chems}
    my_ids = set(by_id)
    out("my complete-graph chemistries:", len(chems))
    out("")
    grand = collections.Counter()

    for label, train_name, val_name in DATASETS:
        out("== %s ==" % label)
        ids = {}
        for split, name in (("train", train_name), ("val", val_name)):
            path = os.path.join(args.data_dir, name)
            if not os.path.exists(path):
                out("  %s: file missing (%s), skipped" % (split, name))
                continue
            data, digest = load_json(path)
            episodes = data["episodes"]
            ids[split] = {int(k) for k in episodes}
            out("  %s file: %s  sha256 %s" % (split, name, digest))
            out("    metadata num_episodes (before the complete-graph filter): %s"
                % data["metadata"].get("num_episodes"))
            out("    episodes in file:", len(episodes))
            lines = ok = unknown_id = 0
            support_sizes = collections.Counter()
            query_sizes = collections.Counter()
            withheld = collections.Counter()
            for key, ep in episodes.items():
                chem = by_id.get(int(key))
                if chem is None:
                    unknown_id += 1
                    continue
                token_to_stone = {their_token(chem.appearance[i], chem.level[i]): i
                                  for i in range(8)}
                move = {(s, p): d for s, p, d in chem.moves}
                support_sizes[len(ep["support"])] += 1
                query_sizes[len(ep["query"])] += 1
                for line in ep["support"] + ep["query"]:
                    lines += 1
                    m = LINE.match(line)
                    cur = token_to_stone.get(m.group(1)) if m else None
                    if cur is not None:
                        for name_p in m.group(2).split():
                            cur = move.get((cur, THEIR_COLOUR.get(name_p)))
                            if cur is None:
                                break
                    if cur is not None and token_to_stone.get(m.group(3)) == cur:
                        ok += 1
                if label.startswith("withheld"):
                    q_cols = {THEIR_COLOUR[LINE.match(q).group(2)] for q in ep["query"]}
                    s_cols = {THEIR_COLOUR[LINE.match(q).group(2)] for q in ep["support"]}
                    pair = [i for i, pr in enumerate(ac.POTION_PAIRS) if set(pr) == q_cols]
                    assert len(pair) == 1 and not (q_cols & s_cols), key
                    withheld[ac.PAIR_NAMES[pair[0]]] += 1
            out("    episode ids not among my complete chemistries:", unknown_id)
            out("    support lines per episode:", dict(support_sizes))
            out("    query lines per episode:", dict(query_sizes))
            out("    lines replayed on my chemistry: %d, reproduced: %d, failed: %d"
                % (lines, ok, lines - ok))
            grand["lines"] += lines
            grand["reproduced"] += ok
            if withheld:
                out("    withheld pair per episode:", dict(sorted(withheld.items())))
        if "train" in ids and "val" in ids:
            union = ids["train"] | ids["val"]
            out("  train + val episodes: %d + %d = %d (overlap %d)" % (
                len(ids["train"]), len(ids["val"]), len(ids["train"]) + len(ids["val"]),
                len(ids["train"] & ids["val"])))
            out("  train + val ids equal my set of complete chemistries:", union == my_ids)
            out("  validation share: %.4f" % (len(ids["val"]) / len(union)))
        out("")
    out("== All files together ==")
    out("lines replayed: %d, reproduced: %d, failed: %d" % (
        grand["lines"], grand["reproduced"], grand["lines"] - grand["reproduced"]))
    out.close()


if __name__ == "__main__":
    main()
