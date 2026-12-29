"""World families for the indirect-concept study (INDIRECT_CONCEPT_DESIGN.md): hidden transition structures
written with random tokens, in Alchemy's event format (state token + action token -> outcome state token).

A world: n_s states, n_a actions, table[a, s] = outcome state, tokens st (n_s of STONE_POOL) and pt (n_a of
POTION_POOL), redrawn every episode. Families:
  cube<n>     set-bit n-cube: corner = n bits; action k = (axis k // 2, side k % 2) sets that bit; built from
              (sigma, pmap) exactly as oracle.true_world / oracle.outcome do, so cube3 = Alchemy without
              rewards (checked in tests_worlds.py)
  scr<n>      scrambled set-world with the cube's counts: for each axis, a random split of the states into two
              halves and a random one-to-one matching between them; the side-1 action moves side-0 states to
              their match, the side-0 action moves them back; states already on the side stay. Same stays share
              (0.5), partners, one-to-one moves and counts as the cube, but no shared cube (moves do not commute
              in general). Axes never share a matched pair, so at n = 2 the move graph is a 4-cycle like the
              2-cube and only the sides (edge directions) differ
  rand<n>     the cube's counts (2^n states, 2n actions), each action an independent random table: each state
              stays with probability 0.5, else goes to a random other state. No partners, no set semantics
  grid<R>x<C> bounded grid, actions N / S / E / W, a step into a wall stays
  ring<N>     ring, actions clockwise / counter-clockwise, never stays

Episodes: a stream of experiments. Length L uniform in 0..max_exp, max_exp = round(share * n_s * n_a). Each
experiment is a new (state, action) pair (random order, no repeats) except that with probability repeat_p
(and once something was shown) it repeats a pair already shown. Rewards: none.
"""
import numpy as np

import oracle as orc
from data import EV_EXP, EV_PAD, POTION_POOL, STONE_POOL


def _set_table(sigma, pmap, n):
    """table[a, s] for a set-bit n-cube; sigma: state -> corner, pmap: action -> signed axis (2 * axis + side)."""
    ns, na = 1 << n, 2 * n
    inv = np.argsort(sigma)
    T = np.zeros((na, ns), np.int64)
    for a in range(na):
        ax, d = int(pmap[a]) // 2, int(pmap[a]) % 2
        for s in range(ns):
            c = int(sigma[s])
            if (c >> ax) & 1 != d:
                c ^= 1 << ax
            T[a, s] = inv[c]
    return T


def _scr_table(rng, n):
    """Resampled until no two axes share a matched pair (as in the cube, whose axes share no edge); this also
    rules out identical actions, and at n = 2 forces the move graph to be a 4-cycle (code review)."""
    ns, na = 1 << n, 2 * n
    while True:
        T = np.tile(np.arange(ns), (na, 1))
        edges = []
        for ax in range(n):
            perm = rng.permutation(ns)
            side0, side1 = perm[: ns // 2], perm[ns // 2:]
            edges.append({frozenset((int(u), int(v))) for u, v in zip(side0, side1)})
            for u, v in zip(side0, side1):     # u on side 0, v on side 1, matched
                T[2 * ax + 1, u] = v           # side-1 action moves side-0 states over
                T[2 * ax, v] = u               # side-0 action moves them back
        if all(not (edges[i] & edges[j]) for i in range(n) for j in range(i + 1, n)):
            return T[rng.permutation(na)]      # action labels in random order


def _rand_table(rng, n):
    ns, na = 1 << n, 2 * n
    T = np.tile(np.arange(ns), (na, 1))
    for a in range(na):
        for s in range(ns):
            if rng.random() >= 0.5:
                T[a, s] = int(rng.choice([x for x in range(ns) if x != s]))
    return T


def _grid_table(R, C):
    ns = R * C
    T = np.zeros((4, ns), np.int64)
    for s in range(ns):
        r, c = divmod(s, C)
        for a, (dr, dc) in enumerate(((-1, 0), (1, 0), (0, 1), (0, -1))):
            rr, cc = r + dr, c + dc
            T[a, s] = rr * C + cc if 0 <= rr < R and 0 <= cc < C else s
    return T


def _ring_table(N):
    s = np.arange(N)
    return np.stack([(s + 1) % N, (s - 1) % N])


def make_world(rng, fam):
    if fam.startswith("cube"):
        n = int(fam[4:])
        T = _set_table(rng.permutation(1 << n), rng.permutation(2 * n), n)
    elif fam.startswith("scr"):
        T = _scr_table(rng, int(fam[3:]))
    elif fam.startswith("rand"):
        T = _rand_table(rng, int(fam[4:]))
    elif fam.startswith("grid"):
        R, C = (int(x) for x in fam[4:].split("x"))
        T = _grid_table(R, C)
    elif fam.startswith("ring"):
        T = _ring_table(int(fam[4:]))
    else:
        raise ValueError(fam)
    na, ns = T.shape
    p = rng.permutation(ns)                    # hide the state numbering of the generator
    T = np.argsort(p)[T[:, p]]                 # relabel: new state i = old state p[i]
    assert ns <= STONE_POOL and na <= POTION_POOL
    return {"fam": fam, "table": T, "n_s": ns, "n_a": na,
            "st": rng.choice(STONE_POOL, ns, replace=False), "pt": rng.choice(POTION_POOL, na, replace=False)}


def make_episode(rng, fam, share=0.4, repeat_p=0.0, max_exp=None):
    w = make_world(rng, fam)
    npairs = w["n_s"] * w["n_a"]
    mx = max_exp if max_exp is not None else int(round(share * npairs))
    L = int(rng.integers(0, mx + 1))
    order = rng.permutation(npairs)
    ev, shown, j = [], [], 0
    for _ in range(L):
        if shown and rng.random() < repeat_p:
            x = shown[int(rng.integers(len(shown)))]
        else:
            if j >= npairs:
                break
            x = int(order[j]); j += 1
            shown.append(x)
        ev.append((x // w["n_a"], x % w["n_a"]))
    w["events"] = ev
    w["max_exp"] = mx
    return w


def encode(ep):
    L = len(ep["events"])
    a = np.array([ep["st"][s] for s, _ in ep["events"]], np.int64)
    b = np.array([ep["pt"][p] for _, p in ep["events"]], np.int64)
    c = np.array([ep["st"][ep["table"][p, s]] for s, p in ep["events"]], np.int64)
    return np.full(L, EV_EXP), a, b, c


def batch_next(rng, fam, n, k=4, share=0.4, repeat_p=0.3):
    """Stage 1: at step t (after t events, 0-based) the targets are the outcomes of events t .. t+k-1.
    qmask[i, t, j] = 1 iff event t + j exists. Steps past the last event have no target."""
    eps = [make_episode(rng, fam, share, repeat_p) for _ in range(n)]
    T = max(1, max(len(e["events"]) for e in eps))
    out = {"typ": np.full((n, T), EV_PAD), "a": np.zeros((n, T), np.int64), "b": np.zeros((n, T), np.int64),
           "c": np.zeros((n, T), np.int64), "qs": np.zeros((n, T + 1, k), np.int64),
           "qp": np.zeros((n, T + 1, k), np.int64), "qy": np.zeros((n, T + 1, k), np.int64),
           "qmask": np.zeros((n, T + 1, k), bool)}
    for i, e in enumerate(eps):
        L = len(e["events"])
        if not L:
            continue
        out["typ"][i, :L], out["a"][i, :L], out["b"][i, :L], out["c"][i, :L] = encode(e)
        for t in range(L):
            for j in range(k):
                if t + j < L:
                    out["qs"][i, t, j] = out["a"][i, t + j]
                    out["qp"][i, t, j] = out["b"][i, t + j]
                    out["qy"][i, t, j] = out["c"][i, t + j]
                    out["qmask"][i, t, j] = True
    out["valid"] = out["qmask"].any(-1)
    return out, eps


def batch_teacher(rng, fam, n, n_query=4, share=None, max_exp=None, repeat_frac=0.0):
    """Stage 2 (Alchemy: fam cube3, max_exp 20 as data.MAX_EXP): no repeats in the stream; after every step
    (step 0 = before any event) n_query random (state, action) questions, target = true outcome; with
    repeat_frac, that share of the questions repeats a shown experiment (the easy start of stage a)."""
    eps = [make_episode(rng, fam, share if share is not None else 0.4, 0.0, max_exp) for _ in range(n)]
    T = max(1, max(len(e["events"]) for e in eps))
    out = {"typ": np.full((n, T), EV_PAD), "a": np.zeros((n, T), np.int64), "b": np.zeros((n, T), np.int64),
           "c": np.zeros((n, T), np.int64), "qs": np.zeros((n, T + 1, n_query), np.int64),
           "qp": np.zeros((n, T + 1, n_query), np.int64), "qy": np.zeros((n, T + 1, n_query), np.int64),
           "qmask": np.zeros((n, T + 1, n_query), bool)}
    for i, e in enumerate(eps):
        L = len(e["events"])
        if L:
            out["typ"][i, :L], out["a"][i, :L], out["b"][i, :L], out["c"][i, :L] = encode(e)
        s = rng.integers(0, e["n_s"], (T + 1, n_query))
        p = rng.integers(0, e["n_a"], (T + 1, n_query))
        if repeat_frac > 0:
            shown = []
            for t, ev in enumerate(e["events"]):
                shown.append(ev)
                pick = rng.random(n_query) < repeat_frac
                for q in np.flatnonzero(pick):
                    s[t + 1, q], p[t + 1, q] = shown[int(rng.integers(len(shown)))]
        out["qs"][i] = e["st"][s]
        out["qp"][i] = e["pt"][p]
        out["qy"][i] = e["st"][e["table"][p, s]]
        out["qmask"][i, :L + 1] = True
    out["valid"] = out["qmask"].any(-1)
    return out, eps


def stays_share(fam, n=200, seed=0):
    g = np.random.default_rng(seed)
    tot, st = 0, 0
    for _ in range(n):
        w = make_world(g, fam)
        st += int((w["table"] == np.arange(w["n_s"])[None]).sum())
        tot += w["table"].size
    return st / tot
