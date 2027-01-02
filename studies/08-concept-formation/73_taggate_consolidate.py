"""Tag-and-gate v0 + consolidation ("sleep" after each level): step a of his one-by-one plan (log entries 38-39).

Same learner and one pass as 72_taggate_v0.py. After the last entry of each level, offline, over the whole suite:
  1 generalise: for every rule with 2-3 premises, try each version with one premise dropped; keep a version if it
    passes the same acceptance as a new rule on every suite entry (no right -> wrong, no new wrong answer, no answer to
    an unfixed question, no contradiction of a shown fact);
  2 prune (the gate as suppression of the redundant): try gating off each rule, most premises and least used first;
    it stays off if no suite question goes from right to not right.
Reference for pruning: the suite's answers after step 1 (step 1 cannot lose answers). Gated-off rules stay in the list
(reason kept); generalised rules join L.tried, so a pruned rule is not proposed again.
Usage: python 73_taggate_consolidate.py [seed] [K] [levels]
Writes output/taggate_cons/s<seed>/: log.txt, rules.txt, result.json.
"""
import collections
import importlib.util
import json
import os
import time

import numpy as np

import taggate as TG

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("tg72", os.path.join(HERE, "72_taggate_v0.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
OUT = os.path.join(HERE, "output", "taggate_cons", "s%d" % M.SEED)


def right_flags(e):
    return [TG.right(a, t, k) for a, t, k in zip(TG.answers(e.known, e.questions), e.truth, e.kind)]


def no_loss(e, ref):
    ans = TG.answers(e.known, e.questions)
    for j, (a, t, k) in enumerate(zip(ans, e.truth, e.kind)):
        ok = TG.right(a, t, k)
        if (ref[j] and not ok) or (a is not None and not ok):
            return False
    return True


def sleep(L, level):
    st = collections.Counter()
    keys = {(r.prem, r.concl) for r in L.rules}
    # 1 generalise
    for r in sorted(L.active(), key=lambda r: -len(r.prem)):
        if len(r.prem) < 2 or not r.on:
            continue
        for d in range(len(r.prem)):
            v = TG.variabilise(list(r.prem[:d] + r.prem[d + 1:]), r.concl)
            if v is None or v in keys:
                continue
            keys.add(v)
            L.tried.add(v)
            st["gen_tried"] += 1
            cand = TG.Rule(L.next_id, v[0], v[1], -level)
            updates = []
            for x in L.suite:
                okx, kx = L.accept_test(cand, x, x.known)
                if not okx:
                    break
                if kx is not x.known:
                    updates.append((x, kx))
            else:
                L.next_id += 1
                cand.origin = "generalised from %d" % r.id
                L.rules.append(cand)
                for x, kx in updates:
                    x.known = kx
                st["gen_kept"] += 1
                L.log("    sleep L%d: + rule %d generalised from %d: %s" % (level, cand.id, r.id, cand.text()))
    # 2 prune
    ref = {id(e): right_flags(e) for e in L.suite}
    for r in sorted(L.active(), key=lambda r: (-len(r.prem), r.good)):
        affected = [e for e in L.suite if any(v[1] == r.id for v in e.known.values())]
        r.on = False
        act = L.active()
        saved = [(e, e.known) for e in affected]
        for e in affected:
            e.known, _ = TG.closure(e.shown, act)
        if all(no_loss(e, ref[id(e)]) for e in affected):
            r.off_reason = "redundant (sleep L%d)" % level
            st["pruned"] += 1
            L.log("    sleep L%d: gate off rule %d (redundant): %s" % (level, r.id, r.text()))
        else:
            r.on = True
            for e, k in saved:
                e.known = k
    return st


def main():
    os.makedirs(OUT, exist_ok=True)
    fh = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")

    def log(msg):
        fh.write(msg + "\n")
        fh.flush()

    t0 = time.time()
    train = [e for e in M.load("train.jsonl") if M.LO <= e.level <= M.HI]
    test = M.load("test.jsonl")
    L = M.Learner(np.random.default_rng(M.SEED), log)
    matrix, sleeps, sizes = {}, {}, {}
    log("seed %d K %d levels %s; train %d entries; consolidation after each level" % (M.SEED, M.K, M.LV, len(train)))
    for n, e in enumerate(train):
        L.train_entry(e, n)
        if n + 1 == len(train) or train[n + 1].level != e.level:
            before = (len(L.active()), sum(len(r.prem) for r in L.active()))
            sleeps[e.level] = dict(sleep(L, e.level))
            after = (len(L.active()), sum(len(r.prem) for r in L.active()))
            sizes[e.level] = dict(rules_before=before[0], premises_before=before[1], rules_after=after[0],
                                  premises_after=after[1])
            matrix[e.level] = M.evaluate(L.active(), test)
            msg = "after L%d (%.0f s): active rules %d -> %d, premises %d -> %d; sleep %s; broken %d; stats %s" % (
                e.level, time.time() - t0, before[0], after[0], before[1], after[1], sleeps[e.level], L.broken(),
                dict(L.stats))
            det = "   test det: " + " ".join("L%d %.2f" % (lv, matrix[e.level][lv]["det"]) for lv in range(1, 11))
            wrong = sum(matrix[e.level][lv]["det_wrong"] for lv in range(1, 11))
            for m in (msg, det + "  (wrong answers %d)" % wrong):
                log(m)
                print(m, flush=True)
    with open(os.path.join(OUT, "rules.txt"), "w", encoding="utf-8") as f:
        for r in L.rules:
            why = "" if r.on else getattr(r, "off_reason", "gated off (wrong answer)")
            f.write("%3d %s good %4d bad %d born %4d  %-62s %s %s\n" % (
                r.id, "on " if r.on else "OFF", r.good, r.bad, r.born, r.text(), getattr(r, "origin", ""), why))
    json.dump(dict(seed=M.SEED, K=M.K, levels=M.LV, minutes=round((time.time() - t0) / 60, 1), stats=dict(L.stats),
                   broken=L.broken(), matrix=matrix, sleeps=sleeps, sizes=sizes,
                   rules=[dict(id=r.id, on=r.on, good=r.good, bad=r.bad, born=r.born, text=r.text(),
                               origin=getattr(r, "origin", ""), off=getattr(r, "off_reason", "")) for r in L.rules]),
              open(os.path.join(OUT, "result.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
