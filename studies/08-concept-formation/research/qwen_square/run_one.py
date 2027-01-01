"""One square puzzle for Qwen3-4B-Thinking-2507 with an extra instruction (his idea, 2026-12-31 ~23:15: Qwen seems to
restore the information symbolic Alchemy hides, by writing stones as bit vectors; ask it to solve one question
without an algebraic solution and see what it does instead).

Same puzzle set and rules-known prompt as run_qwen.py (condition min, first puzzle: pebble / garden / forest / marble,
which Qwen solved with coordinates in the 16k run). Runs on CPU (the GPU is training), bf16, a few threads. The
thinking text is streamed to runs/<name>.txt as it is written; the final record goes to runs/<name>.json.

usage: HF_HOME=E:/hf-cache LLM_MODEL=Qwen/Qwen3-4B-Thinking-2507 python run_one.py <variant> [budget=12000] [threads=6]
variants: noalg (no coordinates, bits or variables), plain (the same prompt without the extra line, as a check),
  unknown (rules-unknown: the cube paragraph replaced by "X + p -> Y means potion p turns X into Y"; his follow-up:
  does it invent coordinates by itself when the frame is not given?)
  ref (his idea, 2027-01-01 ~10:45: rules-unknown, plus one COMPLETE reference world of the same kind: all 48 facts of
  another world, with 8 other stone words (disjoint from this puzzle's world) and potions named qa..qf (no digit
  shared with the puzzle's p1..p9), in a shuffled order; then "given these facts, what is the answer". Does a worked example of the whole
  structure change the process, e.g. a picture of the world, or a mapping from the example to the puzzle?)
DEVICE env: cpu (default) or e.g. cuda:1.
"""
import importlib.util
import json
import os
import random
import sys
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, TextStreamer

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rq", os.path.join(HERE, "run_qwen.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

EXTRA = {
    "noalg": ("Do not use algebra: do not assign coordinates, bit values, binary numbers or variables to the stones. "
              "Reason only with the stones and potions themselves."),
    "plain": "",
    "unknown": "",          # rules-unknown: the cube paragraph is replaced (UNKNOWN below), nothing added
    "ref": "",              # rules-unknown + a complete reference world (reference_block below)
}
REF_INTRO = ("Here is a complete example from another puzzle world of the same kind, with different stones and potions. "
             "It lists every stone with every potion:")


def reference_block(p):
    """All 48 facts of a fresh world: stones from the words this puzzle's world does not use, potions renamed q<n>."""
    rng = random.Random(20270101)
    used = set(p["true_coords"])
    words = [w for w in R.WORDS if w not in used]
    assert len(words) >= 8
    for _ in range(1000):                                    # draw until the 8 stones avoid this world's words
        stones, pots = R.make_world_words(rng)
        if not set(stones) & used:
            break
    assert not set(stones) & used
    pots = {n: v for n, v in zip(["qa", "qb", "qc", "qd", "qe", "qf"], pots.values())}   # letters: no number shared with p1..p9
    facts = [R.G.fmt(f) for f in R.G.all_facts(stones, pots)]
    assert len(facts) == 48
    rng.shuffle(facts)
    return [REF_INTRO] + ["  " + f for f in facts] + ["Now a new world with its own stones and potions."], stones, pots
DEV = os.environ.get("DEVICE", "cpu")
UNKNOWN = ("Puzzle world: there are stones and potions, written as symbols. A fact 'X + p -> Y' means potion p turns "
           "stone X into stone Y. You are not told anything else about how potions work.")


class FileStreamer(TextStreamer):
    def __init__(self, tok, path):
        super().__init__(tok, skip_prompt=True, skip_special_tokens=False)
        self.fh = open(path, "w", encoding="utf-8")

    def on_finalized_text(self, text, stream_end=False):
        self.fh.write(text)
        self.fh.flush()


def main():
    variant = sys.argv[1]
    budget = int(sys.argv[2]) if len(sys.argv) > 2 else 12000
    torch.set_num_threads(int(sys.argv[3]) if len(sys.argv) > 3 else 6)
    R.G.make_world = R.make_world_words
    rng = random.Random(20261231 + 22)                       # as run_qwen.main with n = 20, words
    puzzles = []
    for c in R.CONDS:
        for _ in range(20):
            puzzles.append(R.k20(rng, R.G.make_puzzle(rng, "k10")) if c == "k20" else R.G.make_puzzle(rng, c))
    p = puzzles[0]
    assert p["cond"] == "min"
    prompt = R.prompt_of(p)
    if variant in ("unknown", "ref"):
        assert R.RULES in prompt
        prompt = prompt.replace(R.RULES, UNKNOWN)
    ref_world = None
    if variant == "ref":
        block, rs, rp = reference_block(p)
        ref_world = dict(stones={k: list(v) for k, v in rs.items()}, potions={k: list(v) for k, v in rp.items()})
        assert prompt.count("\nFacts:\n") == 1
        prompt = prompt.replace("\nFacts:\n", "\n" + "\n".join(block) + "\nGiven these facts:\n")
    if EXTRA[variant]:
        prompt = prompt.replace("Give the resulting stone.", EXTRA[variant] + "\nGive the resulting stone.")
    if os.environ.get("DRY"):
        print(prompt)
        print("puzzle world:", p["true_coords"], p["true_potions"])
        return
    if "VL" in R.MODEL:                  # his idea (01-01): a VLM through the text channel only (no image given)
        # text only: the tokenizer's own chat template (the image/video processor needs torchvision, which is not
        # installed in this ROCm venv and is not needed without images)
        from transformers import AutoModelForImageTextToText
        tok = AutoTokenizer.from_pretrained(R.MODEL)
        model = AutoModelForImageTextToText.from_pretrained(R.MODEL, dtype=torch.bfloat16).to(DEV).eval()
        text = tok.apply_chat_template([{"role": "user", "content": [{"type": "text", "text": prompt}]}],
                                       tokenize=False, add_generation_prompt=True)
    else:
        tok = AutoTokenizer.from_pretrained(R.MODEL)
        model = AutoModelForCausalLM.from_pretrained(R.MODEL, dtype=torch.bfloat16).to(DEV).eval()
        text = tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True)
    enc = tok([text], return_tensors="pt").to(DEV)
    name = "%s_one_%s_h%d" % (R.TAG, variant, budget)
    streamer = FileStreamer(tok, os.path.join(HERE, "runs", name + ".txt"))
    torch.manual_seed(0)
    t0 = time.time()
    with torch.no_grad():
        g = model.generate(**enc, max_new_tokens=budget, pad_token_id=tok.pad_token_id, streamer=streamer, **R.SAMPLE)
    out = tok.decode(g[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
    natural = "</think>" in out
    forced = None if natural else R.force(model, tok, text + out + "\n</think>\n\nAnswer:")
    ans = R.parse(out) if natural else R.parse("</think>Answer:" + forced)
    rec = dict(variant=variant, device=DEV, ref_world=ref_world, prompt=prompt, answer=p["answer"], D=p["D"], output=out, natural=natural,
               forced_tail=forced, parsed=ans, correct=(ans or "").lower() == p["answer"].lower(),
               n_tokens=int(g.shape[1] - enc["input_ids"].shape[1]), minutes=round((time.time() - t0) / 60, 1))
    json.dump(rec, open(os.path.join(HERE, "runs", name + ".json"), "w", encoding="utf-8"), indent=1)
    print(name, "natural", natural, "parsed", ans, "answer", p["answer"], "correct", rec["correct"],
          "tokens", rec["n_tokens"], "minutes", rec["minutes"], flush=True)


if __name__ == "__main__":
    main()
