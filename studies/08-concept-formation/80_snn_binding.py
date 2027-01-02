"""Spiking exploration S1 (his overnight request, log entry 47): can local spiking plasticity (no backprop) answer the
curriculum's questions? Memory (recall) and structure (inference) are measured apart.

Network (leaky integrate-and-fire, dt = 1 ms, all on the GPU, batched over episodes, no autograd anywhere):
  input   one group of G_IN neurons per symbol token (24 stone tokens, 16 potion tokens, as data.py's pools); a
          presented token fires its group as Poisson spikes at R_IN Hz;
  core    N_E excitatory + N_I inhibitory LIF neurons; input -> core sparse random fixed weights; core -> core sparse
          random fixed weights plus a fast plastic E -> E matrix F (per episode, reset to 0 at episode start);
  output  one LIF neuron per stone token (24); core(E) -> output weights W are slow and plastic.
Plasticity (local only):
  F (the tag): pair-based STDP with large rate inside an episode (pre-before-post potentiates), clipped to [0, F_MAX];
  W (slow):   ReSuMe-like supervised local rule (Ponulak 2005): during readout windows W moves by (desired - actual
              output spikes) x pre trace; desired = 100 Hz Poisson on the correct output, 0 elsewhere. (Tried first and
              failed: teacher current + STDP, which flattened W; a covariance form, under which untaught outputs won.)
Episode: the entry's facts in order, each as [X + p] for T_A ms then [Y] for T_B ms, gap T_G ms; then each question as
[A + q] for T_A ms and T_R ms with no input, read out over both; answer = output neuron with most spikes (no spike =
"unknown", counted wrong for determined questions).
Conditions: FIXED (one world and one token assignment for every episode: memorising across episodes suffices) and
FRESH (a new world and new tokens each episode, the real task). Questions: recall (answer among the facts) and
inferred (the hidden move of curriculum level 2 / 3).
Usage: python 80_snn_binding.py <fixed|fresh> [episodes] [seed]; writes output/snn_binding/<cond>_s<seed>.json/.txt.
"""
import json
import os
import sys
import time

import numpy as np
import torch

import curriculum as CU

COND = sys.argv[1] if len(sys.argv) > 1 else "fresh"
EPISODES = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 0
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output", "snn_binding")
DEV = torch.device("cuda:1" if torch.cuda.device_count() > 1 else "cuda:0")
torch.cuda.set_per_process_memory_fraction(0.85, DEV)

N_ST, N_PT = 24, 16                  # token pools (data.py)
G_IN, R_IN = 8, 200.0                # neurons per token, Hz
N_E, N_I = 600, 150
N_OUT = N_ST
T_A, T_B, T_G, T_R = 20, 20, 5, 25   # ms
B = 64                               # episodes per batch
TAU_M, V_TH, V_RESET, T_REF = 20.0, 1.0, 0.0, 2
TAU_PLUS, TAU_MINUS = 15.0, 20.0
ETA_F, F_MAX = 0.08, 0.6
ETA_W, TEACH_I = float(os.environ.get("ETA_W", "0.004")), 0.6
W_TOT, WTA = 1.2, 0.4                # total core -> output weight per output neuron; lateral inhibition per output spike
P_IN, P_REC = 0.15, 0.05


def build(g):
    n_in = (N_ST + N_PT) * G_IN
    w_in = (torch.rand(n_in, N_E + N_I, generator=g) < P_IN).float() * 0.25
    rec = (torch.rand(N_E + N_I, N_E + N_I, generator=g) < P_REC).float()
    rec[:N_E] *= 0.08                                       # E -> *
    rec[N_E:] *= -0.45                                      # I -> *
    rec.fill_diagonal_(0)
    w_out = torch.rand(N_E, N_OUT, generator=g)
    w_out *= W_TOT / w_out.sum(0, keepdim=True)
    return w_in.to(DEV), rec.to(DEV), w_out.to(DEV)


def episodes(rng, n, level):
    """n curriculum entries of the level with token assignments; FIXED uses one world and one assignment."""
    lab = CU_LAB
    out = []
    fixed = None
    while len(out) < n:
        if COND == "fixed":
            if fixed is None:
                while fixed is None:
                    fixed = CU.make(np.random.default_rng(SEED + 99), level, lab)
                fixed_tok = (np.random.default_rng(SEED + 98).choice(N_ST, 8, replace=False),
                             np.random.default_rng(SEED + 97).choice(N_PT, 6, replace=False))
            e, (st, pt) = fixed, fixed_tok
            e = dict(e, input=dict(facts=[e["input"]["facts"][i] for i in rng.permutation(len(e["input"]["facts"]))],
                                   questions=[e["input"]["questions"][i] for i in rng.permutation(8)]))
            # keep answers aligned with the shuffled questions
            qa = {tuple(q): a for q, a in zip(fixed["input"]["questions"], fixed["meta"]["answers"])}
            e["meta"] = dict(answers=[qa[tuple(q)] for q in e["input"]["questions"]])
        else:
            e = CU.make(rng, level, lab)
            if e is None:
                continue
            st, pt = rng.choice(N_ST, 8, replace=False), rng.choice(N_PT, 6, replace=False)
        out.append((e, st, pt))
    return out


def schedule(batch):
    """Per time step: which tokens are presented (B x T list) and readout windows (question index, start, end)."""
    plans = []
    for e, st, pt in batch:
        steps, reads = [], []
        for s, p, o in e["input"]["facts"]:
            steps += [("st%d" % st[s], "pt%d" % pt[p])] * T_A + [("st%d" % st[o],)] * T_B + [()] * T_G
        for k, (s, p) in enumerate(e["input"]["questions"]):
            reads.append((k, len(steps), len(steps) + T_A + T_R))   # readout covers the question and its tail
            steps += [("st%d" % st[s], "pt%d" % pt[p])] * T_A
            steps += [()] * T_R + [()] * T_G
        plans.append((steps, reads))
    T = max(len(s) for s, _ in plans)
    return plans, T


def token_rows(tok):
    i = int(tok[2:]) + (0 if tok.startswith("st") else N_ST)
    return slice(i * G_IN, (i + 1) * G_IN)


def run_batch(batch, w_in, rec, w_out, g, train):
    plans, T = schedule(batch)
    n_in = w_in.shape[0]
    rate = torch.zeros(T, B, n_in, device=DEV)
    teach = torch.zeros(T, B, N_OUT, device=DEV)
    for b, (steps, reads) in enumerate(plans):
        for t, toks in enumerate(steps):
            for tok in toks:
                rate[t, b, token_rows(tok)] = R_IN / 1000.0
        e, st, _ = batch[b]
        for k, t0, t1 in reads:
            teach[t0:t1, b, st[e["meta"]["answers"][k]["truth"]]] = TEACH_I
    v = torch.zeros(B, N_E + N_I, device=DEV)
    ref = torch.zeros(B, N_E + N_I, device=DEV)
    vo = torch.zeros(B, N_OUT, device=DEV)
    x_pre = torch.zeros(B, N_E, device=DEV)      # STDP traces of core E
    x_post = torch.zeros(B, N_E, device=DEV)
    xo_post = torch.zeros(B, N_OUT, device=DEV)
    F = torch.zeros(B, N_E, N_E, device=DEV)
    s_core = torch.zeros(B, N_E + N_I, device=DEV)
    counts = torch.zeros(T, B, N_OUT, device=DEV)
    dW = torch.zeros_like(w_out)
    dp, dm = np.exp(-1 / TAU_PLUS), np.exp(-1 / TAU_MINUS)
    for t in range(T):
        inp = (torch.rand(B, n_in, device=DEV) < rate[t]).float()
        syn = inp @ w_in + s_core @ rec
        syn[:, :N_E] += torch.bmm(s_core[:, None, :N_E], F)[:, 0]
        v = v * np.exp(-1 / TAU_M) + syn
        v = torch.where(ref > 0, torch.zeros_like(v), v)
        s_new = (v >= V_TH).float()
        v = torch.where(s_new > 0, torch.full_like(v, V_RESET), v)
        ref = torch.clamp(ref - 1, min=0) + s_new * T_REF
        sE = s_new[:, :N_E]
        # fast tag F: pre (old trace) before post (now) potentiates; post before pre depresses
        F += ETA_F * (x_pre[:, :, None] * sE[:, None, :] - 0.5 * sE[:, :, None] * x_post[:, None, :])
        F.clamp_(0, F_MAX)
        x_pre = x_pre * dp + sE
        x_post = x_post * dm + sE
        # output layer
        vo = vo * np.exp(-1 / TAU_M) + sE @ w_out
        so = (vo >= V_TH).float()
        vo = torch.where(so > 0, torch.zeros_like(vo), vo) - WTA * (so.sum(1, keepdim=True) - so)
        counts[t] = so
        if train:                                          # ReSuMe-like: (desired - actual) output spikes x pre trace
            win = (teach[t].sum(1, keepdim=True) > 0).float()
            desired = (teach[t] > 0).float() * (torch.rand(B, N_OUT, device=DEV) < 0.1).float()
            dW += ETA_W * (x_pre.t() @ ((desired - so) * win)) / B
        xo_post = xo_post * dm + so
        s_core = s_new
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
            a = e["meta"]["answers"][k]
            res.append((a["kind"], guess == a["truth"], "silent" if guess is None else ("absent" if guess == -1 else
                        "episode")))
    return res


def main():
    global CU_LAB
    os.makedirs(OUT, exist_ok=True)
    torch.manual_seed(SEED)
    g = torch.Generator().manual_seed(SEED)
    CU_LAB = CU.Labeller()
    w_in, rec, w_out = build(g)
    rng = np.random.default_rng(SEED)
    test = episodes(np.random.default_rng(SEED + 5000), B * 4, 3)
    log, t0 = [], time.time()
    done = 0
    with torch.no_grad():
        while done < EPISODES:
            lv = 3 if COND == "fixed" else (2 if (done // B) % 2 == 0 else 3)   # FIXED: one world only
            batch = episodes(rng, B, lv)
            run_batch(batch, w_in, rec, w_out, g, train=True)
            done += B
            if done % (B * 20) == 0 or done >= EPISODES:
                r = []
                for i in range(0, len(test), B):
                    r += run_batch(test[i:i + B], w_in, rec, w_out, g, train=False)
                acc = {k: float(np.mean([ok for kk, ok, _ in r if kk == k])) for k in ("shown", "derived")}
                acc.update({w: float(np.mean([ww == w for _, _, ww in r])) for w in ("silent", "absent")})
                line = "%s episodes %6d  %.0f s  test recall %.3f  inferred %.3f  (chance 0.125); silent %.2f, token not in episode %.2f" % (
                    COND, done, time.time() - t0, acc["shown"], acc["derived"], acc["silent"], acc["absent"])
                print(line, flush=True)
                log.append(dict(episodes=done, seconds=round(time.time() - t0), **acc))
    json.dump(dict(cond=COND, seed=SEED, episodes=EPISODES, log=log), open(os.path.join(
        OUT, "%s_s%d.json" % (COND, SEED)), "w"), indent=1)


if __name__ == "__main__":
    main()
