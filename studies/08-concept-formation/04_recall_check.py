"""Does the trained stage (a) network use the events at all?

Splits query answers by what the episode has shown so far:
  repeat      the query (stone, potion) was itself one of the experiments already shown:
              answering needs only recall, no inference
  stone_seen  the query stone has appeared in an event, but not with this potion
  stone_new   the query stone has not appeared yet
For each: accuracy, mean probability on the true token, and the "same stone" baseline
(predict that nothing happens), plus the mass the model puts on the episode's 8 stone
tokens vs the 16 other tokens in the pool.

usage: python 04_recall_check.py --ckpt E:/alchemy-s08/N32_s0.pt --nodes 32
"""
import argparse
import os

import numpy as np
import torch

import data
from model_tf import build

HERE = os.path.dirname(os.path.abspath(__file__))

ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--nodes", type=int, default=32)
ap.add_argument("--arch", choices=("spread", "tf"), default="spread")
ap.add_argument("--episodes", type=int, default=2000)
ap.add_argument("--seed", type=int, default=4242)
ap.add_argument("--out", default=None)
args = ap.parse_args()

torch.set_num_threads(8)
model = build(args.arch, args.nodes)
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()

rng = np.random.default_rng(args.seed)
stats = {k: {"n": 0, "acc": 0, "p_true": 0.0, "same_base": 0} for k in ("repeat", "stone_seen", "stone_new")}
mass_ep, mass_n = 0.0, 0
done = 0
while done < args.episodes:
    bt = data.batch(rng, 200, n_query=8)
    tb = {k: torch.as_tensor(v) for k, v in bt.items()}
    with torch.no_grad():
        probs = model(tb)["logits"].softmax(-1).numpy()           # (B, T+1, Q, POOL)
    B, T1, Q, _ = probs.shape
    for i in range(B):
        ep_tokens = set()
        seen_exp, seen_stone = set(), set()
        for t in range(T1):
            if not bt["valid"][i, t]:
                break
            if t > 0:
                j = t - 1
                if bt["typ"][i, j] == data.EV_EXP:
                    seen_exp.add((bt["a"][i, j], bt["b"][i, j]))
                    seen_stone.update([bt["a"][i, j], bt["c"][i, j]])
                elif bt["typ"][i, j] == data.EV_REW:
                    seen_stone.add(bt["a"][i, j])
            for q in range(Q):
                s, p, y = bt["qs"][i, t, q], bt["qp"][i, t, q], bt["qy"][i, t, q]
                kind = "repeat" if (s, p) in seen_exp else ("stone_seen" if s in seen_stone else "stone_new")
                st = stats[kind]
                pr = probs[i, t, q]
                st["n"] += 1
                st["acc"] += int(pr.argmax() == y)
                st["p_true"] += float(pr[y])
                st["same_base"] += int(s == y)
        # the episode's 8 stone tokens: recover from the query stones over all steps
        toks = np.unique(bt["qs"][i, :int(bt["valid"][i].sum())])
        L = int(bt["valid"][i].sum())
        mass_ep += float(probs[i, :L][..., toks].sum(-1).mean()) * len(toks) / max(len(toks), 1)
        mass_n += 1
    done += B

lines = ["recall check: %s, %d episodes, 8 queries per step" % (os.path.basename(args.ckpt), done), ""]
lines.append("%-11s %8s %7s %8s %15s" % ("kind", "n", "acc", "p_true", "same-stone acc"))
for k, st in stats.items():
    n = max(st["n"], 1)
    lines.append("%-11s %8d %7.3f %8.3f %15.3f" % (k, st["n"], st["acc"] / n, st["p_true"] / n, st["same_base"] / n))
lines.append("")
lines.append("mass on stone tokens queried in the episode (a subset of its 8): %.3f" % (mass_ep / mass_n))
txt = "\n".join(lines)
print(txt)
if args.out:
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(txt + "\n")
