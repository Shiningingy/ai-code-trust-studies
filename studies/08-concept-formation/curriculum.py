"""Teaching curriculum for Study 08: levels 1-10 from the whole structure to the exam (Allen's design, 2027-01-01).

His words: "level 1, the facts is the effective potions + stones, given the model full episode with no noise ...
level 2 is episode minus one effective edge and ask for that missing edge etc. until the final level is like the
example question: no given closing, noise, multiple questions with some unknowns." Small sets (level 1 about 10
entries, level 2 about 20), each entry seen once. Level design beyond his endpoints: Claude's, see CURRICULUM.md.

Terms. A world = oracle.true_world (stone -> corner, potion -> signed axis). move = an experiment whose outcome is
another stone (24 per world, 2 per cube edge); stay = outcome is the same stone (24 per world), the "noise" of the
later levels. Every entry has 8 questions; each question carries
  truth  the true outcome stone (always filled)
  kind   shown (recall of a fact in the entry) | derived (reached by derive.py's rules) | elim (the oracle is certain,
         no local rule reaches it) | unknown (the facts do not fix it: several outcomes remain possible)
  rule, depth, prem   derive.py's first (shallowest) derivation: rule name, closure round, direct premises
Stones are 0-7 and potions 0-5 (episode indices); a trainer gives them fresh random tokens per entry.
Entry layout: {level, input: {facts, questions [[s, p] x 8]}, meta: {sigma, pmap, answers [per question]}}. Only
`input` may be shown to a model; `meta` holds the targets and the labels (kind and prem tell how to answer).
"""
import numpy as np

import derive
import oracle as orc

NQ = 8
SIZES = (10, 20, 40, 60, 100, 150, 200, 300, 400, 500)      # training entries per level 1..10 (total 1780)
NAMES = {1: "whole structure", 2: "one move hidden", 3: "one edge hidden", 4: "a few edges hidden, one step each",
         5: "moves hidden, chains of steps", 6: "stays added (noise)", 7: "half the experiments",
         8: "sparse, deeper answers", 9: "training-like", 10: "exam-like: no closed loop, unknowns"}


def world_from(sg, pm):
    sg, pm = np.asarray(sg), np.asarray(pm)
    T = np.array([[orc.outcome(sg, pm, s, p) for p in range(6)] for s in range(8)], np.int64)   # T[s, p]
    return sg, pm, T


def world(rng):
    return world_from(*orc.true_world(rng))


def moves_of(T):
    return [(s, p, int(T[s, p])) for s in range(8) for p in range(6) if T[s, p] != s]


def stays_of(T):
    return [(s, p, s) for s in range(8) for p in range(6) if T[s, p] == s]


def faces_of(T):
    """The 6 cube faces as sets of 4 stones (4-cycles of the move graph)."""
    nb = {s: {int(T[s, p]) for p in range(6) if T[s, p] != s} for s in range(8)}
    faces = set()
    for a in range(8):
        for b in nb[a]:
            for d in nb[a]:
                if b < d:
                    for c in nb[b] & nb[d]:
                        if c != a:
                            faces.add(frozenset((a, b, c, d)))
    assert len(faces) == 6
    return faces


def has_closed_face(facts, T):
    edges = {frozenset((s, o)) for s, _p, o in facts if o != s}
    return any(sum(1 for e in edges if e <= f) == 4 for f in faces_of(T))


class Labeller:
    def __init__(self):
        self.W = orc.Worlds()

    def label(self, facts, T):
        """Per experiment e = s * 6 + p: dict(kind, rule, depth, prem)."""
        b = orc.Belief(self.W)
        for s, p, o in facts:
            b.add_experiment(s, p, o)
        tb = self.W.table[b.idx]
        certain = tb.min(0) == tb.max(0)
        assert b.n_alive > 0 and all(tb[0, s * 6 + p] == T[s, p] or not certain[s * 6 + p]
                                     for s in range(8) for p in range(6))
        clo = derive.closure(facts)
        out = {}
        for s in range(8):
            for p in range(6):
                e = s * 6 + p
                if (s, p) in clo:
                    o, rule, prem, rnd = clo[(s, p)]
                    assert o == T[s, p] and certain[e], "rules must be sound"
                    kind = "shown" if rule == "SEEN" else "derived"
                    out[e] = dict(kind=kind, rule=rule, depth=int(rnd), prem=[list(x) for x in prem])
                elif certain[e]:
                    out[e] = dict(kind="elim", rule="ELIM", depth=None, prem=[])
                else:
                    out[e] = dict(kind="unknown", rule="OPEN", depth=None, prem=[])
        return out


def deep(q):
    return q["kind"] == "elim" or (q["kind"] == "derived" and q["depth"] >= 2)


def _pick(rng, pool, k):
    pool = list(pool)
    return [pool[i] for i in rng.permutation(len(pool))[:k]]


def make(rng, level, lab):
    """One entry of the level, or None (rejected; the caller draws again)."""
    sg, pm, T = world(rng)
    mv, st = moves_of(T), stays_of(T)
    ex = lambda f: f[0] * 6 + f[1]                                       # noqa: E731
    if level == 1:
        facts, targets = mv, []
    elif level == 2:
        h = _pick(rng, mv, 1)
        facts, targets = [f for f in mv if f not in h], h
    elif level in (3, 4):
        k = 1 if level == 3 else int(rng.integers(2, 4))
        edges = _pick(rng, {frozenset((s, o)) for s, _p, o in mv}, k)
        h = [f for f in mv if frozenset((f[0], f[2])) in edges]
        facts, targets = [f for f in mv if f not in h], h
    elif level == 5:
        h = _pick(rng, mv, int(rng.integers(5, 9)))
        facts, targets = [f for f in mv if f not in h], h
    elif level == 6:
        h = _pick(rng, mv, int(rng.integers(4, 7)))
        extra = _pick(rng, st, int(rng.integers(4, 11)))
        facts, targets = [f for f in mv if f not in h] + extra, h
    else:
        n = {7: (22, 30), 8: (12, 20), 9: (8, 20), 10: (6, 12)}[level]
        allx = mv + st
        facts, targets = _pick(rng, allx, int(rng.integers(n[0], n[1] + 1))), []
        if level == 10 and has_closed_face(facts, T):
            return None
    L = lab.label(facts, T)
    shown = {ex(f) for f in facts}
    if level <= 6:
        tq = [ex(f) for f in targets]
        if level == 6:                                                   # add unshown stays as questions
            tq += _pick(rng, [ex(f) for f in st if ex(f) not in shown], NQ - len(tq))
        if any(L[e]["kind"] != "derived" for e in tq):
            return None
        if level == 4 and any(L[e]["depth"] != 1 for e in tq):
            return None
        if level == 5 and max(L[e]["depth"] for e in tq) < 2:
            return None
        qs = tq + _pick(rng, sorted(shown), NQ - len(tq))                 # recall questions fill up to 8
    else:
        uns = [e for e in range(48) if e not in shown]
        if level == 7:
            pool = [e for e in uns if L[e]["kind"] == "derived" and L[e]["depth"] <= 2]
        elif level in (8, 9):
            pool = [e for e in uns if L[e]["kind"] in ("derived", "elim")]
        else:
            pool = uns
        if len(pool) < NQ:
            return None
        qs = _pick(rng, pool, NQ)
        if level == 8 and sum(deep(L[e]) for e in qs) < 3:
            return None
        if level == 10 and not (any(L[e]["kind"] == "unknown" for e in qs) and any(deep(L[e]) for e in qs)):
            return None
    assert len(qs) == NQ and len(set(qs)) == NQ
    qs = [qs[i] for i in rng.permutation(NQ)]                          # review: no position shortcut
    facts = [list(map(int, facts[i])) for i in rng.permutation(len(facts))]
    return dict(level=level,
                input=dict(facts=facts, questions=[[e // 6, e % 6] for e in qs]),     # all a model may see
                meta=dict(sigma=[int(x) for x in sg], pmap=[int(x) for x in pm],
                          answers=[dict(truth=int(T[e // 6, e % 6]), **L[e]) for e in qs]))


def render(entry, stones=("ash", "bell", "cup", "drum", "egg", "fern", "gem", "harp"), unknown_word="unknown"):
    """Plain text of one entry, for reading (not the training format)."""
    st = lambda i: stones[i]                                            # noqa: E731
    lines = ["Level %d (%s). Facts:" % (entry["level"], NAMES[entry["level"]])]
    lines += ["  %s + p%d -> %s" % (st(s), p + 1, st(o)) for s, p, o in entry["input"]["facts"]]
    lines.append("Questions (answer | kind, rule, depth):")
    for k, ((qs_, qp_), a) in enumerate(zip(entry["input"]["questions"], entry["meta"]["answers"])):
        q = dict(a, s=qs_, p=qp_)
        ans = st(q["truth"]) + ("" if q["kind"] != "unknown" else " (true; label: %s)" % unknown_word)
        lines.append("  Q%d. %s + p%d -> %s | %s %s %s" % (k + 1, st(q["s"]), q["p"] + 1, ans, q["kind"], q["rule"],
                                                          "" if q["depth"] is None else q["depth"]))
    return "\n".join(lines)
