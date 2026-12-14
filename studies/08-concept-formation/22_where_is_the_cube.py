"""Which features carry the cube? (Study 08, 2026-12-14)

21_feature_meaning.py sorted the sparse-autoencoder features of decoder layer 1 into groups:
  token        symbol identity (which stone / potion token)
  fixed        "the answer is fixed" (and the potion was seen), not tied to any answer token
  role/world   other task concepts (shown & stays, potion unseen, open & potion seen, ...)
  unexplained  no dictionary concept or pair reaches 90% precision
Two tests per group:
1. Edge alignment in feature space. A stone's code = its 6 questions' feature activations,
   averaged; edge step = code at the +1 side minus at the -1 side of a cube edge. Cosine
   between same-axis edge steps using only the group's features; wrong cube as control
   (as in 18_directions.py). Also the group's share of the edge steps' energy.
2. Knock-out. Replace the layer-1 state by its SAE reconstruction without the group's
   features, run decoder layer 2 and the read-out. Accuracy on shown, inferred (fixed, not
   shown; split by the fewest experiments that fix it, from 17_miss_depth.py's labels is not
   reused here: inferred as one group), and open questions (top answer among the outcomes
   still possible), and agreement with the unedited network. Reconstruction with ALL
   features is the reference, since the SAE itself loses some information.
"""
import argparse
import importlib
import os
import pickle

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--sae", default=r"E:\alchemy-s08\sae_dec1.pt")
ap.add_argument("--groups", default="output/stage_a/inside/21_feature_groups.npz")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--min-step", type=int, default=13)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)

model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
ck = torch.load(args.sae, map_location="cpu", weights_only=False)
enc_w, enc_b = ck["sae"]["enc.weight"], ck["sae"]["enc.bias"]
dec_w = ck["sae"]["dec"] / ck["sae"]["dec"].norm(dim=1, keepdim=True)
b_sae = ck["sae"]["b"]
mu, sd = torch.from_numpy(ck["mu"]), float(ck["sd"])
g = np.load(args.groups)
live, group = g["live"], g["group"]
GROUPS = ["token", "fixed", "role/world", "unexplained"]

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
with torch.no_grad():
    B, T = bt["typ"].shape
    e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
    h = model.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
    q = model.q_mlp(torch.cat([model.stone(bt["qs"]), model.potion(bt["qp"])], -1)).reshape(B, (T + 1) * 48, -1)
    step = torch.arange(T + 1).repeat_interleave(48)
    qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
    q1 = model.dec[0](q, h, qmask)                                        # layer-1 states (B, (T+1)*48, d)

    def finish(q1x):
        q2 = model.dec[1](q1x, h, qmask)
        return torch.einsum("bnd,sd->bns", model.out(q2), model.stone.weight).argmax(-1).reshape(B, T + 1, 48).numpy()

    top0 = finish(q1)
    xn = (q1 - mu) / sd
    L_ = torch.from_numpy(live)
    codes = torch.relu((xn - b_sae) @ enc_w[L_].T + enc_b[L_])             # (B, N, live) live features only

    def recon(keep_mask):
        c = codes * keep_mask
        return (c @ dec_w[L_] + b_sae) * sd + mu

    keep_all = torch.ones(len(live))
    tops = {"all features": finish(recon(keep_all))}
    for G in GROUPS:
        k = keep_all.clone()
        k[torch.from_numpy(group == G)] = 0
        tops["without " + G] = finish(recon(k))
    C = codes.reshape(B, T + 1, 8, 6, -1).mean(3).numpy()   # (B, T+1, 8, live)

# kinds of question per (i, t, e)
kinds = np.full((B, T + 1, 48), "", object)
possible = {}
for i, ep in enumerate(eps):
    shown = set()
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kd, s_, p_ = ep["events"][t - 1]
            if kd == 0:
                shown.add((s_, p_))
        for e_ in range(48):
            s, p = divmod(e_, 6)
            po = lab["outcome"][e_]
            kinds[i, t, e_] = "shown" if (s, p) in shown else ("inferred" if po.max() == 1 else "open")
            possible[(i, t, e_)] = set(int(ep["st"][k]) for k in np.flatnonzero(po > 0))
truth = np.zeros((B, T + 1, 48), int)
for i, ep in enumerate(eps):
    for e_ in range(48):
        truth[i, :, e_] = ep["st"][orc.outcome(ep["sigma"], ep["pmap"], e_ // 6, e_ % 6)]

lines = ["Which features carry the cube? %s, decoder layer 1, SAE groups from 21_feature_meaning.py" % os.path.basename(args.ckpt), ""]
lines.append("Groups: " + ", ".join("%s %d" % (G, (group == G).sum()) for G in GROUPS))
lines.append("")


# ---------- 1. edge alignment per group ----------
def edges(corner):
    st_of = {int(c): s for s, c in enumerate(corner)}
    return [(st_of[c], st_of[c | (1 << a)], a) for c in range(8) for a in range(3) if not (c >> a) & 1]


rng = np.random.default_rng(0)
acc = {G: {"true": [], "wrong": [], "en_true": [], "en_wrong": []} for G in GROUPS + ["all"]}
for i, ep in enumerate(eps):
    for t in range(args.min_step, len(labels[i])):
        wrong = rng.permutation(ep["sigma"])
        while (wrong == ep["sigma"]).all():
            wrong = rng.permutation(ep["sigma"])
        for lab, corner in (("true", ep["sigma"]), ("wrong", wrong)):
            ed = edges(corner)
            Dall = np.stack([C[i, t, b] - C[i, t, a] for a, b, _ in ed])
            ax = np.array([a for _, _, a in ed])
            tot = (Dall ** 2).sum()
            for G in GROUPS + ["all"]:
                Dg = Dall if G == "all" else Dall[:, group == G]
                n = Dg / (np.linalg.norm(Dg, axis=1, keepdims=True) + 1e-9)
                Cm = n @ n.T
                iu = np.triu_indices(12, 1)
                same = ax[iu[0]] == ax[iu[1]]
                acc[G][lab].append(Cm[iu][same].mean())
                acc[G]["en_" + lab].append((Dg ** 2).sum() / (tot + 1e-12))
lines.append("1. Edge alignment in feature space (steps with %d+ events)" % args.min_step)
lines.append("  %-12s | %-26s | %-28s" % ("features", "same-axis cos true / wrong", "share of edge energy true / wrong"))
for G in ["all"] + GROUPS:
    a = acc[G]
    lines.append("  %-12s | %12.3f / %-11.3f | %13.3f / %-12.3f" % (G, np.mean(a["true"]), np.mean(a["wrong"]),
                                                                  np.mean(a["en_true"]), np.mean(a["en_wrong"])))
lines.append("")

# ---------- 2. knock-out ----------
real = np.zeros((B, T + 1, 48), bool)
for i, ep in enumerate(eps):
    real[i, :len(labels[i])] = True
lines.append("2. Knock-out: answers after removing one group's features from the layer-1 state (all steps)")
lines.append("  %-22s | %7s %9s %13s | %s" % ("layer-1 state", "shown", "inferred", "open: top in", "same top answer as the unedited network"))
lines.append("  %-22s | %7s %9s %13s |" % ("", "acc", "acc", "possible"))
for name, tp in [("unedited", top0)] + list(tops.items()):
    r = []
    for kd in ("shown", "inferred"):
        m = real & (kinds == kd)
        r.append((tp[m] == truth[m]).mean())
    m = real & (kinds == "open")
    idx = np.argwhere(m)
    r.append(np.mean([tp[i, t, e_] in possible[(i, t, e_)] for i, t, e_ in idx]))
    agree = (tp[real] == top0[real]).mean()
    lines.append("  %-22s | %7.3f %9.3f %13.3f | %.3f" % (name, r[0], r[1], r[2], agree))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
