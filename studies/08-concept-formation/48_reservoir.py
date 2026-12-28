"""Step 3 v0: the biological reservoir as the concept area (model_reservoir.py), read by a trained
linear readout (area 3). AUTONOMOUS_LOG entry 11.

1. Build the reservoir (config by name), calibrate its gain (LIF: mean firing near 5%), run the
   development phase if on (slow Hebbian + SET, no labels).
2. Collect evoked states for training episodes: after the episode, each question (stone, potion) is
   injected and the cells' traces are read. Train a linear softmax readout over the 24 stone tokens.
3. Score the probe set (300 episodes, all 48 questions, after the last event): shown / inferred
   (certain, not shown) / open (oracle's most likely answer).

configs: base (classic ESN: everything off), full (everything on), no-<switch> (full minus one):
  no-refractory no-set_dev no-fast_hebb no-sequential no-lif no-inhib

usage: python 48_reservoir.py --cfg full --device cuda:1 --out output/stage_a/step3/48_full_s0.txt
"""
import argparse
import json
import pickle
import time

import numpy as np
import torch
import torch.nn.functional as F

import data as D
import model_reservoir as MR

ap = argparse.ArgumentParser()
ap.add_argument("--cfg", default="full")
ap.add_argument("--grid", type=int, default=8)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--n-train", type=int, default=3000)
ap.add_argument("--nq", type=int, default=8)
ap.add_argument("--head-steps", type=int, default=4000)
ap.add_argument("--n-head", type=int, default=30000, help="episodes for the trained head (concept only, cheap)")
ap.add_argument("--bs", type=int, default=64)
ap.add_argument("--device", default="cuda:1")
ap.add_argument("--probe", default="E:/alchemy-s08/probe_300.pkl")
ap.add_argument("--out", required=True)
ap.add_argument("--set", nargs="*", default=[], help="override cfg keys, e.g. hebb_all=True eta_f=0.1")
args = ap.parse_args()
t0 = time.time()
torch.manual_seed(args.seed)
rng = np.random.default_rng(1000 + args.seed)

SW = ["refractory", "set_dev", "fast_hebb", "sequential", "lif", "inhib"]
if args.cfg == "base":
    cfg = MR.baseline_cfg()
elif args.cfg == "full":
    cfg = dict(MR.DEFAULT)
elif args.cfg.startswith("no-") and args.cfg[3:] in SW:
    cfg = dict(MR.DEFAULT)
    cfg[args.cfg[3:]] = 0 if args.cfg[3:] in ("refractory", "set_dev") else False
else:
    raise ValueError(args.cfg)
cfg["grid"] = args.grid
for kv in args.set:
    k, v = kv.split("=")
    cfg[k] = type(MR.DEFAULT[k])(eval(v))
R = MR.Reservoir(cfg, args.device, args.seed)
log = ["Step 3 v0 reservoir: cfg %s %s, %d cells, seed %d" % (args.cfg, " ".join(args.set), R.N, args.seed),
       "switches: " + ", ".join("%s=%s" % (k, cfg[k]) for k in SW)]


def episodes(n):
    return [D.make_episode(rng) for _ in range(n)]


cal = R.calibrate(episodes(32))
log.append("calibration: %s" % cal)
if cfg["set_dev"]:
    dl = R.develop([episodes(args.bs) for _ in range(cfg["set_dev"])])
    cal2 = R.calibrate(episodes(32))
    log.append("development: %d batches; mean co-activity first %.4f last %.4f; recalibrated %s"
               % (len(dl), dl[0], dl[-1], cal2))


def truth_tok(e, x):
    from oracle import outcome
    return int(e["st"][outcome(e["sigma"], e["pmap"], x // 6, x % 6)])


def collect(eps, Q):
    """Evoked features (n*Q, N) and targets for random questions (linear readout), plus the concept
    (n, N) and all 48 targets (n, 48) for the trained head."""
    X, Y, Cs, Y48, QS, QP = [], [], [], [], [], []
    for a in range(0, len(eps), args.bs):
        ch = eps[a:a + args.bs]
        q = np.stack([rng.choice(48, Q, replace=False) for _ in ch])
        toks = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in row] for e, row in zip(ch, q)])
        out = R.run(ch, toks)
        X.append(out["evoked"].reshape(-1, R.N).cpu())
        Y.append(torch.tensor([[truth_tok(e, x) for x in row] for e, row in zip(ch, q)]).reshape(-1))
        Cs.append(out["concept"].cpu())
        Y48.append(torch.tensor([[truth_tok(e, x) for x in range(48)] for e in ch]))
        QS.append(torch.tensor(np.stack([e["st"][np.repeat(np.arange(8), 6)] for e in ch])))
        QP.append(torch.tensor(np.stack([e["pt"][np.tile(np.arange(6), 8)] for e in ch])))
    return torch.cat(X), torch.cat(Y), torch.cat(Cs), torch.cat(Y48), torch.cat(QS), torch.cat(QP)


class Head(torch.nn.Module):
    """Area 3 as a trained answer head: reads the concept (cell traces) and the question's two tokens."""

    def __init__(self, N, h=256):
        super().__init__()
        self.c = torch.nn.Sequential(torch.nn.Linear(N, h), torch.nn.LayerNorm(h))
        self.s = torch.nn.Embedding(D.STONE_POOL, h)
        self.p = torch.nn.Embedding(D.POTION_POOL, h)
        self.mlp = torch.nn.Sequential(torch.nn.Linear(3 * h, 2 * h), torch.nn.GELU(), torch.nn.Linear(2 * h, h),
                                       torch.nn.GELU(), torch.nn.Linear(h, D.STONE_POOL))

    def forward(self, c, qs, qp):                                              # c (B, N); qs, qp (B, Q)
        cc = self.c(c)[:, None].expand(-1, qs.shape[1], -1)
        q = self.s(qs) + self.p(qp)
        return self.mlp(torch.cat([cc, q, cc * q], -1))


dev = torch.device(args.device)
Xtr, Ytr, Ctr, Y48, QStr, QPtr = collect(episodes(args.n_train), args.nq)
mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-4
cmu, csd = Ctr.mean(0), Ctr.std(0) + 1e-4
Xn, Yd = ((Xtr - mu) / sd).to(dev), Ytr.to(dev)
lin = torch.nn.Linear(R.N, D.STONE_POOL).to(dev)
opt = torch.optim.Adam(lin.parameters(), lr=1e-2, weight_decay=1e-5)
for it in range(600):
    opt.zero_grad()
    loss = F.cross_entropy(lin(Xn), Yd)
    loss.backward()
    opt.step()
log.append("linear readout of the evoked state: %d training questions, loss %.3f" % (len(Ytr), float(loss.detach())))

def concepts_only(eps):
    Cs, Y48, QS, QP = [], [], [], []
    for a in range(0, len(eps), 256):
        ch = eps[a:a + 256]
        Cs.append(R.run(ch)["concept"].cpu())
        Y48.append(torch.tensor([[truth_tok(e, x) for x in range(48)] for e in ch]))
        QS.append(torch.tensor(np.stack([e["st"][np.repeat(np.arange(8), 6)] for e in ch])))
        QP.append(torch.tensor(np.stack([e["pt"][np.tile(np.arange(6), 8)] for e in ch])))
    return torch.cat(Cs), torch.cat(Y48), torch.cat(QS), torch.cat(QP)


if args.n_head > args.n_train:
    C2, Y2, S2, P2 = concepts_only(episodes(args.n_head - args.n_train))
    Ctr, Y48, QStr, QPtr = torch.cat([Ctr, C2]), torch.cat([Y48, Y2]), torch.cat([QStr, S2]), torch.cat([QPtr, P2])
cmu, csd = Ctr.mean(0), Ctr.std(0) + 1e-4
Cn, Y48d, QSd, QPd = ((Ctr - cmu) / csd).to(dev), Y48.to(dev), QStr.to(dev), QPtr.to(dev)
heads, head_loss = {}, {}
nv = 2000                                                                      # held-out episodes for early stopping
tr_i, va_i = torch.arange(nv, len(Cn), device=dev), torch.arange(0, nv, device=dev)
for name, use in (("head", 1.0), ("head, concept zeroed", 0.0)):
    torch.manual_seed(args.seed)
    hd = Head(R.N).to(dev)
    o2 = torch.optim.Adam(hd.parameters(), lr=1e-3, weight_decay=1e-4)
    best = (1e9, None, 0)
    for it in range(args.head_steps):
        idx = tr_i[torch.randint(0, len(tr_i), (256,), device=dev)]
        l2 = F.cross_entropy(hd(Cn[idx] * use, QSd[idx], QPd[idx]).reshape(-1, D.STONE_POOL), Y48d[idx].reshape(-1))
        o2.zero_grad()
        l2.backward()
        o2.step()
        if (it + 1) % 250 == 0:
            with torch.no_grad():
                lv = float(F.cross_entropy(hd(Cn[va_i] * use, QSd[va_i], QPd[va_i]).reshape(-1, D.STONE_POOL),
                                           Y48d[va_i].reshape(-1)))
            if lv < best[0]:
                best = (lv, {k: v.clone() for k, v in hd.state_dict().items()}, it + 1)
    hd.load_state_dict(best[1])
    heads[name] = (hd, use)
    head_loss[name] = best[0]
    log.append("trained head (%s): best held-out loss %.3f at step %d (last training loss %.3f)"
               % (name, best[0], best[2], float(l2.detach())))

# ---- probe ----
peps, plabels = pickle.load(open(args.probe, "rb"))
names = ["linear evoked"] + list(heads)
res = {n: {g: [0, 0] for g in ("shown", "inferred", "open")} for n in names}
stays = {g: [0, 0] for g in ("shown", "inferred", "open")}
rates = []
for a in range(0, len(peps), args.bs):
    ch = peps[a:a + args.bs]
    toks = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
    out = R.run(ch, toks)
    rates.append(out["rate"])
    with torch.no_grad():
        preds = {"linear evoked": lin(((out["evoked"].cpu() - mu) / sd).to(dev)).argmax(-1).cpu().numpy()}
        c = ((out["concept"].cpu() - cmu) / csd).to(dev)
        qs = torch.tensor(toks[:, :, 0], device=dev)
        qp = torch.tensor(toks[:, :, 1], device=dev)
        for n, (hd, use) in heads.items():
            preds[n] = hd(c * use, qs, qp).argmax(-1).cpu().numpy()
    for j, e in enumerate(ch):
        lab = plabels[a + j][-1]["outcome"]
        shown = {s * 6 + p for k, s, p in e["events"] if k == D.EV_EXP}
        for x in range(48):
            top = int(lab[x].argmax())
            g = "shown" if x in shown else ("inferred" if lab[x].max() > 0.999 else "open")
            for n in names:
                res[n][g][0] += int(preds[n][j, x] == e["st"][top])
                res[n][g][1] += 1
            stays[g][0] += int(top == x // 6)
            stays[g][1] += 1
log += ["", "probe (300 episodes, after the last event, all 48 questions; open = agreement with the oracle's most likely answer)",
        "%-22s %8s %8s %8s" % ("readout", "shown", "inferred", "open")]
summary = {}
for n in names:
    summary[n] = {g: res[n][g][0] / max(res[n][g][1], 1) for g in res[n]}
    log.append("%-22s %8.3f %8.3f %8.3f" % (n, summary[n]["shown"], summary[n]["inferred"], summary[n]["open"]))
log.append("%-22s %8.3f %8.3f %8.3f" % ("always 'stays'", *(stays[g][0] / stays[g][1] for g in ("shown", "inferred", "open"))))
log.append("mean firing rate on the probe: %.4f" % float(np.mean(rates)) if cfg["lif"] else "rate cells (tanh)")
log.append("time %.1f min" % ((time.time() - t0) / 60))
open(args.out, "w").write("\n".join(log) + "\n")
gain = head_loss["head, concept zeroed"] - head_loss["head"]
log.insert(-1, "information gain from the concept (held-out loss without - with, nats per question): %.4f" % gain)
open(args.out, "w").write("\n".join(log) + "\n")
json.dump({"cfg": args.cfg, "set": args.set, "seed": args.seed, "summary": summary, "calibration": cal, "head_loss": head_loss, "gain_nats": gain},
          open(args.out[:-4] + ".json", "w"), indent=1)
print("\n".join(log))
