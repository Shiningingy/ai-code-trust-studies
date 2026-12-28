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
  kc: full plus the v0.2 mushroom-body layer, reservoir fast Hebb off (model_reservoir.py); vary it with
      --set, e.g. k_claw=1 apl=False kc_gate=False eta_k=0.0 fast_hebb=True rec_scale=0.0

v0.2 also adds the row "recall (untrained)": no readout is trained; the answer is the stone token whose
outcome-role input cells carry the most evoked trace after the question. It asks whether the reservoir
itself re-activates the remembered outcome. Review fixes (2026-12-28): the trace evoked by a blank
question (no input; same carry-over from the end of the episode) is subtracted, so a last-outcome bias
cancels; cells that are also input cells of the question's own stone or potion are left out; ties break
by a fixed tiny noise, not toward token 0. Two symbolic baselines need no binding: "votes" (the outcome
seen most often with the asked stone token, plus with the asked potion token; none -> stays) and "last
outcome" (the outcome of the last experiment).

v0.3 (2026-12-28 afternoon, AUTONOMOUS_LOG entry 13): cfg kc3 = kc with the directed prediction-error rule
(kc_rule=delta, kc_err=pos, eta_d=1, beta_kc=0.6; chosen on development episodes, output/stage_a/step3/v03_dev);
row "recall: prediction" = the same untrained readout applied to Wk . KC trace after the question (what the
network expects next). Review 2026-12-28: this row is reservoir-independent by construction (a KC-only
memory: PN -> KC -> Wk); compare it with "baseline: votes", never credit it to the reservoir. With
shared_id the evoked "recall (untrained)" row mostly echoes the asked stone (its cells are the 'stays'
answer and get direct input), so it is not valid there; the output says so. A "reverse errors" line; --no-heads skips the
trained heads. String keys in --set are passed as they are (kc_rule=delta).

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
ap.add_argument("--n-train", type=int, default=6000)
ap.add_argument("--nq", type=int, default=8)
ap.add_argument("--head-steps", type=int, default=4000)
ap.add_argument("--n-head", type=int, default=30000, help="episodes for the trained head (concept only, cheap)")
ap.add_argument("--bs", type=int, default=64)
ap.add_argument("--device", default="cuda:1")
ap.add_argument("--probe", default="E:/alchemy-s08/probe_300.pkl")
ap.add_argument("--out", required=True)
ap.add_argument("--no-heads", action="store_true", help="v0.3: skip the trained heads; untrained readouts and baselines only")
ap.add_argument("--set", nargs="*", default=[], help="override cfg keys, e.g. hebb_all=True eta_f=0.1")
args = ap.parse_args()
t0 = time.time()
torch.manual_seed(args.seed)
torch.set_num_threads(4)
rng = np.random.default_rng(1000 + args.seed)

SW = ["refractory", "set_dev", "fast_hebb", "sequential", "lif", "inhib"]
if args.cfg == "base":
    cfg = MR.baseline_cfg()
elif args.cfg == "full":
    cfg = dict(MR.DEFAULT)
elif args.cfg == "kc":
    cfg = dict(MR.DEFAULT, kc=True, fast_hebb=False)      # the KC memory replaces the reservoir's fast Hebb
elif args.cfg == "kc3":                                   # v0.3 (entry 13): directed prediction-error rule
    cfg = dict(MR.DEFAULT, kc=True, fast_hebb=False, kc_rule="delta", kc_err="pos", eta_d=1.0, beta_kc=0.6)
elif args.cfg.startswith("no-") and args.cfg[3:] in SW:
    cfg = dict(MR.DEFAULT)
    cfg[args.cfg[3:]] = 0 if args.cfg[3:] in ("refractory", "set_dev") else False
else:
    raise ValueError(args.cfg)
cfg["grid"] = args.grid
for kv in args.set:
    k, v = kv.split("=")
    cfg[k] = v if isinstance(MR.DEFAULT[k], str) else type(MR.DEFAULT[k])(eval(v))
R = MR.Reservoir(cfg, args.device, args.seed)
log = ["Step 3 v0 reservoir: cfg %s %s, %d cells, seed %d" % (args.cfg, " ".join(args.set), R.N, args.seed),
       "switches: " + ", ".join("%s=%s" % (k, cfg[k]) for k in SW)]
if cfg["kc"]:
    log.append("v0.2 kc layer: " + ", ".join("%s=%s" % (k, cfg[k]) for k in
               ("n_kc", "k_claw", "kc_frac", "kc_theta", "apl", "pn_decay", "eta_k", "decay_k", "wk_max", "gain_kc",
                "kc_gate", "rec_scale", "kc_rule", "eta_d", "kc_err", "beta_kc", "shared_id")))


def episodes(n):
    return [D.make_episode(rng) for _ in range(n)]


cal = R.calibrate(episodes(32))
log.append("calibration: %s" % cal)
if cfg["set_dev"] and cfg["lif"]:
    dl = R.develop([episodes(args.bs) for _ in range(cfg["set_dev"])])
    cal2 = R.calibrate(episodes(32))
    log.append("development: %d batches; mean co-activity first %.4f last %.4f; recalibrated %s"
               % (len(dl), dl[0], dl[-1], cal2))


def truth_tok(e, x):
    from oracle import outcome
    return int(e["st"][outcome(e["sigma"], e["pmap"], x // 6, x % 6)])


def seen_multihot(eps_):
    """Which stone tokens the episode has shown (any role). Control: a head knowing only this already beats
    the question-only head without knowing any fact (review finding 1, 2026-12-27)."""
    from oracle import outcome
    out = torch.zeros(len(eps_), D.STONE_POOL)
    for i, e in enumerate(eps_):
        for k, s, p in e["events"]:
            out[i, int(e["st"][s])] = 1
            if k == D.EV_EXP:
                out[i, int(e["st"][outcome(e["sigma"], e["pmap"], s, p)])] = 1
    return out


def collect(eps, Q):
    """For random questions: evoked states (n, Q, N), targets (n, Q), question tokens (n, Q, 2); plus the
    concept (n, N) and all 48 targets / question tokens for the concept heads."""
    X, Y, T, Cs, Y48, QS, QP = [], [], [], [], [], [], []
    for a in range(0, len(eps), args.bs):
        ch = eps[a:a + args.bs]
        q = np.stack([rng.choice(48, Q, replace=False) for _ in ch])
        toks = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in row] for e, row in zip(ch, q)])
        out = R.run(ch, toks)
        X.append(out["evoked"].cpu())
        Y.append(torch.tensor([[truth_tok(e, x) for x in row] for e, row in zip(ch, q)]))
        T.append(torch.tensor(toks, dtype=torch.long))
        Cs.append(out["concept"].cpu())
        Y48.append(torch.tensor([[truth_tok(e, x) for x in range(48)] for e in ch]))
        QS.append(torch.tensor(np.stack([e["st"][np.repeat(np.arange(8), 6)] for e in ch])))
        QP.append(torch.tensor(np.stack([e["pt"][np.tile(np.arange(6), 8)] for e in ch])))
    cat = torch.cat
    return cat(X), cat(Y), cat(T), cat(Cs), cat(Y48), cat(QS), cat(QP)


def concepts_only(eps):
    Cs, Y48, QS, QP = [], [], [], []
    for a in range(0, len(eps), 256):
        ch = eps[a:a + 256]
        Cs.append(R.run(ch)["concept"].cpu())
        Y48.append(torch.tensor([[truth_tok(e, x) for x in range(48)] for e in ch]))
        QS.append(torch.tensor(np.stack([e["st"][np.repeat(np.arange(8), 6)] for e in ch])))
        QP.append(torch.tensor(np.stack([e["pt"][np.tile(np.arange(6), 8)] for e in ch])))
    return torch.cat(Cs), torch.cat(Y48), torch.cat(QS), torch.cat(QP)


class Head(torch.nn.Module):
    """Area 3 as a trained answer head: reads features (per episode, or per question) and the question's tokens."""

    def __init__(self, n_in, h=256):
        super().__init__()
        self.c = torch.nn.Sequential(torch.nn.Linear(n_in, h), torch.nn.LayerNorm(h))
        self.s = torch.nn.Embedding(D.STONE_POOL, h)
        self.p = torch.nn.Embedding(D.POTION_POOL, h)
        self.mlp = torch.nn.Sequential(torch.nn.Linear(3 * h, 2 * h), torch.nn.GELU(), torch.nn.Linear(2 * h, h),
                                       torch.nn.GELU(), torch.nn.Linear(h, D.STONE_POOL))

    def forward(self, c, qs, qp):                       # c (B, n_in) or (B, Q, n_in); qs, qp (B, Q)
        cc = self.c(c)
        if cc.dim() == 2:
            cc = cc[:, None].expand(-1, qs.shape[1], -1)
        q = self.s(qs) + self.p(qp)
        return self.mlp(torch.cat([cc, q, cc * q], -1))


def split(n, seed):
    g = torch.Generator().manual_seed(seed)
    p = torch.randperm(n, generator=g).to(dev)
    a, b = int(0.8 * n), int(0.9 * n)
    return p[:a], p[a:b], p[b:]                                                # train / early stop / test


def fit_head(F_, Y_, S_, P_, idx, steps):
    tr, va, te = idx
    torch.manual_seed(args.seed)
    hd = Head(F_.shape[-1]).to(dev)
    o2 = torch.optim.Adam(hd.parameters(), lr=1e-3, weight_decay=1e-4)
    lossf = lambda ii: F.cross_entropy(hd(F_[ii], S_[ii], P_[ii]).reshape(-1, D.STONE_POOL), Y_[ii].reshape(-1))
    best = (1e9, None, 0)
    for it in range(steps):
        ii = tr[torch.randint(0, len(tr), (256,), device=dev)]
        l2 = lossf(ii)
        o2.zero_grad()
        l2.backward()
        o2.step()
        if (it + 1) % 50 == 0:
            with torch.no_grad():
                lv = float(lossf(va))
            if lv < best[0]:
                best = (lv, {k: v.clone() for k, v in hd.state_dict().items()}, it + 1)
    hd.load_state_dict(best[1])
    with torch.no_grad():
        return hd, float(lossf(te)), best[2]


dev = torch.device(args.device)
head_loss, gain_c, gain_e = {}, None, None
if not args.no_heads:
    train_eps = episodes(args.n_train)
    Xtr, Ytr, Ttr, Ctr, Y48, QStr, QPtr = collect(train_eps, args.nq)
    Str = seen_multihot(train_eps)
    mu, sd = Xtr.reshape(-1, R.N).mean(0), Xtr.reshape(-1, R.N).std(0).clamp(min=1e-2)   # review: clamp sd
    Xn = ((Xtr - mu) / sd).to(dev)
    Yd = Ytr.to(dev)
    lin = torch.nn.Linear(R.N, D.STONE_POOL).to(dev)
    opt = torch.optim.Adam(lin.parameters(), lr=1e-2, weight_decay=1e-5)
    for it in range(600):
        opt.zero_grad()
        loss = F.cross_entropy(lin(Xn.reshape(-1, R.N)), Yd.reshape(-1))
        loss.backward()
        opt.step()
    log.append("linear readout of the evoked state: %d training questions, loss %.3f" % (Yd.numel(), float(loss.detach())))

    Cfull, Yfull, Sfull, Pfull, SEENfull = Ctr, Y48, QStr, QPtr, Str
    if args.n_head > args.n_train:
        extra = episodes(args.n_head - args.n_train)
        C2, Y2, S2, P2 = concepts_only(extra)
        Cfull, Yfull, Sfull, Pfull = torch.cat([Ctr, C2]), torch.cat([Y48, Y2]), torch.cat([QStr, S2]), torch.cat([QPtr, P2])
        SEENfull = torch.cat([Str, seen_multihot(extra)])
    cmu, csd = Cfull.mean(0), Cfull.std(0).clamp(min=1e-2)
    FEAT = {"concept": ((Cfull - cmu) / csd).to(dev), "seen tokens": SEENfull.to(dev),
            "question only": torch.zeros(len(Cfull), 1, device=dev)}
    Yc, Sc, Pc = Yfull.to(dev), Sfull.to(dev), Pfull.to(dev)
    heads, head_loss = {}, {}
    idx_c = split(len(Cfull), 11)
    for name in ("concept", "seen tokens", "question only"):
        heads[name], head_loss[name], st_ = fit_head(FEAT[name], Yc, Sc, Pc, idx_c, args.head_steps)
        log.append("head on %-27s test loss %.4f (stopped at step %d)" % (name + ":", head_loss[name], st_))
    # evoked heads: the state after the question has run through the fast weights (review finding 2)
    Te = Ttr.to(dev)
    EV = {"evoked": Xn, "seen tokens (evoked set)": Str.to(dev)}
    idx_e = split(len(train_eps), 12)
    for name in ("evoked", "seen tokens (evoked set)"):
        heads[name], head_loss[name], st_ = fit_head(EV[name], Yd, Te[:, :, 0], Te[:, :, 1], idx_e, args.head_steps)
        log.append("head on %-27s test loss %.4f (stopped at step %d)" % (name + ":", head_loss[name], st_))
    gain_c = head_loss["seen tokens"] - head_loss["concept"]
    gain_e = head_loss["seen tokens (evoked set)"] - head_loss["evoked"]
    log.append("information gain over the seen-tokens control (nats per question, test split): concept %.4f, evoked %.4f"
               % (gain_c, gain_e))
    log.append("(seen tokens vs question only: %.4f nats; at most about 0.595 without facts)"
               % (head_loss["question only"] - head_loss["seen tokens"]))

# ---- probe ----
peps, plabels = pickle.load(open(args.probe, "rb"))
names = ([] if args.no_heads else ["linear evoked", "head: evoked", "head: concept", "head: seen tokens",
                                    "head: question only"]) + ["recall (untrained)"] + \
        (["recall: prediction"] if cfg["kc"] else []) + ["baseline: votes", "baseline: last outcome"]
OUTC = torch.tensor(np.stack([R.in_cells[2][t] for t in range(D.STONE_POOL)]), device=dev)   # (24, k_in)
TIE = torch.tensor(np.random.default_rng(4242).random(D.STONE_POOL) * 1e-6, dtype=torch.float32, device=dev)


def recall_pred(evq, null, toks_):
    """evq (B, Q, N) evoked (or v0.3 prediction), null (B, N) the blank question's, toks_ (B, Q, 2) -> (B, Q)
    stone tokens. v0.3: with shared_id the outcome cells are the stone cells, so the asked stone's own cells
    are kept (else 'stays' could never be answered); only the potion's cells are left out."""
    diff = evq - null[:, None]
    keep = torch.ones_like(diff)
    for i in range(toks_.shape[0]):
        for q in range(toks_.shape[1]):
            if not cfg["shared_id"]:
                keep[i, q, R.in_cells[0][int(toks_[i, q, 0])]] = 0
            keep[i, q, R.in_cells[1][int(toks_[i, q, 1])]] = 0
    num = (diff * keep)[:, :, OUTC].sum(-1)                                    # (B, Q, 24)
    den = keep[:, :, OUTC].sum(-1).clamp(min=1)
    return (num / den + TIE).argmax(-1)


def symbolic_preds(e):
    """(48,) stone tokens for the two baselines that need no binding."""
    from oracle import outcome
    exps = [(int(e["st"][s]), int(e["pt"][p]), int(e["st"][outcome(e["sigma"], e["pmap"], s, p)]))
            for k, s, p in e["events"] if k == D.EV_EXP]
    votes, last = np.zeros(48, np.int64), np.zeros(48, np.int64)
    for x in range(48):
        A, B = int(e["st"][x // 6]), int(e["pt"][x % 6])
        cnt = np.zeros(D.STONE_POOL)
        for sa, pb, o in exps:
            cnt[o] += (sa == A) + (pb == B)
        best = np.flatnonzero(cnt == cnt.max())
        votes[x] = A if (cnt.max() == 0 or A in best) else int(best[0])
        last[x] = exps[-1][2] if exps else A
    return votes, last
res = {n: {g: [0, 0] for g in ("shown", "inferred", "open")} for n in names}
rev = {n: [0, 0] for n in names}             # v0.3 reverse errors: question (A, B) after a shown (X, B) -> A
stays = {g: [0, 0] for g in ("shown", "inferred", "open")}
rates, krates = [], []
for a in range(0, len(peps), args.bs):
    ch = peps[a:a + args.bs]
    toks = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
    toks49 = np.concatenate([toks, np.full((len(ch), 1, 2), -1, toks.dtype)], 1)   # + one blank question
    out = R.run(ch, toks49)
    null_ev = out["evoked"][:, 48]
    out["evoked"] = out["evoked"][:, :48]
    if cfg["kc"]:
        null_pr, out["pred"] = out["pred"][:, 48], out["pred"][:, :48]
    rates.append(out["rate"])
    krates.append(out.get("kc_rate", 0.0))
    qs = torch.tensor(toks[:, :, 0], device=dev)
    qp = torch.tensor(toks[:, :, 1], device=dev)
    with torch.no_grad():
        preds = {"recall (untrained)": recall_pred(out["evoked"].to(dev), null_ev.to(dev), toks)}
        if cfg["kc"]:
            preds["recall: prediction"] = recall_pred(out["pred"].to(dev), null_pr.to(dev), toks)
        if not args.no_heads:
            ev = ((out["evoked"].cpu() - mu) / sd).to(dev)
            c = ((out["concept"].cpu() - cmu) / csd).to(dev)
            sn = seen_multihot(ch).to(dev)
            preds.update({"linear evoked": lin(ev).argmax(-1),
                          "head: evoked": heads["evoked"](ev, qs, qp).argmax(-1),
                          "head: concept": heads["concept"](c, qs, qp).argmax(-1),
                          "head: seen tokens": heads["seen tokens"](sn, qs, qp).argmax(-1),
                          "head: question only": heads["question only"](torch.zeros(len(ch), 1, device=dev), qs, qp).argmax(-1)})
        preds = {k: v.cpu().numpy() for k, v in preds.items()}
        sym = [symbolic_preds(e) for e in ch]
        preds["baseline: votes"] = np.stack([v for v, _ in sym])
        preds["baseline: last outcome"] = np.stack([l for _, l in sym])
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
        from oracle import outcome as _oc
        for k, s, p in e["events"]:
            if k != D.EV_EXP:
                continue
            A = _oc(e["sigma"], e["pmap"], s, p)
            if A == s:
                continue
            for n in names:
                rev[n][0] += int(preds[n][j, A * 6 + p] == e["st"][s])
                rev[n][1] += 1
log += ["", "probe (300 episodes, after the last event, all 48 questions; open = agreement with the oracle's most likely answer)",
        "%-22s %8s %8s %8s" % ("readout", "shown", "inferred", "open")]
summary = {}
for n in names:
    summary[n] = {g: res[n][g][0] / max(res[n][g][1], 1) for g in res[n]}
    log.append("%-22s %8.3f %8.3f %8.3f" % (n, summary[n]["shown"], summary[n]["inferred"], summary[n]["open"]))
log.append("%-22s %8.3f %8.3f %8.3f" % ("always 'stays'", *(stays[g][0] / stays[g][1] for g in ("shown", "inferred", "open"))))
if cfg["shared_id"]:
    log.append("NOTE: shared_id on: 'recall (untrained)' (evoked) mostly echoes the asked stone; not valid here")
if cfg["kc"] and cfg["kc_rule"] == "delta":
    log.append("NOTE: 'recall: prediction' uses no reservoir state (KC-only memory); compare with votes")
revs = {n: rev[n][0] / max(rev[n][1], 1) for n in names}
log.append("reverse errors (question (A, B) after a shown (X, B) -> A; truth A; share answering X; %d cases): %s"
           % (rev[names[0]][1], ", ".join("%s %.3f" % (n, revs[n]) for n in names)))
log.append("mean firing rate on the probe (active rounds): %.4f" % float(np.mean(rates)) if cfg["lif"] else "rate cells (tanh)")
if cfg["kc"]:
    log.append("mean KC firing on the probe (active rounds): %.4f" % float(np.mean(krates)))
log.append("time %.1f min" % ((time.time() - t0) / 60))
open(args.out, "w").write("\n".join(log) + "\n")
json.dump({"cfg": args.cfg, "set": args.set, "seed": args.seed, "summary": summary, "calibration": cal,
           "cfg_full": cfg, "rate_probe": float(np.mean(rates)), "kc_rate_probe": float(np.mean(krates)),
           "calibration_after_dev": cal2 if (cfg["set_dev"] and cfg["lif"]) else None,
           "head_loss": head_loss, "gain_concept_nats": gain_c, "gain_evoked_nats": gain_e,
           "reverse_errors": revs, "no_heads": args.no_heads},
          open(args.out[:-4] + ".json", "w"), indent=1)
print("\n".join(log))
