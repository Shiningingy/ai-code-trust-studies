"""Exact oracle for Alchemy with arbitrary symbols (Study 08).

A world = where each of the 8 stone symbols sits on the cube (sigma: stone -> corner)
and which signed axis each of the 6 potion symbols moves along (pi: potion -> signed
axis). Reward symbols are 4 arbitrary tokens for the 4 levels; their mapping is not a
stored part of a world but checked for consistency (see add_reward).

Corners are 3-bit numbers: bit a = 1 means coordinate +1 on axis a. A potion on
signed axis k = 2a + d (d = 0: towards -1, d = 1: towards +1) changes a stone at corner
c only if bit a of c is not already at that side, and then flips bit a; otherwise the
stone is unchanged ("nothing happens"). Reward level of a stone = number of +1
coordinates (0..3 = -3, -1, +1, +15), as in dm_alchemy (latent sum).

Relabelling the three axes (6 ways) changes no observation, so pi is kept only in a
canonical axis order: 720 / 6 = 120 potion maps. Worlds kept: 40,320 x 120 = 4,838,400.
Each stands for 6 equally likely (sigma, pi) pairs, so worlds are equally likely.
Flipping an axis also changes no transition, only reward levels: without reward
information, worlds come in groups of 8 that cannot be told apart.
"""
import itertools

import numpy as np

N_STONES, N_POTIONS = 8, 6
N_EXP = N_STONES * N_POTIONS          # experiments: (stone, potion), index s * 6 + p


def canonical_potion_maps():
    """All pi (potion -> signed axis) with axes ordered by their smallest potion index."""
    maps = []
    for perm in itertools.permutations(range(6)):
        axis = [k // 2 for k in perm]
        first = [min(p for p in range(6) if axis[p] == a) for a in range(3)]
        if first == sorted(first):
            maps.append(perm)
    assert len(maps) == 120
    return np.array(maps, np.int8)


class Worlds:
    """All worlds with their outcome tables, built once (about 30 s, about 300 MB)."""

    def __init__(self):
        sig = np.array(list(itertools.permutations(range(8))), np.int8)   # (40320, 8) stone -> corner
        inv = np.argsort(sig, axis=1).astype(np.int8)                     # corner -> stone
        pis = canonical_potion_maps()                                     # (120, 6) potion -> signed axis
        ns, npi = len(sig), len(pis)
        self.n = ns * npi
        self.sigma, self.pi = sig, pis
        self.n_pi = npi
        table = np.empty((ns, npi, N_STONES, N_POTIONS), np.int8)
        for j, pmap in enumerate(pis):
            for p in range(6):
                a, d = int(pmap[p]) // 2, int(pmap[p]) % 2
                bit = (sig >> a) & 1
                moves = bit != d
                newc = np.where(moves, sig ^ (1 << a), sig)
                table[:, j, :, p] = np.take_along_axis(inv, newc.astype(np.int64), 1)
        self.table = table.reshape(self.n, N_EXP)                          # outcome stone per experiment
        pc = np.array([bin(c).count("1") for c in range(8)], np.int8)
        self.level_sigma = pc[sig]                                         # (40320, 8)

    def sigma_index(self, idx):
        return idx // self.n_pi

    def pi_index(self, idx):
        return idx % self.n_pi


class Belief:
    """The set of worlds consistent with what one episode has shown so far."""

    def __init__(self, worlds):
        self.W = worlds
        self.idx = np.arange(worlds.n, dtype=np.int64)
        self.rewards = []            # (stone, reward symbol) seen

    def copy(self):
        b = Belief.__new__(Belief)
        b.W, b.idx, b.rewards = self.W, self.idx.copy(), list(self.rewards)
        return b

    def add_experiment(self, s, p, outcome):
        self.idx = self.idx[self.W.table[self.idx, s * N_POTIONS + p] == outcome]

    def add_reward(self, s, r):
        """Stone s shows reward symbol r. Same symbol = same level, different symbol =
        different level (the symbol-to-level map is a bijection, otherwise unknown)."""
        lev = self.W.level_sigma[self.W.sigma_index(self.idx)]
        keep = np.ones(len(self.idx), bool)
        for s2, r2 in self.rewards:
            keep &= (lev[:, s] == lev[:, s2]) if r2 == r else (lev[:, s] != lev[:, s2])
        self.idx = self.idx[keep]
        self.rewards.append((s, r))

    @property
    def n_alive(self):
        return len(self.idx)

    def outcome_probs(self):
        """(48, 8): probability of each outcome stone for every experiment."""
        t = self.W.table[self.idx].astype(np.int64)                       # (m, 48)
        out = np.zeros((N_EXP, N_STONES))
        for e in range(N_EXP):
            out[e] = np.bincount(t[:, e], minlength=N_STONES)
        return out / len(self.idx)

    def partner_probs(self):
        """(6, 6): probability that potion q undoes potion p (same axis, other side)."""
        pk = self.W.pi[self.W.pi_index(self.idx)].astype(np.int64)        # (m, 6) signed axes
        out = np.zeros((6, 6))
        for p in range(6):
            for q in range(6):
                if q != p:
                    out[p, q] = np.mean(pk[:, q] == (pk[:, p] ^ 1))
        return out

    def distance_probs(self):
        """(8, 8, 4): probability of each cube distance (0..3 axes apart) between stones."""
        sg = self.W.sigma[self.W.sigma_index(self.idx)].astype(np.int64)  # (m, 8) corners
        pc = np.array([bin(c).count("1") for c in range(8)])
        out = np.zeros((8, 8, 4))
        for s in range(8):
            for t in range(8):
                d = pc[sg[:, s] ^ sg[:, t]]
                out[s, t] = np.bincount(d, minlength=4) / len(d)
        return out

    def level_probs(self):
        """(8, 4): probability of each reward level per stone (only informative once
        reward symbols have been seen)."""
        lev = self.W.level_sigma[self.W.sigma_index(self.idx)].astype(np.int64)
        return np.stack([np.bincount(lev[:, s], minlength=4) / len(lev) for s in range(8)])


def entropy_bits(p, axis=-1):
    q = np.where(p > 0, p, 1)
    return -(p * np.log2(q)).sum(axis)


def true_world(rng):
    """A random world as (sigma, signed axis per potion), uniformly over all 40,320 x 720."""
    return rng.permutation(8), rng.permutation(6)


def outcome(sigma, pmap, s, p):
    c = int(sigma[s])
    a, d = int(pmap[p]) // 2, int(pmap[p]) % 2
    if (c >> a) & 1 != d:
        c ^= 1 << a
    return int(np.where(sigma == c)[0][0])


def level(sigma, s):
    return bin(int(sigma[s])).count("1")
