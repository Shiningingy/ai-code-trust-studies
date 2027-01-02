"""Process audit (his question, log entries 43-44: "do we just examine the answer, or also check the process?").

Replays a run's active rules on the test sets with the closure recording premises, rebuilds the proof tree of every
answer, and compares it with derive.py's proof of the same fact on the same facts:
  depth  = longest chain from shown facts to the answer (shown fact = 0), for both provers;
  size   = number of rule applications in the tree (tree size: a shared sub-proof counts once per use; it also depends
           on which premises each prover recorded first, and derive.py's PAIR / CNT rules carry many premises, so size
           is weaker evidence than depth);
  reach  = answered by the learner only / by derive.py only / by both.
Rules do not change; only the record of how an answer was reached.
Usage: python 76_process_audit.py <run folder under output/> [seeds, e.g. 0,1,2]
Writes output/process_audit/<run>.txt (summary per level + readable proof examples) and <run>.json.
"""
import collections
import json
import os
import re
import sys

import derive
import taggate as TG

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = sys.argv[1] if len(sys.argv) > 1 else "taggate_expand_nostop"
SEEDS = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0,1,2").split(",")]
WORDS = ("ash", "bell", "cup", "drum", "egg", "fern", "gem", "harp")
LINE = re.compile(r"^\s*(\d+)\s+(on |OFF).*?born\s+-?\d+\s+(.*?=>\s+\S+)")


def parse_rules(path):
    def atom(a):
        a = a.strip()
        return ord(a[0]) - 65, int(a.split("+p")[1].split("->")[0]) - 1, ord(a.split("->")[1][0]) - 65
    out = []
    for ln in open(path, encoding="utf-8"):
        m = LINE.match(ln)
        if not m or m.group(2) != "on ":
            continue
        prem, concl = m.group(3).split("  =>  ")
        out.append(TG.Rule(int(m.group(1)), tuple(atom(x) for x in prem.split(", ")), atom(concl), 0))
    return out


def tree_stats(key, get, memo):
    """(depth, size) of the proof of key; get(key) -> (rule or None, premise keys)."""
    if key in memo:
        return memo[key]
    rule, prem = get(key)
    if rule is None:
        memo[key] = (0, 0)
    else:
        sub = [tree_stats(k, get, memo) for k in prem]
        memo[key] = (1 + max((d for d, _ in sub), default=0), 1 + sum(z for _, z in sub))
    return memo[key]


def render(key, known, rules_by_id, depth=0, seen=None, out=None):
    """Proof tree as indented lines with word names."""
    seen = set() if seen is None else seen
    out = [] if out is None else out
    s, p = key
    o, rid, prem = known[key]
    tag = "shown" if rid is None else "rule %d: %s" % (rid, rules_by_id[rid].text())
    out.append("%s%s + p%d -> %s   [%s]" % ("    " * depth, WORDS[s], p + 1, WORDS[o], tag))
    if rid is not None and key not in seen:
        seen.add(key)
        for k in prem:
            render(k, known, rules_by_id, depth + 1, seen, out)
    return out


def audit_seed(path, test):
    rules = parse_rules(path)
    by_id = {r.id: r for r in rules}
    use = collections.Counter()
    lv = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    for e in test:
        known, _ = TG.closure(e.shown, rules)
        clo = derive.closure(e.shown)
        memo_l, memo_d = {}, {}
        get_l = lambda k: (known[k][1], known[k][2])                           # noqa: E731
        get_d = lambda k: (None if clo[k][1] == "SEEN" else clo[k][1], clo[k][2])  # noqa: E731
        for (s, p), t, k in zip(e.questions, e.truth, e.kind):
            key = (s, p)
            if k in ("unknown", "shown"):
                continue
            c = lv[e.level]
            ln = key in known and known[key][1] is not None
            dn = key in clo and clo[key][1] != "SEEN"
            c["determined"] += 1
            if ln:
                assert known[key][0] == t
                dl, zl = tree_stats(key, get_l, memo_l)
                c["learner"] += 1
                c["l_depth_sum"] += dl
                c["l_size_sum"] += zl
                stack, seen = [key], set()
                while stack:                                                     # rules used in this proof
                    x = stack.pop()
                    if x in seen or known[x][1] is None:
                        continue
                    seen.add(x)
                    use[(e.level, known[x][1])] += 1
                    stack.extend(known[x][2])
            if dn:
                c["derive"] += 1
            if ln and dn:
                dd, zd = tree_stats(key, get_d, memo_d)
                dl, zl = memo_l[key]
                c["both"] += 1
                c["depth_eq"] += dl == dd
                c["depth_lt"] += dl < dd
                c["depth_gt"] += dl > dd
                c["size_lt"] += zl < zd
                c["size_gt"] += zl > zd
            if ln and not dn:
                c["learner_only"] += 1
                if len(examples[(e.level, "learner_only")]) < 2:
                    examples[(e.level, "learner_only")].append(render(key, known, by_id))
            if dn and not ln:
                c["derive_only"] += 1
            if ln and dn and len(examples[(e.level, "both")]) < 1 and memo_l[key][0] >= 2:
                examples[(e.level, "both")].append(render(key, known, by_id))
    return rules, lv, use, examples


def main():
    test = [TG.Entry(json.loads(x)) for x in open("E:/alchemy-s08/curriculum/test.jsonl", encoding="utf-8")]
    os.makedirs(os.path.join(HERE, "output", "process_audit"), exist_ok=True)
    txt, js = [], {}
    for sd in SEEDS:
        path = os.path.join(HERE, "output", RUN, "s%d" % sd, "rules.txt")
        rules, lv, use, ex = audit_seed(path, test)
        txt.append("=== %s seed %d: %d active rules" % (RUN, sd, len(rules)))
        txt.append("level determined learner derive both | depth =/</> (learner vs derive) | size </> | "
                   "learner-only derive-only | mean learner depth, size")
        for L in range(2, 11):
            c = lv[L]
            if not c["determined"]:
                continue
            txt.append("L%-2d %4d %4d %4d %4d | %4d %4d %4d | %4d %4d | %4d %4d | %.2f %.2f" % (
                L, c["determined"], c["learner"], c["derive"], c["both"], c["depth_eq"], c["depth_lt"],
                c["depth_gt"], c["size_lt"], c["size_gt"], c["learner_only"], c["derive_only"],
                c["l_depth_sum"] / max(1, c["learner"]), c["l_size_sum"] / max(1, c["learner"])))
        txt.append("rule use in proofs (level: rule id x uses), levels 8-10:")
        for L in (8, 9, 10):
            top = sorted(((n, rid) for (lvl, rid), n in use.items() if lvl == L), reverse=True)[:8]
            txt.append("  L%d: %s" % (L, ", ".join("r%d x%d" % (rid, n) for n, rid in top)))
        txt.append("rules: " + "; ".join("r%d %s" % (r.id, r.text()) for r in rules))
        for (L, kind), trees in sorted(ex.items()):
            for t in trees:
                txt.append("-- example L%d, %s (words stand for this entry's stones):" % (L, kind))
                txt.extend("   " + x for x in t)
        js[sd] = {L: dict(lv[L]) for L in lv}
        txt.append("")
    out = os.path.join(HERE, "output", "process_audit", RUN)
    open(out + ".txt", "w", encoding="utf-8").write("\n".join(txt) + "\n")
    json.dump(js, open(out + ".json", "w", encoding="utf-8"), indent=1)
    print("\n".join(txt[:40]))


if __name__ == "__main__":
    main()
