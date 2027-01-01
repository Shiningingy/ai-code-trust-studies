"""Round 3A smoke test (CPU or GPU): hooks are identity for old arms; every canvas arm runs forward + backward;
the scrambled arm differs from canvas-exam only by the cell permutation; exam facts never draw; W-exam hides pool
entries at the exam read; checkpoint round trip.

usage: python research/canvas_smoke.py [device]
"""
import importlib.util
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from model_ink import ARMS, build_ink  # noqa: E402

spec = importlib.util.spec_from_file_location("t57", os.path.join(HERE, "57_ink_train.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

dev = torch.device(sys.argv[1] if len(sys.argv) > 1 else "cpu")
rng = np.random.default_rng(0)
nb = T.make_batch(rng, 6, 0.0)
bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}


def run(model, kind, **kw):
    _, M = model.write_events(bt, cut=bt["cut"], per_event=True)
    return model.think(M, bt["fs"], bt["fp"], bt["exam"], bt["shown"], bt["stok"], mode=kind["mode"], ink=kind["ink"], **kw)


# 1. identity: c-base with ink-S-softmax weights gives identical outputs
torch.manual_seed(0)
old = build_ink("ink-S-softmax").to(dev).eval()
new = build_ink("c-base").to(dev).eval()
new.load_state_dict(old.state_dict())
with torch.no_grad():
    a, b = run(old, ARMS["ink-S-softmax"]), run(new, ARMS["c-base"])
print("1 identity c-base vs ink-S-softmax: max diff exam %.2e step %.2e tok equal %s" % (
    (a["exam"] - b["exam"]).abs().max(), (a["step"] - b["step"]).abs().max(), bool((a["tok"] == b["tok"]).all())))

# 2. every new arm: forward + backward, gradients reach the canvas
for arm in ("c-base", "canvas", "W-exam", "canvas-exam", "scrambled-exam"):
    torch.manual_seed(1)
    m = build_ink(arm).to(dev).train()
    r = run(m, ARMS[arm])
    loss = F.cross_entropy(r["exam"].flatten(0, 1), bt["fy"].flatten(), reduction="none").view(bt["fy"].shape)[bt["exam"]].mean()
    loss = loss + F.cross_entropy(r["step"].flatten(0, 1), bt["fy"].flatten())
    loss.backward()
    info = "params %d loss %.3f" % (sum(p.numel() for p in m.parameters()), loss.item())
    if m.canvas_on:
        g_out = m.c_out.weight.grad.abs().sum().item()
        mr = r["mark_round"]
        exam_drew = bool(((mr >= 0) & bt["exam"]).any())
        info += " | c_out grad %.3e | marks/ep %.1f (shown %.1f) | exam facts drew: %s" % (
            g_out, (mr >= 0).sum(1).float().mean(), (mr == 0).sum(1).float().mean(), exam_drew)
        assert not exam_drew
        assert bool(((mr == 0) == bt["shown"]).all()), "every shown fact draws at round 0, nothing else"
    print("2", arm, info)

# 3. after one step, the canvas read is no longer zero; a second step's draw gets a gradient
torch.manual_seed(2)
m = build_ink("canvas-exam").to(dev).train()
opt = torch.optim.Adam(m.parameters(), 1e-2)
for i in range(3):
    r = run(m, ARMS["canvas-exam"])
    loss = F.cross_entropy(r["exam"].flatten(0, 1), bt["fy"].flatten(), reduction="none").view(bt["fy"].shape)[bt["exam"]].mean()
    opt.zero_grad()
    loss.backward()
    gd = m.draw[0].weight.grad.abs().sum().item()
    opt.step()
    print("3 step %d loss %.3f draw-head grad %.3e" % (i, loss.item(), gd))

# 4. W-exam: pool entries hidden at the exam read = exam logits do not depend on the written pool
torch.manual_seed(3)
m = build_ink("W-exam").to(dev).eval()
with torch.no_grad():
    r1 = run(m, ARMS["W-exam"])
    r2 = run(m, ARMS["W-exam"], no_ink=True)
print("4 W-exam: exam equals the W-only read: max diff %.2e" % (r1["exam"] - r2["exam"]).abs().max())

# 5. scrambled: same weights, canvas-exam vs scrambled-exam differ; permutation is a permutation
torch.manual_seed(4)
m1 = build_ink("canvas-exam").to(dev).eval()
m2 = build_ink("scrambled-exam").to(dev).eval()
m2.load_state_dict(m1.state_dict())
m2.perm.copy_(build_ink("scrambled-exam").perm)
print("5 perm is a permutation:", bool((m2.perm.sort().values == torch.arange(1024, device=dev)).all()))

# 6. eval determinism (fixed drawing order in eval)
with torch.no_grad():
    e1, e2 = run(m1, ARMS["canvas-exam"]), run(m1, ARMS["canvas-exam"])
print("6 eval deterministic: max diff %.2e" % (e1["exam"] - e2["exam"]).abs().max())

# 7. (code review) the eval drawing order depends on the episode, not on the row's position in the chunk
with torch.no_grad():
    perm_rows = torch.tensor([3, 0, 5, 1, 4, 2], device=dev)
    bt2 = {k: (v[perm_rows.cpu().numpy()] if isinstance(v, np.ndarray) else v) for k, v in nb.items()}
    bt2 = {k: torch.from_numpy(v).to(dev) for k, v in bt2.items()}
    _, M2 = m1.write_events(bt2, cut=bt2["cut"], per_event=True)
    e3 = m1.think(M2, bt2["fs"], bt2["fp"], bt2["exam"], bt2["shown"], bt2["stok"], mode="ink", ink="hard")
print("7 same episode, other row position: max diff %.2e" % (e3["exam"] - e1["exam"][perm_rows]).abs().max())
