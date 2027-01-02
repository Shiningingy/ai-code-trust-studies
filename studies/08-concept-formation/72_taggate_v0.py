"""Tag-and-gate learner v0 on the curriculum (TAGGATE_DESIGN.md): one pass over train.jsonl, each entry seen once.

Per entry: answer before teaching (one-shot curve) -> self-check against shown facts (no teacher) -> teacher: strengthen
rules that answered right, gate off rules that answered wrong -> at each impasse draw up to K random hypotheses from
the impasse and keep the first that passes the current entry and the whole regression suite -> the entry joins the
suite. After each level: all ten test sets with the rules frozen.
Usage: python 72_taggate_v0.py [seed] [K] [levels, e.g. 1-10]
Writes output/taggate_v0/s<seed>/: log.txt, rules.txt, result.json.
"""
import collections
import json
import os
import sys
import time

import numpy as np

import taggate as TG

DATA = "E:/alchemy-s08/curriculum"
HERE = os.path.dirname(os.path.abspath(__file__))
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 0
K = int(sys.argv[2]) if len(sys.argv) > 2 else 300
LV = sys.argv[3] if len(sys.argv) > 3 else "1-10"
LO, HI = (int(x) for x in LV.split("-"))
OUT = os.path.join(HERE, "output", "taggate_v0", "s%d" % SEED)


def load(name):
    return [TG.Entry(json.loads(line)) for line in open(os.path.join(DATA, name), encoding="utf-8")]


class Learner:
    def __init__(self, rng, log):
        self.rng, self.log = rng, log
        self.rules, self.suite, self.tried = [], [], set()
        self.next_id = 0
        self.stats = collections.Counter()

    def active(self):
        return [r for r in self.rules if r.on]

    def by_id(self, rid):
        return next(r for r in self.rules if r.id == rid)

    def gate_off(self, rid, why):
        r = self.by_id(rid)
        if not r.on:
            return
        r.on = False
        self.stats["gate_off_" + why] += 1
        self.log("    gate off rule %d (%s): %s" % (rid, why, r.text()))
        act = self.active()
        for e in self.suite:                            # entries whose closure used the rule: recompute
            if any(v[1] == rid for v in e.known.values()):
                e.known, _ = TG.closure(e.shown, act)

    def broken(self):
        n = 0
        for e in self.suite:
            ans = TG.answers(e.known, e.questions)
            n += sum(er and not TG.right(a, t, k) for er, a, t, k in zip(e.ever_right, ans, e.truth, e.kind))
        return n

    def accept_test(self, cand, e, known_before):
        """(ok, new closure) for one entry: cand may not turn any question wrong, answer an unfixed question, or
        contradict a shown fact."""
        if not TG.fires(cand, known_before):
            return True, known_before
        known, conf = TG.closure(e.shown, self.active() + [cand], known=known_before)
        ans, ok, shown_conf = e.check(known, conf)
        old = TG.answers(known_before, e.questions)
        for j in range(len(e.questions)):
            was_right = TG.right(old[j], e.truth[j], e.kind[j])
            if was_right and not ok[j]:
                return False, None
            if ans[j] is not None and not ok[j]:
                return False, None
        return (not shown_conf), known

    def propose(self, e, qi, n_entry):
        s, q = e.questions[qi]
        o = e.truth[qi]
        pool = [(a, p, v[0]) for (a, p), v in e.known.items() if (a, p) != (s, q)]
        seeds = [f for f in pool if f[0] in (s, o) or f[2] in (s, o) or f[1] == q]
        if not seeds:
            return False
        for _ in range(K):
            self.stats["proposals"] += 1
            k = int(self.rng.integers(1, 4))
            sub = [seeds[int(self.rng.integers(len(seeds)))]]
            while len(sub) < k:
                st = {x for f in sub for x in (f[0], f[2])}
                pt = {f[1] for f in sub}
                cands = [f for f in pool if f not in sub and (f[0] in st or f[2] in st or f[1] in pt)]
                if not cands:
                    break
                sub.append(cands[int(self.rng.integers(len(cands)))])
            v = TG.variabilise(sub, (s, q, o))
            if v is None or v in self.tried:
                continue
            self.tried.add(v)
            cand = TG.Rule(self.next_id, v[0], v[1], n_entry)
            ok, known_e = self.accept_test(cand, e, e.known)
            if not ok or TG.answers(known_e, [(s, q)])[0] != o:
                self.stats["rejected_current"] += 1
                continue
            updates = []
            for x in self.suite:
                okx, kx = self.accept_test(cand, x, x.known)
                if not okx:
                    break
                if kx is not x.known:
                    updates.append((x, kx))
            else:
                self.next_id += 1
                self.rules.append(cand)
                e.known = known_e
                for x, kx in updates:
                    x.known = kx
                self.stats["accepted"] += 1
                self.log("    + rule %d (entry %d, L%d): %s" % (cand.id, n_entry, e.level, cand.text()))
                return True
            self.stats["rejected_suite"] += 1
        return False

    def train_entry(self, e, n_entry):
        act = self.active()
        e.known, conf = TG.closure(e.shown, act)
        shown_keys = {(s, p) for s, p, _ in e.shown}
        hit = False
        for rid, key, _o in conf:                        # self-check: a rule contradicting a shown fact
            if rid is not None and key in shown_keys:
                self.gate_off(rid, "self")
                hit = True
        if hit:
            e.known, _ = TG.closure(e.shown, self.active())
        ans = TG.answers(e.known, e.questions)
        pre = [TG.right(a, t, k) for a, t, k in zip(ans, e.truth, e.kind)]
        for j, (s, p) in enumerate(e.questions):         # teacher
            src = e.known[(s, p)][1] if (s, p) in e.known else None
            if src is None:
                continue
            r = self.by_id(src)
            if pre[j]:
                r.good += 1
            else:
                r.bad += 1
                self.gate_off(src, "teacher")
        e.known, _ = TG.closure(e.shown, self.active())
        for j in range(len(e.questions)):                # impasses
            ans = TG.answers(e.known, e.questions)
            if e.kind[j] != "unknown" and ans[j] is None:
                self.stats["impasses"] += 1
                if self.propose(e, j, n_entry):
                    self.stats["impasses_solved"] += 1
        ans = TG.answers(e.known, e.questions)
        e.ever_right = [TG.right(a, t, k) for a, t, k in zip(ans, e.truth, e.kind)]
        self.suite.append(e)
        return pre


def evaluate(rules, test):
    """Accuracy per test level: determined questions (shown/derived/elim) and unfixed ones (must say unknown)."""
    out = {}
    for lv in range(1, 11):
        tot = collections.Counter()
        for e in (x for x in test if x.level == lv):
            known, _ = TG.closure(e.shown, rules)
            for a, t, k in zip(TG.answers(known, e.questions), e.truth, e.kind):
                g = "unk" if k == "unknown" else "det"
                tot[g + "_n"] += 1
                tot[g + "_ok"] += TG.right(a, t, k)
                if g == "det" and a is not None and a != t:
                    tot["det_wrong"] += 1
        out[lv] = {g: round(tot[g + "_ok"] / tot[g + "_n"], 3) for g in ("det", "unk") if tot[g + "_n"]}
        out[lv]["det_wrong"] = tot["det_wrong"]
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    fh = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")

    def log(msg):
        fh.write(msg + "\n")
        fh.flush()

    t0 = time.time()
    train = [e for e in load("train.jsonl") if LO <= e.level <= HI]
    test = load("test.jsonl")
    L = Learner(np.random.default_rng(SEED), log)
    curve = collections.defaultdict(lambda: collections.Counter())
    matrix = {}
    log("seed %d K %d levels %s; train %d entries" % (SEED, K, LV, len(train)))
    for n, e in enumerate(train):
        pre = L.train_entry(e, n)
        for ok, k in zip(pre, e.kind):
            curve[e.level][k + "_n"] += 1
            curve[e.level][k + "_ok"] += ok
        last = n + 1 == len(train) or train[n + 1].level != e.level
        if last:
            matrix[e.level] = evaluate(L.active(), test)
            c = curve[e.level]
            kinds = sorted({k[:-2] for k in c if k.endswith("_n")})
            msg = "after L%d (%.0f s): rules on %d / made %d; broken %d; one-shot %s; stats %s" % (
                e.level, time.time() - t0, len(L.active()), len(L.rules), L.broken(),
                " ".join("%s %d/%d" % (k, c[k + "_ok"], c[k + "_n"]) for k in kinds), dict(L.stats))
            log(msg)
            log("   test det: " + " ".join("L%d %.2f" % (lv, matrix[e.level][lv]["det"]) for lv in range(1, 11)))
            print(msg, flush=True)
            print("   test det: " + " ".join("L%d %.2f" % (lv, matrix[e.level][lv]["det"]) for lv in range(1, 11)),
                  flush=True)
    with open(os.path.join(OUT, "rules.txt"), "w", encoding="utf-8") as f:
        for r in L.rules:
            f.write("%3d %s good %d bad %d born %d  %s\n" % (r.id, "on " if r.on else "OFF", r.good, r.bad, r.born,
                                                           r.text()))
    json.dump(dict(seed=SEED, K=K, levels=LV, minutes=round((time.time() - t0) / 60, 1), stats=dict(L.stats),
                   broken=L.broken(), matrix=matrix, curve={lv: dict(c) for lv, c in curve.items()},
                   rules=[dict(id=r.id, on=r.on, good=r.good, bad=r.bad, born=r.born, text=r.text())
                          for r in L.rules]),
              open(os.path.join(OUT, "result.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
