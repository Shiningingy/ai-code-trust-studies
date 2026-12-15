"""Where are facts combined: in the encoder, or in the decoder? (Study 08, 2026-12-14)

27_lookup_solver.py showed that lookups alone fall far short of the network, so facts are
combined somewhere. Two candidates: the encoder (each event attends to earlier events, so
"y + q -> x" could absorb "x + p -> y" before any question reads it) or the decoder and its
MLPs (a question reads several events and combines them itself).

Test, with no retraining: in the trained 20-hour network, stop encoder events from attending
to EACH OTHER (each event may attend only to itself and START), in one encoder layer or in
all three, and rerun every probe question. Accuracy by how many shown experiments fix the
answer (labels as in 17_miss_depth.py, exact over all worlds):
  shown / 1 fact / 2 facts / 3+ facts / + rewards / open (top answer possible)
If the encoder does the combining, the 2- and 3+-fact answers should collapse while recall
survives; if the decoder does it, they should mostly survive.

The labels take a while to compute; they are cached in --labels.
"""
import argparse
import importlib
import itertools
import os
import pickle
import time

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--labels", default=r"E:\alchemy-s08\miss_depth_labels.npz")
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
t0 = time.time()
eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
B, T = bt["typ"].shape

# ---------- labels (as in 17_miss_depth.py) ----------
if os.path.exists(args.labels):
    K = np.load(args.labels, allow_pickle=True)["K"]
else:
    W = orc.Worlds()
    COL = [np.ascontiguousarray(W.table[:, e]) for e in range(48)]
    cache = {}

    def canon(facts, s, p):
        sm, pm = {}, {}
        for a, b, c in facts:
            for x in (a, c):
                sm.setdefault(x, len(sm))
            pm.setdefault(b, len(pm))
        sm.setdefault(s, len(sm)); pm.setdefault(p, len(pm))
        return tuple((sm[a], pm[b], sm[c]) for a, b, c in facts), (sm[s], pm[p])

    def fixed_by(facts, s, p):
        key = canon(facts, s, p)
        r = cache.get(key)
        if r is None:
            cf, (cs, cp) = key
            m = None
            for a, b, c in cf:
                hit = COL[a * 6 + b] == c
                m = hit if m is None else (m & hit)
            out = COL[cs * 6 + cp][m]
            r = bool((out == out[0]).all())
            cache[key] = r
        return r

    K = np.full((B, T + 1, 48), "", object)
    for i, ep in enumerate(eps):
        facts = []
        bel = orc.Belief(W)
        for t, lab in enumerate(labels[i]):
            if t > 0:
                kind, s_, p_ = ep["events"][t - 1]
                if kind == 0:
                    o_ = orc.outcome(ep["sigma"], ep["pmap"], s_, p_)
                    facts.append((s_, p_, o_))
                    bel.add_experiment(s_, p_, o_)
            shown = {(a, c) for a, c, _ in facts}
            po_exp = bel.outcome_probs() if facts else None
            for e in range(48):
                s, p = divmod(e, 6)
                if (s, p) in shown:
                    k = "shown"
                elif lab["outcome"][e].max() < 1:
                    k = "open"
                elif po_exp is None or po_exp[e].max() < 1:
                    k = "rew"
                elif any(fixed_by([f], s, p) for f in facts):
                    k = "d1"
                elif any(fixed_by([f, g], s, p) for f, g in itertools.combinations(facts, 2)):
                    k = "d2"
                else:
                    k = "d3"
                K[i, t, e] = k
        if i % 50 == 49:
            print("labelled %d episodes, %.0fs" % (i + 1, time.time() - t0), flush=True)
    np.savez_compressed(args.labels, K=K)

real = np.zeros((B, T + 1, 48), bool)
truth = np.zeros((B, T + 1, 48), int)
poss = np.zeros((B, T + 1, 48, 24), bool)
for i, ep in enumerate(eps):
    real[i, :len(labels[i])] = True
    for e in range(48):
        truth[i, :, e] = ep["st"][orc.outcome(ep["sigma"], ep["pmap"], e // 6, e % 6)]
    for t, lab in enumerate(labels[i]):
        poss[i, t][:, ep["st"]] = lab["outcome"] > 0

# ---------- network with encoder mixing switched off in chosen layers ----------
model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
causal = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)            # True = blocked
alone = torch.ones(T + 1, T + 1, dtype=torch.bool)
alone[:, 0] = False                                                            # START
alone[torch.arange(T + 1), torch.arange(T + 1)] = False                        # itself
step = torch.arange(T + 1).repeat_interleave(48)
qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)


@torch.no_grad()
def run(no_mix_layers):
    out = []
    for c in range(0, B, 50):
        sl = slice(c, min(c + 50, B)); b = sl.stop - sl.start
        e = model.embed_event(bt["typ"][sl], bt["a"][sl], bt["b"][sl], bt["c"][sl])
        x = torch.cat([model.start.view(1, 1, -1).expand(b, 1, -1), e], 1)
        for l, layer in enumerate(model.enc.layers):
            x = layer(x, src_mask=alone if l in no_mix_layers else causal)
        q = model.q_mlp(torch.cat([model.stone(bt["qs"][sl]), model.potion(bt["qp"][sl])], -1)).reshape(b, (T + 1) * 48, -1)
        for blk in model.dec:
            q = blk(q, x, qmask)
        out.append(torch.einsum("bnd,sd->bns", model.out(q), model.stone.weight).argmax(-1).reshape(b, T + 1, 48).numpy())
    return np.concatenate(out)


with torch.no_grad():
    ref = model(bt)["logits"].argmax(-1).numpy()
COND = [("unedited", ()), ("no mixing in encoder layer 1", (0,)), ("no mixing in encoder layer 2", (1,)),
        ("no mixing in encoder layer 3", (2,)), ("no mixing in layers 2-3", (1, 2)), ("no mixing in any layer", (0, 1, 2))]
KS = [("shown", "shown"), ("d1", "1 fact"), ("d2", "2 facts"), ("d3", "3+ facts"), ("rew", "+ rewards"), ("open", "open")]
lines = ["Where are facts combined? %s, probe set (%d episodes). 'No mixing': encoder events attend only to themselves and START."
         % (os.path.basename(args.ckpt), B), "",
         "questions: " + ", ".join("%s %d" % (n, (real & (K == k)).sum()) for k, n in KS), "",
         "  %-30s | %s" % ("encoder", " | ".join("%8s" % n for _, n in KS)) + " | same answer as unedited"]
for name, layers in COND:
    tp = run(layers)
    if name == "unedited":
        lines.insert(2, "check: manual run matches the model on %.4f of answers" % (tp[real] == ref[real]).mean())
    r = []
    for k, _ in KS:
        m = real & (K == k)
        if k == "open":
            r.append(np.take_along_axis(poss, tp[..., None], -1)[..., 0][m].mean())
        else:
            r.append((tp[m] == truth[m]).mean())
    lines.append("  %-30s | %s | %.3f" % (name, " | ".join("%8.3f" % v for v in r), (tp[real] == ref[real]).mean()))
    print(lines[-1], flush=True)
lines.append("  (open: top answer is a possible outcome)")
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
