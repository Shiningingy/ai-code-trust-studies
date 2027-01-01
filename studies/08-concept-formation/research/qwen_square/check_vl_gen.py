"""Checks vl_gen.VLGen against transformers' generate() (greedy) and itself across chunk sizes, then its speed.
usage: HF_HOME=E:/hf-cache python check_vl_gen.py
"""
import os
import time

import numpy as np
import torch
from PIL import Image, ImageDraw
from transformers import AutoImageProcessor, AutoModelForImageTextToText, AutoTokenizer

from vl_gen import VLGen

M = "Qwen/Qwen3-VL-4B-Thinking"
dev = torch.device("cuda:1")
tok = AutoTokenizer.from_pretrained(M)
ip = AutoImageProcessor.from_pretrained(M, backend="pil")
model = AutoModelForImageTextToText.from_pretrained(M, dtype=torch.bfloat16).to(dev).eval()
G = VLGen(model, tok, dev)


def expand(text, grids):
    parts = text.split("<|vision_start|><|image_pad|><|vision_end|>")
    full = parts[0]
    for k, g in enumerate(grids):
        full += "<|vision_start|>" + "<|image_pad|>" * int(g.prod() // ip.merge_size ** 2) + "<|vision_end|>" + parts[k + 1]
    return tok([full], return_tensors="pt")["input_ids"]


def hf(ids, pix, grids, n):
    kw = {}
    if grids:
        kw = dict(pixel_values=torch.cat(pix).to(dev, torch.bfloat16), image_grid_thw=torch.stack(grids).to(dev),
                  mm_token_type_ids=(ids == G.pad).int().to(dev))
    with torch.no_grad():
        g = model.generate(input_ids=ids.to(dev), attention_mask=torch.ones_like(ids).to(dev), **kw, max_new_tokens=n,
                           do_sample=False, pad_token_id=tok.pad_token_id)
    return g[0, ids.shape[1]:].tolist()


# 1. text only, greedy: ours vs generate, and ours with tiny chunks
t = "<|im_start|>user\nA potion turns pebble into garden. What could a second potion do? Think briefly.<|im_end|>\n<|im_start|>assistant\n<think>\n"
ids = expand(t, [])
a = hf(ids, None, [], 40)
b, _ = G.run(ids, max_new=40)
G.chunk = 7
c, _ = G.run(ids, max_new=40)
G.chunk = 1024
print("1 text greedy: ours == generate", a == b, "| chunk 7 == chunk 1024", b == c)
if a != b:
    print("   generate:", tok.decode(a)); print("   ours:    ", tok.decode(b))

# 2. two images in separate turns (as run_draw builds them), greedy
ims = []
for k in range(2):
    im = Image.new("RGB", (512, 512), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([100 + 150 * k, 200, 140 + 150 * k, 240], fill="black")
    d.text((100 + 150 * k, 250), "pebble" if k == 0 else "garden", fill="black")
    ims.append(im)
pix, grids = [], []
for im in ims:
    o = ip(images=[im], return_tensors="pt")
    pix.append(o["pixel_values"])
    grids.append(o["image_grid_thw"][0])
IMG = "<|vision_start|><|image_pad|><|vision_end|>"
t2 = ("<|im_start|>user\nHere is a canvas:\n" + IMG + "<|im_end|>\n<|im_start|>assistant\n<think>\nI see one dot.\n</think>\n\n"
      "One dot.<|im_end|>\n<|im_start|>user\nHere is the canvas now:\n" + IMG + "\nWhat changed?<|im_end|>\n"
      "<|im_start|>assistant\n<think>\n")
ids2 = expand(t2, grids)
a = hf(ids2, pix, grids, 40)
b, _ = G.run(ids2, pix, grids, max_new=40)
G.chunk = 100                                         # forces cuts next to / across image spans (moved past them)
c, _ = G.run(ids2, pix, grids, max_new=40)
G.chunk = 1024
print("2 images greedy: ours == generate", a == b, "| chunk 100 == chunk 1024", b == c, "| context", ids2.shape[1])
if a != b:
    print("   generate:", tok.decode(a)); print("   ours:    ", tok.decode(b))

# 3. sampling runs and is reproducible with a seeded generator
s = dict(temperature=1.0, top_k=20, top_p=0.95)
g1 = torch.Generator(device=dev).manual_seed(0)
g2 = torch.Generator(device=dev).manual_seed(0)
x, _ = G.run(ids, max_new=30, sample=s, seed_gen=g1)
y, _ = G.run(ids, max_new=30, sample=s, seed_gen=g2)
print("3 sampling reproducible:", x == y)

# 4. speed as the context grows (sampling, 3000 tokens)
g = torch.Generator(device=dev).manual_seed(1)
t4 = "<|im_start|>user\nWrite a very long, detailed story about a lighthouse keeper.<|im_end|>\n<|im_start|>assistant\n<think>\n"
st = {"t": time.time(), "n": 0}


def tick(_):
    st["n"] += 1
    if st["n"] % 500 == 0:
        now = time.time()
        print("4 tokens %5d  last-500 %.1f tok/s  alloc %.2f GB  reserved %.2f GB" % (
            st["n"], 500 / (now - st["t"]), torch.cuda.memory_allocated(dev) / 1e9, torch.cuda.memory_reserved(dev) / 1e9),
            flush=True)
        st["t"] = now


G.eos = set()                                          # run the full 3000
G.run(expand(t4, []), max_new=3000, sample=s, seed_gen=g, on_token=tick)
print("peak GB", round(torch.cuda.max_memory_allocated(dev) / 1e9, 2))
