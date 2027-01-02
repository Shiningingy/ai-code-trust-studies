"""Step b of his one-by-one plan: expressiveness raised by the learner's own record of failure (log entries 38-39).

Same learner, one pass and sleep as 73_taggate_consolidate.py, plus a self-record ("what I cannot do"):
  language 0: rules of 1-3 premises, conclusion symbols all in the premises (v0);
  language 1: 1-4 premises, and the conclusion may hold one or more fresh variables (bound at use to any known symbol
              of their sort that no premise variable holds), so "a stone moved by three potions stays under every
              other potion" (derive.py CNT_S) can be written.
The learner counts impasses it failed in a row in its current language. After W failures in a row it records that
the language is spent and moves to the next; when the last language is spent it stops drawing (impasses are still
counted). The self-record (what it knows, what failed, when it moved) goes to self_report.json.
Usage: python 74_taggate_expand.py [seed] [K] [levels] [W]
Env: NOISE=<rate> makes the teacher wrong on that share of determined training questions (a random other stone,
fixed per question, drawn with NOISE_SEED, default 7; the fixed/unknown signal stays right; test sets stay clean);
TAG=<suffix> writes to output/taggate_expand<suffix>/; NO_STOP=1 keeps drawing after the last language is judged
spent (the judgement is still recorded; moving between languages is unchanged).
Writes output/taggate_expand<TAG>/s<seed>/: log.txt, rules.txt, result.json, self_report.json.
"""
import collections
import importlib.util
import json
import os
import sys
import time

import numpy as np

import taggate as TG

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _load("tg72", "72_taggate_v0.py")
C = _load("tg73", "73_taggate_consolidate.py")
W = int(sys.argv[4]) if len(sys.argv) > 4 else 100
NOISE = float(os.environ.get("NOISE", "0"))
NO_STOP = os.environ.get("NO_STOP", "0") == "1"
NOISE_SEED = int(os.environ.get("NOISE_SEED", "7"))
OUT = os.path.join(HERE, "output", "taggate_expand" + os.environ.get("TAG", ""), "s%d" % M.SEED)


def add_noise(train):
    """The teacher's answer becomes a random other stone on a NOISE share of determined questions."""
    g = np.random.default_rng(NOISE_SEED)
    n = 0
    for e in train:
        e.truth_clean = list(e.truth)
        for j, k in enumerate(e.kind):
            if k != "unknown" and g.random() < NOISE:
                e.truth[j] = int(g.choice([x for x in range(8) if x != e.truth[j]]))
                n += 1
    return n
LANGS = ({"max_prem": 3, "fresh": False}, {"max_prem": 4, "fresh": True})


class Learner(M.Learner):
    def __init__(self, rng, log):
        super().__init__(rng, log)
        self.lang, self.streak, self.spent = 0, 0, False
        self.record = [dict(language=i, impasses=0, solved=0, draws=0, moved_on=None) for i in range(len(LANGS))]
        self.n_entry, self.level = 0, 0

    def propose(self, e, qi, n_entry):
        if self.spent:
            self.stats["skipped_spent"] += 1
            return False
        rec = self.record[self.lang]
        rec["impasses"] += 1
        d0 = self.stats["proposals"]
        ok = self._propose(e, qi, n_entry, LANGS[self.lang])
        rec["draws"] += self.stats["proposals"] - d0
        if ok:
            rec["solved"] += 1
            self.streak = 0
            return True
        self.streak += 1
        if self.streak >= W:
            rec["moved_on"] = dict(entry=n_entry, level=e.level, after_failed_in_a_row=self.streak)
            self.streak = 0
            if self.lang + 1 < len(LANGS):
                self.lang += 1
                self.log("  SELF: language %d spent (%d impasses failed in a row) at entry %d, L%d -> language %d"
                         % (self.lang - 1, W, n_entry, e.level, self.lang))
            elif NO_STOP:
                self.log("  SELF: last language judged spent at entry %d, L%d (NO_STOP: drawing goes on)"
                         % (n_entry, e.level))
            else:
                self.spent = True
                self.log("  SELF: last language spent at entry %d, L%d -> stop drawing" % (n_entry, e.level))
        return False

    def _propose(self, e, qi, n_entry, lang):
        """72's propose with the language's premise limit and fresh-variable permission."""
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
                cand.language = self.lang
                self.rules.append(cand)
                e.known = known_e
                for x, kx in updates:
                    x.known = kx
                self.stats["accepted"] += 1
                self.log("    + rule %d (entry %d, L%d, language %d): %s" % (cand.id, n_entry, e.level, self.lang,
                                                                           cand.text()))
                return True
            self.stats["rejected_suite"] += 1
        return False

    def self_report(self):
        act = self.active()
        return dict(
            what_i_know=[dict(id=r.id, rule=r.text(), used_right=r.good, language=getattr(r, "language", 0))
                         for r in act],
            what_i_cannot=[dict(language=r["language"], premises_max=LANGS[r["language"]]["max_prem"],
                                fresh_variables=LANGS[r["language"]]["fresh"], impasses_met=r["impasses"],
                                impasses_solved=r["solved"], draws=r["draws"], judged_spent_at=r["moved_on"])
                           for r in self.record],
            stopped_drawing=self.spent, impasses_skipped_after_stop=self.stats["skipped_spent"],
            gate_offs={k: v for k, v in self.stats.items() if k.startswith("gate_off")})


def main():
    os.makedirs(OUT, exist_ok=True)
    fh = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")

    def log(msg):
        fh.write(msg + "\n")
        fh.flush()

    t0 = time.time()
    train = [e for e in M.load("train.jsonl") if M.LO <= e.level <= M.HI]
    n_noisy = add_noise(train) if NOISE > 0 else 0
    test = M.load("test.jsonl")
    L = Learner(np.random.default_rng(M.SEED), log)
    matrix, sleeps = {}, {}
    log("seed %d K %d levels %s W %d; train %d entries; languages %s; teacher noise %.3f (%d answers wrong)" % (
        M.SEED, M.K, M.LV, W, len(train), LANGS, NOISE, n_noisy))
    for n, e in enumerate(train):
        L.train_entry(e, n)
        if n + 1 == len(train) or train[n + 1].level != e.level:
            sleeps[e.level] = dict(C.sleep(L, e.level))
            matrix[e.level] = M.evaluate(L.active(), test)
            wrong = sum(matrix[e.level][lv]["det_wrong"] for lv in range(1, 11))
            msg = ("after L%d (%.0f s): language %d%s; active rules %d; sleep %s; broken %d; wrong on test %d; "
                   "stats %s") % (e.level, time.time() - t0, L.lang, " (spent, not drawing)" if L.spent else "",
                                  len(L.active()), sleeps[e.level], L.broken(), wrong, dict(L.stats))
            det = "   test det: " + " ".join("L%d %.2f" % (lv, matrix[e.level][lv]["det"]) for lv in range(1, 11))
            unk = "   test unknown (L10): %.2f" % matrix[e.level][10].get("unk", float("nan"))
            for m in (msg, det, unk):
                log(m)
                print(m, flush=True)
    with open(os.path.join(OUT, "rules.txt"), "w", encoding="utf-8") as f:
        for r in L.rules:
            why = "" if r.on else getattr(r, "off_reason", "gated off (wrong answer / contradiction)")
            f.write("%3d %s lang %d good %4d bad %d born %4d  %-66s %s %s\n" % (
                r.id, "on " if r.on else "OFF", getattr(r, "language", 0), r.good, r.bad, r.born, r.text(),
                getattr(r, "origin", ""), why))
    json.dump(L.self_report(), open(os.path.join(OUT, "self_report.json"), "w", encoding="utf-8"), indent=1)
    json.dump(dict(seed=M.SEED, K=M.K, W=W, levels=M.LV, noise=NOISE, noisy_answers=n_noisy, minutes=round((time.time() - t0) / 60, 1),
                   stats=dict(L.stats), broken=L.broken(), matrix=matrix, sleeps=sleeps),
              open(os.path.join(OUT, "result.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
