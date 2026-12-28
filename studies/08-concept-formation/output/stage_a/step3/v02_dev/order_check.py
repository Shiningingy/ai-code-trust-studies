"""Allen's question (2026-12-28 afternoon): if a token had ONE code for every role (shared identity, like one
embedding for every meaning of a word), can the order in which tokens arrive keep "s7 -> s12" apart from
"s12 -> s7"? His idea: a sequence of states separates them, as theta-gamma nesting might (items held in
successive gamma cycles inside one theta cycle); in LLMs the shortcut is the positional embedding.

Scratch check on the KC layer only (no reservoir, no learning). Three codes for the same two events
  A: stone s7, potion p3, outcome s12        B: stone s12, potion p3, outcome s7
  1 role-split  : today's v0.2, stone and outcome roles have separate channels (reference)
  2 shared      : one channel per stone token, used for both roles; order only in the decaying PN trace
  3 shared+phase: as 2, plus 3 "phase" channels (slot 1, 2, 3 of the event), one on per slot, like a
                  gamma-cycle index inside a theta cycle; KCs sample tokens and phases alike
Measure: overlap (Jaccard) of the active KC sets per round, and cosine of the KC trace at the end of the
outcome rounds (what the fast Hebb would link to the outcome). 1 = indistinguishable.
Each code gets its own random KC wiring with the v0.2 settings (2000 KCs, 6 claws, top 2%, pn_decay 0.5).
Several wirings are averaged. Run from the study folder."""
import numpy as np

S, P, NKC, CLAW, KACT, DECAY, THETA, BETA = 24, 16, 2000, 6, 40, 0.5, 0.5, 0.85


def wiring(nch, seed):
    r = np.random.default_rng(seed)
    W = np.zeros((NKC, nch), np.float32)
    for j in range(NKC):
        W[j, r.choice(nch, CLAW, replace=False)] = r.gamma(2.0, 0.5, CLAW)
    return W


def chans(code, s, p, o):
    """Per-round channel vectors for one event (2 rounds per token, then 2 rest rounds)."""
    if code == "role-split":
        n, idx = S + P + S, [s, S + p, S + P + o]
    else:
        n, idx = S + P + (3 if code == "shared+phase" else 0), [s, S + p, o]
    out = []
    for slot, i in enumerate(idx):
        v = np.zeros(n, np.float32)
        v[i] = 1.0
        if code == "shared+phase":
            v[S + P + slot] = 1.0
        out += [v, v]
    return out + [np.zeros(n, np.float32)] * 2


def run(W, rounds):
    pn, tr, sets = np.zeros(W.shape[1]), np.zeros(NKC), []
    for ch in rounds:
        pn = pn * DECAY + ch
        d = W @ pn
        kc = (d >= np.sort(d)[-KACT]) & (d > THETA)
        tr = tr * BETA + kc
        sets.append((set(np.flatnonzero(kc)), tr.copy()))
    return sets


def jac(a, b):
    return len(a & b) / max(1, len(a | b))


A, B = (7, 3, 12), (12, 3, 7)
print("round:            stone  stone potion potion outc   outc  | trace cosine at the last outcome round")
for code in ["role-split", "shared", "shared+phase"]:
    J, C = [], []
    for seed in range(10):
        nch = len(chans(code, *A)[0])
        W = wiring(nch, 100 + seed)
        ra, rb = run(W, chans(code, *A)), run(W, chans(code, *B))
        J.append([jac(x[0], y[0]) for x, y in zip(ra[:6], rb[:6])])
        ta, tb = ra[5][1], rb[5][1]
        C.append(ta @ tb / (np.linalg.norm(ta) * np.linalg.norm(tb)))
    J = np.mean(J, 0)
    print(f"  {code:14s}" + " ".join(f"{x:6.2f}" for x in J) + f"  | {np.mean(C):.2f} (sd {np.std(C):.2f}, 10 wirings)")
