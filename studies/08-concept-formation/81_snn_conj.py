"""Spiking exploration S1b: test the cause suggested by S1 (80_snn_binding.py): no conjunctive code for (stone, potion).

Layers (leaky integrate-and-fire, dt = 1 ms, GPU, batched, no autograd):
  input    one group of G_IN Poisson neurons per token (24 stone, 16 potion tokens);
  conj     N_C conjunction neurons; each listens to one stone-token group and one potion-token group, with weights set
           so that one group alone stays below threshold and both together fire (a fixed, random pair assignment that
           covers every pair several times: the dentate-gyrus / granule-cell idea of pattern separation);
  answer   N_R neurons; each stone token has a fixed random sparse code of K_R answer neurons; the token drives its code
           only in the outcome phase of a fact (a phase gate; never while a question is asked);
  output   one neuron per stone token.
Plasticity (local only):
  tag F (conj -> answer), per episode, reset at episode start: pre-trace x post-spike potentiation (conj(X, p) fires in
           the first phase, the code of Y in the second), clipped at F_MAX;
  readout W (answer -> output), slow, across episodes: ReSuMe-like (desired - actual output spikes) x pre trace.
Episode as in S1: each fact [X + p] T_A ms then [Y] T_B ms, gap; each question [A + q] T_A + T_R ms read out.
Questions: recall (answer among the facts) and inferred (the hidden move). Conditions: fresh (the real task) or
fixed (one world and one token assignment).
Usage: python 81_snn_conj.py <fresh|fixed> [episodes] [seed]; writes output/snn_conj/<cond>_s<seed>.json.
"""
import json
import os
import sys
import time

import numpy as np
import torch

import curriculum as CU

COND = sys.argv[1] if len(sys.argv) > 1 else "fresh"
EPISODES = int(sys.argv[2]) if len(sys.argv) > 2 else 5120
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 0
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output", "snn_conj")
DEV = torch.device("cuda:1" if torch.cuda.device_count() > 1 else "cuda:0")
torch.cuda.set_per_process_memory_fraction(0.85, DEV)

N_ST, N_PT, G_IN, R_IN = 24, 16, 8, 200.0
N_C, N_R, K_R = 1152, 480, 20
T_A, T_B, T_G, T_R = 30, 30, int(os.environ.get("T_G", "5")), 25
B = 64
TAU_M, V_TH, T_REF = 20.0, 1.0, 2
W_C = float(os.environ.get("W_C", "0.025"))       # one group ~0.8, two groups ~1.6 of threshold
W_YR = 0.25                                         # token -> its answer code (outcome phase)
ETA_F, F_MAX, TAU_PRE = float(os.environ.get("ETA_F", "0.15")), 0.4, float(os.environ.get("TAU_PRE", "25"))
ETA_W = float(os.environ.get("ETA_W", "0.01"))
WTA = 0.4


def build(g):
    n_in = (N_ST + N_PT) * G_IN
    w_ic = torch.zeros(n_in, N_C)
    pairs = [(s, p) for s in range(N_ST) for p in range(N_PT)]
    order = torch.randperm(N_C, generator=g)
    for k in range(N_C):
        s, p = pairs[int(order[k]) % len(pairs)]
        w_ic[s * G_IN:(s + 1) * G_IN, k] = W_C
        w_ic[(N_ST + p) * G_IN:(N_ST + p + 1) * G_IN, k] = W_C
    code = torch.zeros(N_ST, N_R)
    for s in range(N_ST):
        code[s, torch.randperm(N_R, generator=g)[:K_R]] = 1.0
    w_out = torch.rand(N_R, N_ST, generator=g) * 0.01
    return w_ic.to(DEV), code.to(DEV), w_out.to(DEV)


def episodes(rng, n, level, lab):
    out, fixed = [], None
    while len(out) < n:
        if COND == "fixed":
            if fixed is None:
                while fixed is None:
                    fixed = CU.make(np.random.default_rng(SEED + 99), level, lab)
                tok = (np.random.default_rng(SEED + 98).choice(N_ST, 8, replace=False),
                       np.random.default_rng(SEED + 97).choice(N_PT, 6, replace=False))
            fi, qi = rng.permutation(len(fixed["input"]["facts"])), rng.permutation(8)
            e = dict(input=dict(facts=[fixed["input"]["facts"][i] for i in fi],
                                questions=[fixed["input"]["questions"][i] for i in qi]),
                     meta=dict(answers=[fixed["meta"]["answers"][i] for i in qi]))
            out.append((e, tok[0], tok[1]))
        else:
            e = CU.make(rng, level, lab)
            if e is not None:
                out.append((e, rng.choice(N_ST, 8, replace=False), rng.choice(N_PT, 6, replace=False)))
    return out


def run_batch(batch, w_ic, code, w_out, train):
    plans = []
    for e, st, pt in batch:
        steps, reads = [], []
        for s, p, o in e["input"]["facts"]:
            steps += [((int(st[s]), int(pt[p])), None)] * T_A + [((), int(st[o]))] * T_B + [((), None)] * T_G
        for k, (s, p) in enumerate(e["input"]["questions"]):
            reads.append((k, len(steps), len(steps) + T_A + T_R))
            steps += [((int(st[s]), int(pt[p])), None)] * T_A + [((), None)] * (T_R + T_G)
        plans.append((steps, reads))
    T = max(len(s) for s, _ in plans)
    n_in = w_ic.shape[0]
    rate = torch.zeros(T, B, n_in, device=DEV)
    ydrive = torch.zeros(T, B, N_R, device=DEV)
    teach = torch.zeros(T, B, N_ST, device=DEV)
    for b, (steps, reads) in enumerate(plans):
        for t, (toks, y) in enumerate(steps):
            if toks:
                s, p = toks
                rate[t, b, s * G_IN:(s + 1) * G_IN] = R_IN / 1000
                rate[t, b, (N_ST + p) * G_IN:(N_ST + p + 1) * G_IN] = R_IN / 1000
            if y is not None:
                ydrive[t, b] = code[y] * W_YR
        e, st, _ = batch[b]
        for k, t0, t1 in reads:
            teach[t0:t1, b, int(st[e["meta"]["answers"][k]["truth"]])] = 1.0
    vc = torch.zeros(B, N_C, device=DEV)
    vr = torch.zeros(B, N_R, device=DEV)
    vo = torch.zeros(B, N_ST, device=DEV)
    rc = torch.zeros(B, N_C, device=DEV)
    xc = torch.zeros(B, N_C, device=DEV)
    xr = torch.zeros(B, N_R, device=DEV)
    F = torch.zeros(B, N_C, N_R, device=DEV)
    counts = torch.zeros(T, B, N_ST, device=DEV)
    rcounts = torch.zeros(T, B, N_R, device=DEV)
    dW = torch.zeros_like(w_out)
    dm, dpre = np.exp(-1 / TAU_M), np.exp(-1 / TAU_PRE)
    sc = torch.zeros(B, N_C, device=DEV)
    sc_tot = 0.0
    for t in range(T):
        inp = (torch.rand(B, n_in, device=DEV) < rate[t]).float()
        vc = vc * dm + inp @ w_ic
        vc = torch.where(rc > 0, torch.zeros_like(vc), vc)
        sc = (vc >= V_TH).float()
        vc = torch.where(sc > 0, torch.zeros_like(vc), vc)
        rc = torch.clamp(rc - 1, min=0) + sc * T_REF
        sc_tot += float(sc.mean()) if os.environ.get("DIAG") else 0.0
        vr = vr * dm + ydrive[t] + torch.bmm(sc[:, None, :], F)[:, 0]
        sr = (vr >= V_TH).float()
        vr = torch.where(sr > 0, torch.zeros_like(vr), vr)
        F += ETA_F * xc[:, :, None] * sr[:, None, :]
        F.clamp_(max=F_MAX)
        xc = xc * dpre + sc
        vo = vo * dm + sr @ w_out
        so = (vo >= V_TH).float()
        vo = torch.where(so > 0, torch.zeros_like(vo), vo) - WTA * (so.sum(1, keepdim=True) - so)
        counts[t] = so
        rcounts[t] = sr
        if train:
            win = (teach[t].sum(1, keepdim=True) > 0).float()
            desired = teach[t] * (torch.rand(B, N_ST, device=DEV) < 0.1).float()
            dW += ETA_W * (xr.t() @ ((desired - so) * win)) / B
        xr = xr * dpre + sr
    if os.environ.get("DIAG"):
        print("DIAG conj rate Hz %.1f, answer rate Hz %.1f, F max %.3f mean>0 %.4f, ydrive max %.3f" % (
            1000 * float(sc_tot) / T, 1000 * float(rcounts.mean()), float(F.max()), float((F > 0).float().mean()),
            float(ydrive.max())), flush=True)
    if train:
        w_out += dW
        w_out.clamp_(0, 1)
    res = []
    for b, (steps, reads) in enumerate(plans):
        e, st, _ = batch[b]
        inv = {int(tok): i for i, tok in enumerate(st)}
        for k, t0, t1 in reads:
            c = counts[t0:t1, b].sum(0)
            guess = None if float(c.max()) == 0 else inv.get(int(c.argmax()), -1)
            # code read-out (analysis only): which token's answer code is most active in the window
            rc_ = rcounts[t0:t1, b].sum(0)
            codeguess = None if float(rc_.sum()) == 0 else inv.get(int((code @ rc_).argmax()), -1)
            a = e["meta"]["answers"][k]
            res.append((a["kind"], guess == a["truth"], codeguess == a["truth"], guess is None, float(rc_.sum())))
    return res


def main():
    os.makedirs(OUT, exist_ok=True)
    torch.manual_seed(SEED)
    g = torch.Generator().manual_seed(SEED)
    lab = CU.Labeller()
    w_ic, code, w_out = build(g)
    rng = np.random.default_rng(SEED)
    test = episodes(np.random.default_rng(SEED + 5000), B * 4, 3, lab)
    log, t0, done = [], time.time(), 0
    with torch.no_grad():
        while done < EPISODES:
            lv = 3 if COND == "fixed" else (2 if (done // B) % 2 == 0 else 3)
            run_batch(episodes(rng, B, lv, lab), w_ic, code, w_out, True)
            done += B
            if done % (B * 10) == 0 or done >= EPISODES:
                r = []
                for i in range(0, len(test), B):
                    r += run_batch(test[i:i + B], w_ic, code, w_out, False)
                acc = {}
                for k in ("shown", "derived"):
                    rr = [x for x in r if x[0] == k]
                    acc[k] = float(np.mean([x[1] for x in rr]))
                    acc[k + "_code"] = float(np.mean([x[2] for x in rr]))
                    acc[k + "_silent"] = float(np.mean([x[3] for x in rr]))
                    acc[k + "_answer_spikes"] = float(np.mean([x[4] for x in rr]))
                line = ("%s %6d ep %4.0f s | recall: output %.3f code %.3f silent %.2f | inferred: output %.3f code "
                        "%.3f silent %.2f | answer-layer spikes recall %.1f inferred %.1f") % (
                    COND, done, time.time() - t0, acc["shown"], acc["shown_code"], acc["shown_silent"],
                    acc["derived"], acc["derived_code"], acc["derived_silent"], acc["shown_answer_spikes"],
                    acc["derived_answer_spikes"])
                print(line, flush=True)
                log.append(dict(episodes=done, seconds=round(time.time() - t0), **acc))
    json.dump(dict(cond=COND, seed=SEED, episodes=EPISODES, W_C=W_C, ETA_F=ETA_F, ETA_W=ETA_W, log=log),
              open(os.path.join(OUT, "%s_s%d.json" % (COND, SEED)), "w"), indent=1)


if __name__ == "__main__":
    main()
