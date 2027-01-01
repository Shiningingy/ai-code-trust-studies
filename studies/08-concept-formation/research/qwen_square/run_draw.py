"""A drawing canvas for the VL model, with a notepad control (his idea, 2027-01-01 ~13:30: "should we give it our
canvas?"). Same puzzle and rules-unknown prompt as run_one.py `unknown` (condition min, first puzzle: pebble / garden /
forest / marble, answer forest). Two arms, identical except for the tool:

  draw: the model may end a reply with <draw> ... </draw> commands (dot / arrow / text / clear on a 0-10 square);
        we render the canvas to a 512 x 512 PNG and show it back as an image in the next user turn.
  note: the model may end a reply with <note> ... </note> lines; we show the whole notepad back as text.

The question: does the model, once it must place stones somewhere, draw the same potion as the same direction, and
does it read the square off the picture? The notepad control separates "a scratch space and extra turns" from "seeing a
picture" (as the scrambled control does in round 3A).

Multi-turn text is built by hand so that earlier thinking stays in the context for both arms (the chat template would
drop it); image placeholders are expanded as the Qwen3-VL processor does (grid t*h*w / merge^2 pads per image), because
the full processor needs torchvision for its video part, which this ROCm venv does not have.

usage: HF_HOME=E:/hf-cache LLM_MODEL=Qwen/Qwen3-VL-4B-Thinking DEVICE=cuda:1 python run_draw.py <draw|note> [seed=0]
         [total_budget=16000] [turn_budget=8000] [max_turns=6]
       DRY=1 ... prints both prompts and renders a test canvas.
"""
import importlib.util
import json
import math
import os
import random
import re
import sys
import time

import torch
from PIL import Image, ImageDraw, ImageFont

from vl_gen import VLGen

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rq", os.path.join(HERE, "run_qwen.py"))
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
spec1 = importlib.util.spec_from_file_location("r1", os.path.join(HERE, "run_one.py"))
R1 = importlib.util.module_from_spec(spec1)
spec1.loader.exec_module(R1)

DEV = os.environ.get("DEVICE", "cpu")
TOOL = {
    "draw": ("You have a drawing canvas with coordinates from 0 to 10 on each axis (x to the right, y upward). "
             "To draw, put commands between <draw> and </draw> at the end of your reply, one per line:\n"
             "  dot X Y LABEL            a dot at (X, Y) with a label\n"
             "  arrow X1 Y1 X2 Y2 LABEL  an arrow from (X1, Y1) to (X2, Y2) with a label\n"
             "  text X Y WORDS           words written at (X, Y)\n"
             "  clear                    erase everything\n"
             "After each drawing you will be shown the whole canvas as an image, and you can continue. Drawing is "
             "optional. When you are done, end your reply with a line of the form 'Answer: <stone>'."),
    "note": ("You have a notepad. To write on it, put lines between <note> and </note> at the end of your reply; they "
             "are added to the notepad (the line 'clear' erases everything). After each note you will be shown the whole "
             "notepad, and you can continue. Using the notepad is optional. When you are done, end your reply with a "
             "line of the form 'Answer: <stone>'."),
}
IMG = "<|vision_start|><|image_pad|><|vision_end|>"
SIZE, MARGIN = 512, 36


def puzzle():
    """run_one.py's puzzle and its rules-unknown prompt, without the final instruction line (the tool text ends it)."""
    R.G.make_world = R.make_world_words
    rng = random.Random(20261231 + 22)
    puzzles = []
    for c in R.CONDS:
        for _ in range(20):
            puzzles.append(R.k20(rng, R.G.make_puzzle(rng, "k10")) if c == "k20" else R.G.make_puzzle(rng, c))
    p = puzzles[0]
    assert p["cond"] == "min"
    prompt = R.prompt_of(p).replace(R.RULES, R1.UNKNOWN)
    last = "Give the resulting stone. End with a line of the form 'Answer: <stone>'."
    assert prompt.endswith(last)
    return p, prompt[:-len(last)] + "Give the resulting stone."


class Canvas:
    def __init__(self):
        self.items = []

    def apply(self, lines):
        """Returns the ignored lines with a reason. Tolerant of list markers, commas, parentheses and case (review)."""
        bad = []
        for ln in lines:
            s = re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", ln)
            s = s.replace(",", " ").replace("(", " ").replace(")", " ")
            t = s.split()
            if not t:
                continue
            cmd = t[0].lower()
            nnum = {"dot": 2, "text": 2, "arrow": 4}.get(cmd)
            if cmd == "clear" and len(t) == 1:
                self.items = []
                continue
            if nnum is None or len(t) < nnum + 1:
                bad.append("%s (not a command)" % ln)
                continue
            try:
                v = [float(x) for x in t[1:nnum + 1]]
            except ValueError:
                bad.append("%s (not numbers)" % ln)
                continue
            if not all(math.isfinite(x) for x in v):
                bad.append("%s (not numbers)" % ln)
                continue
            if not all(0 <= x <= 10 for x in v):
                bad.append("%s (outside 0-10)" % ln)
                continue
            self.items.append(tuple([cmd] + v + [" ".join(t[nnum + 1:])]))
        return bad

    def render(self):
        im = Image.new("RGB", (SIZE, SIZE), "white")
        d = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=15)
        small = ImageFont.load_default(size=11)
        sc = (SIZE - 2 * MARGIN) / 10.0

        def xy(x, y):
            return MARGIN + x * sc, SIZE - MARGIN - y * sc
        for k in range(11):                       # axis numbers on the border only; no interior grid (review: a grid
            a, _ = xy(k, 0)                       # invites placing stones on its corners)
            _, b = xy(0, k)
            d.line([(a, SIZE - MARGIN), (a, SIZE - MARGIN + 4)], fill=(150, 150, 150))
            d.line([(MARGIN - 4, b), (MARGIN, b)], fill=(150, 150, 150))
            d.text((a - 3, SIZE - MARGIN + 6), str(k), fill=(150, 150, 150), font=small)
            d.text((MARGIN - 18, b - 6), str(k), fill=(150, 150, 150), font=small)
        d.rectangle([xy(0, 10), xy(10, 0)], outline=(180, 180, 180))

        def label(x, y, s, fill, f):                                    # keep labels inside the image (review)
            w = d.textlength(s, font=f)
            x = min(x, SIZE - 4 - w)
            d.text((max(x, 2), max(y, 2)), s, fill=fill, font=f)
        for it in self.items:
            if it[0] == "arrow":
                (x1, y1), (x2, y2) = xy(it[1], it[2]), xy(it[3], it[4])
                vx, vy = x2 - x1, y2 - y1
                n = max((vx * vx + vy * vy) ** 0.5, 1e-6)
                ux, uy = vx / n, vy / n
                ox, oy = -uy * 4, ux * 4                  # shift to one side of travel: reversed pairs separate (review)
                x1, y1, x2, y2 = x1 + ox, y1 + oy, x2 + ox, y2 + oy
                d.line([(x1, y1), (x2, y2)], fill=(30, 80, 200), width=2)
                hx, hy = x2 - 12 * ux, y2 - 12 * uy
                d.polygon([(x2, y2), (hx - 6 * uy, hy + 6 * ux), (hx + 6 * uy, hy - 6 * ux)], fill=(30, 80, 200))
                label((x1 + x2) / 2 + ox * 3, (y1 + y2) / 2 + oy * 3 - 8, it[5], (30, 80, 200), font)
        for it in self.items:
            if it[0] == "dot":
                x, y = xy(it[1], it[2])
                d.ellipse([x - 5, y - 5, x + 5, y + 5], fill="black")
                label(x + 7, y - 18, it[3], "black", font)
            elif it[0] == "text":
                x, y = xy(it[1], it[2])
                label(x, y - 8, it[3], (120, 40, 40), font)
        return im


def block(reply, tag):
    """The last block; a one-line block that only quotes the tags in prose ('<draw> and </draw>') is skipped (review)."""
    m = re.findall(r"<%s>(.*?)</%s>" % (tag, tag), reply, re.S)
    m = [b for b in m if "\n" in b.strip() or len(b.strip().split()) > 2] or m
    return None if not m else [ln.strip() for ln in m[-1].strip().splitlines()]


def main():
    arm = sys.argv[1]
    assert arm in TOOL
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    total = int(sys.argv[3]) if len(sys.argv) > 3 else 16000
    per_turn = int(sys.argv[4]) if len(sys.argv) > 4 else 8000
    max_turns = int(sys.argv[5]) if len(sys.argv) > 5 else 6
    p, base = puzzle()
    prompt = base + "\n" + TOOL[arm]
    name = "%s_draw_%s_s%d" % (R.TAG, arm, seed)
    outdir = os.path.join(HERE, "runs", name)
    os.makedirs(outdir, exist_ok=True)
    if os.environ.get("DRY"):
        print(prompt)
        c = Canvas()
        print("bad:", c.apply(["dot 2 2 pebble", "dot 6 2 garden", "arrow 2 2 6 2 p4", "text 1 9 hello", "nonsense 1"]))
        c.render().save(os.path.join(outdir, "dry.png"))
        return
    from transformers import AutoImageProcessor, AutoModelForImageTextToText, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(R.MODEL)
    ip = AutoImageProcessor.from_pretrained(R.MODEL, backend="pil")
    model = AutoModelForImageTextToText.from_pretrained(R.MODEL, dtype=torch.bfloat16).to(DEV).eval()
    pad_id = tok.convert_tokens_to_ids("<|image_pad|>")
    VG = VLGen(model, tok, torch.device(DEV))                    # own loop: chunked context read, memory cap (vl_gen.py)
    sgen = torch.Generator(device=torch.device(DEV)).manual_seed(seed)
    smp = dict(temperature=R.SAMPLE["temperature"], top_k=R.SAMPLE.get("top_k"), top_p=R.SAMPLE["top_p"])
    text = "<|im_start|>user\n" + prompt + "<|im_end|>\n<|im_start|>assistant\n<think>\n"
    images, pix, grids = [], [], []
    canvas, notepad = Canvas(), []
    turns, used, answer, t0 = [], 0, None, time.time()

    def gen(txt, n, greedy=False, stream=None):
        parts = txt.split(IMG)
        assert len(parts) == len(images) + 1
        full = parts[0]
        for k, g in enumerate(grids):                                       # expand pads as the processor does
            full += "<|vision_start|>" + "<|image_pad|>" * int(g.prod() // ip.merge_size ** 2) + "<|vision_end|>" + parts[k + 1]
        ids = tok([full], return_tensors="pt")["input_ids"]
        assert int((ids == pad_id).sum()) == sum(int(g.prod() // ip.merge_size ** 2) for g in grids)
        fh = open(stream, "a", encoding="utf-8") if stream else None
        buf = []

        def on_tok(t):
            if fh:
                buf.append(t)
                if len(buf) >= 16:
                    fh.write(tok.decode(buf, skip_special_tokens=True))
                    fh.flush()
                    buf.clear()
        new, _ = VG.run(ids, pix, grids, max_new=n, sample=None if greedy else smp, seed_gen=sgen, on_token=on_tok)
        if fh:
            fh.write(tok.decode(buf, skip_special_tokens=True))
            fh.close()
        return tok.decode(new, skip_special_tokens=True), len(new)

    def save(final=False, **extra):
        rs = dict(arm=arm, seed=seed, prompt=prompt, answer_true=p["answer"], D=p["D"], n_tokens=used,
                  n_turns=len(turns), minutes=round((time.time() - t0) / 60, 1), device=DEV, finished=final,
                  turns=turns, transcript=text, **extra)
        json.dump(rs, open(os.path.join(outdir, "result.json"), "w", encoding="utf-8"), indent=1)
        return rs

    for turn in range(max_turns):
        n = min(per_turn, total - used)
        if n <= 200:
            break
        live = os.path.join(outdir, "turn%d.txt" % turn)
        open(live, "w", encoding="utf-8").close()
        out, k = gen(text, n, stream=live)
        used += k
        think_forced = "</think>" not in out
        k2 = 0
        if think_forced and total - used > 50:                             # let it still write a reply (and a drawing)
            out += "\n</think>\n\n"
            with open(live, "a", encoding="utf-8") as fh:
                fh.write("\n</think>\n\n")
            more, k2 = gen(text + out, min(1200, total - used), stream=live)
            out += more
            used += k2
        text += out
        reply = out.split("</think>")[-1]
        cmds = block(reply, "draw" if arm == "draw" else "note")
        ans = R.parse("</think>" + reply)
        rec = dict(turn=turn, tokens=k + k2, think_forced=think_forced, output=out, commands=cmds, answer=ans,
                   answer_with_block=bool(ans) and cmds is not None)    # a final drawing/note is saved but never shown
        if cmds is not None:
            if arm == "draw":
                bad = canvas.apply(cmds)
                im = canvas.render()
                path = os.path.join(outdir, "turn%d.png" % turn)
                im.save(path)
                rec.update(image=path, ignored=bad, items=[list(i) for i in canvas.items])
            else:
                for ln in cmds:
                    if ln == "clear":
                        notepad = []
                    elif ln:
                        notepad.append(ln)
                rec.update(notepad=list(notepad))
        turns.append(rec)
        save()
        print("turn", turn, "tokens", k + k2, "think_forced", think_forced, "commands", None if cmds is None else len(cmds),
              "answer", ans, flush=True)
        if ans:
            answer = ans
            break
        if cmds is None:                                                   # neither a tool call nor an answer
            user = "Please give your final answer as a line of the form 'Answer: <stone>'."
        elif arm == "draw":
            o = ip(images=[im], return_tensors="pt")
            images.append(im)
            pix.append(o["pixel_values"])
            grids.append(o["image_grid_thw"][0])
            user = "Here is the canvas now:\n" + IMG + ("\n(Ignored lines: %s)" % "; ".join(bad) if bad else "")
        else:
            user = "Here is the notepad now:\n" + ("\n".join(notepad) if notepad else "(empty)")
        text += "<|im_end|>\n<|im_start|>user\n" + user + "<|im_end|>\n<|im_start|>assistant\n<think>\n"
    forced = None
    if answer is None:     # forced one-word answer, greedy, WITH the images in context for both arms (review: R.force is
        closing = "" if text.rstrip().endswith("</think>") else "\n</think>\n\n"          # text-only)
        forced, _ = gen(text + closing + "Answer:", 12, greedy=True)
        answer = R.parse("</think>Answer:" + forced)
    res = save(final=True, parsed=answer, forced_tail=forced, correct=(answer or "").lower() == p["answer"].lower())
    print(name, "answer", answer, "correct", res["correct"], "turns", len(turns), "tokens", used, "minutes",
          res["minutes"], flush=True)


if __name__ == "__main__":
    main()
