"""Claude takes the small model's exam (his go, 2027-01-01 ~17:55: "go play with sonnet", API credit available).

Items: exam_rows.json (export_exam.py): probe_norew_300, the 1561 rows of ink_common.build_rows(seed 0), 8 exam facts
per row, the same items the small model is scored on (58's T1, 65, 70). Per episode the 8 stones get 8 distinct words
and the 6 potions names p<n> (distinct n in 1..9), drawn with a seed from the episode index, as the Qwen square runs
(run_qwen.make_world_words). The rules paragraph is run_qwen.RULES verbatim (read from that file, not retyped), so the
LLM is told the cube structure; every probe episode is a cube world (checked by export_exam.py). The small model is
not told the rules; it learned from 10k batches of episodes. This is a comparison of "told the world" against
"learned the world", not like for like.

Prompt: RULES, the episode's shown facts in a seeded random order, 8 questions, and an answer format. No tools, no
system prompt. One request per row, no retry of wrong answers. Thinking text not requested.

usage: E:/claude-api/.venv/Scripts/python.exe run_exam.py <tag> <n_rows|all> [effort=medium] [model=claude-sonnet-5-6]
         [workers=4] [pick=depth2] [rules|norules]
  norules: run_one.py's UNKNOWN paragraph instead of RULES (the model is not told the cube structure).
  pick=depth2: a seeded random sample of rows that contain at least one scored depth>=2 item (pilot); all: every row.
  Results: runs/<tag>/row<j>.json (a row already present is skipped, so a stopped run resumes).
  DRY=1 prints the prompt of the first picked row.
"""
import ast
import concurrent.futures as cf
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
QS = os.path.join(HERE, "..", "qwen_square", "run_qwen.py")
EX = json.load(open(os.path.join(HERE, "exam_rows.json")))


def _literal(name):
    for node in ast.parse(open(QS, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(name)


RULES = _literal("RULES")
# rules-unknown paragraph: run_one.py's UNKNOWN, read from that file (the Qwen and Sonnet square runs used it)
UNKNOWN = ast.literal_eval(next(n.value for n in ast.parse(open(os.path.join(HERE, "..", "qwen_square", "run_one.py"),
    encoding="utf-8").read()).body if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "UNKNOWN" for t in n.targets)))
RULESET = {"rules": None, "norules": None}
WORDS = _literal("WORDS")


def names(ep):
    rng = random.Random(1000003 + ep)
    stones = rng.sample(WORDS, 8)
    pots = ["p%d" % n for n in rng.sample(range(1, 10), 6)]
    return stones, pots


def prompt_of(row, rules="rules"):
    ep = EX["episodes"][row["ep"]]
    st, po = names(row["ep"])
    facts = ["%s + %s -> %s" % (st[s], po[p], st[o]) for s, p, o in ep["facts"]]
    random.Random(2000003 + row["row"]).shuffle(facts)
    qs = ["Q%d. %s + %s -> ?" % (k + 1, st[f // 6], po[f % 6]) for k, f in enumerate(row["exam"])]
    lines = [RULES if rules == "rules" else UNKNOWN, "Facts:"] + ["  " + f for f in facts] + ["Questions:"] + ["  " + q for q in qs]
    lines.append("Answer every question with one stone. End with exactly 8 lines of the form 'Q<n>: <stone>'.")
    truth = [st[ep["truth"][f]] for f in row["exam"]]
    return "\n".join(lines), truth, st


ANS_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**Q(\d)\**\s*[:.)=\u2013-]\s*\**\s*([A-Za-z]+)\s*\**\.?\s*$")
ANS_TABLE = re.compile(r"^\s*\|\s*\**Q(\d)\**\s*\|\s*\**([A-Za-z]+)\**\s*\|\s*$")


def parse(text, st):
    """Answer lines only: the whole line must be 'Q<n>: <stone>' (or a table row), so restated questions and equation
    lines ('Q1: x + p4 -> y', which would score the question's own stone) never count (review). Last line wins."""
    ans = [None] * 8
    for line in (text or "").splitlines():
        m = ANS_LINE.match(line) or ANS_TABLE.match(line)
        if m:
            k = int(m.group(1)) - 1
            if 0 <= k < 8 and m.group(2).lower() in st:
                ans[k] = m.group(2).lower()
    return ans


def pick_rows(n, how):
    rows = EX["rows"]
    if how == "all":
        cand = rows
    else:
        cand = [r for r in rows if any(s and c >= 2 for s, c in zip(r["scored"], r["cr"]))]
    if n == "all":
        return cand
    return random.Random(7).sample(cand, int(n))


def main():
    tag, n = sys.argv[1], sys.argv[2]
    effort = sys.argv[3] if len(sys.argv) > 3 else "medium"
    model = sys.argv[4] if len(sys.argv) > 4 else "claude-sonnet-5-6"
    workers = int(sys.argv[5]) if len(sys.argv) > 5 else 4
    how = sys.argv[6] if len(sys.argv) > 6 else "depth2"
    rules = sys.argv[7] if len(sys.argv) > 7 else "rules"
    assert rules in RULESET
    rows = pick_rows(n, how)
    if os.environ.get("DRY"):
        p, t, _ = prompt_of(rows[0], rules)
        print(p)
        print("truth:", t)
        return
    out = os.path.join(HERE, "runs", tag)
    os.makedirs(out, exist_ok=True)
    cfg = dict(model=model, effort=effort, pick=how, n=n, rules=rules, rows=[r["row"] for r in rows])
    cf_path = os.path.join(out, "config.json")
    if os.path.exists(cf_path):                              # resume only with the same settings (review)
        old = json.load(open(cf_path))
        assert old == cfg, "config differs from the one in %s; use a new tag" % out
    json.dump(cfg, open(cf_path, "w"), indent=1)
    import anthropic
    client = anthropic.Anthropic(max_retries=4)

    def one(row):
        f = os.path.join(out, "row%d.json" % row["row"])
        if os.path.exists(f):
            return "skip"
        p, truth, st = prompt_of(row, rules)
        t0 = time.time()
        try:
            r = client.messages.create(model=model, max_tokens=16000, output_config={"effort": effort},
                                       messages=[{"role": "user", "content": p}])
        except Exception as e:                               # noqa: BLE001 (record and go on)
            json.dump(dict(row=row["row"], error="%s: %s" % (type(e).__name__, str(e)[:300])),
                      open(f + ".err", "w"), indent=1)
            return "error"
        text = "".join(b.text for b in r.content if b.type == "text")
        ans = parse(text, st)
        rec = dict(row=row["row"], ep=row["ep"], prompt=p, truth=truth, answers=ans, n_unparsed=ans.count(None),
                   excluded=r.stop_reason in ("max_tokens", "refusal"),   # cut off or refused: not scored (review)
                   right=[a == t for a, t in zip(ans, truth)], scored=row["scored"], cr=row["cr"], rule=row["rule"],
                   nder=row["nder"], stop_reason=r.stop_reason, usage=r.usage.model_dump(), text=text,
                   blocks=[b.type for b in r.content], seconds=round(time.time() - t0, 1))
        if getattr(r, "stop_details", None):
            rec["stop_details"] = r.stop_details.model_dump()
        json.dump(rec, open(f + ".tmp", "w"), indent=1)
        os.replace(f + ".tmp", f)                             # atomic: a killed run never leaves a partial file
        return "ok"

    done = {"ok": 0, "skip": 0, "error": 0}
    with cf.ThreadPoolExecutor(workers) as pool:
        for k, res in enumerate(pool.map(one, rows)):
            done[res] += 1
            if (k + 1) % 10 == 0 or k + 1 == len(rows):
                print(time.strftime("%H:%M:%S"), k + 1, "/", len(rows), done, flush=True)


if __name__ == "__main__":
    main()
