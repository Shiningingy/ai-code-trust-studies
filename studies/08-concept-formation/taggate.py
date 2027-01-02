"""Tag-and-gate learner v0 (TAGGATE_DESIGN.md): rules found at impasses, kept only if the regression suite holds.

Facts are (s, p, o) with episode indices; a rule is a variabilised snapshot
    premises ((a, b, c), ...) => conclusion (a, b, c)
a, c = stone variables, b = potion variable; distinct variables bind distinct symbols (stones and potions separately).
"""
import collections
import itertools

MAX_ROUNDS = 10


class Rule:
    def __init__(self, rid, prem, concl, born):
        self.id, self.prem, self.concl, self.born = rid, prem, concl, born
        self.good, self.bad, self.on = 0, 0, True

    def text(self):
        S = "ABCDEFGHIJ"
        f = lambda a: "%s+p%d->%s" % (S[a[0]], a[1] + 1, S[a[2]])        # noqa: E731
        return "%s  =>  %s" % (", ".join(f(a) for a in self.prem), f(self.concl))


def variabilise(prem_facts, concl, allow_fresh=False):
    """Canonical (prem, concl) for these facts and conclusion, or None if the conclusion uses a symbol not in the
    premises (unless allow_fresh: such a symbol becomes a fresh variable, which at use binds to any known symbol of its
    sort that no premise variable holds). Canonical = smallest over premise orders, so the same rule drawn twice has
    one key."""
    best = None
    for order in itertools.permutations(prem_facts):
        sm, pm = {}, {}
        prem = tuple((sm.setdefault(s, len(sm)), pm.setdefault(p, len(pm)), sm.setdefault(o, len(sm)))
                     for s, p, o in order)
        s, p, o = concl
        if not allow_fresh and (s not in sm or p not in pm or o not in sm):
            return None
        sm2, pm2 = dict(sm), dict(pm)
        key = (prem, (sm2.setdefault(s, len(sm2)), pm2.setdefault(p, len(pm2)), sm2.setdefault(o, len(sm2))))
        if best is None or key < best:
            best = key
    return best


def index(known):
    allf = [(s, p, v[0]) for (s, p), v in known.items()]
    ix = {"all": allf, "s": collections.defaultdict(list), "p": collections.defaultdict(list),
          "o": collections.defaultdict(list)}
    for f in allf:
        ix["s"][f[0]].append(f)
        ix["p"][f[1]].append(f)
        ix["o"][f[2]].append(f)
    return ix


def matches(prem, ix):
    """All injective bindings of the premises to known facts: yields (stone binding, potion binding)."""
    def rec(i, sb, pb):
        if i == len(prem):
            yield sb, pb
            return
        a, b, c = prem[i]
        cands = [ix["all"]]
        if a in sb:
            cands.append(ix["s"].get(sb[a], ()))
        if c in sb:
            cands.append(ix["o"].get(sb[c], ()))
        if b in pb:
            cands.append(ix["p"].get(pb[b], ()))
        for s, p, o in min(cands, key=len):
            nsb, npb = sb, pb
            ok = True
            for var, val, bind in ((a, s, 0), (c, o, 0), (b, p, 1)):
                d = nsb if bind == 0 else npb
                if var in d:
                    if d[var] != val:
                        ok = False
                        break
                else:
                    if val in d.values():
                        ok = False
                        break
                    d = dict(d)
                    d[var] = val
                    if bind == 0:
                        nsb = d
                    else:
                        npb = d
            if ok:
                yield from rec(i + 1, nsb, npb)
    yield from rec(0, {}, {})


def conclusions(rule, sb, pb, ix):
    """(key, outcome) for one premise binding; fresh conclusion variables range over the known symbols of their sort
    not held by a premise variable (distinct from each other too)."""
    a, b, c = rule.concl
    free_s = [v for v in dict.fromkeys((a, c)) if v not in sb]
    if b in pb and not free_s:
        yield (sb[a], pb[b]), sb[c]
        return
    stones = [x for x in {f[0] for f in ix["all"]} | {f[2] for f in ix["all"]} if x not in sb.values()]
    pots = [x for x in {f[1] for f in ix["all"]} if x not in pb.values()] if b not in pb else [pb[b]]
    for vals in itertools.permutations(stones, len(free_s)):
        s2 = dict(sb)
        s2.update(zip(free_s, vals))
        for pv in pots:
            yield (s2[a], pv), s2[c]


def closure(shown, rules, known=None):
    """Forward chaining to a fixed point. Returns (known: (s, p) -> (o, rule id or None, premise keys), conflicts:
    list of (rule id, (s, p), o) where a rule's conclusion disagrees with what is known). known may be given to continue
    from. The premise keys ((s, p) of the facts the rule was applied to) let a proof tree be rebuilt (process audit)."""
    if known is None:
        known = {(s, p): (o, None, ()) for s, p, o in shown}
    else:
        known = dict(known)
    strength = {r.id: r.good - r.bad for r in rules}
    conflicts = []
    for _ in range(MAX_ROUNDS):
        ix = index(known)
        new = {}
        for r in rules:
            for sb, pb in matches(r.prem, ix):
                pk = tuple((sb[a], pb[b]) for a, b, _c in r.prem)
                for key, o in conclusions(r, sb, pb, ix):
                    if key in known:
                        if known[key][0] != o:
                            conflicts.append((r.id, key, o))
                    elif key in new:
                        if new[key][0] != o:
                            other = new[key][1]
                            conflicts.append((r.id, key, o))
                            if strength[r.id] > strength[other]:           # the stronger rule wins the slot
                                conflicts.append((other, key, new[key][0]))
                                new[key] = (o, r.id, pk)
                    else:
                        new[key] = (o, r.id, pk)
        if not new:
            break
        known.update(new)
    return known, conflicts


def fires(rule, known):
    """Does the rule conclude anything new or conflicting on this closure (so the closure would change)?"""
    ix = index(known)
    for sb, pb in matches(rule.prem, ix):
        for key, o in conclusions(rule, sb, pb, ix):
            if key not in known or known[key][0] != o:
                return True
    return False


def answers(known, questions):
    return [known[(s, p)][0] if (s, p) in known else None for s, p in questions]


def right(ans, truth, kind):
    """Determined questions: the true stone; questions the facts do not fix: 'unknown' (None)."""
    return ans is None if kind == "unknown" else ans == truth


class Entry:
    def __init__(self, d):
        self.level = d["level"]
        self.shown = [tuple(f) for f in d["input"]["facts"]]
        self.questions = [tuple(q) for q in d["input"]["questions"]]
        self.truth = [a["truth"] for a in d["meta"]["answers"]]
        self.kind = [a["kind"] for a in d["meta"]["answers"]]
        self.known = None          # cached closure under the current rules
        self.ever_right = [False] * len(self.questions)

    def check(self, known, conflicts):
        """(n right, broken flags): a closure is acceptable for the suite if no shown fact is contradicted."""
        ans = answers(known, self.questions)
        ok = [right(a, t, k) for a, t, k in zip(ans, self.truth, self.kind)]
        shown_conflict = any(key in {(s, p) for s, p, _ in self.shown} for _, key, _ in conflicts)
        return ans, ok, shown_conflict
