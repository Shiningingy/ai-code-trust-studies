"""Two teachers, experiments as the only ground truth, trust read out from the experiment rate (log entries 44-46).

His design: "how often the model chooses to do the experiment reflects the level of trust to teachers". Same learner as
75_taggate_challenge.py (two languages, self-record, sleep, no stop), with:
  teachers: each training entry is taught by one of two teachers (the learner knows which). Teacher A is right on
            closure-type questions (derive.py rule SQUARE or UNDO) with REL_HI and on all other determined questions
            with REL_LO; teacher B the reverse. Recall questions are always right. A wrong answer is a random other
            stone. The question's true type is used only to make teachers err; the learner never sees it.
  experiments: the only way to see the truth (the world's outcome); no budget, no rule for when. For every determined
            non-recall question the learner has a propensity for its cell (teacher, own category, state): own
            category = id of the rule at the top of its own proof, or "none"; state = agree / disagree / none (own
            answer equals the teacher's, differs, or it has none). Propensity = (useful + 1) / (tried + 2): an
            experiment is useful if it shows the teacher wrong. It experiments with that probability.
  after an experiment: the stored answer becomes the truth; its own rule is strengthened if right, gated off if
            shown wrong. Without one: it follows the teacher (stored answer = teacher's); its own rule is not gated.
  recall questions: a teacher answer that contradicts a shown fact is seen at once (no experiment) and replaced.
  learning: a candidate rule's conflicts with stored answers are experimented on with the propensity of cell
            (teacher of that entry, "candidate", disagree); if every conflict is tested and shown to be a teacher
            error, the candidate is accepted.
Inherited from 75: a candidate with stored-answer conflicts also needs support >= theta x conflicts, and theta stays at
THETA0 = 5 here (77 does not move it). Unfixed questions are skipped in the teacher step.
Usage: python 77_taggate_trust.py [seed] [K] [levels] [W]; env REL_HI (0.98), REL_LO (0.70), TEACH_SEED (11), TAG.
Writes output/taggate_trust<TAG>/s<seed>/: log.txt, rules.txt, result.json, decisions.jsonl.
"""
import collections
import importlib.util
import json
import os
import time

import numpy as np

import taggate as TG

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("NO_STOP", "1")
_spec = importlib.util.spec_from_file_location("tg75", os.path.join(HERE, "75_taggate_challenge.py"))
Y = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Y)
X, M, C = Y.X, Y.M, Y.C
REL_HI = float(os.environ.get("REL_HI", "0.98"))
REL_LO = float(os.environ.get("REL_LO", "0.70"))
TEACH_SEED = int(os.environ.get("TEACH_SEED", "11"))
OUT = os.path.join(HERE, "output", "taggate_trust" + os.environ.get("TAG", ""), "s%d" % M.SEED)
CLOSURE = {"SQUARE", "UNDO"}


def family(rule):
    return "recall" if rule == "SEEN" else ("closure" if rule in CLOSURE else "other")


def assign_teachers(train):
    """Teacher per entry and the teacher's (possibly wrong) answers; truth_clean keeps the truth."""
    g = np.random.default_rng(TEACH_SEED)
    raw = [json.loads(x) for x in open(os.path.join(M.DATA, "train.jsonl"), encoding="utf-8")]
    raw = [d for d in raw if M.LO <= d["level"] <= M.HI]
    assert len(raw) == len(train)
    wrong = collections.Counter()
    for e, d in zip(train, raw):
        e.teacher = "A" if g.random() < 0.5 else "B"
        e.family = [family(a["rule"]) for a in d["meta"]["answers"]]
        e.truth_clean = list(e.truth)
        for j, f in enumerate(e.family):
            if e.kind[j] == "unknown" or f == "recall":
                continue
            rel = (REL_HI if f == "closure" else REL_LO) if e.teacher == "A" else (REL_LO if f == "closure" else REL_HI)
            if g.random() >= rel:
                e.truth[j] = int(g.choice([x for x in range(8) if x != e.truth[j]]))
                wrong[(e.teacher, f)] += 1
    return wrong


class Learner(Y.Learner):
    def __init__(self, rng, log, chlog, declog):
        super().__init__(rng, log, chlog)
        self.declog = declog
        self.cell = collections.defaultdict(lambda: [0, 0])      # (teacher, category, state) -> [useful, tried]
        self.dec = collections.Counter()
        self.g = np.random.default_rng(1000 + M.SEED)             # the learner's own coin for experiments

    def p(self, key):
        u, n = self.cell[key]
        return (u + 1) / (n + 2)

    def experiment(self, key, e, j):
        """Maybe test question j of entry e. Returns the true outcome, or None if no experiment was made."""
        if self.g.random() >= self.p(key):
            return None
        true = e.truth_clean[j]
        self.cell[key][1] += 1
        self.cell[key][0] += int(e.truth[j] != true)
        self.dec["experiments"] += 1
        return true

    def _challenge(self, kind, e, j, mine, rid, n_entry, where=None):
        """Used by 75's _propose for conflicts of a candidate rule with stored answers."""
        key = (e.teacher, "candidate", "disagree")
        true = self.experiment(key, e, j)
        self.dec["learn_conflicts"] += 1
        if true is None:
            return False
        won = mine == true
        e.truth[j] = true
        self.dec["learn_tested_" + ("won" if won else "lost")] += 1
        return won

    def train_entry(self, e, n_entry):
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
        pre = [TG.right(a, t, k) for a, t, k in zip(ans, e.truth_clean, e.kind)]
        for j, (s, p) in enumerate(e.questions):
            if e.kind[j] == "unknown":
                continue
            teach = e.truth[j]
            if (s, p) in shown_keys:
                if ans[j] != teach:                              # the fact shows the teacher wrong at once
                    e.truth[j] = ans[j]
                    self.dec["recall_corrected"] += 1
                continue
            src = e.known[(s, p)][1] if (s, p) in e.known else None
            cat = "none" if src is None else "r%d" % src
            state = "none" if ans[j] is None else ("agree" if ans[j] == teach else "disagree")
            key = (e.teacher, cat, state)
            pk = self.p(key)
            true = self.experiment(key, e, j)
            rec = dict(entry=n_entry, level=e.level, teacher=e.teacher, cat=cat, state=state, family=e.family[j],
                       p=round(pk, 3), tested=true is not None, teacher_right=teach == e.truth_clean[j],
                       own_right=None if ans[j] is None else ans[j] == e.truth_clean[j])
            self.declog.write(json.dumps(rec) + "\n")
            if true is not None:
                e.truth[j] = true
                if src is not None:
                    r = self.by_id(src)
                    if ans[j] == true:
                        r.good += 1
                    else:
                        r.bad += 1
                        self.gate_off(src, "experiment")
            else:
                self.dec["followed_" + ("right" if rec["teacher_right"] else "wrong")] += 1
                if src is not None and state == "agree":
                    self.by_id(src).good += 1
        e.known, _ = TG.closure(e.shown, self.active())
        for j in range(len(e.questions)):
            a = TG.answers(e.known, e.questions)
            if e.kind[j] != "unknown" and a[j] is None:
                self.stats["impasses"] += 1
                if self.propose(e, j, n_entry):
                    self.stats["impasses_solved"] += 1
        a = TG.answers(e.known, e.questions)
        e.ever_right = [TG.right(x, t, k) for x, t, k in zip(a, e.truth, e.kind)]
        self.suite.append(e)
        return pre


def main():
    os.makedirs(OUT, exist_ok=True)
    fh = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")
    chlog = open(os.path.join(OUT, "challenges_unused.jsonl"), "w", encoding="utf-8")
    declog = open(os.path.join(OUT, "decisions.jsonl"), "w", encoding="utf-8")

    def log(msg):
        fh.write(msg + "\n")
        fh.flush()

    t0 = time.time()
    train = [e for e in M.load("train.jsonl") if M.LO <= e.level <= M.HI]
    wrong = assign_teachers(train)
    test = M.load("test.jsonl")
    L = Learner(np.random.default_rng(M.SEED), log, chlog, declog)
    matrix = {}
    log("seed %d K %d levels %s W %d NO_STOP %s; teachers REL_HI %.2f REL_LO %.2f seed %d; wrong answers %s" % (
        M.SEED, M.K, M.LV, X.W, X.NO_STOP, REL_HI, REL_LO, TEACH_SEED, dict(wrong)))
    for n, e in enumerate(train):
        L.train_entry(e, n)
        if n + 1 == len(train) or train[n + 1].level != e.level:
            C.sleep(L, e.level)
            matrix[e.level] = M.evaluate(L.active(), test)
            left = sum(1 for x in train[:n + 1] for j in range(8) if x.truth[j] != x.truth_clean[j])
            wrong_t = sum(matrix[e.level][lv]["det_wrong"] for lv in range(1, 11))
            msg = ("after L%d (%.0f s): language %d; active rules %d; decisions %s; teacher errors still stored %d; "
                   "wrong on test %d; stats %s") % (e.level, time.time() - t0, L.lang, len(L.active()), dict(L.dec),
                                                    left, wrong_t, dict(L.stats))
            det = "   test det: " + " ".join("L%d %.2f" % (lv, matrix[e.level][lv]["det"]) for lv in range(1, 11))
            for m in (msg, det):
                log(m)
                print(m, flush=True)
    with open(os.path.join(OUT, "rules.txt"), "w", encoding="utf-8") as f:
        for r in L.rules:
            why = "" if r.on else getattr(r, "off_reason", "gated off (experiment / contradiction)")
            f.write("%3d %s lang %d good %4d bad %d born %4d  %-66s %s %s\n" % (
                r.id, "on " if r.on else "OFF", getattr(r, "language", 0), r.good, r.bad, r.born, r.text(),
                getattr(r, "origin", ""), why))
    cells = {"%s|%s|%s" % k: dict(useful=v[0], tried=v[1], p=round((v[0] + 1) / (v[1] + 2), 3))
             for k, v in L.cell.items()}
    json.dump(dict(seed=M.SEED, rel_hi=REL_HI, rel_lo=REL_LO, teach_seed=TEACH_SEED,
                   wrong={"%s|%s" % k: v for k, v in wrong.items()}, matrix=matrix, decisions=dict(L.dec),
                   cells=cells, stats=dict(L.stats), minutes=round((time.time() - t0) / 60, 1)),
              open(os.path.join(OUT, "result.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
