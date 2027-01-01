"""The drawing canvas as a NATIVE tool (his points, 2027-01-01 ~17:10): the model should think until it stops by
itself; whether it calls a tool mid-way is the question; and tool use is the harness's job, so give the canvas in the
function-calling format the model was trained with, not as an instruction in the user prompt.

Same puzzle and the same user prompt as run_one.py `unknown` (rules-unknown, condition min, first puzzle: pebble /
garden / forest / marble, answer forest; the user prompt does not mention any tool). Two arms, differing only in the
tool declared through the model's own chat template (system "# Tools" block):
  draw(commands): dot / arrow / text / clear on a 0-10 canvas; the tool response is the rendered canvas as an image.
  note(lines):    lines added to a notepad; the tool response is the whole notepad as text.
Generation stops at </tool_call> wherever it appears (inside or after the thinking), the call is executed and its
response appended in the template's format (<tool_response> in a user turn), then the assistant turn restarts with
<think>, keeping all earlier text (the template also keeps the thinking inside a tool loop). No per-turn cap: one total
budget (default 16000 tokens); at most 8 tool calls. Own generation loop (vl_gen.py; chunked context, memory cap).
The canvas drawing code is run_draw.py's (reviewed).

usage: HF_HOME=E:/hf-cache LLM_MODEL=Qwen/Qwen3-VL-4B-Thinking DEVICE=cuda:1 python run_tool.py <draw|note> [seed=0]
         [total_budget=16000] [max_calls=8]
       DRY=1 ... prints the initial context.
"""
import importlib.util
import json
import os
import re
import sys
import time

import torch

from vl_gen import VLGen

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rd", os.path.join(HERE, "run_draw.py"))
RD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RD)
R, R1 = RD.R, RD.R1
DEV = os.environ.get("DEVICE", "cpu")
IMG = RD.IMG

TOOLS = {
    "draw": {"type": "function", "function": {
        "name": "draw",
        "description": ("Draw on a canvas with coordinates from 0 to 10 on each axis (x to the right, y upward). "
                        "You are then shown the whole canvas as an image."),
        "parameters": {"type": "object", "properties": {"commands": {"type": "string", "description": (
            "One command per line: 'dot X Y LABEL' (a labelled dot), 'arrow X1 Y1 X2 Y2 LABEL' (a labelled arrow), "
            "'text X Y WORDS', or 'clear' (erase everything).")}}, "required": ["commands"]}}},
    "note": {"type": "function", "function": {
        "name": "note",
        "description": "Write on a notepad. You are then shown the whole notepad.",
        "parameters": {"type": "object", "properties": {"lines": {"type": "string", "description": (
            "One or more lines to add to the notepad; the line 'clear' erases everything.")}}, "required": ["lines"]}}},
}
ARG = {"draw": "commands", "note": "lines"}


def user_prompt():
    """run_one.py's rules-unknown prompt, unchanged (with its own final 'Answer:' instruction)."""
    p, base = RD.puzzle()
    prompt = base[:-len("Give the resulting stone.")] + "Give the resulting stone. End with a line of the form 'Answer: <stone>'."
    return p, prompt


def parse_call(seg):
    """The last <tool_call> JSON in a segment: (name, argument text) or (None, error)."""
    i = seg.rfind("<tool_call>")                    # only the LAST opening tag (review: prose mentions before it)
    j = seg.find("</tool_call>", i + 1) if i >= 0 else -1
    if i < 0 or j < 0:
        return None, "no call"
    try:
        c = json.loads(seg[i + len("<tool_call>"):j].strip())
        a = c.get("arguments", {})
        if isinstance(a, str):
            a = json.loads(a)
        return c.get("name"), a
    except Exception as e:                                                 # noqa: BLE001 (report any parse failure)
        return None, "bad call: %s" % type(e).__name__


def main():
    arm = sys.argv[1]
    assert arm in TOOLS
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    total = int(sys.argv[3]) if len(sys.argv) > 3 else 16000
    max_calls = int(sys.argv[4]) if len(sys.argv) > 4 else 8
    p, prompt = user_prompt()
    if os.environ.get("TEST_FORCE_TOOL") == "1":              # smoke tests only: exercise the tool path (never in real runs)
        prompt += " Before answering, use the tool once."
    from transformers import AutoImageProcessor, AutoModelForImageTextToText, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(R.MODEL)
    text = tok.apply_chat_template([{"role": "user", "content": [{"type": "text", "text": prompt}]}], tools=[TOOLS[arm]],
                                   tokenize=False, add_generation_prompt=True)
    assert text.endswith("<|im_start|>assistant\n<think>\n") and prompt in text
    name = "%s_tool_%s_s%d" % (R.TAG, arm, seed) + ("_TEST" if os.environ.get("TEST_FORCE_TOOL") == "1" else "")
    outdir = os.path.join(HERE, "runs", name)
    os.makedirs(outdir, exist_ok=True)
    if os.environ.get("DRY"):
        print(text)
        return
    ip = AutoImageProcessor.from_pretrained(R.MODEL, backend="pil")
    model = AutoModelForImageTextToText.from_pretrained(R.MODEL, dtype=torch.bfloat16).to(DEV).eval()
    VG = VLGen(model, tok, torch.device(DEV))
    pad_id = tok.convert_tokens_to_ids("<|image_pad|>")
    stop = (tok.convert_tokens_to_ids("</tool_call>"),)
    sgen = torch.Generator(device=torch.device(DEV)).manual_seed(seed)
    smp = dict(temperature=R.SAMPLE["temperature"], top_k=R.SAMPLE.get("top_k"), top_p=R.SAMPLE["top_p"])
    images, pix, grids = [], [], []
    canvas, notepad = RD.Canvas(), []
    segs, used, t0 = [], 0, time.time()

    def gen(txt, n, greedy=False, stream=None, stop_ids=()):
        parts = txt.split(IMG)
        assert len(parts) == len(images) + 1
        full = parts[0]
        for k, g in enumerate(grids):
            full += "<|vision_start|>" + "<|image_pad|>" * int(g.prod() // ip.merge_size ** 2) + "<|vision_end|>" + parts[k + 1]
        ids = tok([full], return_tensors="pt")["input_ids"]
        assert int((ids == pad_id).sum()) == sum(int(g.prod() // ip.merge_size ** 2) for g in grids)
        fh = open(stream, "a", encoding="utf-8") if stream else None
        buf = []

        def on_tok(t):
            if fh:
                buf.append(t)
                if len(buf) >= 16:
                    fh.write(tok.decode(buf, skip_special_tokens=False))
                    fh.flush()
                    buf.clear()
        new, fin = VG.run(ids, pix, grids, max_new=n, sample=None if greedy else smp, seed_gen=sgen, on_token=on_tok,
                          stop_ids=stop_ids)
        if fh:
            fh.write(tok.decode(buf, skip_special_tokens=False))
            fh.close()
        stopped_at_call = bool(new) and new[-1] in stop_ids
        return tok.decode(new, skip_special_tokens=False), len(new), fin, stopped_at_call

    def save(final=False, **extra):
        rs = dict(arm=arm, seed=seed, prompt=prompt, tool=TOOLS[arm], answer_true=p["answer"], D=p["D"], n_tokens=used,
                  n_segments=len(segs), minutes=round((time.time() - t0) / 60, 1), device=DEV, finished=final,
                  segments=segs, transcript=text, **extra)
        json.dump(rs, open(os.path.join(outdir, "result.json"), "w", encoding="utf-8"), indent=1)
        return rs

    answer, calls, end = None, 0, None
    while True:
        n = total - used
        if n <= 0:
            end = "budget"
            break
        live = os.path.join(outdir, "seg%d.txt" % len(segs))
        open(live, "w", encoding="utf-8").close()
        if os.environ.get("TEST_FORCE_TOOL") == "1" and not segs:   # smoke test only: a scripted first call
            arg = {"draw": {"commands": "dot 2 2 pebble\ndot 6 2 garden\narrow 2 2 6 2 p4"},
                   "note": {"lines": "pebble + p4 -> garden"}}[arm]
            out = "Let me use the tool.\n</think>\n\n<tool_call>\n" + json.dumps({"name": arm, "arguments": arg}) + "\n</tool_call>"
            k, fin, at_call = 0, True, True
        else:
            out, k, fin, at_call = gen(text, n, stream=live, stop_ids=stop if calls < max_calls else ())
        used += k
        clean = out.replace("<|im_end|>", "").replace("<|endoftext|>", "")
        text += clean
        rec = dict(seg=len(segs), tokens=k, output=clean, tool_call=at_call)
        if at_call:
            calls += 1
            turn_text = text[text.rfind("<|im_start|>assistant"):]                 # this assistant turn, call included
            inside = "</think>" not in turn_text[:turn_text.rfind("<tool_call>")]  # called before closing its thinking
            rec["call_inside_think"] = inside
            nm, arg = parse_call(clean)
            rec["call_name"], rec["call_args"] = nm, arg
            if nm == arm and isinstance(arg, dict) and isinstance(arg.get(ARG[arm]), str):
                lines = [ln.strip() for ln in arg[ARG[arm]].splitlines()]
                if arm == "draw":
                    bad = canvas.apply(lines)
                    im = canvas.render()
                    path = os.path.join(outdir, "call%d.png" % calls)
                    im.save(path)
                    o = ip(images=[im], return_tensors="pt")
                    images.append(im)
                    pix.append(o["pixel_values"])
                    grids.append(o["image_grid_thw"][0])
                    resp = IMG + (("\nIgnored lines: %s" % "; ".join(bad)) if bad else "")
                    rec.update(image=path, ignored=bad, items=[list(i) for i in canvas.items])
                else:
                    for ln in lines:
                        if ln == "clear":
                            notepad = []
                        elif ln:
                            notepad.append(ln)
                    resp = "\n".join(notepad) if notepad else "(empty)"
                    rec.update(notepad=list(notepad))
            else:
                resp = "Error: could not use this call (%s)." % (arg if nm is None else "unknown function or arguments")
            rec["response"] = resp.replace(IMG, "[image]")
            text += "<|im_end|>\n<|im_start|>user\n<tool_response>\n" + resp + "\n</tool_response><|im_end|>\n" \
                    "<|im_start|>assistant\n<think>\n"
            segs.append(rec)
            save()
            print("seg", rec["seg"], "tokens", k, "tool call", nm, "inside think", inside, flush=True)
            continue
        reply = clean.split("</think>")[-1] if "</think>" in clean else ""
        answer = R.parse("</think>" + reply) if reply else None
        rec["answer"] = answer
        segs.append(rec)
        save()
        print("seg", rec["seg"], "tokens", k, "eos", fin, "answer", answer, flush=True)
        end = "eos" if fin else "budget"
        break
    forced = None
    if answer is None:                                 # forced one-word answer, greedy, images kept (as run_draw)
        tail = text[text.rfind("<|im_start|>assistant"):]
        closing = "" if "</think>" in tail else "\n</think>\n\n"
        forced, _, _, _ = gen(text + closing + "Answer:", 12, greedy=True)
        answer = R.parse("</think>Answer:" + forced)
    res = save(final=True, end=end, n_calls=calls, parsed=answer, forced_tail=forced,
               correct=(answer or "").lower() == p["answer"].lower())
    print(name, "answer", answer, "correct", res["correct"], "calls", calls, "tokens", used, "end", end, "minutes",
          res["minutes"], flush=True)


if __name__ == "__main__":
    main()
