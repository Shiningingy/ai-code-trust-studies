"""Feature steering: do the named features do what their names say? (Study 08, 2026-12-14)

21_feature_meaning.py named sparse-autoencoder features of decoder layer 1 by what is true
when they FIRE. That shows correlation, not use. Here we edit the layer-1 state through the
features and let the rest of the network (decoder layer 2 + read-out) answer.

All edits are deltas: layer-1 state + (change in feature codes) @ decoder rows * sd, so the
part the SAE cannot rebuild is kept.

A. Symbol swap. For a question about stone A (token a), switch off a's stone-token features
   and switch on stone B's (B another stone of the same episode) at B's mean profile. If the
   features carry "this is stone B" and the network uses them, the answers become the
   network's own unedited answers for B. Control: match with a third stone C. Same for
   potion tokens. "Remove only" switches a's features off and adds nothing.
B. "Answer is fixed" features. Direction = mean fixed-group code on rule-fixed questions
   minus on open questions. Add it to open questions (prediction: confidence rises); switch
   the group off on fixed questions (prediction: confidence falls). Control: the same
   values placed on random non-token, non-fixed features.
C. One feature at a time (every non-token feature): add --strength x its mean activation
   (when firing) on late steps of --n-single episodes. What does it do to the answer?
   change rate; among changed answers: share still legal (the new answer is the query stone
   or one cube step from it: the only outcomes any potion can give), share "nothing happens"
   (new answer = query stone), and level up / down vs the old answer. Control: random
   directions in the 128-d state with the same size.
"""
import argparse
import importlib
import os
import pickle

import numpy as np
import torch

import oracle as orc
from data import POTION_POOL, STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--sae", default=r"E:\alchemy-s08\sae_dec1.pt")
ap.add_argument("--groups", default="output/stage_a/inside/21_feature_groups.npz")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--chunk", type=int, default=50)
ap.add_argument("--n-single", type=int, default=60)
ap.add_argument("--min-step", type=int, default=13)
ap.add_argument("--strength", type=float, default=2.0)
ap.add_argument("--n-random", type=int, default=30)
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
EW, EB, D = enc_w[L_], enc_b[L_], dec_w[L_]                                # (nl,d) (nl,) (nl,d)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
B, T = bt["typ"].shape
N = (T + 1) * 48
step = torch.arange(T + 1).repeat_interleave(48)
qmask = torch.arange(T + 1).view(1, -1) > step.view(-1, 1)
cmask = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1)
QS = bt["qs"].reshape(B, N)
QP = bt["qp"].reshape(B, N)

# ---------- question kinds, truth, possible outcomes ----------
real = np.zeros((B, T + 1, 48), bool)
kinds = np.full((B, T + 1, 48), "", object)
truth = np.zeros((B, T + 1, 48), int)
poss = np.zeros((B, T + 1, 48, STONE_POOL), bool)
for i, ep in enumerate(eps):
    real[i, :len(labels[i])] = True
    shown = set()
    for t, lab in enumerate(labels[i]):
        if t > 0:
            kd, s_, p_ = ep["events"][t - 1]
            if kd == 0:
                shown.add((s_, p_))
        po = lab["outcome"]
        poss[i, t][:, ep["st"]] = po > 0
        for e_ in range(48):
            s, p = divmod(e_, 6)
            kinds[i, t, e_] = "shown" if (s, p) in shown else ("inferred" if po[e_].max() == 1 else "open")
    for e_ in range(48):
        truth[i, :, e_] = ep["st"][orc.outcome(ep["sigma"], ep["pmap"], e_ // 6, e_ % 6)]
realN = torch.from_numpy(real.reshape(B, N))
kindN = kinds.reshape(B, N)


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
    pr = torch.einsum("bnd,sd->bns", model.out(q2), model.stone.weight).softmax(-1)
    conf, top = pr.max(-1)
    return top.numpy(), conf.numpy()


def steer(q1, dc):
    return q1 + (dc @ D) * sd


chunks = [slice(c, min(c + args.chunk, B)) for c in range(0, B, args.chunk)]
tokmask = torch.from_numpy(group == "token")
fixmask = torch.from_numpy(group == "fixed")

# ---------- pass 1: statistics + unedited answers ----------
top0 = np.zeros((B, N), int); conf0 = np.zeros((B, N), np.float32)
s_num = torch.zeros(STONE_POOL, nl); s_cnt = torch.zeros(STONE_POOL)
p_num = torch.zeros(POTION_POOL, nl); p_cnt = torch.zeros(POTION_POOL)
act_sum = torch.zeros(nl); fire_cnt = torch.zeros(nl)
fx_sum = torch.zeros(nl); fx_cnt = 0
op_sum = torch.zeros(nl); op_cnt = 0
for sl in chunks:
    h, q1, codes = encode(sl)
    top0[sl], conf0[sl] = finish(h, q1)
    r = realN[sl]
    c = codes[r]                                                          # (M, nl)
    qs, qp = QS[sl][r], QP[sl][r]
    s_num.index_add_(0, qs, c); s_cnt += torch.bincount(qs, minlength=STONE_POOL)
    p_num.index_add_(0, qp, c); p_cnt += torch.bincount(qp, minlength=POTION_POOL)
    act_sum += c.sum(0); fire_cnt += (c > 0).sum(0)
    kd = kindN[sl][r.numpy()]
    fm = torch.from_numpy(kd != "open"); om = torch.from_numpy(kd == "open")
    fx_sum += c[fm].sum(0); fx_cnt += int(fm.sum())
    op_sum += c[om].sum(0); op_cnt += int(om.sum())
    print("pass 1", sl, flush=True)
top0 = top0.reshape(B, T + 1, 48); conf0 = conf0.reshape(B, T + 1, 48)
mean_act = act_sum / fire_cnt.clamp(min=1)
# activation-weighted precision of each feature for each query-stone / query-potion token
s_prec = (s_num / act_sum.clamp(min=1e-9)).T                              # (nl, STONE_POOL)
p_prec = (p_num / act_sum.clamp(min=1e-9)).T
stone_feats = (s_prec >= 0.9) & tokmask[:, None]                          # (nl, STONE_POOL)
potion_feats = (p_prec >= 0.9) & tokmask[:, None]
S_MASK = stone_feats.T.float()                                            # (STONE_POOL, nl)
P_MASK = potion_feats.T.float()
S_PROF = s_num / s_cnt.clamp(min=1)[:, None] * S_MASK                     # mean profile on token k, own features only
P_PROF = p_num / p_cnt.clamp(min=1)[:, None] * P_MASK
dfix = (fx_sum / fx_cnt - op_sum / op_cnt) * fixmask
others = np.flatnonzero((group != "token") & (group != "fixed"))
fx_idx = np.flatnonzero(group == "fixed")
dctl = torch.zeros(nl)
dctl[rng.choice(others, len(fx_idx), replace=False)] = dfix[fx_idx][torch.from_numpy(rng.permutation(len(fx_idx)))]

# ---------- pass 2: swaps and the fixed direction ----------
COND = ["stone swap", "stone remove", "potion swap", "potion remove",
        "open + fixed dir", "open + control dir", "fixed group off", "control group off"]
tops = {k: np.zeros((B, N), int) for k in COND}
confs = {k: np.zeros((B, N), np.float32) for k in COND}
tgt_s = np.zeros((B, 8), int); ctl_s = np.zeros((B, 8), int)
tgt_p = np.zeros((B, 6), int); ctl_p = np.zeros((B, 6), int)
for i in range(B):
    for s in range(8):
        o = rng.permutation([k for k in range(8) if k != s])
        tgt_s[i, s], ctl_s[i, s] = o[0], o[1]
    for p in range(6):
        o = rng.permutation([k for k in range(6) if k != p])
        tgt_p[i, p], ctl_p[i, p] = o[0], o[1]
E_S = np.repeat(np.arange(8), 6); E_P = np.tile(np.arange(6), 8)
st_tok = np.stack([ep["st"] for ep in eps]); pt_tok = np.stack([ep["pt"] for ep in eps])
ctl_group = torch.zeros(nl); ctl_group[rng.choice(others, len(fx_idx), replace=False)] = 1
for sl in chunks:
    h, q1, codes = encode(sl)
    b = sl.stop - sl.start
    ids = np.arange(sl.start, sl.stop)
    qs, qp = QS[sl], QP[sl]
    # stone
    b_tok = torch.from_numpy(np.tile(st_tok[ids[:, None], tgt_s[ids][:, E_S]], (1, T + 1)))   # (b, N)
    R = codes * S_MASK[qs]
    tops["stone swap"][sl], confs["stone swap"][sl] = finish(h, steer(q1, S_PROF[b_tok] - R))
    tops["stone remove"][sl], confs["stone remove"][sl] = finish(h, steer(q1, -R))
    # potion
    b_tok = torch.from_numpy(np.tile(pt_tok[ids[:, None], tgt_p[ids][:, E_P]], (1, T + 1)))
    R = codes * P_MASK[qp]
    tops["potion swap"][sl], confs["potion swap"][sl] = finish(h, steer(q1, P_PROF[b_tok] - R))
    tops["potion remove"][sl], confs["potion remove"][sl] = finish(h, steer(q1, -R))
    # fixed
    tops["open + fixed dir"][sl], confs["open + fixed dir"][sl] = finish(h, steer(q1, dfix.expand_as(codes)))
    tops["open + control dir"][sl], confs["open + control dir"][sl] = finish(h, steer(q1, dctl.expand_as(codes)))
    tops["fixed group off"][sl], confs["fixed group off"][sl] = finish(h, steer(q1, -codes * fixmask))
    tops["control group off"][sl], confs["control group off"][sl] = finish(h, steer(q1, -codes * ctl_group))
    print("pass 2", sl, flush=True)
for k in COND:
    tops[k] = tops[k].reshape(B, T + 1, 48); confs[k] = confs[k].reshape(B, T + 1, 48)

lines = ["Feature steering. %s, decoder layer 1, SAE %s" % (os.path.basename(args.ckpt), os.path.basename(args.sae)), ""]

# ---------- A. report ----------
n_sf = stone_feats.any(1).sum().item(); n_pf = potion_feats.any(1).sum().item()
lines.append("A. Symbol swap")
lines.append("  token features: %d; %d mean a query-stone token (%d of %d tokens covered), %d a query-potion token (%d of %d covered)"
             % (int(tokmask.sum()), n_sf, int(stone_feats.any(0).sum()), STONE_POOL, n_pf, int(potion_feats.any(0).sum()), POTION_POOL))
lines.append("  share of answers equal to the network's unedited answer for: the new symbol B / a control symbol C / the own symbol A")
I, Tt, E = np.meshgrid(np.arange(B), np.arange(T + 1), np.arange(48), indexing="ij")
tgtE_s = tgt_s[I, E_S[E]] * 6 + E_P[E]; ctlE_s = ctl_s[I, E_S[E]] * 6 + E_P[E]
tgtE_p = E_S[E] * 6 + tgt_p[I, E_P[E]]; ctlE_p = E_S[E] * 6 + ctl_p[I, E_P[E]]
for name, tg, cl in [("stone", tgtE_s, ctlE_s), ("potion", tgtE_p, ctlE_p)]:
    ansB, ansC = top0[I, Tt, tg], top0[I, Tt, cl]
    lines.append("  %-8s %-22s | %8s %8s %8s" % (name, "condition / questions", "B", "C", "A"))
    for cond in ("unedited", name + " swap", name + " remove"):
        tp = top0 if cond == "unedited" else tops[cond]
        for kd in ("all", "shown", "inferred", "open"):
            m = real if kd == "all" else real & (kinds == kd)
            lines.append("  %-8s %-22s | %8.3f %8.3f %8.3f" % ("", cond + " / " + kd, (tp[m] == ansB[m]).mean(),
                                                               (tp[m] == ansC[m]).mean(), (tp[m] == top0[m]).mean()))
lines.append("")

# ---------- B. report ----------
lines.append("B. 'Answer is fixed' features (83): confidence = the network's top probability")
lines.append("  %-20s | %-9s | %10s %10s" % ("condition", "questions", "confidence", "acc / top in possible"))
top_in_poss = lambda tp: np.take_along_axis(poss, tp[..., None], -1)[..., 0]
for cond in ["unedited", "open + fixed dir", "open + control dir", "fixed group off", "control group off"]:
    tp = top0 if cond == "unedited" else tops[cond]
    cf = conf0 if cond == "unedited" else confs[cond]
    for kd in ("shown", "inferred", "open"):
        m = real & (kinds == kd)
        sc = (tp[m] == truth[m]).mean() if kd != "open" else top_in_poss(tp)[m].mean()
        lines.append("  %-20s | %-9s | %10.3f %10.3f" % (cond, kd, cf[m].mean(), sc))
lines.append("")

# ---------- C. one feature at a time ----------
ns = min(args.n_single, B)
sl = slice(0, ns)
h, q1, codes = encode(sl)
base_top, _ = finish(h, q1)
base_top = base_top.reshape(ns, T + 1, 48)
m_late = real[:ns].copy(); m_late[:, :args.min_step] = False
corner = np.stack([ep["sigma"] for ep in eps[:ns]])                      # corner of stone s
inv = np.full((ns, STONE_POOL), -1)
for i in range(ns):
    inv[i, eps[i]["st"]] = np.arange(8)
qstone = np.broadcast_to(E_S, (ns, T + 1, 48))
POP = np.array([bin(k).count("1") for k in range(8)])
pc = lambda x: POP[x]
II = np.broadcast_to(np.arange(ns)[:, None, None], (ns, T + 1, 48))


def effect(delta):
    tp, _ = finish(h, q1 + delta)
    tp = tp.reshape(ns, T + 1, 48)
    ch = m_late & (tp != base_top)
    rate = ch.sum() / m_late.sum()
    if ch.sum() == 0:
        return rate, np.nan, np.nan, np.nan, np.nan
    i_, new, old, qs_ = II[ch], inv[II[ch], tp[ch]], inv[II[ch], base_top[ch]], qstone[ch]
    inep = new >= 0
    cq = corner[i_, qs_]
    cn = np.where(inep, corner[i_, np.maximum(new, 0)], -1)
    ham = np.where(inep, pc(np.bitwise_xor(cq, np.maximum(cn, 0))), 9)
    legal = (ham <= 1).mean()
    stays = (new == qs_).mean()
    both = inep & (old >= 0)
    dl = pc(corner[i_, np.maximum(new, 0)]) - pc(corner[i_, np.maximum(old, 0)])
    up = (dl[both] > 0).mean() if both.any() else np.nan
    down = (dl[both] < 0).mean() if both.any() else np.nan
    return rate, legal, stays, up, down


rows = []
cand = np.flatnonzero(group != "token")
for j, f in enumerate(cand):
    delta = (args.strength * mean_act[f] * D[f] * sd).view(1, 1, -1)
    rows.append((int(live[f]), group[f]) + effect(delta))
    if j % 25 == 0:
        print("single", j, len(cand), flush=True)
typ_norm = float(np.median([args.strength * mean_act[f].item() * sd for f in cand]))
for r in range(args.n_random):
    v = torch.randn(D.shape[1]); v = v / v.norm() * typ_norm
    rows.append((-1, "random dir") + effect(v.view(1, 1, -1)))

lines.append("C. One feature at a time: add %.1f x its mean activation; %d episodes, steps %d+ (%d questions)"
             % (args.strength, ns, args.min_step, int(m_late.sum())))
lines.append("  legal = new answer is the query stone or one cube step from it (the only outcomes a potion can give)")
lines.append("  %-12s | %5s | %11s | %10s %10s %10s %10s | %s" % ("group", "n", "change rate", "legal", "stays", "level up",
                                                                  "level down", "features changing >= 5% of answers"))
for G in ["fixed", "role/world", "unexplained", "random dir"]:
    R_ = [r for r in rows if r[1] == G]
    a = np.array([r[2:] for r in R_], float)
    big = a[:, 0] >= 0.05
    med = [np.nanmedian(a[big, c]) if big.any() else np.nan for c in (1, 2, 3, 4)]
    lines.append("  %-12s | %5d | %11.3f | %10.3f %10.3f %10.3f %10.3f | %d" % ((G, len(R_), np.median(a[:, 0])) + tuple(med) + (big.sum(),)))
lines.append("  (change rate: median over features; the other columns: median over features changing >= 5%)")
lines.append("")
lines.append("  unexplained features, largest effect first: feature | change rate | legal | stays | level up | level down")
U = sorted([r for r in rows if r[1] == "unexplained"], key=lambda r: -r[2])
for r in U[:30]:
    lines.append("    %4d | %.3f | %.3f | %.3f | %.3f | %.3f" % (r[0], r[2], r[3], r[4], r[5], r[6]))
lines.append("")
lines.append("  random directions: change rate | legal | stays | level up | level down")
for r in [r for r in rows if r[1] == "random dir"][:10]:
    lines.append("    %.3f | %.3f | %.3f | %.3f | %.3f" % (r[2], r[3], r[4], r[5], r[6]))

np.savez("output/stage_a/inside/23_single_feature_effects.npz",
         feature=np.array([r[0] for r in rows]), group=np.array([r[1] for r in rows]),
         effect=np.array([r[2:] for r in rows], float))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
