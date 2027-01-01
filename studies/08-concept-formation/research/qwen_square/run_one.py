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
}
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
    if variant == "unknown":
        assert R.RULES in prompt
        prompt = prompt.replace(R.RULES, UNKNOWN)
    if EXTRA[variant]:
        prompt = prompt.replace("Give the resulting stone.", EXTRA[variant] + "\nGive the resulting stone.")
    if "VL" in R.MODEL:                  # his idea (01-01): a VLM through the text channel only (no image given)
        # text only: the tokenizer's own chat template (the image/video processor needs torchvision, which is not
        # installed in this ROCm venv and is not needed without images)
        from transformers import AutoModelForImageTextToText
        tok = AutoTokenizer.from_pretrained(R.MODEL)
        model = AutoModelForImageTextToText.from_pretrained(R.MODEL, dtype=torch.bfloat16).eval()
        text = tok.apply_chat_template([{"role": "user", "content": [{"type": "text", "text": prompt}]}],
                                       tokenize=False, add_generation_prompt=True)
    else:
        tok = AutoTokenizer.from_pretrained(R.MODEL)
        model = AutoModelForCausalLM.from_pretrained(R.MODEL, dtype=torch.bfloat16).eval()
        text = tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True)
    enc = tok([text], return_tensors="pt")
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
    rec = dict(variant=variant, prompt=prompt, answer=p["answer"], D=p["D"], output=out, natural=natural,
               forced_tail=forced, parsed=ans, correct=(ans or "").lower() == p["answer"].lower(),
               n_tokens=int(g.shape[1] - enc["input_ids"].shape[1]), minutes=round((time.time() - t0) / 60, 1))
    json.dump(rec, open(os.path.join(HERE, "runs", name + ".json"), "w", encoding="utf-8"), indent=1)
    print(name, "natural", natural, "parsed", ans, "answer", p["answer"], "correct", rec["correct"],
          "tokens", rec["n_tokens"], "minutes", rec["minutes"], flush=True)


if __name__ == "__main__":
    main()
