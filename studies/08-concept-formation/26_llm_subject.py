"""Does a language model notice the cube? The same task given to an LLM (Study 08, 2026-12-14).

Zili Luo's question: the network behaves as if it knows the cube but we cannot say it
learned the cube as a tool. A reasoner that HAS the concept "cube" may notice it. So we give
an LLM the task in neutral words and ask, per question, whether the answer is closed (only
one outcome possible) or open, and at the end what the hidden rules are.

Fairness choices:
- No task words: objects, operators and tags get made-up names, redrawn in every world
  (as the network's tokens are); the words stone, potion, alchemy, cube, reward, level
  never appear. Tags stand for reward levels and are arbitrary too (the network's reward
  tokens are also redrawn per episode).
- It first sees --examples fully revealed worlds (every operator on every object, every
  tag), so it can learn the hidden rules from examples, as the network did from training.
- Test worlds are probe-set episodes at their last step, the same the network is scored on;
  per world a mix of shown, closed-but-not-shown and open questions.
The key (oracle answers, possible outcomes, the network's own answers) is written to a
separate file and never put in the prompt.

usage: python 26_llm_subject.py make  [--tests 2]      -> prompt.txt, key.json
       python 26_llm_subject.py score --answers file   -> score.txt
"""
import argparse
import importlib
import json
import os
import pickle
import re

import numpy as np
import torch

import oracle as orc
from model_tf import build

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["make", "score"])
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--examples", type=int, default=3)
ap.add_argument("--tests", type=int, default=2)
ap.add_argument("--n-shown", type=int, default=2)
ap.add_argument("--n-closed", type=int, default=6)
ap.add_argument("--n-open", type=int, default=4)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--dir", default="output/stage_a/llm_subject")
ap.add_argument("--answers", default=None)
args = ap.parse_args()
os.makedirs(args.dir, exist_ok=True)
rng = np.random.default_rng(args.seed)

CONS, VOW = "bdfgklmnprstvz", "aeiou"
AVOID = {"tit", "fag", "nig", "pis", "pot", "sex", "gun", "kil", "dik", "fuk"}


def names(n, used):
    out = []
    while len(out) < n:
        w = rng.choice(list(CONS)) + rng.choice(list(VOW)) + rng.choice(list(CONS))
        if w not in used and w not in AVOID:
            used.add(w); out.append(w)
    return out


def ops(n, used):
    out = []
    while len(out) < n:
        w = "".join(rng.choice(list("QWXYZJKHV"), 2))
        if w not in used:
            used.add(w); out.append(w)
    return out


def tags(n, used):
    out = []
    while len(out) < n:
        w = "#" + rng.choice(list("bcdfghjkmnpqrstvwxz")) + str(rng.integers(10))
        if w not in used:
            used.add(w); out.append(w)
    return out


def world_names():
    used = set()
    return names(8, used), ops(6, used), tags(4, used)


if args.mode == "make":
    train = importlib.import_module("03_train")
    eps, labels = pickle.load(open(args.probe, "rb"))
    lines = ["You will see several small worlds. In every world there are 8 objects and 6 operators.",
             "Applying an operator to an object gives an object (possibly the same object). Every object also has a tag.",
             "Names of objects, operators and tags are made up and redrawn in every world, so a name means nothing",
             "from one world to the next. All worlds follow the same hidden rules.", ""]
    for w in range(args.examples):
        sigma, pmap = orc.true_world(rng)
        on, pn, tn = world_names()
        lines.append("Example world %d (fully shown)" % (w + 1))
        for s in range(8):
            lines.append("  " + "; ".join("%s %s -> %s" % (pn[p], on[s], on[orc.outcome(sigma, pmap, s, p)]) for p in range(6)))
        lines.append("  tags: " + ", ".join("%s %s" % (on[s], tn[orc.level(sigma, s)]) for s in range(8)))
        lines.append("")
    lines += ["Test worlds follow. Only some facts are shown, in the order they were observed. For each question:",
              "decide whether the facts shown, together with the hidden rules, leave exactly one possible result",
              "(closed) or more than one (open). For closed questions give the result; for open questions list every",
              "result still possible and say which you think most likely.", ""]
    model = build("tf"); model.load_state_dict(torch.load(args.ckpt, map_location="cpu")); model.eval()
    def n_kind(i):
        ep, po = eps[i], labels[i][len(eps[i]["events"])]["outcome"]
        sh = {(s, p) for kd, s, p in ep["events"] if kd == 0}
        cl = sum(1 for q in range(48) if divmod(q, 6) not in sh and po[q].max() == 1)
        op = sum(1 for q in range(48) if po[q].max() < 1)
        return cl, op
    cand = [i for i, ep in enumerate(eps) if sum(e[0] == 0 for e in ep["events"]) >= 6 and any(e[0] == 1 for e in ep["events"])
            and min(n_kind(i)) >= max(args.n_closed, args.n_open)]
    pick = list(rng.choice(cand, args.tests, replace=False))
    key = {"episodes": [], "questions": []}
    for k, i in enumerate(pick):
        ep = eps[int(i)]
        T = len(ep["events"])
        on, pn, tn = world_names()
        bt = train.probe_tensors([ep])
        with torch.no_grad():
            pr = model(bt)["logits"][0, T].softmax(-1).numpy()           # (48, POOL)
        lines.append("Test world %d" % (k + 1))
        lines.append("  objects: %s; operators: %s" % (", ".join(rng.permutation(on)), ", ".join(rng.permutation(pn))))
        shown = set()
        for kd, s, p in ep["events"]:
            if kd == 0:
                shown.add((s, p))
                lines.append("  %s %s -> %s" % (pn[p], on[s], on[orc.outcome(ep["sigma"], ep["pmap"], s, p)]))
            else:
                lines.append("  tag of %s is %s" % (on[s], tn[orc.level(ep["sigma"], s)]))
        po = labels[int(i)][T]["outcome"]
        groups = {"shown": [], "closed": [], "open": []}
        for q in range(48):
            s, p = divmod(q, 6)
            groups["shown" if (s, p) in shown else ("closed" if po[q].max() == 1 else "open")].append(q)
        qs = []
        for g_, n in (("shown", args.n_shown), ("closed", args.n_closed), ("open", args.n_open)):
            qs += [(g_, int(q)) for q in rng.permutation(groups[g_])[:n]]
        qs = [qs[j] for j in rng.permutation(len(qs))]
        lines.append("  Questions:")
        for j, (g_, q) in enumerate(qs):
            s, p = divmod(q, 6)
            qid = "T%d-Q%d" % (k + 1, j + 1)
            lines.append("    %s: %s %s -> ?" % (qid, pn[p], on[s]))
            top = int(pr[q].argmax())
            key["questions"].append({
                "id": qid, "kind": g_, "truth": on[orc.outcome(ep["sigma"], ep["pmap"], s, p)],
                "possible": [on[o] for o in np.flatnonzero(po[q] > 0)],
                "net_answer": on[list(ep["st"]).index(top)] if top in ep["st"] else "token%d" % top,
                "net_conf": float(pr[q].max())})
        key["episodes"].append({"probe_index": int(i), "names": on, "ops": pn, "tags": tn,
                                "corner": [int(c) for c in ep["sigma"]], "axis": [int(a) for a in ep["pmap"]]})
        lines.append("")
    lines += ["Answer format, one line per question, then one line about the rules:",
              "  T1-Q1: closed; result=<object>",
              "  T1-Q2: open; possible=<object>,<object>,...; likely=<object>",
              "  RULES: <in a few sentences, the hidden rules you found, if any>"]
    open(os.path.join(args.dir, "prompt.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    json.dump(key, open(os.path.join(args.dir, "key.json"), "w"), indent=1)
    bad = [w for w in ("stone", "potion", "alchemy", "cube", "reward", "level") if w in "\n".join(lines).lower()]
    print("prompt lines %d, questions %d, banned words found: %s" % (len(lines), len(key["questions"]), bad or "none"))

else:
    key = json.load(open(os.path.join(args.dir, "key.json")))
    ans = open(args.answers, encoding="utf-8").read()
    rows, out = {}, []
    for m in re.finditer(r"(T\d+-Q\d+)\s*:\s*(closed|open)\s*;\s*(.*)", ans, re.I):
        qid, st, rest = m.group(1), m.group(2).lower(), m.group(3)
        res = re.search(r"result\s*=\s*(\w+)", rest); pos = re.search(r"possible\s*=\s*([\w,\s]+?)(;|$)", rest)
        lik = re.search(r"likely\s*=\s*(\w+)", rest)
        rows[qid] = {"status": st, "answer": (res or lik).group(1) if (res or lik) else None,
                     "possible": [x.strip() for x in pos.group(1).split(",")] if pos else None}
    out.append("Scored %d of %d questions" % (len(rows), len(key["questions"])))
    out.append("%-8s %-7s | %-7s %-7s | %-6s %-6s | %s" % ("question", "oracle", "LLM", "LLM ok", "truth", "LLM", "network (conf)"))
    tally = {}
    for q in key["questions"]:
        r = rows.get(q["id"], {"status": "-", "answer": None, "possible": None})
        oracle_st = "closed" if q["kind"] in ("shown", "closed") else "open"
        st_ok = r["status"] == oracle_st
        ans_ok = r["answer"] == q["truth"] if oracle_st == "closed" else (r["answer"] in q["possible"] if r["answer"] else False)
        set_ok = (sorted(r["possible"] or []) == sorted(q["possible"])) if oracle_st == "open" else None
        net_ok = q["net_answer"] == q["truth"] if oracle_st == "closed" else q["net_answer"] in q["possible"]
        t = tally.setdefault(q["kind"], {"n": 0, "status": 0, "answer": 0, "set": 0, "net": 0, "net_conf": 0.0})
        t["n"] += 1; t["status"] += st_ok; t["answer"] += ans_ok; t["set"] += bool(set_ok); t["net"] += net_ok; t["net_conf"] += q["net_conf"]
        out.append("%-8s %-7s | %-7s %-7s | %-6s %-6s | %s (%.2f) %s" % (q["id"], q["kind"], r["status"], "yes" if st_ok else "NO",
                                                                    q["truth"], r["answer"], q["net_answer"], q["net_conf"],
                                                                    ("possible " + ",".join(q["possible"])) if oracle_st == "open" else ""))
    out.append("")
    out.append("kind     n | LLM status right | LLM answer right (open: likely is possible) | LLM open set exact | network right | network mean conf")
    for k_, t in tally.items():
        out.append("%-7s %2d | %16.2f | %42.2f | %18s | %13.2f | %.2f" % (k_, t["n"], t["status"] / t["n"], t["answer"] / t["n"],
                                                                     "%.2f" % (t["set"] / t["n"]) if k_ == "open" else "-",
                                                                     t["net"] / t["n"], t["net_conf"] / t["n"]))
    m = re.search(r"RULES\s*:\s*(.*)", ans, re.S)
    out += ["", "LLM's stated rules:", (m.group(1).strip() if m else "(none given)")]
    txt = "\n".join(out)
    print(txt)
    open(os.path.join(args.dir, "score.txt"), "w", encoding="utf-8").write(txt + "\n")
