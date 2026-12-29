"""Round 1 forgetting check: does Alchemy post-training (stage 2) erase what stage 1 learned?

For each arm and seed, loads the stage-1 weights (<arm>_s<s>.pt) and the stage-2 weights
(<arm>_s<s>_post.pt) and runs the same checks 51_transfer.py ran during stage 1:
  eval_next on the arm's own families (new pairs / repeats) and eval_gate on cube2/cube4 rules.
Output: output/stage_a/transfer/forgetting.json and forgetting.txt
"""
import importlib.util, json, os, sys
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
spec = importlib.util.spec_from_file_location("t51", os.path.join(HERE, "51_transfer.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

CACHE = "E:/alchemy-s08/transfer"
ARMS = {"Pcube": "cube2,cube4", "Pscr": "scr2,scr4", "Prand": "rand2,rand4",
        "Pgraph": "grid3x3,grid3x4,ring7,ring9"}
dev = torch.device(sys.argv[1] if len(sys.argv) > 1 else "cuda:1")
res, lines = {}, []
for arm, fams in ARMS.items():
    for s in (0, 1, 2):
        for stage, f in (("pre", "%s_s%d.pt" % (arm, s)), ("post", "%s_s%d_post.pt" % (arm, s))):
            m = T.build("fw-delta-h3").to(dev)
            m.load_state_dict(torch.load(os.path.join(CACHE, f), map_location=dev))
            nx = T.eval_next(m, fams.split(","), dev)
            gt = T.eval_gate(m, dev)
            res["%s_s%d_%s" % (arm, s, stage)] = {"next": nx, "gate": gt}
            print(arm, s, stage, " ".join("%s %.3f/%.3f" % (k, v["new"], v["repeat"]) for k, v in nx.items()), flush=True)

lines.append("Forgetting check: stage-1 weights (pre) vs after 10k Alchemy steps (post), seed mean")
lines.append("next = own-family next-event accuracy, new pairs / repeats")
for arm, fams in ARMS.items():
    for stage in ("pre", "post"):
        rs = [res["%s_s%d_%s" % (arm, s, stage)] for s in (0, 1, 2)]
        nx = " ".join("%s %.3f/%.3f" % (f, np.mean([r["next"][f]["new"] for r in rs]),
                                        np.mean([r["next"][f]["repeat"] for r in rs])) for f in fams.split(","))
        lines.append("  %-7s %-4s next: %s" % (arm, stage, nx))
        for w in ("cube2", "cube4"):
            lines.append("  %-7s %-4s gate %s: " % (arm, stage, w) + " ".join(
                "%s %.2f" % (rk, np.mean([r["gate"][w][rk]["acc"] for r in rs])) for rk in rs[0]["gate"][w]))
out = os.path.join(HERE, "output", "stage_a", "transfer")
json.dump(res, open(os.path.join(out, "forgetting.json"), "w"), indent=1)
open(os.path.join(out, "forgetting.txt"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
