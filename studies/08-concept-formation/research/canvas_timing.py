"""Round 3A: seconds per training batch and peak memory per arm (bs 128), before queueing."""
import importlib.util, os, sys, time
import numpy as np
import torch
import torch.nn.functional as F
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from model_ink import ARMS, build_ink
spec = importlib.util.spec_from_file_location("t57", os.path.join(HERE, "57_ink_train.py"))
T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
dev = torch.device("cuda:1")
rng = np.random.default_rng(0)
batches = [T.make_batch(rng, 128, 0.0) for _ in range(12)]
for arm in sys.argv[1:]:
    torch.manual_seed(0)
    m = build_ink(arm).to(dev).train()
    opt = torch.optim.Adam(m.parameters(), 1e-3)
    torch.cuda.reset_peak_memory_stats(dev)
    ts = []
    for i, nb in enumerate(batches):
        torch.cuda.synchronize(dev); t = time.time()
        bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        logits, M = m.write_events(bt, cut=bt["cut"], per_event=True)
        r = m.think(M, bt["fs"], bt["fp"], bt["exam"], bt["shown"], bt["stok"], mode="ink", ink="hard")
        B = 128
        loss = F.cross_entropy(r["exam"].flatten(0, 1), bt["fy"].flatten(), reduction="none").view(B, 48)[bt["exam"]].mean()
        loss = loss + F.cross_entropy(r["step"].flatten(0, 1), bt["fy"].flatten())
        opt.zero_grad(); loss.backward(); opt.step()
        torch.cuda.synchronize(dev); ts.append(time.time() - t)
    print("%-15s %.3f s/batch (10k batches = %.0f min)  peak %.2f GB" % (
        arm, np.mean(ts[2:]), np.mean(ts[2:]) * 10000 / 60, torch.cuda.max_memory_allocated(dev) / 1e9), flush=True)
    del m, opt; torch.cuda.empty_cache()
