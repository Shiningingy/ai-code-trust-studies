"""Is the cube in how the unexplained features combine within an episode? (Study 08, 2026-12-14)

23_feature_steering.py found that no single unexplained feature makes a cube move by itself.
Three checks of the alternative, that the cube lives in their per-episode combination:

1. Size control for the knock-out of 22_where_is_the_cube.py: remove 113 features drawn at
   random from the 303 live ones (10 draws), and 113 drawn from the non-symbol features.
   If the unexplained group's cost (inferred 0.805 -> 0.598) is about WHICH features,
   random groups of the same size should cost less.
2. Group-restricted axis step (19_causal_edit.py, done through the features). For stone s at
   a late step and its neighbour n along axis a, the step = mean of (code at the +1 side minus
   code at the -1 side) over the OTHER edges of axis a, oriented from s towards n, using only
   one group's features; added to all 6 questions of s. Score: share of the 6 answers equal
   to the network's unedited answers for n. Conditions: no edit, all features, unexplained,
   fixed, unexplained from a wrong cube (shuffled corners). Steps are scaled to the norm of
   the all-features step, so groups are compared at the same size.
3. Shared across episodes? Per episode, the 3 axis steps (mean over the axis's 4 edges, in the
   unexplained features) span a 3-d subspace. Overlap of two episodes' subspaces = mean
   squared cosine of their principal angles (1 = same subspace). True cube vs wrong cube,
   over episode pairs; also for all features and the fixed group.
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
ap.add_argument("--chunk", type=int, default=50)
ap.add_argument("--min-step", type=int, default=13)
ap.add_argument("--draws", type=int, default=10)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
rng = np.random.default_rng(args.seed)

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
nl = len(live)
L_ = torch.from_numpy(live)
EW, EB, D = enc_w[L_], enc_b[L_], dec_w[L_]

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
B, T = bt["typ"].shape
N = (T + 1) * 48
step = torch.arange(T + 1).repeat_interleave(48)
qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
cmask = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)

real = np.zeros((B, T + 1, 48), bool)
kinds = np.full((B, T + 1, 48), "", object)
truth = np.zeros((B, T + 1, 48), int)
for i, ep in enumerate(eps):
    real[i, :len(labels[i])] = True
    shown = set()
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kd, s_, p_ = ep["events"][t - 1]
            if kd == 0:
                shown.add((s_, p_))
        po = lab["outcome"]
        for e_ in range(48):
            s, p = divmod(e_, 6)
            kinds[i, t, e_] = "shown" if (s, p) in shown else ("inferred" if po[e_].max() == 1 else "open")
    for e_ in range(48):
        truth[i, :, e_] = ep["st"][orc.outcome(ep["sigma"], ep["pmap"], e_ // 6, e_ % 6)]


@torch.no_grad()
def encode(sl):
    b = sl.stop - sl.start
    e = model.embed_event(bt["typ"][sl], bt["a"][sl], bt["b"][sl], bt["c"][sl])
    x = torch.cat([model.start.view(1, 1, -1).expand(b, 1, -1), e], 1)
    h = model.enc(x, mask=cmask)
    q = model.q_mlp(torch.cat([model.stone(bt["qs"][sl]), model.potion(bt["qp"][sl])], -1)).reshape(b, N, -1)
    q1 = model.dec[0](q, h, qmask)
    codes = torch.relu(((q1 - mu) / sd - b_sae) @ EW.T + EB)
    return h, q1, codes


@torch.no_grad()
def finish(h, q1x):
    q2 = model.dec[1](q1x, h, qmask)
    return torch.einsum("bnd,sd->bns", model.out(q2), model.stone.weight).argmax(-1).numpy()


def edges(corner):
    st_of = {int(c): s for s, c in enumerate(corner)}
    return [(st_of[c], st_of[c | (1 << a)], a) for c in range(8) for a in range(3) if not (c >> a) & 1]


non_tok = np.flatnonzero(group != "token")
masks = {"unexplained": torch.from_numpy(group == "unexplained").float(),
         "fixed": torch.from_numpy(group == "fixed").float()}
rand_all = [rng.choice(nl, 113, replace=False) for _ in range(args.draws)]
rand_nt = [rng.choice(non_tok, 113, replace=False) for _ in range(args.draws)]

ko = {"all features": [], "without unexplained": []}
ko.update({"without random 113 (any) #%d" % k: [] for k in range(args.draws)})
ko.update({"without random 113 (non-symbol) #%d" % k: [] for k in range(args.draws)})
top0 = np.zeros((B, N), int)
ko_top = {k: np.zeros((B, N), int) for k in ko}
STEER = ["no edit", "all features", "unexplained", "fixed", "unexplained, wrong cube", "all features, wrong cube"]
steer_score = {k: [] for k in STEER}
axis_steps = {G: {"true": [], "wrong": []} for G in ("all", "unexplained", "fixed")}
axis_ep = []
SEL = {"all": torch.ones(nl), "unexplained": masks["unexplained"], "fixed": masks["fixed"]}

for sl in [slice(c, min(c + args.chunk, B)) for c in range(0, B, args.chunk)]:
    h, q1, codes = encode(sl)
    b = sl.stop - sl.start
    top0[sl] = finish(h, q1)

    def recon(keep):
        return ((codes * keep) @ D + b_sae) * sd + mu
    one = torch.ones(nl)
    ko_top["all features"][sl] = finish(h, recon(one))
    ko_top["without unexplained"][sl] = finish(h, recon(one - masks["unexplained"]))
    for k in range(args.draws):
        m = one.clone(); m[rand_all[k]] = 0
        ko_top["without random 113 (any) #%d" % k][sl] = finish(h, recon(m))
        m = one.clone(); m[rand_nt[k]] = 0
        ko_top["without random 113 (non-symbol) #%d" % k][sl] = finish(h, recon(m))

    # ---- 2 and 3: per stone codes at late steps ----
    C = codes.reshape(b, T + 1, 8, 6, nl).mean(3)                          # (b, T+1, 8, nl)
    t0 = top0[sl].reshape(b, T + 1, 8, 6)
    deltas, targets, where = [], [], []
    for ii in range(b):
        i = sl.start + ii
        ep = eps[i]
        wrong = rng.permutation(ep["sigma"])
        while (wrong == ep["sigma"]).all():
            wrong = rng.permutation(ep["sigma"])
        for t in range(args.min_step, len(labels[i])):
            Ct = C[ii, t]
            axis_ep.append(i)
            ed_true, ed_wrong = edges(ep["sigma"]), edges(wrong)
            for lab, ed in (("true", ed_true), ("wrong", ed_wrong)):
                for G in axis_steps:
                    ax_vec = []
                    for a in range(3):
                        v = torch.stack([Ct[hi] - Ct[lo] for lo, hi, aa in ed if aa == a]).mean(0) * SEL[G]
                        ax_vec.append(v.numpy())
                    axis_steps[G][lab].append(np.stack(ax_vec))
            # steering: one random edge per (episode, step), random direction along it
            lo, hi, a = ed_true[rng.integers(12)]
            s, n = (lo, hi) if rng.random() < 0.5 else (hi, lo)
            sign = 1.0 if s == lo else -1.0
            others = [(l2, h2) for l2, h2, a2 in ed_true if a2 == a and (l2, h2) != (lo, hi)]
            step_true = sign * torch.stack([Ct[h2] - Ct[l2] for l2, h2 in others]).mean(0)
            # wrong cube: same stone, the step of an axis of the wrong cube containing s
            wa = [(l2, h2, a2) for l2, h2, a2 in ed_wrong if s in (l2, h2)][rng.integers(3)]
            wsign = 1.0 if s == wa[0] else -1.0
            w_others = [(l2, h2) for l2, h2, a2 in ed_wrong if a2 == wa[2] and (l2, h2) != (wa[0], wa[1])]
            step_wrong = wsign * torch.stack([Ct[h2] - Ct[l2] for l2, h2 in w_others]).mean(0)
            ref = (step_true @ D).norm() + 1e-9
            d = {"no edit": torch.zeros(nl), "all features": step_true}
            for G in ("unexplained", "fixed"):
                v = step_true * masks[G]
                d[G] = v * ref / ((v @ D).norm() + 1e-9)
            v = step_wrong * masks["unexplained"]
            d["unexplained, wrong cube"] = v * ref / ((v @ D).norm() + 1e-9)
            d["all features, wrong cube"] = step_wrong * ref / ((step_wrong @ D).norm() + 1e-9)
            deltas.append(torch.stack([d[k] for k in STEER]))
            targets.append(t0[ii, t, n])
            where.append((ii, t, s))
    # apply all steering edits: one forward per condition, editing only the chosen stone's 6 questions
    for ci, k in enumerate(STEER):
        q1e = q1.clone().reshape(b, T + 1, 8, 6, -1)
        for (ii, t, s), dl in zip(where, deltas):
            q1e[ii, t, s] += (dl[ci] @ D) * sd
        te = finish(h, q1e.reshape(b, N, -1)).reshape(b, T + 1, 8, 6)
        steer_score[k] += [(te[ii, t, s] == tg).mean() for (ii, t, s), tg in zip(where, targets)]
    print("chunk", sl, flush=True)

lines = ["Combination checks. %s, decoder layer 1, SAE %s" % (os.path.basename(args.ckpt), os.path.basename(args.sae)), ""]
top0 = top0.reshape(B, T + 1, 48)
lines.append("1. Size control for the knock-out (accuracy; reference = all features)")
lines.append("  %-32s | %7s %9s | %s" % ("layer-1 state", "shown", "inferred", "same top answer as unedited"))


def ko_row(tp):
    tp = tp.reshape(B, T + 1, 48)
    r = [(tp[real & (kinds == kd)] == truth[real & (kinds == kd)]).mean() for kd in ("shown", "inferred")]
    return r + [(tp[real] == top0[real]).mean()]


for k in ("all features", "without unexplained"):
    r = ko_row(ko_top[k])
    lines.append("  %-32s | %7.3f %9.3f | %.3f" % (k, *r))
for lab in ("any", "non-symbol"):
    R = np.array([ko_row(ko_top["without random 113 (%s) #%d" % (lab, k)]) for k in range(args.draws)])
    lines.append("  %-32s | %7.3f %9.3f | %.3f   (mean of %d; inferred min %.3f, max %.3f)"
                 % ("without random 113 (%s)" % lab, *R.mean(0), args.draws, R[:, 1].min(), R[:, 1].max()))
lines.append("")

lines.append("2. Axis step through one group (steps %d+, one random edge per episode step; %d edits)"
             % (args.min_step, len(steer_score["no edit"])))
lines.append("  share of the stone's 6 answers equal to the network's unedited answers for its neighbour")
for k in STEER:
    lines.append("  %-26s %.3f" % (k, np.mean(steer_score[k])))
lines.append("")


def overlap(X, Y):
    qx, _ = np.linalg.qr(X.T); qy, _ = np.linalg.qr(Y.T)
    s = np.linalg.svd(qx.T @ qy, compute_uv=False)
    return (s ** 2).mean()


lines.append("3. Are the axis directions shared across episodes? subspace overlap of two episodes' 3 axis steps")
lines.append("  (1 = same 3-d subspace; random 3-d subspaces in k dims overlap about 3/k)")
axis_ep = np.array(axis_ep)
pairs = rng.integers(0, len(axis_ep), (6000, 2))
pairs = pairs[axis_ep[pairs[:, 0]] != axis_ep[pairs[:, 1]]][:3000]          # pairs from different episodes only
for G in axis_steps:
    k_dims = int(SEL[G].sum())
    r = {}
    for lab in ("true", "wrong"):
        X = axis_steps[G][lab]
        r[lab] = np.mean([overlap(X[a], X[b_]) for a, b_ in pairs if a != b_ and np.linalg.norm(X[a]) > 0 and np.linalg.norm(X[b_]) > 0])
    lines.append("  %-12s (%3d features) true %.3f   wrong %.3f   random 3/k %.3f" % (G, k_dims, r["true"], r["wrong"], 3 / k_dims))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
