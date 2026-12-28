"""v0.3 equivalence: with kc_rule='hebb' and shared_id=False (the defaults) the new model_reservoir.py must
give exactly the v0.2 numbers. argv[1] = the v0.2 file (git show 1b617dc:.../model_reservoir.py).
Run from the study folder."""
import importlib.util
import sys

import numpy as np
import torch

sys.path.insert(0, ".")
import data as D
import model_reservoir as MR

spec = importlib.util.spec_from_file_location("mr_v02", sys.argv[1])
OLD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OLD)
dev = sys.argv[2] if len(sys.argv) > 2 else "cuda:1"

rng = np.random.default_rng(5)
eps = [D.make_episode(rng) for _ in range(16)]
qs = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in eps])
for name, cfg in [("kc", dict(kc=True, fast_hebb=False)), ("full", {}), ("tanh", dict(lif=False)),
                  ("kc nogate", dict(kc=True, fast_hebb=False, kc_gate=False))]:
    torch.manual_seed(0)
    a = OLD.Reservoir(cfg, dev, 0)
    torch.manual_seed(0)
    b = MR.Reservoir(cfg, dev, 0)
    a.gain = b.gain = 0.4
    oa, ob = a.run(eps, qs), b.run(eps, qs)
    print("%-10s concept %.3g evoked %.3g rate %.6f %.6f" % (
        name, float((oa["concept"] - ob["concept"]).abs().max()), float((oa["evoked"] - ob["evoked"]).abs().max()),
        oa["rate"], ob["rate"]))
cal = [D.make_episode(np.random.default_rng(7)) for _ in range(16)]
dv = [[D.make_episode(np.random.default_rng(8 + i)) for _ in range(8)] for i in range(3)]
cfg = dict(kc=True, fast_hebb=False)
outs = []
for M in (OLD, MR):
    torch.manual_seed(0)
    R = M.Reservoir(cfg, dev, 0)
    c1 = R.calibrate(cal)
    torch.manual_seed(1)
    d = R.develop(dv)
    c2 = R.calibrate(cal)
    outs.append((c1, d, c2, R.run(eps, qs)["evoked"]))
print("calibrate/develop equal:", outs[0][0] == outs[1][0], outs[0][1] == outs[1][1], outs[0][2] == outs[1][2],
      "evoked after dev max diff %.3g" % float((outs[0][3] - outs[1][3]).abs().max()))
