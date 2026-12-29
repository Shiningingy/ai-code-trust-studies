"""Derivations in a small grammar: how a certain answer follows from shown experiments (Study 08 step 2a).

Zili Luo's request (2026-12-25): the translator should not produce fluent language, but a rough,
human-checkable account of its thinking, e.g. for the question "? p s":
    p1,s1 -> s2 ; p2,s2 -> s3 ; therefore p,s -> s3

A derivation is a list of lines (stone, potion, outcome, rule), each following from the shown
experiments and the lines above it, ending in the answer. Rules (all sound in every Alchemy world;
stones and potions are episode indices here, the model works with their random tokens):

  SEEN    the experiment was shown in the episode
  STAYS   x + p -> y with y != x gives y + p -> y (a potion never moves the stone it produced)
  UNDO    p and q are partners (some x + p -> y and y + q -> x were shown or derived);
          then every move a + p -> b gives b + q -> a
  PSTAY   ... and a + q -> a (a stone moved by p is already on q's side)
  SQUARE  A + p1 -> B, B + p2 -> C, A + p2 -> D (all moves) give D + p1 -> C (the cube's squares:
          two potions on different axes commute)
  CNT_S   a stone is moved by exactly 3 potions (one per axis): once 3 are known, every other
          potion leaves it where it is
  CNT_P   a potion moves exactly 4 stones: once 4 are known, it leaves every other stone
  SIDE    A + p -> A (p leaves A) and A + r -> C, with r neither p nor p's partner (known from a
          stone both move, or from a partner found elsewhere) give C + p -> C (r changes another
          axis, so C is on the same side of p's axis as A)
  PAIR    once the 4 stones p leaves in place are known, p moves the other 4 into them one-to-one;
          when 3 of those moves are known, the last is forced

Rules are applied in rounds until nothing new follows; each fact keeps the first (shallowest)
derivation found. Answers the oracle is certain of that these rules do not reach are marked ELIM
(fixed by the whole structure, no short local account); answers the oracle is not certain of: OPEN.
Rewards are not used.
"""
RULES = ("SEEN", "STAYS", "UNDO", "PSTAY", "SQUARE", "CNT_S", "CNT_P", "SIDE", "PAIR")


def closure(facts, only=None, n_s=8, n_a=6):
    """facts: iterable of (s, p, o) shown. Returns dict (s, p) -> (o, rule, premises, round).
    only: apply just this rule, one round (used by check).
    n_s, n_a: states and actions of a set-bit cube (default Alchemy 8 / 6; 2-cube 4 / 4, 4-cube 16 / 8),
    used by the counting rules (n_a / 2 moves per stone, n_s / 2 stones per potion) and PAIR."""
    known = {}
    for s, p, o in facts:
        known[(s, p)] = (o, "SEEN", (), 0)
    rnd = 0
    while True:
        rnd += 1
        new = {}

        def add(key, o, rule, prem):
            if only is not None and rule != only:
                return
            if key not in known and key not in new:
                new[key] = (o, rule, tuple(prem), rnd)

        moves = [(s, p, v[0]) for (s, p), v in known.items() if v[0] != s]
        # STAYS
        for s, p, o in moves:
            add((o, p), o, "STAYS", [(s, p)])
        # partners
        partner = {}
        for s, p, o in moves:
            for s2, q, o2 in moves:
                if q != p and s2 == o and o2 == s and p not in partner:
                    partner[p] = (q, (s, p), (s2, q))
        for s, p, o in moves:
            if p in partner:
                q, f1, f2 = partner[p]
                prem = [(s, p)] + [f for f in (f1, f2) if f != (s, p)]
                add((o, q), s, "UNDO", prem)
                add((s, q), s, "PSTAY", prem)
        # SQUARE
        by_stone = {}
        for s, p, o in moves:
            by_stone.setdefault(s, []).append((p, o))
        mv = {(s, p): o for s, p, o in moves}
        for A, outs in by_stone.items():
            for p1, B in outs:
                for p2, D in outs:
                    if p2 == p1:
                        continue
                    C = mv.get((B, p2))
                    if C is not None and C != B:
                        add((D, p1), C, "SQUARE", [(A, p1), (B, p2), (A, p2)])
        # CNT_S
        for s, outs in by_stone.items():
            if len(outs) >= n_a // 2:
                prem = [(s, p) for p, _ in outs[:n_a // 2]]
                for r in range(n_a):
                    if all(r != p for p, _ in outs):
                        add((s, r), s, "CNT_S", prem)
        # CNT_P
        by_potion = {}
        for s, p, o in moves:
            by_potion.setdefault(p, []).append(s)
        for p, ss in by_potion.items():
            if len(ss) >= n_s // 2:
                prem = [(s, p) for s in ss[:n_s // 2]]
                for x in range(n_s):
                    if x not in ss:
                        add((x, p), x, "CNT_P", prem)
        # SIDE
        def not_partner(p, r):
            for x, outs in by_stone.items():
                ps = {q for q, _ in outs}
                if p in ps and r in ps:
                    return [(x, p), (x, r)]
            for a, b in ((p, r), (r, p)):
                if a in partner and partner[a][0] != b:
                    return [partner[a][1], partner[a][2]]
            return None
        stays = [(s, p) for (s, p), v in known.items() if v[0] == s]
        for A, p in stays:
            for r, C in by_stone.get(A, []):
                if r != p and (C, p) not in known and (C, p) not in new:
                    npe = not_partner(p, r)
                    if npe is not None:
                        add((C, p), C, "SIDE", [(A, p), (A, r)] + [f for f in npe if f not in ((A, p), (A, r))])
        # PAIR
        for p in range(n_a):
            R = [y for y in range(n_s) if known.get((y, p), (None,))[0] == y]
            if len(R) != n_s // 2:
                continue
            movers = [x for x in range(n_s) if x not in R]
            done = {x: mv[(x, p)] for x in movers if (x, p) in mv}
            free_m = [x for x in movers if x not in done]
            free_t = [y for y in R if y not in done.values()]
            if len(free_m) == 1 and len(free_t) == 1:
                add((free_m[0], p), free_t[0], "PAIR", [(y, p) for y in R] + [(x, p) for x in done])
        if not new or only is not None:
            known.update(new)
            return known
        known.update(new)


def proof(known, key):
    """Lines (s, p, o, rule) deriving key, premises first, in derivation order."""
    seen, order = set(), []

    def visit(k):
        if k in seen:
            return
        seen.add(k)
        for pk in known[k][2]:
            visit(pk)
        order.append(k)
    visit(key)
    pos = {k: j for j, k in enumerate(order)}
    order.sort(key=lambda k: (known[k][3], pos[k]))
    return [(k[0], k[1], known[k][0], known[k][1]) for k in order]


def explain(facts, s, p, certain, max_lines=12):
    """Derivation for question (s, p): (kind, lines). kind = 'proof' | 'ELIM' | 'OPEN'."""
    if not certain:
        return "OPEN", []
    known = closure(facts)
    if (s, p) not in known:
        return "ELIM", []
    lines = proof(known, (s, p))
    if len(lines) > max_lines:
        return "ELIM", []
    return "proof", lines


def check(lines, shown, answer=None):
    """Is every line valid given the shown experiments (dict (s, p) -> o) and the lines above it,
    and does the last line answer the question? A line is valid if it was shown (SEEN) or if its
    stated rule gives it in one step from the lines above. Returns (all_valid, n_valid_lines)."""
    known = {}
    n_ok = 0
    for s, p, o, rule in lines:
        if rule == "SEEN":
            ok = shown.get((s, p)) == o
        else:
            ok = closure_one_rule([(a, b, c) for (a, b), c in known.items()], rule).get((s, p)) == o
        n_ok += ok
        known[(s, p)] = o
    valid = n_ok == len(lines) and len(lines) > 0
    if answer is not None and lines:
        valid = valid and lines[-1][2] == answer
    return valid, n_ok


def closure_one_rule(facts, rule):
    """One round of a single rule (used by check)."""
    known = {(s, p): o for s, p, o in facts}
    out = {}
    moves = [(s, p, o) for (s, p), o in known.items() if o != s]
    if rule == "STAYS":
        for s, p, o in moves:
            out[(o, p)] = o
    elif rule in ("UNDO", "PSTAY"):
        for s, p, o in moves:
            for s2, q, o2 in moves:
                if q != p and s2 == o and o2 == s:
                    for a, b_, c in moves:
                        if b_ == p:
                            out[(c, q) if rule == "UNDO" else (a, q)] = a
    elif rule == "SQUARE":
        mv = {(s, p): o for s, p, o in moves}
        for A, p1, B in moves:
            for A2, p2, D in moves:
                if A2 == A and p2 != p1 and (B, p2) in mv:
                    out[(D, p1)] = mv[(B, p2)]
    elif rule == "CNT_S":
        for s in range(8):
            ps = [p for (a, p, o) in moves if a == s]
            if len(ps) >= 3:
                for r in range(6):
                    if r not in ps:
                        out[(s, r)] = s
    elif rule == "CNT_P":
        for p in range(6):
            ss = [a for (a, b, o) in moves if b == p]
            if len(ss) >= 4:
                for x in range(8):
                    if x not in ss:
                        out[(x, p)] = x
    elif rule in ("SIDE", "PAIR"):
        for k, v in closure(facts, only=rule).items():
            if v[1] == rule:
                out[k] = v[0]
    return out
