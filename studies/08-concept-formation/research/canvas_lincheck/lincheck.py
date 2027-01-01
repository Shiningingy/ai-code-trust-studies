import sys
import numpy as np
sys.path.insert(0, r"G:\PhD-Prototype-s08\studies\08-concept-formation")
import oracle as orc
import derive

rng = np.random.default_rng(0)
NS, NA = 8, 6


def rowspace_implied(moves, s, p, o):
    # variables: P[0..7], V[0..5] (one coordinate; coordinates separate)
    rows = []
    for (a, b, c) in moves:
        r = np.zeros(NS + NA); r[c] += 1; r[a] -= 1; r[NS + b] -= 1; rows.append(r)
    t = np.zeros(NS + NA); t[o] += 1; t[s] -= 1; t[NS + p] -= 1
    if not rows:
        return False
    A = np.array(rows)
    r1 = np.linalg.matrix_rank(A); r2 = np.linalg.matrix_rank(np.vstack([A, t]))
    return r1 == r2


def solve(moves, z0, mu, k=3):
    # z = (P 8xk, V 6xk); minimise ||z-z0||^2 + mu sum ||P[o]-P[s]-V[p]||^2
    n = NS + NA
    L = np.zeros((n, n))
    for (a, b, c) in moves:
        r = np.zeros(n); r[c] += 1; r[a] -= 1; r[NS + b] -= 1
        L += np.outer(r, r)
    return np.linalg.solve(np.eye(n) + mu * L, z0)


stats = {}
sq = {"mu": [], "ok": [], "ratio": []}
for ep_i in range(1500):
    sigma, pmap = orc.true_world(rng)
    n = int(rng.integers(1, 21))
    exps = rng.permutation(48)[:n]
    shown = [(int(e) // 6, int(e) % 6, orc.outcome(sigma, pmap, int(e) // 6, int(e) % 6)) for e in exps]
    moves_sh = [f for f in shown if f[2] != f[0]]
    known = derive.closure(shown)
    moves_all = [(s, p, v[0]) for (s, p), v in known.items() if v[0] != s]
    for (s, p), (o, rule, prem, rnd) in known.items():
        if rule == "SEEN" or o == s:
            continue
        d = stats.setdefault(rule, [0, 0, 0])
        d[0] += 1
        d[1] += rowspace_implied(moves_sh, s, p, o)
        d[2] += rowspace_implied([m for m in moves_all if (m[0], m[1]) != (s, p)], s, p, o)
        if rule in ("SQUARE", "UNDO", "PAIR"):
            z0 = rng.normal(size=(NS + NA, 3))
            for mu in (1.0, 10.0, 100.0):
                z = solve(moves_sh, z0, mu)
                P, V = z[:NS], z[NS:]
                t = P[s] + V[p]
                dist = ((P - t) ** 2).sum(1); dist[s] = np.inf
                key = (rule, mu)
                e = stats.setdefault(key, [0, 0])
                e[0] += 1; e[1] += int(dist.argmin() == o)

for k, v in stats.items():
    if isinstance(k, str):
        print(f"{k:8s} n={v[0]:6d} implied by shown moves {v[1]/v[0]:.3f}  by shown+derived moves {v[2]/v[0]:.3f}")
for k, v in sorted((k, v) for k, v in stats.items() if not isinstance(k, str)):
    print(k, f"nearest stone correct {v[1]/v[0]:.3f} (n={v[0]})")

# stays questions: target landing on a stone? (using true cube coords = ideal drawing)
cnt = [0, 0]
for _ in range(2000):
    sigma, pmap = orc.true_world(rng)
    P = np.array([[(sigma[i] >> b) & 1 for b in range(3)] for i in range(8)], float)
    V = np.zeros((6, 3))
    for q in range(6):
        a, d = pmap[q] // 2, pmap[q] % 2
        V[q, a] = 1 if d == 1 else -1
    s, p = rng.integers(8), rng.integers(6)
    o = orc.outcome(sigma, pmap, s, p)
    if o == s:
        t = P[s] + V[p]
        dm = ((P - t) ** 2).sum(1).min()
        cnt[0] += 1; cnt[1] += dm < 1e-9
print("stays questions, ideal drawing: target on a stone", cnt[1], "/", cnt[0])
