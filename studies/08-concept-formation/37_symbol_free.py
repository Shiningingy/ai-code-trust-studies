"""Symbol-free check of the concept z for any ConceptNet checkpoint (with or without translator).

Same test as the last part of 36_explain_eval.py, so the concept-only runs (cn-notr) can be compared:
one world shown twice with redrawn symbols (same events) vs another world with the same symbols.
Centred cosine of the flattened slots after the last event, 200 worlds of 12+ experiments.
Also reports the same with slots averaged (order-free), as a check that slot order does not drive it.

usage: python 37_symbol_free.py --ckpt E:/alchemy-s08/S2a_cnnotr_s0.pt --arch cn-notr
"""
import argparse
import importlib

import numpy as np
import torch

import data as D
from data import STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--arch", default="cn")
ap.add_argument("--n", type=int, default=200)
args = ap.parse_args()
torch.set_num_threads(8)
model = build(args.arch)
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()

srng = np.random.default_rng(1357)          # same worlds as 36_explain_eval.py


def long_episode():
    e = D.make_episode(srng, reward_cond="none")
    while len(e["events"]) < 12:
        e = D.make_episode(srng, reward_cond="none")
    return e


Z = {"a": [], "b": [], "c": []}
for _ in range(args.n):
    e1 = long_episode()
    e2 = dict(e1, st=srng.choice(STONE_POOL, 8, replace=False), pt=srng.choice(16, 6, replace=False))
    e3 = long_episode()
    e3 = dict(e3, st=e1["st"], pt=e1["pt"], rt=e1["rt"])
    for k, e in (("a", e1), ("b", e2), ("c", e3)):
        with torch.no_grad():
            Z[k].append(model(train.probe_tensors([e]))["z"][0, len(e["events"])])
for k in Z:
    Z[k] = torch.stack(Z[k])                     # (n, K, d)


def report(za, zb, zc):
    mu = torch.cat([za, zb, zc]).mean(0)
    cos = lambda x, y: torch.nn.functional.cosine_similarity(x - mu, y - mu, dim=1).mean().item()
    perm = torch.roll(torch.arange(len(za)), 1)
    return cos(za, zb), cos(za, zc), cos(za, zb[perm])


flat = report(*(Z[k].flatten(1) for k in "abc"))
mean = report(*(Z[k].mean(1) for k in "abc"))
print("%s  flat slots: same world/new symbols %.3f  other world/same symbols %.3f  other/other %.3f"
      "  |  slot mean: %.3f %.3f %.3f" % ((args.ckpt.split("\\")[-1].split("/")[-1],) + flat + mean))
