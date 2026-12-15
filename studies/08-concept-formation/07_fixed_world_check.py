"""Sanity check: can the network learn ONE fixed chemistry with fixed symbols?

Same model, same training as 03_train.py (true outcomes, random episodes of 0-20
experiments with reward events, 4 random questions after every event), but every episode
uses the same world and the same tokens. The answers then need no events at all: the
weights can store the 48-entry table. Expected: about 100% quickly. If not, something is
wrong in the model or the data.

Scored on fresh episodes of the same world: accuracy on all 48 questions at step 0 (no
event shown) and after every step; also on random worlds (should stay near the guess).

usage: python 07_fixed_world_check.py --minutes 5
"""
import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

import data as D
from model import SpreadNet

HERE = os.path.dirname(os.path.abspath(__file__))

ap = argparse.ArgumentParser()
ap.add_argument("--minutes", type=float, default=5)
ap.add_argument("--world-seed", type=int, default=123)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--nodes", type=int, default=32)
ap.add_argument("--bs", type=int, default=128)
args = ap.parse_args()

torch.set_num_threads(8)
torch.manual_seed(args.seed)
fixed = D.fixed_world(args.world_seed)
model = SpreadNet(args.nodes)
opt = torch.optim.Adam(model.parameters(), lr=1e-3)
rng = np.random.default_rng(args.seed)


@torch.no_grad()
def score(fx, n=200):
    """Accuracy over all 48 questions after every step, on n fresh episodes."""
    r = np.random.default_rng(999)
    eps = [D.make_episode(r, fixed=fx) for _ in range(n)]
    T = max(1, max(len(e["events"]) for e in eps))
    bt = {k: np.zeros((n, T), np.int64) for k in ("a", "b", "c")}
    bt["typ"] = np.full((n, T), D.EV_PAD)
    s, p = np.repeat(np.arange(8), 6), np.tile(np.arange(6), 8)
    bt["qs"], bt["qp"] = np.zeros((n, T + 1, 48), np.int64), np.zeros((n, T + 1, 48), np.int64)
    truth = np.zeros((n, T + 1, 48), np.int64)
    valid = np.zeros((n, T + 1), bool)
    import oracle as orc
    for i, ep in enumerate(eps):
        L = len(ep["events"])
        if L:
            bt["typ"][i, :L], bt["a"][i, :L], bt["b"][i, :L], bt["c"][i, :L] = D.encode(ep)
        bt["qs"][i], bt["qp"][i] = ep["st"][s], ep["pt"][p]
        truth[i] = ep["st"][[orc.outcome(ep["sigma"], ep["pmap"], a, b) for a, b in zip(s, p)]]
        valid[i, :L + 1] = True
    model.eval()
    pred = model({k: torch.from_numpy(v) for k, v in bt.items()})["logits"].argmax(-1).numpy()
    model.train()
    hit = pred == truth
    return {"step0": float(hit[:, 0].mean()), "all_steps": float(hit[valid].mean())}


log = []
t0, it = time.time(), 0
row = {"batch": 0, "minutes": 0.0, "fixed_world": score(fixed), "random_worlds": score(None)}
print(json.dumps(row), flush=True)
log.append(row)
while (time.time() - t0) / 60 < args.minutes:
    bt = {k: torch.from_numpy(v) for k, v in D.batch(rng, args.bs, fixed=fixed).items()}
    logits = model(bt)["logits"]
    mask = bt["valid"].unsqueeze(-1).expand_as(bt["qy"])
    loss = F.cross_entropy(logits[mask], bt["qy"][mask])
    opt.zero_grad()
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    opt.step()
    it += 1
    if it % 100 == 0:
        row = {"batch": it, "minutes": round((time.time() - t0) / 60, 1), "loss": round(loss.item(), 4),
               "fixed_world": score(fixed)}
        print(json.dumps(row), flush=True)
        log.append(row)
row = {"batch": it, "minutes": round((time.time() - t0) / 60, 1), "final": True,
       "fixed_world": score(fixed), "random_worlds": score(None)}
print(json.dumps(row), flush=True)
log.append(row)
out = os.path.join(HERE, "output", "stage_a", "fixed_world_check.jsonl")
with open(out, "w") as f:
    for r_ in log:
        f.write(json.dumps(r_) + "\n")
print("wrote", out)
