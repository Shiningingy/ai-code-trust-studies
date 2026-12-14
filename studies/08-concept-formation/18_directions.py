"""How many directions? Looking for the cube inside the network (Study 08, 2026-12-14).

If the network holds the episode's stones as corners of a cube, the vector step between
two stones one potion apart (an edge) points the same way for all 4 edges of one axis:
12 edges collapse onto 3 directions. Stone tokens are redrawn every episode, so a stone's
vector also carries its random token, which adds noise in every direction; edge steps on
a WRONG cube (the same stones put on shuffled corners) carry the same noise and serve as
the baseline.

Stone vectors, per late step (13+ events), at each stage of the network:
  embed, enc1..enc3   mean of the event states (after that encoder layer) of the events
                      the stone took part in (as the stone or the outcome), as in test 14;
                      only steps where all 8 stones have appeared
  dec1, dec2, out     the decoder's state for the 6 questions "stone s + potion p", averaged
                      over the potions (the network's view of stone s when it answers)
Measures (true cube vs wrong cube):
  same-axis      mean cosine between edge steps of the same axis (signed from the -1 side
                 to the +1 side); a cube code gives a high value, noise about 0
  other-axis     the same between edges of different axes; a clean cube code gives about 0
  top-3 share    share of the 12 edge steps' energy in their 3 strongest directions
                 (1.0 = exactly 3 directions)
  controls       ans_net: each question replaced by the token embedding of the network's own
                 answer; ans_true: by the true answer's token. These show how much edge
                 alignment correct answers alone produce in the answer space ("out")
  shared         are the episode's 3 axis directions the same across episodes? share of
                 all episodes' axis directions inside one common 3-direction space
                 (3 random directions in 128 dimensions: about 3/128 = 0.02 + sampling)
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
ap.add_argument("--ckpt", action="append", required=True, help="a .pt state dict or 'untrained'")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--min-step", type=int, default=13)
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(6)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
STAGES = ["embed", "enc1", "enc2", "enc3", "dec1", "dec2", "out", "ans_net", "ans_true"]


def states(model):
    """Per-stage tensors: encoder stages (B, T+1, d); decoder stages (B, T+1, 48, d)."""
    out = {}
    with torch.no_grad():
        B, T = bt["typ"].shape
        Q = bt["qs"].shape[-1]
        e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
        causal = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)
        out["embed"] = x.numpy()
        h = x
        for k, layer in enumerate(model.enc.layers):
            h = layer(h, src_mask=causal)
            out["enc%d" % (k + 1)] = h.numpy()
        q = model.q_mlp(torch.cat([model.stone(bt["qs"]), model.potion(bt["qp"])], -1)).reshape(B, (T + 1) * Q, -1)
        step = torch.arange(T + 1).repeat_interleave(Q)
        qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
        for k, blk in enumerate(model.dec):
            q = blk(q, h, qmask)
            out["dec%d" % (k + 1)] = q.reshape(B, T + 1, Q, -1).numpy()
        o = model.out(q)
        out["out"] = o.reshape(B, T + 1, Q, -1).numpy()
        W = model.stone.weight                                         # (POOL, d) stone tokens
        tok = torch.einsum("bnd,sd->bns", o, W).argmax(-1)              # the network's answer token
        out["ans_net"] = W[tok].reshape(B, T + 1, Q, -1).numpy()
        out["W"] = W.numpy()
    return out


def qindex():
    """Which (stone, potion) each of the 48 query slots asks, per episode (episode-local ids)."""
    qs, qp = bt["qs"].numpy(), bt["qp"].numpy()          # tokens, (B, T+1, Q)
    return qs, qp


def edges(corner):
    """12 cube edges as (stone at bit 0, stone at bit 1, axis)."""
    st_of = {int(c): s for s, c in enumerate(corner)}
    out = []
    for c in range(8):
        for a in range(3):
            if not (c >> a) & 1:
                out.append((st_of[c], st_of[c | (1 << a)], a))
    return out


def measure(S, corner):
    """S: (8, d) stone vectors. Returns same-axis cos, other-axis cos, top-3 share, 3 axis dirs."""
    ed = edges(corner)
    D = np.stack([S[b] - S[a] for a, b, _ in ed])
    ax = np.array([a for _, _, a in ed])
    n = D / (np.linalg.norm(D, axis=1, keepdims=True) + 1e-9)
    C = n @ n.T
    iu = np.triu_indices(12, 1)
    same = ax[iu[0]] == ax[iu[1]]
    sv = np.linalg.svd(D, compute_uv=False) ** 2
    dirs = np.stack([D[ax == a].mean(0) for a in range(3)])
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True) + 1e-9
    return C[iu][same].mean(), C[iu][~same].mean(), sv[:3].sum() / sv.sum(), dirs


rng = np.random.default_rng(0)
lines = ["How many directions? Edge steps between stones one potion apart (probe set, steps with %d+ events)" % args.min_step, ""]
for ck in args.ckpt:
    model = build("tf")
    if ck != "untrained":
        model.load_state_dict(torch.load(ck, map_location="cpu"))
    else:
        torch.manual_seed(0)
        model = build("tf")
    model.eval()
    st = states(model)
    qs, qp = qindex()
    res = {g: {"true": [], "wrong": []} for g in STAGES}
    dirs_all = {g: {"true": [], "wrong": []} for g in STAGES}
    for i, ep in enumerate(eps):
        tok2s = {int(t): s for s, t in enumerate(ep["st"])}
        tok2p = {int(t): p for p, t in enumerate(ep["pt"])}
        for t in range(args.min_step, len(labels[i])):
            # encoder-stage stone vectors from the events so far
            members = {s: [] for s in range(8)}
            for j in range(t):
                kind, s_, p_ = ep["events"][j]
                members[s_].append(j + 1)
                if kind == 0:
                    members[orc.outcome(ep["sigma"], ep["pmap"], s_, p_)].append(j + 1)
            enc_ok = all(members[s] for s in range(8))
            wrong = rng.permutation(ep["sigma"])
            while (wrong == ep["sigma"]).all():
                wrong = rng.permutation(ep["sigma"])
            for g in STAGES:
                if g.startswith("dec") or g in ("out", "ans_net", "ans_true"):
                    if g == "ans_true":                               # answers alone: the true outcome's token
                        V = np.stack([st["W"][ep["st"][orc.outcome(ep["sigma"], ep["pmap"], k // 6, k % 6)]] for k in range(48)])
                    else:
                        V = st[g][i, t]                               # (48, d)
                    S = np.zeros((8, V.shape[1]))
                    cnt = np.zeros(8)
                    for k in range(V.shape[0]):
                        s = tok2s.get(int(qs[i, t, k]))
                        if s is not None and int(qp[i, t, k]) in tok2p:
                            S[s] += V[k]
                            cnt[s] += 1
                    if (cnt == 0).any():
                        continue
                    S /= cnt[:, None]
                else:
                    if not enc_ok:
                        continue
                    S = np.stack([st[g][i, members[s]].mean(0) for s in range(8)])
                for lab, corner in (("true", ep["sigma"]), ("wrong", wrong)):
                    a, b, c, d = measure(S, corner)
                    res[g][lab].append((a, b, c))
                    dirs_all[g][lab].append(d)
    name = ck if ck == "untrained" else os.path.basename(ck)
    lines.append(name)
    lines.append("  %-6s %6s | %-24s | %-24s | %-24s | %-15s" % ("stage", "n", "same-axis cos true/wrong", "other-axis cos true/wrong",
                                                                "top-3 share true/wrong", "shared true/wrong"))
    for g in STAGES:
        if not res[g]["true"]:
            continue
        T_ = np.array(res[g]["true"]); W_ = np.array(res[g]["wrong"])
        sh = []
        for lab in ("true", "wrong"):
            A = np.concatenate(dirs_all[g][lab])                      # (3n, d) unit axis directions
            sv = np.linalg.svd(A, compute_uv=False) ** 2
            sh.append(sv[:3].sum() / sv.sum())
        lines.append("  %-6s %6d | %11.3f / %-10.3f | %11.3f / %-10.3f | %11.3f / %-10.3f | %6.3f / %-6.3f" %
                     (g, len(T_), T_[:, 0].mean(), W_[:, 0].mean(), T_[:, 1].mean(), W_[:, 1].mean(),
                      T_[:, 2].mean(), W_[:, 2].mean(), sh[0], sh[1]))
    lines.append("")
    print("\n".join(lines[-len(STAGES) - 3:]), flush=True)
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
