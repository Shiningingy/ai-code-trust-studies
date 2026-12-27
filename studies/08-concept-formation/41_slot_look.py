"""What is inside the 8 concept slots? (step-2a concept-only network, cn-notr)

1. What each slot reads from the memory: the slot's query against each event's key (keys are unit
   vectors; the delta memory returns roughly sum_t v_t (k_t . q)), after the last event, by round.
   Summarised by event age (last event, 2nd last, ...) and by event kind (the stone moved vs stayed).
2. Which slots the answer head reads, per question group (its cross-attention weights, both layers).
3. Knock-out: replace one slot by its mean over the probe set, then answer accuracy per question group.
4. How alike the slots are (cosine between slots of the same episode).

usage: python 41_slot_look.py --ckpt E:/alchemy-s08/S2a_cnnotr_s0.pt
"""
import argparse
import collections
import importlib
import pickle

import numpy as np
import torch
import torch.nn.functional as F

import derive as DV
import explain_data as XD
import oracle as orc
from data import EV_EXP
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
eps, labels = pickle.load(open(args.probe, "rb"))
m = build("cn-notr")
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()
K, R, H = m.K, m.R, m.H
bt = train.probe_tensors(eps)
out_lines = ["Inside the concept slots: %s" % args.ckpt, ""]
P = lambda s="": out_lines.append(s)

with torch.no_grad():
    out = m(bt)
Z = out["z"]                                                        # (N, T+1, K, d)

# ---- 1. what each slot reads ----
with torch.no_grad():
    B, T = bt["typ"].shape
    e = m.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
    keys = F.normalize(m.wk(e).view(B, T, H, m.dk), dim=-1)          # (B, T, H, dk)
    age_w = np.zeros((R, K, 6))
    kind_w = np.zeros((R, K, 2))
    age_n = np.zeros(6)
    kind_n = np.zeros(2)
    for i, ep in enumerate(eps):
        L = len(ep["events"])
        if L < 6:
            continue
        # recompute slot queries after the last event (z before each round's read)
        Mi = None
        # rebuild M for episode i
        kk = keys[i, :L]
        v = m.wv(e[i, :L]).view(L, H, m.dv)
        beta = torch.sigmoid(m.wb(e[i, :L]))
        Mi = torch.zeros(H, m.dv, m.dk)
        for t in range(L):
            vt = v[t] - torch.einsum("hvk,hk->hv", Mi, kk[t])
            Mi = Mi + beta[t, :, None, None] * torch.einsum("hv,hk->hvk", vt, kk[t])
        z = m.slot0.clone()
        moved = []
        for kd, a, b in ep["events"]:
            moved.append(kd == EV_EXP and orc.outcome(ep["sigma"], ep["pmap"], a, b) != a)
        for r in range(R):
            q = F.normalize(m.s_wq[r](m.s_ln[r](z)).view(K, H, m.dk), dim=-1)
            sim = torch.einsum("khd,thd->kt", q, kk).numpy() / H         # (K, L) mean over heads
            w = np.abs(sim)
            w = w / w.sum(1, keepdims=True)                              # share of |key . query| per slot
            for age in range(6):
                age_w[r, :, age] += w[:, L - 1 - age]
            for t in range(L):
                kind_w[r, :, int(moved[t])] += w[:, t]
            rd = torch.einsum("hvk,qhk->qhv", Mi, q).reshape(K, H * m.dv)
            z = m.s_blk[r]((z + m.s_wo[r](rd))[None])[0]
        age_n += 1
        kind_n += np.bincount(np.array(moved, int), minlength=2)
P("1. What each slot reads (after the last event; episodes with 6+ events). Read share relative to an even")
P("   spread: 1.00 = average, >1 = this slot reads such events more. Approximate: share of |key . query|;")
P("   the delta rule partly overwrites old events, which this ignores.")
L_avg = np.mean([len(ep["events"]) for ep in eps if len(ep["events"]) >= 6])
for r in range(R):
    P("   round %d    last   2nd   3rd   4th   5th   6th  | moved  stayed" % (r + 1))
    for k in range(K):
        a = age_w[r, k] / age_n * L_avg
        kd = kind_w[r, k] / kind_n * L_avg
        P("   slot %d   " % k + " ".join("%5.2f" % x for x in a) + "  | %5.2f  %5.2f" % (kd[1], kd[0]))

# ---- question groups ----
groups = collections.defaultdict(list)
for i, ep in enumerate(eps):
    for t in range(1, len(ep["events"]) + 1):
        facts = XD.facts_after(ep, t)
        shown = {(s, p) for s, p, _ in facts}
        known = DV.closure(facts)
        po = labels[i][t]["outcome"]
        for e_ in range(48):
            s, p = divmod(e_, 6)
            if (s, p) in shown:
                g = "shown"
            elif po[e_].max() < 1:
                g = "open"
            elif (s, p) in known and len(DV.proof(known, (s, p))) <= XD.MAX_LINES:
                g = "reached"
            else:
                g = "elim"
            groups[g].append((i, t, s, p))
rng = np.random.default_rng(5)
for g in groups:
    groups[g] = [groups[g][j] for j in rng.permutation(len(groups[g]))[:3000]]


def answer(zr, items, want_attn=False):
    qs = torch.tensor([int(eps[i]["st"][s]) for i, _, s, _ in items])
    qp = torch.tensor([int(eps[i]["pt"][p]) for i, _, _, p in items])
    x = m.q_mlp(torch.cat([m.stone(qs), m.potion(qp)], -1))[:, None]
    attn = []
    for blk in m.a_blk:
        h = blk.n2(x)
        o, w = blk.ca(h, zr, zr, need_weights=True)                  # w: (N, 1, K), mean over heads
        attn.append(w[:, 0])
        x = x + o
        x = x + blk.ff(blk.n3(x))
    tok = (m.out(x[:, 0]) @ m.stone.weight.t()).argmax(-1)
    return tok, attn


def acc(tok, items):
    ok = 0
    for j, (i, t, s, p) in enumerate(items):
        ep = eps[i]
        a = {int(x): k for k, x in enumerate(ep["st"])}.get(int(tok[j]))
        po = labels[i][t]["outcome"][s * 6 + p]
        ok += (a is not None and po[a] > 0) if po.max() < 1 else a == orc.outcome(ep["sigma"], ep["pmap"], s, p)
    return ok / len(items)


P("")
P("2. Which slots the answer head reads (cross-attention share, mean over heads), per question group")
P("   group      layer   " + " ".join("slot%d" % k for k in range(K)))
base_acc = {}
with torch.no_grad():
    for g in ("shown", "reached", "elim", "open"):
        items = groups[g]
        zr = torch.stack([Z[i, t] for i, t, _, _ in items])
        tok, attn = answer(zr, items, True)
        base_acc[g] = acc(tok, items)
        for li, w in enumerate(attn):
            P("   %-9s  %d       " % (g, li + 1) + " ".join("%5.2f" % x for x in w.mean(0).numpy()))

P("")
P("3. Knock-out: one slot replaced by its mean over the probe set; answer accuracy per group (open: possible)")
P("   %-10s " % "" + " ".join("%8s" % g for g in ("shown", "reached", "elim", "open")))
P("   %-10s " % "none" + " ".join("%8.3f" % base_acc[g] for g in ("shown", "reached", "elim", "open")))
zmean = Z.reshape(-1, K, Z.shape[-1]).mean(0)                         # (K, d)
with torch.no_grad():
    for k in range(K):
        row = []
        for g in ("shown", "reached", "elim", "open"):
            items = groups[g]
            zr = torch.stack([Z[i, t] for i, t, _, _ in items]).clone()
            zr[:, k] = zmean[k]
            row.append(acc(answer(zr, items)[0], items))
        P("   slot %d     " % k + " ".join("%8.3f" % x for x in row))

P("")
P("4. Cosine between slots (after the last event, mean over episodes)")
zl = torch.stack([Z[i, len(ep["events"])] for i, ep in enumerate(eps)])   # (N, K, d)
zl = zl - zl.mean(0, keepdim=True)
cs = torch.einsum("nkd,njd->nkj", F.normalize(zl, dim=-1), F.normalize(zl, dim=-1)).mean(0).numpy()
P("          " + " ".join("slot%d" % k for k in range(K)))
for k in range(K):
    P("   slot %d " % k + " ".join("%5.2f" % x for x in cs[k]))
txt = "\n".join(out_lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
