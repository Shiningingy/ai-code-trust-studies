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
  3  "partial"      (second run only, load(partial=True)) the rewards of 1..7 random
                    stones are "_" wherever they appear -> target = the answer's reward
                    if the visible rewards determine it over all look-alike
                    chemistries, else "_" (see resample_partial)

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
CONDITIONS = ("shown", "query-hidden", "all-hidden", "partial")
KINDS = ("visible", "inferable", "unknowable")   # partial condition, per query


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


def picture_key(c, pair):
    """What a model sees of (chemistry, withheld pair) when no reward is shown:
    the 16 visible moves written in appearances. Same key = look-alike chemistries."""
    return frozenset((c.appearance[s], p, c.appearance[d]) for s, p, d in c.moves if p // 2 != pair)


def reward_layouts(chems):
    """(cid, pair) -> int array (L, 8): every reward layout (level of each of this
    chemistry's stones, in its own stone order) found among its look-alikes.
    The true layout is always one of them. Also returns group statistics."""
    groups = {}
    for c in chems:
        for pair in range(3):
            groups.setdefault(picture_key(c, pair), []).append((c, pair))
    out = {}
    for members in groups.values():
        for c, pair in members:
            lays = set()
            for c2, _ in members:
                lev_of_app = {c2.appearance[i]: c2.level[i] for i in range(8)}
                lays.add(tuple(lev_of_app[c.appearance[i]] for i in range(8)))
            out[(c.cid, pair)] = np.array(sorted(lays), np.int64)
    sizes = sorted({len(m) for m in groups.values()})
    n_lay = sorted({len(v) for v in out.values()})
    stats = {"groups": len(groups), "group_sizes": sizes, "layouts_per_case": n_lay}
    return out, stats


def resample_partial(A, idx, rng):
    """Hides the rewards of a random set of 1..7 stones in each "partial" row of idx
    (hidden everywhere the stone appears) and sets each query's target: the answer's
    reward if every layout consistent with the visible rewards agrees on it, else "_".
    q_kind: 0 = answer's own reward visible, 1 = hidden but inferable, 2 = unknowable."""
    for r in idx:
        lev = A["lev"][r]
        h = rng.integers(1, 8)
        hidden = np.zeros(8, bool)
        hidden[rng.choice(8, h, replace=False)] = True
        lays = A["layouts"][r][A["layout_ok"][r]]                      # (L, 8)
        consistent = ((lays == lev) | hidden).all(1)                   # (L,)
        cl = lays[consistent]
        assert (cl == lev).all(1).any()                                # true layout survives
        A["rew_in_support"][r] = np.where(hidden, HIDDEN, lev)
        A["rew_in_query"][r] = np.where(hidden[A["q_src"][r]], HIDDEN, lev[A["q_src"][r]])
        ans = A["q_dst"][r]
        determined = (cl[:, ans] == lev[ans]).all(0)                   # (8,)
        A["rew_target"][r] = np.where(determined, lev[ans], HIDDEN)
        A["q_kind"][r] = np.where(~hidden[ans], 0, np.where(determined, 1, 2))
        A["n_hidden"][r] = h


def build(chems, ids, paper_pair=None, layouts=None, mask_rng=None):
    """Returns a dict of numpy arrays, one row per (chemistry, pair, condition).
    With `layouts` given, a fourth condition "partial" is added (masks from mask_rng)."""
    by_id = {c.cid: c for c in chems}
    n_cond = 4 if layouts is not None else 3
    rows = []
    for cid in ids:
        c = by_id[cid]
        app = np.array(c.appearance) + 1          # (8, 3) in 0..2
        lev = np.array(c.level)                   # (8,)
        for pair in range(3):
            support = [m for m in c.moves if m[1] // 2 != pair]
            query = sorted([m for m in c.moves if m[1] // 2 == pair])
            assert len(support) == 16 and len(query) == 8
            for cond in range(n_cond):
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
    A["q_kind"] = np.full((n, 8), -1, np.int64)
    A["n_hidden"] = np.zeros(n, np.int64)
    if layouts is not None:
        lmax = max(len(v) for v in layouts.values())
        A["layouts"] = np.zeros((n, lmax, 8), np.int64)
        A["layout_ok"] = np.zeros((n, lmax), bool)
        for r in range(n):
            L = layouts[(int(A["cid"][r]), int(A["pair"][r]))]
            A["layouts"][r, :len(L)] = L
            A["layout_ok"][r, :len(L)] = True
        resample_partial(A, np.where(A["cond"] == 3)[0], mask_rng)
    return A


def load(dm_src, val_file, partial=False, val_mask_seed=777, train_mask_seed=0):
    """partial=True adds the "partial" condition; validation masks are fixed by
    val_mask_seed (same for every run), training masks are redrawn each epoch."""
    chems, _ = ac.enumerate_complete_chemistries(dm_src)
    val_ids, data = read_val_ids(val_file)
    all_ids = sorted(c.cid for c in chems)
    vset = set(val_ids)
    assert vset <= set(all_ids)
    train_ids = [i for i in all_ids if i not in vset]
    pp = paper_withheld_pair(data)
    if not partial:
        return chems, build(chems, train_ids), build(chems, val_ids, pp), train_ids, val_ids
    lays, _ = reward_layouts(chems)
    tr = build(chems, train_ids, layouts=lays, mask_rng=np.random.default_rng(train_mask_seed))
    va = build(chems, val_ids, pp, layouts=lays, mask_rng=np.random.default_rng(val_mask_seed))
    return chems, tr, va, train_ids, val_ids
