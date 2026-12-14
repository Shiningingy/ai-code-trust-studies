"""Test 2: can the network ask for the information it is missing?

The network chooses its own experiments: at every step it tests the (stone, potion) it is
most unsure about (highest entropy of its own answer), sees the true outcome, and goes on,
until the oracle says the whole chemistry is fixed (8 worlds left = every one of the 48
outcomes determined; the 8 are the cube's axis flips, which change no outcome). No
training: the network was only ever trained to answer, never to choose.

Which question is most worth asking depends on the cube's structure, so a network whose
uncertainty follows the cube should need few experiments. Yardsticks on the same worlds:
  random        a random order of the 48 experiments (step 2: 11.9 on average)
  oracle        the oracle's own most-unsure question (greedy; = the most informative
                experiment, since the outcome is fixed by the world; step 2: 8.2)
  no strategy can average fewer than 6.4 (step 2)

usage: python 16_asking.py --ckpt E:/alchemy-s08/TF_long_s0.pt [--ckpt ...] [--episodes 300] --out file
"""
import argparse
import importlib
import os
import pickle
import time

import numpy as np
import torch

import data as D
import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", action="append", default=[], help="a .pt state dict, or 'untrained'")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl", help="worlds and symbols are taken from here")
ap.add_argument("--episodes", type=int, default=300)
ap.add_argument("--cap", type=int, default=30, help="give up after this many experiments (counted as not done)")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default=None)
args = ap.parse_args()

torch.set_num_threads(4)
eps, _ = pickle.load(open(args.probe, "rb"))
eps = eps[:args.episodes]
t0 = time.time()
W = orc.Worlds()
LOG2_START = np.log2(W.n)


def run(ep, choose):
    """Experiments until the chemistry is fixed; returns (count or None, bits learned after each)."""
    b = orc.Belief(W)
    tried, events, bits = set(), [], []
    while b.n_alive > 8:
        if len(events) >= args.cap:
            return None, bits
        e = choose(ep, b, events, tried)
        s, p = divmod(e, 6)
        tried.add(e)
        events.append((D.EV_EXP, s, p))
        b.add_experiment(s, p, orc.outcome(ep["sigma"], ep["pmap"], s, p))
        bits.append(LOG2_START - np.log2(b.n_alive))
    return len(events), bits


def make_random(rng):
    def choose(ep, b, events, tried):
        return int(rng.choice([e for e in range(48) if e not in tried]))
    return choose


def make_oracle(rng):
    def choose(ep, b, events, tried):
        h = orc.entropy_bits(b.outcome_probs())
        h[list(tried)] = -1
        return int(rng.choice(np.flatnonzero(h == h.max())))
    return choose


def make_net(model, rng):
    @torch.no_grad()
    def choose(ep, b, events, tried):
        e2 = dict(ep, events=list(events))
        bt = train.probe_tensors([e2])
        prob = model(bt)["logits"][0, len(events)].softmax(-1)          # (48, POOL), after the last event
        h = -(prob * prob.clamp_min(1e-12).log2()).sum(-1).numpy()
        h[list(tried)] = -1
        return int(rng.choice(np.flatnonzero(h >= h.max() - 1e-9)))
    return choose


strategies = [("random order", make_random), ("oracle, most unsure", make_oracle)]
for ck in args.ckpt:
    model = build("tf")
    if ck != "untrained":
        model.load_state_dict(torch.load(ck, map_location="cpu"))
    model.eval()
    name = "network, most unsure: " + ("untrained" if ck == "untrained" else os.path.basename(ck))
    strategies.append((name, lambda rng, m=model: make_net(m, rng)))

lines = ["Test 2: asking for missing information (%d worlds from the probe set, no reward symbols; "
         "give up after %d experiments)" % (len(eps), args.cap), "",
         "%-46s %6s %6s %8s %8s | %s" % ("who chooses", "mean", "median", "range", "not done",
                                          "bits learned after 2 / 4 / 6 experiments (19.2 needed)")]
for name, make in strategies:
    rng = np.random.default_rng(args.seed)
    counts, b2, b4, b6 = [], [], [], []
    for ep in eps:
        n, bits = run(ep, make(rng))
        counts.append(n)
        for lst, k in ((b2, 2), (b4, 4), (b6, 6)):
            lst.append(bits[k - 1] if len(bits) >= k else 19.2)
    done = np.array([c for c in counts if c is not None])
    lines.append("%-46s %6.2f %6.1f %4d-%-3d %8d | %.1f / %.1f / %.1f" %
                 (name, done.mean(), np.median(done), done.min(), done.max(), sum(c is None for c in counts),
                  np.mean(b2), np.mean(b4), np.mean(b6)))
    print(lines[-1], flush=True)
lines += ["", "mean / median / range over the episodes that finished; %.0f s in all" % (time.time() - t0)]
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
