"""Square puzzles for a small open-weight reasoning model (DeepSeek-R1-Distill-Qwen-1.5B), entry 22f.

His idea (2026-12-31): try an open-weight LLM weaker than today's models, so we can see how it reasons about this
kind of problem (its <think> text is visible) and, later, look inside it.

Puzzles come from ../llm_square/gen_puzzles.py (cube world, symbols redrawn per puzzle, every answer checked by brute
force to be the only one). Conditions: min, shuf, k4, k10, derive (as there) and k20 (k10 plus 10 more true facts of
the same world; adding true facts cannot make the answer ambiguous). Rules-known prompt only in this first run.

Usage (dedicated venv on E:):  HF_HOME=E:/hf-cache E:/llm-gpu/.venv/Scripts/python.exe run_qwen.py [n_per_cond]
  [letters|words] [thinking budget, default 4096]. Harness: loop detection stops a row that repeats itself;
  rows without a closed </think> get '</think> Answer:' forced (budget forcing, s1) and a short greedy continuation. The first smoke run (2-letter codes, 4096 tokens) never finished: the model split
  codes like 'QC' into letters.
Writes runs/r1q15_<names>_<n>.jsonl (prompt, full output, parsed answer, correct) and prints accuracy by condition.
"""
import importlib.util
import itertools
import json
import os
import random
import re
import sys
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, StoppingCriteria, StoppingCriteriaList

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gen", os.path.join(HERE, "..", "llm_square", "gen_puzzles.py"))
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

MODEL = os.environ.get("LLM_MODEL", "deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B")
TAG = {"deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B": "r1q15", "Qwen/Qwen3-4B-Thinking-2507": "q3t4",
       "Qwen/Qwen3-VL-4B-Thinking": "q3vl4"}.get(MODEL, "m")
# sampling as each model card recommends (both: temperature 0.6, top_p 0.95; Qwen3 adds top_k 20; Qwen3-VL Thinking:
# temperature 1.0, top_p 0.95, top_k 20, as in its shipped generation_config.json, checked 2027-01-01)
SAMPLE = dict(do_sample=True, temperature=1.0 if "VL" in MODEL else 0.6, top_p=0.95,
              **({"top_k": 20} if "Qwen3" in MODEL else {}))
WORDS = ["apple", "river", "candle", "tiger", "violin", "pebble", "rocket", "garden", "mirror", "lemon", "anchor",
         "forest", "copper", "falcon", "marble", "pillow", "saddle", "tulip", "walnut", "harbor"]


def make_world_words(rng):
    """As gen_puzzles.make_world, but stones are common words (the first run found 2-letter codes split into letters)."""
    corners = list(itertools.product([0, 1], repeat=3))
    rng.shuffle(corners)
    stones = dict(zip(rng.sample(WORDS, 8), corners))
    nums = rng.sample(range(1, 10), 6)
    slots = [(a, v) for a in range(3) for v in (0, 1)]
    rng.shuffle(slots)
    return stones, {f"p{n}": s for n, s in zip(nums, slots)}
CONDS = ["min", "shuf", "k4", "k10", "k20", "derive"]
RULES = ("Puzzle world: there are 8 stones and 6 potions, written as symbols. Each stone sits on a different corner of "
         "a cube, so it has a hidden 3-bit coordinate. For each of the 3 axes, one potion sets that bit to 1 and one "
         "potion sets it to 0. Applying a potion to a stone moves the stone to the corner with that bit set; if the bit "
         "already has that value, the stone stays the same. A fact 'X + p -> Y' means potion p turns stone X into "
         "stone Y. You are not told the coordinates or which potion is which.")


def k20(rng, base):
    stones = {k: tuple(int(c) for c in v) for k, v in base["true_coords"].items()}
    pot = {k: (int(v[4]), int(v[6])) for k, v in base["true_potions"].items()}
    have = set(base["facts"]) | {f"{base['D']} + {base['p1']} -> {base['answer']}"}
    pool = [G.fmt(f) for f in G.all_facts(stones, pot) if G.fmt(f) not in have]
    p = dict(base, cond="k20", facts=base["facts"] + rng.sample(pool, 10))
    rng.shuffle(p["facts"])
    return p


def prompt_of(p):
    lines = [RULES]
    if p["note"]:
        lines.append(p["note"])
    lines.append("Facts:")
    lines += ["  " + f for f in p["facts"]]
    lines.append("Question: %s" % p["query"])
    lines.append("Give the resulting stone. End with a line of the form 'Answer: <stone>'.")
    return "\n".join(lines)


def parse(text):
    tail = text.split("</think>")[-1]
    m = re.findall(r"Answer:\s*\**\s*([A-Za-z]+)\b", tail)
    if not m:
        m = re.findall(r"\\boxed\{\s*(?:\\text\{)?\s*([A-Za-z]+)", tail)
    return m[-1] if m else None


class LoopStop(StoppingCriteria):
    """Harness 1 (his go, 2026-12-31): stop a row when its last W tokens already occur at least twice in the
    preceding window (the model is repeating itself). Checked every 32 steps. Rows stopped this way are recorded."""

    def __init__(self, start, W=48, back=1536):
        self.start, self.W, self.back, self.hit = start, W, back, None

    def __call__(self, input_ids, scores, **kw):
        B, T = input_ids.shape
        if self.hit is None:
            self.hit = torch.zeros(B, dtype=torch.bool, device=input_ids.device)
        if (T - self.start) % 32 or T - self.start < 3 * self.W:
            return self.hit.clone()
        ids = input_ids[:, max(self.start, T - self.back):]
        tail = ids[:, -self.W:]
        win = ids[:, :-self.W].unfold(1, self.W, 1)                       # (B, n, W)
        cnt = (win == tail[:, None, :]).all(-1).sum(-1)
        self.hit |= cnt >= 2
        return self.hit.clone()


@torch.no_grad()
def force(model, tok, text, chunk=1024, steps=12):
    """Greedy short continuation of `text` (budget forcing). The context is read in chunks through the KV cache, so a
    16k-token re-read never builds a full attention matrix; equivalent to generate(do_sample=False, max_new_tokens=steps)
    up to float rounding (checked in check_force.py)."""
    from transformers import DynamicCache
    ids = tok([text], return_tensors="pt")["input_ids"].to(model.device)
    cache = DynamicCache()
    for s0 in range(0, ids.shape[1] - 1, chunk):
        model(ids[:, s0:min(s0 + chunk, ids.shape[1] - 1)], past_key_values=cache, use_cache=True)
    cur, out = ids[:, -1:], []
    eos = set(model.generation_config.eos_token_id if isinstance(model.generation_config.eos_token_id, list)
              else [model.generation_config.eos_token_id])
    for _ in range(steps):
        nxt = model(cur, past_key_values=cache, use_cache=True).logits[:, -1].argmax(-1, keepdim=True)
        if int(nxt) in eos:
            break
        out.append(int(nxt))
        cur = nxt
    return tok.decode(out, skip_special_tokens=True)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    names = sys.argv[2] if len(sys.argv) > 2 else "words"
    budget = int(sys.argv[3]) if len(sys.argv) > 3 else 4096
    take = int(sys.argv[4]) if len(sys.argv) > 4 else n      # run only the first `take` puzzles per condition
    bs = int(sys.argv[5]) if len(sys.argv) > 5 else 16       # rows per batch (16k tokens of KV for a 4B model ~2.4 GB a row)
    if names == "words":
        G.make_world = make_world_words
    rng = random.Random(20261231 + 22)
    puzzles = []
    for c in CONDS:
        for _ in range(n):
            p = k20(rng, G.make_puzzle(rng, "k10")) if c == "k20" else G.make_puzzle(rng, c)
            puzzles.append(p)
    # same generator and seed as the n-per-condition run, so the first `take` of each condition are the same puzzles
    puzzles = [p for c in CONDS for p in [q for q in puzzles if q["cond"] == c][:take]]
    tok = AutoTokenizer.from_pretrained(MODEL)
    tok.padding_side = "left"
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    model = AutoModelForCausalLM.from_pretrained(MODEL, dtype=torch.bfloat16).to("cuda:1").eval()
    out_path = os.path.join(HERE, "runs", "%s_%s_%d%s_h%d.jsonl" % (TAG, names, n, "" if take == n else "t%d" % take, budget))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    texts = [tok.apply_chat_template([{"role": "user", "content": prompt_of(p)}], tokenize=False,
                                     add_generation_prompt=True) for p in puzzles]
    t0 = time.time()
    with open(out_path, "w", encoding="utf-8") as fh:
        for a in range(0, len(texts), bs):
            enc = tok(texts[a:a + bs], return_tensors="pt", padding=True).to("cuda:1")
            L = enc["input_ids"].shape[1]
            stop = LoopStop(L)
            torch.manual_seed(a)
            with torch.no_grad():
                gen = model.generate(**enc, max_new_tokens=budget, **SAMPLE,
                                     pad_token_id=pad, stopping_criteria=StoppingCriteriaList([stop]))
            outs = [tok.decode(g[L:], skip_special_tokens=True) for g in gen]
            looped = stop.hit.cpu().tolist() if stop.hit is not None else [False] * len(outs)
            # harness 2 (budget forcing, s1): rows without a closed </think> get "</think> ... Answer:" appended and
            # a short greedy continuation; recorded as forced
            forced_ans = [None] * len(outs)
            need = [k for k, o in enumerate(outs) if "</think>" not in o]
            torch.cuda.empty_cache()
            for k in need:                                      # one row at a time (a batched re-read ran out of memory)
                forced_ans[k] = force(model, tok, texts[a + k] + outs[k] + "\n</think>\n\nAnswer:")
            for k, g in enumerate(gen):
                p = puzzles[a + k]
                o = outs[k]
                natural = "</think>" in o
                ans = parse(o) if natural else parse("</think>Answer:" + forced_ans[k])
                rec = dict(cond=p["cond"], prompt=prompt_of(p), answer=p["answer"], D=p["D"], premises=p["premises"],
                           output=o, forced_tail=forced_ans[k], parsed=ans,
                           correct=(ans or "").lower() == p["answer"].lower(), natural=natural,
                           looped=bool(looped[k]) and not natural, budget_hit=not natural and not looped[k],
                           n_tokens=int((g[L:] != pad).sum()))
                fh.write(json.dumps(rec) + "\n")
            print("batch %d/%d  %.1f min" % (a // bs + 1, (len(texts) + bs - 1) // bs, (time.time() - t0) / 60), flush=True)
    recs = [json.loads(l) for l in open(out_path, encoding="utf-8")]
    for c in CONDS:
        r = [x for x in recs if x["cond"] == c]
        nat = [x for x in r if x["natural"]]
        print("%-7s correct %d/%d (natural finish %d, correct among them %d; forced %d, correct among them %d) "
              "looped %d  said D %d  mean tokens %.0f" % (
                  c, sum(x["correct"] for x in r), len(r), len(nat), sum(x["correct"] for x in nat),
                  len(r) - len(nat), sum(x["correct"] for x in r if not x["natural"]), sum(x["looped"] for x in r),
                  sum((x["parsed"] or "").lower() == x["D"].lower() for x in r), sum(x["n_tokens"] for x in r) / len(r)))


if __name__ == "__main__":
    main()
