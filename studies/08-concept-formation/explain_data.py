"""Translator sequences for step 2a: the grammar, its vocabulary, and training examples (see derive.py).

Vocabulary (one id space): stone tokens [0, STONE_POOL), potion tokens [STONE_POOL, +POTION_POOL),
then specials: BOS EOS EQ NOPROOF and one id per rule.

A sequence for question "? p s" (s, p = the episode's random tokens):
    s p BOS  s1 p1 o1 RULE1  s2 p2 o2 RULE2 ...  EQ answer EOS
or, when the rules give no proof of at most 12 lines (certain-by-structure and open questions are
merged, because the oracle is too slow to run on every training batch):
    s p BOS  NOPROOF EQ answer EOS
answer = the true outcome stone token. The loss covers every token after BOS.
"""
import numpy as np

import derive as DV
import oracle as orc
from data import EV_EXP, POTION_POOL, STONE_POOL

SPECIALS = ["BOS", "EOS", "EQ", "NOPROOF"] + list(DV.RULES)
N_SPECIAL = len(SPECIALS)
MAX_LINES = 12
MAX_LEN = 3 + 4 * MAX_LINES + 3 + 2          # prompt + lines + EQ answer EOS, with room
V = STONE_POOL + POTION_POOL + N_SPECIAL


def tok(name):
    return STONE_POOL + POTION_POOL + SPECIALS.index(name)


def facts_after(ep, t):
    """Experiments (s, p, o) among the first t events, episode indices."""
    out = []
    for kind, s, p in ep["events"][:t]:
        if kind == EV_EXP:
            out.append((s, p, orc.outcome(ep["sigma"], ep["pmap"], s, p)))
    return out


def target(ep, known, s, p):
    """Token ids after BOS for question (s, p), given the closure `known` of the shown facts."""
    st, pt = ep["st"], ep["pt"]
    ans = int(st[orc.outcome(ep["sigma"], ep["pmap"], s, p)])
    lines = DV.proof(known, (s, p)) if (s, p) in known else None
    if lines is None or len(lines) > MAX_LINES:
        return [tok("NOPROOF"), tok("EQ"), ans, tok("EOS")]
    ids = []
    for a, b, c, rule in lines:
        ids += [int(st[a]), STONE_POOL + int(pt[b]), int(st[c]), tok(rule)]
    return ids + [tok("EQ"), ans, tok("EOS")]


def batch(eps, rng, n_ep=32, n_q=4, p_reached=0.5, p_shown=0.2):
    """Translator examples for the first n_ep episodes of a training batch: one random step each,
    n_q questions (a share from those the rules reach but that were not shown, a share shown,
    the rest random). Returns numpy arrays (tr_ep, tr_t, tr_in, tr_tgt, tr_mask)."""
    rows = []
    for i, ep in enumerate(eps[:n_ep]):
        t = int(rng.integers(0, len(ep["events"]) + 1))
        facts = facts_after(ep, t)
        known = DV.closure(facts)
        shown = [(s, p) for s, p, _ in facts]
        reached = [k for k in known if k not in set(shown)]
        for _ in range(n_q):
            u = rng.random()
            if u < p_reached and reached:
                s, p = reached[int(rng.integers(len(reached)))]
            elif u < p_reached + p_shown and shown:
                s, p = shown[int(rng.integers(len(shown)))]
            else:
                s, p = int(rng.integers(8)), int(rng.integers(6))
            seq = [int(ep["st"][s]), STONE_POOL + int(ep["pt"][p]), tok("BOS")] + target(ep, known, s, p)
            rows.append((i, t, seq))
    L = max(len(r[2]) for r in rows) - 1
    N = len(rows)
    tr_in = np.full((N, L), tok("EOS"), np.int64)
    tr_tgt = np.full((N, L), tok("EOS"), np.int64)
    tr_mask = np.zeros((N, L), bool)
    for j, (_, _, seq) in enumerate(rows):
        n = len(seq) - 1
        tr_in[j, :n] = seq[:-1]
        tr_tgt[j, :n] = seq[1:]
        tr_mask[j, 2:n] = True                   # predict every token after BOS
    return {"tr_ep": np.array([r[0] for r in rows]), "tr_t": np.array([r[1] for r in rows]),
            "tr_in": tr_in, "tr_tgt": tr_tgt, "tr_mask": tr_mask}


def parse(ids, ep):
    """Generated ids (after BOS) -> (kind, lines in episode indices, answer stone index or None).
    kind: 'proof', 'NOPROOF' or 'malformed'."""
    s_of = {int(t): i for i, t in enumerate(ep["st"])}
    p_of = {int(t): i for i, t in enumerate(ep["pt"])}
    rule_of = {tok(r): r for r in DV.RULES}
    ids = [int(x) for x in ids]
    j, lines = 0, []
    if ids and ids[0] == tok("NOPROOF"):
        if len(ids) >= 3 and ids[1] == tok("EQ"):
            return "NOPROOF", [], s_of.get(ids[2])
        return "malformed", [], None
    while j + 4 <= len(ids) and ids[j] != tok("EQ"):
        a, b, c, r = ids[j:j + 4]
        if a not in s_of or (b - STONE_POOL) not in p_of or c not in s_of or r not in rule_of:
            return "malformed", lines, None
        lines.append((s_of[a], p_of[b - STONE_POOL], s_of[c], rule_of[r]))
        j += 4
    if j + 1 < len(ids) and ids[j] == tok("EQ") and lines:
        return "proof", lines, s_of.get(ids[j + 1])
    return "malformed", lines, None


def show(kind, lines, ans, s, p):
    """Human-readable text in Zili Luo's notation (episode indices)."""
    q = "? p%d,s%d" % (p, s)
    if kind == "NOPROOF":
        return "%s  ->  no short account; answer s%s" % (q, ans)
    if kind == "malformed":
        return "%s  ->  (malformed)" % q
    body = " ; ".join("p%d,s%d -> s%d (%s)" % (b, a, c, r) for a, b, c, r in lines)
    return "%s  ->  %s  =>  s%s" % (q, body, ans)
