"""1. kc off: new model_reservoir.py == v0.1 (52d1459) on the same episodes.
2. kc on: dev-episode diagnostics (KC firing, untrained recall on shown facts), a few settings.
Run from the study folder with the old file saved as scratchpad/mr_v01.py."""
import importlib.util
import sys
import time

import numpy as np
import torch

sys.path.insert(0, ".")
import data as D
import model_reservoir as MR
from oracle import outcome

spec = importlib.util.spec_from_file_location("mr_v01", sys.argv[1])
OLD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OLD)
dev = sys.argv[2] if len(sys.argv) > 2 else "cuda:1"
torch.set_num_threads(4)

rng = np.random.default_rng(5)
eps = [D.make_episode(rng) for _ in range(16)]
qs = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in eps])
for cfg in ():
    a = OLD.Reservoir(cfg, dev, 0)
    b = MR.Reservoir(cfg, dev, 0)
    a.gain = b.gain = 0.4
    oa, ob = a.run(eps, qs), b.run(eps, qs)
    print("equivalence", "lif" if cfg.get("lif", True) else "tanh",
          float((oa["concept"] - ob["concept"]).abs().max()), float((oa["evoked"] - ob["evoked"]).abs().max()),
          oa["rate"], ob["rate"])


def recall_dev(R, n=128):
    rng2 = np.random.default_rng(99)
    E2 = [D.make_episode(rng2) for _ in range(n)]
    OUTC = torch.tensor(np.stack([R.in_cells[2][t] for t in range(D.STONE_POOL)]), device=R.dev)
    hit = tot = 0
    hit_any = 0
    kr = []
    for a in range(0, n, 32):
        ch = E2[a:a + 32]
        q = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
        out = R.run(ch, q)
        kr.append(out.get("kc_rate", 0))
        pred = out["evoked"][:, :, OUTC].mean(-1).argmax(-1).cpu().numpy()
        for j, e in enumerate(ch):
            shown = {s * 6 + p for k, s, p in e["events"] if k == D.EV_EXP}
            for x in shown:
                t = e["st"][outcome(e["sigma"], e["pmap"], x // 6, x % 6)]
                hit += int(pred[j, x] == t)
                tot += 1
    return hit / max(tot, 1), float(np.mean(kr))


cal_eps = [D.make_episode(rng) for _ in range(32)]
G = dict(kc=True, kc_gate=True, kc_frac=0.02)
runs = []
for pn in (0.5, 0.8):
    for g in (0.05, 0.1, 0.2, 0.3):
        for fh in (True, False):
            runs.append(("pn%.1f gkc %.2f fh %d" % (pn, g, fh), dict(G, pn_decay=pn, gain_kc=g, fast_hebb=fh), 0.39))
runs += [("claw1 pn.5 gkc .1", dict(G, pn_decay=0.5, gain_kc=0.1, k_claw=1), 0.39),
         ("nogate pn.5 gkc .1", dict(G, pn_decay=0.5, gain_kc=0.1, kc_gate=False), 0.39),
         ("frac.05 pn.5 gkc .1", dict(G, pn_decay=0.5, gain_kc=0.1, kc_frac=0.05), 0.39)]
for name, over, gain in runs:
    t0 = time.time()
    R = MR.Reservoir(dict(MR.DEFAULT, **over), dev, 0)
    R.gain = gain
    acc, kr = recall_dev(R)
    rr = R.run(cal_eps)["rate"]
    print("%-26s rate %.3f | recall on shown (dev) %.3f | %.0fs" % (name, rr, acc, time.time() - t0), flush=True)
