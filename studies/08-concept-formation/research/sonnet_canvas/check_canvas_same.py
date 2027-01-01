"""Asserts canvas_render.Canvas draws pixel-identical images to qwen_square/run_draw.Canvas (run with the LLM venv)."""
import importlib.util
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "qwen_square"))
import canvas_render as CR  # noqa: E402

spec = importlib.util.spec_from_file_location("rd", os.path.join(HERE, "..", "qwen_square", "run_draw.py"))
RD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RD)
cmds = ["- dot 2, 2 pebble", "Dot (6,2) garden", "1. dot 2 6 marble", "dot 6 6 forest", "arrow 2 2 6 2 p4",
        "arrow 6 2 2 2 p9", "arrow 2 2 2 6 p6", "arrow 6 2 6 6 p6", "dot 10 10 rightedge", "text 1 9 hello",
        "dot nan 2 x", "dot 12 5 off", "clear", "dot 3 3 a", "arrow 3 3 7 8 q"]
for cut in (12, len(cmds)):
    a, b = CR.Canvas(), RD.Canvas()
    assert a.apply(cmds[:cut]) == b.apply(cmds[:cut])
    assert (np.asarray(a.render()) == np.asarray(b.render())).all()
print("canvas_render == run_draw.Canvas: identical")
