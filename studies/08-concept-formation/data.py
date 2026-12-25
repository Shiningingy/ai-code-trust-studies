"""Episodes for Study 08 stage (a): arbitrary symbols, events arriving one at a time.

One episode = one random world (oracle.true_world: stone -> corner, potion -> signed axis)
written with fresh random tokens: the 8 stones get 8 of STONE_POOL token ids, the 6
potions 6 of POTION_POOL, the 4 reward levels 4 of REWARD_POOL. Token ids carry no
meaning across episodes.

Events, in random order, up to MAX_EXP experiments:
  experiment  (stone, potion, outcome stone); outcome = the same stone if nothing happens
  reward      (stone, reward token) -- reward condition per episode: none / some / all
Each experiment is one of the 48 (stone, potion) pairs, drawn without repetition, so
"nothing happens" outcomes appear as well as moves.

Training target after every event: the outcome of random query experiments, as the
token of the true resulting stone (decision 4: true outcomes only, no "unknown" label).
"""
import numpy as np

import oracle as orc

STONE_POOL, POTION_POOL, REWARD_POOL = 24, 16, 8
MAX_EXP = 20            # the informative window: random order needs about 12 on average
REWARD_CONDS = ("none", "some", "all")
EV_EXP, EV_REW, EV_PAD = 0, 1, 2


def fixed_world(seed):
    """One chemistry with fixed symbols, for the sanity check (07_fixed_world_check.py)."""
    r = np.random.default_rng(seed)
    sigma, pmap = orc.true_world(r)
    return {"sigma": sigma, "pmap": pmap, "st": r.choice(STONE_POOL, 8, replace=False),
            "pt": r.choice(POTION_POOL, 6, replace=False), "rt": r.choice(REWARD_POOL, 4, replace=False)}


def make_episode(rng, max_exp=MAX_EXP, reward_cond=None, fixed=None):
    if fixed is None:
        sigma, pmap = orc.true_world(rng)
        st = rng.choice(STONE_POOL, 8, replace=False)       # token of stone i
        pt = rng.choice(POTION_POOL, 6, replace=False)      # token of potion p
        rt = rng.choice(REWARD_POOL, 4, replace=False)      # token of reward level l
    else:
        sigma, pmap, st, pt, rt = (fixed[k] for k in ("sigma", "pmap", "st", "pt", "rt"))
    n_exp = int(rng.integers(0, max_exp + 1))
    exps = rng.permutation(48)[:n_exp]
    events = [(EV_EXP, int(e) // 6, int(e) % 6) for e in exps]
    cond = reward_cond or REWARD_CONDS[int(rng.integers(3))]
    if cond != "none":
        k = 8 if cond == "all" else int(rng.integers(1, 8))
        events += [(EV_REW, int(s), -1) for s in rng.choice(8, k, replace=False)]
    order = rng.permutation(len(events))
    events = [events[i] for i in order]
    return {"sigma": sigma, "pmap": pmap, "st": st, "pt": pt, "rt": rt, "cond": cond, "events": events}


def encode(ep):
    """Event list -> arrays of token ids: type, a (stone), b (potion or reward token), c (outcome)."""
    T = len(ep["events"])
    typ = np.full(T, EV_PAD)
    a = np.zeros(T, np.int64)
    b = np.zeros(T, np.int64)
    c = np.zeros(T, np.int64)
    for t, (kind, s, p) in enumerate(ep["events"]):
        typ[t] = kind
        a[t] = ep["st"][s]
        if kind == EV_EXP:
            b[t] = ep["pt"][p]
            c[t] = ep["st"][orc.outcome(ep["sigma"], ep["pmap"], s, p)]
        else:
            b[t] = ep["rt"][orc.level(ep["sigma"], s)]
    return typ, a, b, c


def batch(rng, n, n_query=4, max_exp=MAX_EXP, repeat_frac=0.0, fixed=None, return_eps=False):
    """A training batch. Events padded to the longest episode; a query block after every
    event step (and one before the first event, step 0).
    repeat_frac: share of queries (once an experiment has been shown) that repeat one of
    the experiments already shown -- an easy start (recall before inference); targets are
    still the true outcomes."""
    eps = [make_episode(rng, max_exp, fixed=fixed) for _ in range(n)]
    T = max(1, max(len(e["events"]) for e in eps))
    typ = np.full((n, T), EV_PAD)
    a = np.zeros((n, T), np.int64)
    b = np.zeros((n, T), np.int64)
    c = np.zeros((n, T), np.int64)
    qs = np.zeros((n, T + 1, n_query), np.int64)    # query stone token
    qp = np.zeros((n, T + 1, n_query), np.int64)    # query potion token
    qy = np.zeros((n, T + 1, n_query), np.int64)    # target: outcome stone token
    valid = np.zeros((n, T + 1), bool)              # step exists for this episode
    for i, ep in enumerate(eps):
        L = len(ep["events"])
        if L:
            typ[i, :L], a[i, :L], b[i, :L], c[i, :L] = encode(ep)
        valid[i, :L + 1] = True
        s = rng.integers(0, 8, (T + 1, n_query))
        p = rng.integers(0, 6, (T + 1, n_query))
        if repeat_frac > 0:
            shown = []
            for t, (kind, s_, p_) in enumerate(ep["events"]):
                if kind == EV_EXP:
                    shown.append((s_, p_))
                if shown:
                    pick = rng.random(n_query) < repeat_frac
                    for q in np.flatnonzero(pick):
                        s[t + 1, q], p[t + 1, q] = shown[int(rng.integers(len(shown)))]
        qs[i] = ep["st"][s]
        qp[i] = ep["pt"][p]
        out = np.vectorize(lambda s_, p_: orc.outcome(ep["sigma"], ep["pmap"], s_, p_))(s, p)
        qy[i] = ep["st"][out]
    out = {"typ": typ, "a": a, "b": b, "c": c, "qs": qs, "qp": qp, "qy": qy, "valid": valid}
    return (out, eps) if return_eps else out


def probe_set(W, rng, n, max_exp=MAX_EXP):
    """Fixed episodes with oracle labels after every step (step 0 = before any event).
    Labels per step: outcome distribution for all 48 experiments over the 8 stones,
    the set of stones seen so far, and concept statistics for later probes."""
    p0 = orc.Belief(W)
    p0_out, p0_par, p0_dist, p0_lev = p0.outcome_probs(), p0.partner_probs(), p0.distance_probs(), p0.level_probs()
    eps, labels = [], []
    for _ in range(n):
        ep = make_episode(rng, max_exp)
        b = orc.Belief(W)
        seen = np.zeros(8, bool)
        lab = [{"outcome": p0_out, "partner": p0_par, "distance": p0_dist, "level": p0_lev,
                "seen": seen.copy(), "n_alive": b.n_alive}]
        for kind, s, p in ep["events"]:
            seen[s] = True
            if kind == EV_EXP:
                o = orc.outcome(ep["sigma"], ep["pmap"], s, p)
                b.add_experiment(s, p, o)
                seen[o] = True
            else:
                # the oracle only uses equality of symbols, so the level index serves as the label
                b.add_reward(s, orc.level(ep["sigma"], s))
            lab.append({"outcome": b.outcome_probs(), "partner": b.partner_probs(),
                        "distance": b.distance_probs(), "level": b.level_probs(),
                        "seen": seen.copy(), "n_alive": b.n_alive})
        eps.append(ep)
        labels.append(lab)
    return eps, labels
