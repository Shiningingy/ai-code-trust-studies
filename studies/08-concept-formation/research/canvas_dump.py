"""Round 3A: dump what a trained canvas arm drew on probe episodes, for plotting (research/canvas_plot.py) and for the
"what did it draw" measures. Runs on CPU by default, so it can run while the GPU trains.

usage: python research/canvas_dump.py <tag> <arm> [n_episodes=16] [device=cpu] [checkpoint path]
writes output/stage_a/ink/<tag>/canvas_dump.npz: canvas (n, C, 32, 32), mark_pos / mark_ink / mark_size / mark_str /
mark_round (n, 48, ...), truth (n, 48) outcome stone index per fact, shown (n, 48), cr (n, 48) closure round,
sigma (n, ...) the episode's stone -> corner map, exam (n, 48) the row's exam facts, right (n, 48) exam answers right.
"""
import os
import sys

import numpy as np
import torch

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import ink_common as IC  # noqa: E402
import pool_common as C  # noqa: E402
from model_ink import ARMS, build_ink  # noqa: E402

tag, arm = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 16
dev = torch.device(sys.argv[4] if len(sys.argv) > 4 else "cpu")
ck = sys.argv[5] if len(sys.argv) > 5 else os.path.join("E:/alchemy-s08/ink", tag + ".pt")

probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
infos = [IC.episode_info(e) for e in probe["eps"]]
rows_all = IC.build_rows(infos, seed=0)
first, rows = set(), []
for r in rows_all:                                  # the first exam row of each episode, episodes in probe order
    if r[0] not in first:
        first.add(r[0])
        rows.append(r)
rows = rows[:n]

model = build_ink(arm)
sd = torch.load(ck, map_location="cpu", weights_only=False)
model.load_state_dict(sd["model"] if "model" in sd else sd)
model.to(dev)
model.keep_canvas = True
res = IC.run_rows(model, probe["eps"], infos, rows, dev, ARMS[arm])
right, sc, cr8, fidx = IC.exam_correct(res, infos, rows)
ex = np.zeros((len(rows), 48), bool)
rt = np.zeros((len(rows), 48), bool)
for j, (i, e, _s) in enumerate(rows):
    ex[j, e] = True
    rt[j, e] = right[j]
out = {k: res[k] for k in ("canvas", "mark_pos", "mark_ink", "mark_size", "mark_str", "mark_round") if k in res}
out.update(truth=np.stack([infos[i]["truth"] for i, _, _ in rows]), shown=np.stack([infos[i]["shown"] for i, _, _ in rows]),
           cr=np.stack([infos[i]["cr"] for i, _, _ in rows]), sigma=np.stack([np.asarray(probe["eps"][i]["sigma"]) for i, _, _ in rows]),
           exam=ex, right=rt, episode=np.array([i for i, _, _ in rows]), tok_written=res["tok"],
           tok_true=np.stack([infos[i]["tok"] for i, _, _ in rows]))
path = os.path.join(HERE, "output", "stage_a", "ink", tag, "canvas_dump.npz")
os.makedirs(os.path.dirname(path), exist_ok=True)
np.savez_compressed(path, **out)
print("wrote", path, {k: v.shape for k, v in out.items()})
