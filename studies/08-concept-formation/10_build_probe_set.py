"""Build a larger labelled probe set for the concept probes (same generator and seed as the
300-episode set in 03_train.py, so its first 300 episodes are those same episodes).

usage: python 10_build_probe_set.py --n 1500   ->  E:/alchemy-s08/probe_1500.pkl
"""
import argparse
import os
import pickle
import time

import numpy as np

import data as D
import oracle as orc

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=1500)
ap.add_argument("--seed", type=int, default=777)
ap.add_argument("--cache-dir", default=r"E:\alchemy-s08")
args = ap.parse_args()

t0 = time.time()
W = orc.Worlds()
eps, labels = D.probe_set(W, np.random.default_rng(args.seed), args.n)
path = os.path.join(args.cache_dir, "probe_%d.pkl" % args.n)
pickle.dump((eps, labels), open(path, "wb"))
print("built %d episodes in %.0f s -> %s" % (args.n, time.time() - t0, path), flush=True)
