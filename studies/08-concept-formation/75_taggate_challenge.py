"""Challenge the teacher (his loop, log entry 43): "challenge -> correct -> enhance; challenge -> wrong -> weaken".

Same learner as 74_taggate_expand.py (two languages, self-record, sleep), with a noisy teacher (env NOISE, as in 74)
and one new ability: when its own evidence disagrees with the teacher, the learner says so instead of giving way.
  answering: its derived answer differs from the teacher's; if the deriving rule's strength (right - wrong uses) is at
             least the confidence threshold theta, it challenges;
  facts:     the teacher's answer to a recall question differs from the shown fact: always challenged;
  learning:  a candidate rule that would break only stored teacher answers (at most MAX_CONFLICTS of them, no shown
             fact contradicted, no answer to an unfixed question) and newly answers at least theta x conflicts stored
             answers right, is challenged on those answers.
On a challenge the teacher looks again and gives the true answer (assumption: a careful second look is right).
  won  (learner right): the stored answer is corrected, the rule is strengthened (or the candidate accepted), and
       confidence grows: theta -> max(1, theta - 1) (fact challenges cannot be lost and leave theta alone);
  lost (teacher right): the rule is gated off (or the candidate rejected), and confidence falls: theta -> 2 theta.
Not yet: challenging the question itself (the fixed/unknown signal is kept right).
Review fixes (after the 77 review): a conflict counts only where the candidate changes the answer (an old disagreement
of the current rules is not blamed on it); a candidate rejected for conflicts or support is not banned for good but
cools down for COOLDOWN entries; the conflict bound scales with support (support >= theta x conflicts), with only a
hard stop at MAX_CONFLICTS (was a fixed 3, which rejected the broadest sound rules).
Usage: python 75_taggate_challenge.py [seed] [K] [levels] [W]; env NOISE, NOISE_SEED, TAG, NO_STOP, THETA0 (default 5).
Writes output/taggate_challenge<TAG>/s<seed>/: log.txt, rules.txt, result.json, self_report.json, challenges.jsonl.
"""
import collections
import importlib.util
import json
import os
import time

import numpy as np

import taggate as TG

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("tg74", os.path.join(HERE, "74_taggate_expand.py"))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)
M, C = X.M, X.C
OUT = os.path.join(HERE, "output", "taggate_challenge" + os.environ.get("TAG", ""), "s%d" % M.SEED)
THETA0 = float(os.environ.get("THETA0", "5"))
MAX_CONFLICTS = int(os.environ.get("MAX_CONFLICTS", "50"))   # hard stop only; the real bound is support >= theta x conflicts
COOLDOWN = int(os.environ.get("COOLDOWN", "25"))             # entries before a rejected candidate may be drawn again


class Learner(X.Learner):
    def __init__(self, rng, log, chlog):
        super().__init__(rng, log)
        self.theta = THETA0
        self.cool = {}
        self.chlog = chlog
        self.ch = collections.Counter()

    def _challenge(self, kind, e, j, mine, rid, n_entry, where=None):
        """Ask the teacher to look again at question j of entry e. Returns True if the learner was right."""
        true = getattr(e, "truth_clean", e.truth)[j]
        won = mine == true
        self.ch[kind + ("_won" if won else "_lost")] += 1
        rec = dict(entry=n_entry, question_entry=where if where is not None else n_entry, level=e.level, kind=kind, question=list(e.questions[j]), teacher=e.truth[j],
                   learner=mine, true=true, won=won, rule=rid, theta_before=self.theta)
        if won:
            e.truth[j] = true
        if kind != "fact":                                     # review fix: facts cannot be lost; theta is for rules
            self.theta = max(1.0, self.theta - 1) if won else self.theta * 2
        rec["theta_after"] = self.theta
        self.chlog.write(json.dumps(rec) + "\n")
        self.chlog.flush()
        return won

    def train_entry(self, e, n_entry):
        """72's train_entry with the answering challenge in the teacher step."""
        act = self.active()
        e.known, conf = TG.closure(e.shown, act)
        shown_keys = {(s, p) for s, p, _ in e.shown}
        hit = False
        for rid, key, _o in conf:
            if rid is not None and key in shown_keys:
                self.gate_off(rid, "self")
                hit = True
        if hit:
            e.known, _ = TG.closure(e.shown, self.active())
        ans = TG.answers(e.known, e.questions)
        pre = [TG.right(a, t, k) for a, t, k in zip(ans, getattr(e, "truth_clean", e.truth), e.kind)]
        for j, (s, p) in enumerate(e.questions):
            src = e.known[(s, p)][1] if (s, p) in e.known else None
            if src is None:
                if (s, p) in shown_keys and ans[j] != e.truth[j]:   # the fact itself is the evidence: always say so
                    self._challenge("fact", e, j, ans[j], None, n_entry)
                continue
            r = self.by_id(src)
            if TG.right(ans[j], e.truth[j], e.kind[j]):
                r.good += 1
                continue
            if e.kind[j] != "unknown" and r.good - r.bad >= self.theta and self._challenge(
                    "answer", e, j, ans[j], src, n_entry):
                r.good += 1
                continue
            r.bad += 1
            self.gate_off(src, "teacher")
        e.known, _ = TG.closure(e.shown, self.active())
        for j in range(len(e.questions)):
            ans = TG.answers(e.known, e.questions)
            if e.kind[j] != "unknown" and ans[j] is None:
                self.stats["impasses"] += 1
                if self.propose(e, j, n_entry):
                    self.stats["impasses_solved"] += 1
        ans = TG.answers(e.known, e.questions)
        e.ever_right = [TG.right(a, t, k) for a, t, k in zip(ans, e.truth, e.kind)]
        self.suite.append(e)
        return pre

    def judge(self, cand, e, known_before):
        """Candidate on one entry: (hard_fail, conflicts [(j, learner answer)], support, new closure)."""
        if not TG.fires(cand, known_before):
            return False, [], 0, known_before
        known, conf = TG.closure(e.shown, self.active() + [cand], known=known_before)
        if any(key in {(s, p) for s, p, _ in e.shown} for _, key, _ in conf):
            return True, [], 0, None
        ans = TG.answers(known, e.questions)
        old = TG.answers(known_before, e.questions)
        conflicts, support = [], 0
        for j, (a, t, k) in enumerate(zip(ans, e.truth, e.kind)):
            if a is None:                                      # review fix: the closure only grows, nothing is lost
                continue
            if k == "unknown":
                return True, [], 0, None
            if a != t and a != old[j]:                          # review fix (77): blame only answers the rule changes
                conflicts.append((j, a))
            elif old[j] is None:
                support += 1
        return False, conflicts, support, known

    def _propose(self, e, qi, n_entry, lang):
        """74's _propose with conflicts on stored teacher answers collected and, if the evidence is strong, challenged."""
        s, q = e.questions[qi]
        o = e.truth[qi]
        pool = [(a, p, v[0]) for (a, p), v in e.known.items() if (a, p) != (s, q)]
        seeds = [f for f in pool if f[0] in (s, o) or f[2] in (s, o) or f[1] == q]
        if not seeds:
            return False
        for _ in range(M.K):
            self.stats["proposals"] += 1
            k = int(self.rng.integers(1, lang["max_prem"] + 1))
            sub = [seeds[int(self.rng.integers(len(seeds)))]]
            while len(sub) < k:
                st = {x for f in sub for x in (f[0], f[2])}
                pt = {f[1] for f in sub}
                cands = [f for f in pool if f not in sub and (f[0] in st or f[2] in st or f[1] in pt)]
                if not cands:
                    break
                sub.append(cands[int(self.rng.integers(len(cands)))])
            v = TG.variabilise(sub, (s, q, o), allow_fresh=lang["fresh"])
            if v is None or v in self.tried:
                continue
            if n_entry - self.cool.get(v, -10 ** 9) < COOLDOWN:
                continue
            self.tried.add(v)
            cand = TG.Rule(self.next_id, v[0], v[1], n_entry)
            hard, conflicts, support, known_e = self.judge(cand, e, e.known)
            if hard or TG.answers(known_e, [(s, q)])[0] != o:
                self.stats["rejected_current"] += 1
                continue
            allc = [(e, j, a) for j, a in conflicts]
            updates, ok = [], True
            for x in self.suite:
                hx, cx, sx, kx = self.judge(cand, x, x.known)
                if hx:
                    ok = False
                    break
                allc += [(x, j, a) for j, a in cx]
                support += sx
                if len(allc) > MAX_CONFLICTS:
                    self.stats["rejected_conflict_cap"] += 1
                    ok = False
                    break
                if kx is not x.known:
                    updates.append((x, kx))
            if not ok:
                self.stats["rejected_suite"] += 1
                if len(allc) > MAX_CONFLICTS:
                    self.tried.discard(v)                      # review fix (77): a conflict rejection is not a ban
                    self.cool[v] = n_entry
                continue
            if allc:
                if support < self.theta * len(allc):
                    self.stats["rejected_suite"] += 1
                    self.tried.discard(v)
                    self.cool[v] = n_entry
                    continue
                won = True
                for x, j, a in allc:
                    if not self._challenge("learn", x, j, a, None, n_entry, where=self.suite.index(x)
                                           if x in self.suite else n_entry):
                        won = False
                        break
                if not won:
                    self.stats["rejected_after_challenge"] += 1
                    self.tried.discard(v)
                    self.cool[v] = n_entry
                    continue
            self.next_id += 1
            cand.language = self.lang
            self.rules.append(cand)
            e.known = known_e
            for x, kx in updates:
                x.known = kx
            self.stats["accepted"] += 1
            self.log("    + rule %d (entry %d, L%d, language %d, challenged %d): %s" % (
                cand.id, n_entry, e.level, self.lang, len(allc), cand.text()))
            return True
        return False


def main():
    os.makedirs(OUT, exist_ok=True)
    fh = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")
    chlog = open(os.path.join(OUT, "challenges.jsonl"), "w", encoding="utf-8")

    def log(msg):
        fh.write(msg + "\n")
        fh.flush()

    t0 = time.time()
    train = [e for e in M.load("train.jsonl") if M.LO <= e.level <= M.HI]
    n_noisy = X.add_noise(train) if X.NOISE > 0 else 0
    test = M.load("test.jsonl")
    L = Learner(np.random.default_rng(M.SEED), log, chlog)
    matrix = {}
    log("seed %d K %d levels %s W %d; noise %.3f (%d wrong answers); theta0 %.1f" % (
        M.SEED, M.K, M.LV, X.W, X.NOISE, n_noisy, THETA0))
    for n, e in enumerate(train):
        L.train_entry(e, n)
        if n + 1 == len(train) or train[n + 1].level != e.level:
            C.sleep(L, e.level)
            matrix[e.level] = M.evaluate(L.active(), test)
            wrong = sum(matrix[e.level][lv]["det_wrong"] for lv in range(1, 11))
            left = sum(1 for x in train[:n + 1] for j in range(8)
                       if hasattr(x, "truth_clean") and x.truth[j] != x.truth_clean[j])
            msg = ("after L%d (%.0f s): language %d; active rules %d; theta %.1f; challenges %s; teacher errors still "
                   "in suite %d; wrong on test %d; stats %s") % (e.level, time.time() - t0, L.lang, len(L.active()),
                                                             L.theta, dict(L.ch), left, wrong, dict(L.stats))
            det = "   test det: " + " ".join("L%d %.2f" % (lv, matrix[e.level][lv]["det"]) for lv in range(1, 11))
            for m in (msg, det):
                log(m)
                print(m, flush=True)
    with open(os.path.join(OUT, "rules.txt"), "w", encoding="utf-8") as f:
        for r in L.rules:
            why = "" if r.on else getattr(r, "off_reason", "gated off (wrong answer / contradiction)")
            f.write("%3d %s lang %d good %4d bad %d born %4d  %-66s %s %s\n" % (
                r.id, "on " if r.on else "OFF", getattr(r, "language", 0), r.good, r.bad, r.born, r.text(),
                getattr(r, "origin", ""), why))
    json.dump(dict(L.self_report(), challenges=dict(L.ch), theta_final=L.theta),
              open(os.path.join(OUT, "self_report.json"), "w", encoding="utf-8"), indent=1)
    json.dump(dict(seed=M.SEED, noise=X.NOISE, noisy_answers=n_noisy, theta0=THETA0, matrix=matrix,
                   challenges=dict(L.ch), stats=dict(L.stats), minutes=round((time.time() - t0) / 60, 1)),
              open(os.path.join(OUT, "result.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
