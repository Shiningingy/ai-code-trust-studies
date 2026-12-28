"""Idealised KC memory, no reservoir: during each experiment event, while the outcome token is on, add
KC trace (x) onehot(outcome token) to M. Question (A, B): run the question's PN/KC rounds, answer =
argmax M^T kc_trace. Recall on shown facts, dev episodes. Says whether the KC code itself can hold
an episode's facts, separately from the reservoir path."""
import sys
import time

import numpy as np
import torch

sys.path.insert(0, ".")
import data as D
import model_reservoir as MR
from oracle import outcome

dev = sys.argv[1] if len(sys.argv) > 1 else "cuda:1"
rng2 = np.random.default_rng(99)
EPS = [D.make_episode(rng2) for _ in range(128)]


def ideal(over, use="trace"):
    R = MR.Reservoir(dict(MR.DEFAULT, kc=True, **over), dev, 0)
    c = R.c
    hit = tot = 0
    for e in EPS:
        st = R.init_state((1,))
        M = torch.zeros(c["n_kc"], D.STONE_POOL, device=dev)
        for k, s, p in e["events"]:
            if k == D.EV_EXP:
                o = outcome(e["sigma"], e["pmap"], s, p)
                toks = [(0, e["st"][s]), (1, e["pt"][p]), (2, e["st"][o])]
            else:
                from oracle import level
                toks = [(0, e["st"][s]), (3, e["rt"][level(e["sigma"], s)])]
            rounds = []
            for r, t in toks:
                rounds += [(r, t)] * c["tok_rounds"]
            rounds += [None] * c["rest_rounds"]
            for rt in rounds:
                ch = torch.zeros(1, R.P, device=dev) if rt is None else torch.tensor(R._chan(*rt), device=dev)[None]
                st["pn"], st["kc"], st["kctr"] = R.kc_step(st, ch)
                if rt is not None and rt[0] == 2:
                    pre = st["kctr"][0] if use == "trace" else st["kc"][0]
                    M[:, int(rt[1])] += pre
        shown = sorted({s * 6 + p for k, s, p in e["events"] if k == D.EV_EXP})
        for x in shown:
            q = {kk: v.clone() for kk, v in st.items()}
            q["pn"].zero_(); q["kc"].zero_(); q["kctr"].zero_()          # fresh PN/KC state for the question
            for rt in [(0, e["st"][x // 6])] * c["tok_rounds"] + [(1, e["pt"][x % 6])] * c["tok_rounds"]:
                q["pn"], q["kc"], q["kctr"] = R.kc_step(q, torch.tensor(R._chan(*rt), device=dev)[None])
            pre = q["kctr"][0] if use == "trace" else q["kc"][0]
            pred = int((pre @ M).argmax())
            hit += int(pred == e["st"][outcome(e["sigma"], e["pmap"], x // 6, x % 6)])
            tot += 1
    return hit / tot


for name, over, use in [("claw6 pn.5", {}, "trace"), ("claw6 pn.8", dict(pn_decay=0.8), "trace"),
                        ("claw6 pn.8 spikes", dict(pn_decay=0.8), "spikes"),
                        ("claw1 pn.8", dict(pn_decay=0.8, k_claw=1), "trace"),
                        ("claw3 pn.8", dict(pn_decay=0.8, k_claw=3), "trace"),
                        ("claw6 pn.8 frac.02", dict(pn_decay=0.8, kc_frac=0.02), "trace"),
                        ("claw6 pn.8 n4000 frac.02", dict(pn_decay=0.8, kc_frac=0.02, n_kc=4000), "trace")]:
    t0 = time.time()
    print("%-26s ideal recall on shown %.3f  (%.0fs)" % (name, ideal(over, use), time.time() - t0), flush=True)
