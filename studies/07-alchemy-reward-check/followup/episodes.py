"""Builds withheld-pair episodes for the node-model trial, on the paper's train/val split.

One episode = one complete chemistry x one withheld potion pair x one reward condition.
  support: the 16 visible moves (start stone, potion, end stone)
  queries: the 8 moves of the withheld pair (one per start stone)
Reward conditions (the "reward slot" test):
  0  "shown"        every reward visible                         -> target = answer's reward
  1  "query-hidden" query stone's reward is "_", support shows    -> target = answer's reward
                    rewards (the answer stone appears in the support,
                    so its reward is readable there; checked in 00_check_data.py)
  2  "all-hidden"   every reward is "_"                            -> target = "_"
                    (Study 07, 03_withheld_pair.txt: with every reward hidden all
                    4 reward values occur as the answer for every query)

Encodings: appearance feature value -1/0/+1 -> 0/1/2; reward level 0..3 = -3/-1/+1/+15,
4 = "_" (hidden). Potion colour index 0..5 as in alchemy_common.POTION_COLOURS.

Split: validation ids are read from the paper's released file
(heldout_val.json, sha256 checked); training = every other complete chemistry.
"""
import hashlib
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # the Study 07 folder, for alchemy_common
import alchemy_common as ac  # noqa: E402

VAL_FILE_SHA256 = "76dbcc7381190141f527b348041c327adee9c116a47451975bea4fe51d2c756b"
HIDDEN = 4
CONDITIONS = ("shown", "query-hidden", "all-hidden")


def read_val_ids(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != VAL_FILE_SHA256:
        raise SystemExit("heldout_val.json hash mismatch: " + digest)
    data = json.loads(raw)
    return sorted(int(k) for k in data["episodes"]), data


def paper_withheld_pair(data):
    """Validation id -> the pair the paper withheld for that chemistry."""
    colour = {"RED": 0, "GREEN": 1, "ORANGE": 2, "YELLOW": 3, "PINK": 4, "CYAN": 5}
    out = {}
    for key, ep in data["episodes"].items():
        cols = {colour[q.split("} ")[1].split(" ->")[0].strip()] for q in ep["query"]}
        pair = [i for i, pr in enumerate(ac.POTION_PAIRS) if set(pr) == cols]
        assert len(pair) == 1, key
        out[int(key)] = pair[0]
    return out


def build(chems, ids, paper_pair=None):
    """Returns a dict of numpy arrays, one row per (chemistry, pair, condition)."""
    by_id = {c.cid: c for c in chems}
    rows = []
    for cid in ids:
        c = by_id[cid]
        app = np.array(c.appearance) + 1          # (8, 3) in 0..2
        lev = np.array(c.level)                   # (8,)
        for pair in range(3):
            support = [m for m in c.moves if m[1] // 2 != pair]
            query = sorted([m for m in c.moves if m[1] // 2 == pair])
            assert len(support) == 16 and len(query) == 8
            for cond in range(3):
                rows.append((c, app, lev, pair, cond, support, query))
    n = len(rows)
    A = {
        "cid": np.zeros(n, np.int64), "pair": np.zeros(n, np.int64),
        "cond": np.zeros(n, np.int64), "paper_pair": np.zeros(n, bool),
        "s_src": np.zeros((n, 16), np.int64), "s_pot": np.zeros((n, 16), np.int64),
        "s_dst": np.zeros((n, 16), np.int64),
        "q_src": np.zeros((n, 8), np.int64), "q_pot": np.zeros((n, 8), np.int64),
        "q_dst": np.zeros((n, 8), np.int64),
        "app": np.zeros((n, 8, 3), np.int64),       # appearance of stone i
        "lev": np.zeros((n, 8), np.int64),          # reward level of stone i
        "rew_in_support": np.zeros((n, 8), np.int64),  # reward token each stone shows in support
        "rew_in_query": np.zeros((n, 8), np.int64),    # reward token shown for the query stone
        "rew_target": np.zeros((n, 8), np.int64),      # reward-slot target for each query
        "latent": np.zeros((n, 8, 3), np.int64),
    }
    for r, (c, app, lev, pair, cond, support, query) in enumerate(rows):
        A["cid"][r], A["pair"][r], A["cond"][r] = c.cid, pair, cond
        A["paper_pair"][r] = paper_pair is not None and paper_pair.get(c.cid) == pair
        A["s_src"][r] = [m[0] for m in support]
        A["s_pot"][r] = [m[1] for m in support]
        A["s_dst"][r] = [m[2] for m in support]
        A["q_src"][r] = [m[0] for m in query]
        A["q_pot"][r] = [m[1] for m in query]
        A["q_dst"][r] = [m[2] for m in query]
        A["app"][r], A["lev"][r] = app, lev
        A["latent"][r] = np.array(c.latent)
        A["rew_in_support"][r] = lev if cond < 2 else HIDDEN
        A["rew_in_query"][r] = lev[A["q_src"][r]] if cond == 0 else HIDDEN
        A["rew_target"][r] = lev[A["q_dst"][r]] if cond < 2 else HIDDEN
    return A


def load(dm_src, val_file):
    chems, _ = ac.enumerate_complete_chemistries(dm_src)
    val_ids, data = read_val_ids(val_file)
    all_ids = sorted(c.cid for c in chems)
    vset = set(val_ids)
    assert vset <= set(all_ids)
    train_ids = [i for i in all_ids if i not in vset]
    pp = paper_withheld_pair(data)
    return chems, build(chems, train_ids), build(chems, val_ids, pp), train_ids, val_ids
