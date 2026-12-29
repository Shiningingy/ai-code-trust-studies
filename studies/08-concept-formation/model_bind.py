"""Step 3 v1.0 (option 1 of V1_TEM_DESIGN.md): given cube and moves, fast local binding per episode.

Structure (given, fixed): corners 0..2^n_axes-1; move k = 2a + d sets bit a of the corner to d
(oracle.outcome; n_axes = 3 gives Alchemy's 8 corners and 6 moves). T[k][new, old] = 1.
struct="scrambled" (control): each T[k] relabelled by its own random corner permutation, so every move
still "sets a bit" in its own labels but moves no longer share one cube (they do not commute).

Beliefs per episode (reset every episode):
  stone token t -> belief over corners (column of A), potion token p -> belief over moves (column of B).
All values a message needs are read before it is applied.

rule="bp" (default; after the blind review): each column is prior x product of the messages its events
sent, kept as sums of logs (an additive, local update in log space). Messages of one event:
  move (s, p, o), o != s:  to o  log sum_k b_k T'_k a_s
                            to s  log sum_k b_k T'_k^T a_o
                            to p  log (a_o . T'_k a_s) per move k
  (T'_k = T_k without its fixed points: the stone moved, so its corner was not a fixed point; code review)
  stays (s, p, s):          to s  log sum_k b_k diag(T_k)      (s is a fixed point of p's move)
                            to p  log sum_c a_s[c] T_k[c, c]
  using cavity beliefs (each column without this event's own message). Online = each event sends its
  messages once on arrival; replay K = K more sweeps that recompute every stored event's messages
  (loopy belief propagation, damped in log space). Approximations (code review): the cavity divides the
  post-competition belief by the event's own message, so that message still acts through the Sinkhorn
  scalings; messages are floored at eps (log eps = -9.2), so clamps and pins (+10) are soft.
rule="delta" (ablation, the first design): each column moves eta of the way to the event's message, so
messages are averaged instead of combined (the review's main finding).

excl: competition, eight stones on eight corners once each and six potions on six moves: Sinkhorn on the
seen tokens' columns plus one slack column ("not seen yet", mass n_corners - m), so the matrix is square in
mass. Applied to the beliefs used for messages and readout; the stored logs are not changed.
pin: symmetry breaking by construction instead of noise: the first move event (s, p, o), o != s, puts s on
corner 0, p on move (axis 0, side 1) and o on corner 1. This loses nothing (the cube's 48 symmetries, with
moves relabelled alongside, take any directed edge to this one); 2 symmetries remain, broken by the noise.
The pinned edge is read from the given T[1] (first corner it moves, and its image), so a scrambled structure
gets an edge it really has (code review: the fixed 0 -> 1 pin was impossible there).
decim (commit): after the sweeps, clamp the most confident not-yet-clamped seen token to its best place,
propagate decim_sweeps sweeps, repeat until all seen tokens are clamped. This is a constraint-satisfaction
solver step (greedy, serial, global), not a local learner: any consistent decode is a world the oracle keeps
alive, so it answers every certain fact right (code review). Its sweeps also wash out earlier replay.

Readout, no training: question (s, p): q = sum_k b_k T_k a_s; candidates = stone tokens that appeared in
events plus the asked token; an asked token not seen gets the slack column. Score a_t . q; random tie
break (seeded). Abstain (counted wrong) if the best score is below thr. Nothing here reads the truth:
ep["st"] / sigma are used only to turn the shown events into token triples.
"""
import numpy as np

from data import EV_EXP, POTION_POOL, STONE_POOL

DEFAULT = dict(n_axes=3, rule="bp", eta=0.6, excl=1, sink_rounds=20, replay=0, noise=0.01, pin=1,
               damp=0.5, eps=1e-4, thr=0.0, struct="cube", decim=0, decim_sweeps=2)


def moves(n_axes, struct="cube"):
    assert struct in ("cube", "scrambled"), struct
    nc = 1 << n_axes
    T = np.zeros((2 * n_axes, nc, nc))
    for a in range(n_axes):
        for d in range(2):
            for c in range(nc):
                new = (c | (1 << a)) if d else (c & ~(1 << a))
                T[2 * a + d, new, c] = 1.0
    if struct == "scrambled":
        g = np.random.default_rng(123)
        for k in range(len(T)):
            P = np.eye(nc)[g.permutation(nc)]
            T[k] = P @ T[k] @ P.T
    return T


def _norm(v):
    s = v.sum()
    return v / s if s > 1e-12 else np.full_like(v, 1.0 / len(v))


def _softmax_cols(L):
    E = np.exp(L - L.max(0, keepdims=True))
    return E / E.sum(0, keepdims=True)


def _sinkhorn_slack(S, rounds):
    """S (n, m) column-stochastic, m <= n. Adds a slack column of mass n - m; rows sum to 1."""
    n, m = S.shape
    if m == 0:
        return S, np.full(n, 1.0 / n)
    if m >= n:                                        # all tokens seen: plain square Sinkhorn, no slack
        M = S[:, :n] + 1e-12
        for _ in range(rounds):
            M *= (1.0 / M.sum(1, keepdims=True))
            M *= (1.0 / M.sum(0, keepdims=True))
        return M, np.full(n, 1.0 / n)
    M = np.concatenate([S, np.full((n, 1), 1.0 / n)], 1) + 1e-12
    want = np.array([1.0] * m + [float(n - m)])
    for _ in range(rounds):
        M *= (1.0 / M.sum(1, keepdims=True))          # rows to 1
        M *= want / M.sum(0, keepdims=True)           # columns to 1 (slack to n - m)
    return M[:, :m], _norm(M[:, m])


class Binder:
    def __init__(self, cfg=None, seed=0):
        self.c = dict(DEFAULT, **(cfg or {}))
        self.T = moves(self.c["n_axes"], self.c["struct"])
        self.nm, self.nc = self.T.shape[0], self.T.shape[1]
        self.diag = np.stack([np.diag(t) for t in self.T])          # (moves, corners): fixed points
        self.Toff = self.T - np.stack([np.diag(d) for d in self.diag])  # moves only (o != s): no fixed points
        self.pin_from = int(np.flatnonzero(self.diag[1] == 0)[0])   # pin edge taken from the given T[1]
        self.pin_to = int(self.T[1][:, self.pin_from].argmax())
        self.seed = seed

    # ---------- beliefs ----------
    def _beliefs(self):
        """Current beliefs (after competition) for all tokens; slack columns for unseen ones."""
        c = self.c
        if c["rule"] == "bp":
            A = _softmax_cols(self.LA + self.MA)
            B = _softmax_cols(self.LB + self.MB)
        else:
            A, B = self.A.copy(), self.B.copy()
        sa, sb = np.full(self.nc, 1.0 / self.nc), np.full(self.nm, 1.0 / self.nm)
        if c["excl"]:
            if self.seen_s:
                A[:, self.seen_s], sa = _sinkhorn_slack(A[:, self.seen_s], c["sink_rounds"])
            if self.seen_p:
                B[:, self.seen_p], sb = _sinkhorn_slack(B[:, self.seen_p], c["sink_rounds"])
        self.Ab, self.Bb, self.slack_s, self.slack_p = A, B, sa, sb

    def reset(self, ep_index):
        c = self.c
        g = np.random.default_rng([self.seed, ep_index])               # noise per (seed, episode)
        self.LA = np.log(1 + c["noise"] * g.random((self.nc, STONE_POOL)))
        self.LB = np.log(1 + c["noise"] * g.random((self.nm, POTION_POOL)))
        self.MA = np.zeros_like(self.LA)                               # sum of incoming messages
        self.MB = np.zeros_like(self.LB)
        self.msg = {}                                                  # event index -> its messages
        self.A, self.B = _softmax_cols(self.LA), _softmax_cols(self.LB)
        self.seen_s, self.seen_p = [], []
        self.pinned = False
        self.tie = np.random.default_rng([self.seed, ep_index, 1])
        self._beliefs()

    def _see(self, s, p, o):
        for t in (s, o):
            if t not in self.seen_s:
                self.seen_s.append(t)
        if p not in self.seen_p:
            self.seen_p.append(p)
        if self.c["pin"] and not self.pinned and o != s:
            big = 10.0
            self.LA[self.pin_from, s] += big
            self.LA[self.pin_to, o] += big
            self.LB[1, p] += big                                       # an edge move 1 really has (cube: 0 -> 1)
            if self.c["rule"] == "delta":
                self.A[:, s] = np.eye(self.nc)[self.pin_from]
                self.A[:, o] = np.eye(self.nc)[self.pin_to]
                self.B[:, p] = np.eye(self.nm)[1]
            self.pinned = True

    def _targets(self, s, p, o, a_s, a_o, b):
        """Messages (as probability vectors) to s, o, p from one event."""
        T = self.T
        if o == s:
            to_s = b @ self.diag
            to_p = self.diag @ a_s
            return to_s, None, to_p
        T = self.Toff                                                  # o != s: s was moved, so not a fixed point
        Ta_s = T @ a_s
        to_o = b @ Ta_s
        to_s = b @ np.einsum("kno,n->ko", T, a_o)
        to_p = Ta_s @ a_o
        return to_s, to_o, to_p

    def update(self, i, s, p, o):
        c = self.c
        self._see(s, p, o)
        self._beliefs()
        if c["rule"] == "bp":
            old = self.msg.get(i)
            a_s, a_o, b = self.Ab[:, s], self.Ab[:, o], self.Bb[:, p]
            if old is not None:                                        # cavity: remove this event's own message
                a_s = _norm(a_s * np.exp(-old[0]))
                b = _norm(b * np.exp(-old[2]))
                if old[1] is not None:
                    a_o = _norm(a_o * np.exp(-old[1]))
            ts, to, tp = self._targets(s, p, o, a_s, a_o, b)
            new = [np.log(_norm(v) + c["eps"]) if v is not None else None for v in (ts, to, tp)]
            new = [v - v.max() if v is not None else None for v in new]
            if old is not None:
                new = [(1 - c["damp"]) * ov + c["damp"] * nv if nv is not None else None for ov, nv in zip(old, new)]
                self.MA[:, s] -= old[0]
                self.MB[:, p] -= old[2]
                if old[1] is not None:
                    self.MA[:, o] -= old[1]
            self.MA[:, s] += new[0]
            self.MB[:, p] += new[2]
            if new[1] is not None:
                self.MA[:, o] += new[1]
            change = 0.0 if old is None else max(np.abs(n - ov).max() for n, ov in zip(new, old) if n is not None)
            self.msg[i] = new
        else:
            a_s, a_o, b = self.Ab[:, s].copy(), self.Ab[:, o].copy(), self.Bb[:, p].copy()
            ts, to, tp = self._targets(s, p, o, a_s, a_o, b)
            before = np.concatenate([self.A[:, [s, o]].ravel(), self.B[:, p]])
            if o == s:
                ts = a_s * ts                                          # stays: keep only the fixed-point corners
            self.A[:, s] += c["eta"] * (_norm(ts) - self.A[:, s])
            if to is not None:
                self.A[:, o] += c["eta"] * (_norm(to) - self.A[:, o])
            self.B[:, p] += c["eta"] * (_norm(tp) - self.B[:, p])
            change = np.abs(np.concatenate([self.A[:, [s, o]].ravel(), self.B[:, p]]) - before).max()
        return change

    def run_episode(self, ep, ep_index):
        """Returns the token triples of the shown experiments and the max message change per pass."""
        from oracle import outcome
        self.reset(ep_index)
        evs = [(int(ep["st"][s]), int(ep["pt"][p]), int(ep["st"][outcome(ep["sigma"], ep["pmap"], s, p)]))
               for k, s, p in ep["events"] if k == EV_EXP]
        changes = []
        for rnd in range(1 + self.c["replay"]):
            ch = [self.update(i, *ev) for i, ev in enumerate(evs)]
            changes.append(max(ch) if ch else 0.0)
        if self.c["decim"] and self.c["rule"] == "bp":
            self._commit(evs)
        self._beliefs()
        return evs, changes

    def _commit(self, evs):
        """Commit to one interpretation (decimation): clamp the most confident not-yet-clamped seen token to
        its best place, propagate a few sweeps, repeat until every seen token is clamped. No backtracking."""
        done = set()
        while True:
            self._beliefs()
            cand = [(self.Ab[:, t].max(), "s", t) for t in self.seen_s if ("s", t) not in done]
            cand += [(self.Bb[:, p].max(), "p", p) for p in self.seen_p if ("p", p) not in done]
            if not cand:
                return
            _, kind, t = max(cand)
            if kind == "s":
                self.LA[int(self.Ab[:, t].argmax()), t] += 10.0
            else:
                self.LB[int(self.Bb[:, t].argmax()), t] += 10.0
            done.add((kind, t))
            for _ in range(self.c["decim_sweeps"]):
                for i, ev in enumerate(evs):
                    self.update(i, *ev)

    # ---------- readout ----------
    def col_s(self, t):
        return self.Ab[:, t] if t in self.seen_s else self.slack_s

    def col_p(self, p):
        return self.Bb[:, p] if p in self.seen_p else self.slack_p

    def answer(self, s, p):
        """Returns (token or None for abstain, best score)."""
        q = self.col_p(p) @ (self.T @ self.col_s(s))
        cands = list(dict.fromkeys(self.seen_s + [s]))
        sc = np.array([self.col_s(t) @ q for t in cands])
        best = np.flatnonzero(sc >= sc.max() - 1e-9)
        if sc.max() < self.c["thr"]:
            return None, float(sc.max())
        return cands[int(self.tie.choice(best))], float(sc.max())

    def consistent(self, evs):
        """Hard decode (argmax per seen token): distinct corners, distinct moves, every event reproduced."""
        cs = {t: int(self.Ab[:, t].argmax()) for t in self.seen_s}
        ms = {p: int(self.Bb[:, p].argmax()) for p in self.seen_p}
        if len(set(cs.values())) < len(cs) or len(set(ms.values())) < len(ms):
            return False
        return all(int(self.T[ms[p]][:, cs[s]].argmax()) == cs[o] for s, p, o in evs)

    def entropy_seen(self):
        A = self.Ab[:, self.seen_s]
        return float(-(A * np.log2(np.clip(A, 1e-12, 1))).sum(0).mean()) if self.seen_s else float(self.n_axes_bits())

    def n_axes_bits(self):
        return np.log2(self.nc)
