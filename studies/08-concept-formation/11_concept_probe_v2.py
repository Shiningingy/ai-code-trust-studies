"""Concept probes, version 2 (version 1 = 09_concept_probe.py, underpowered: on open items
it did worse than a constant prior).

Changes from version 1:
- 1,500 labelled episodes (10_build_probe_set.py), split by episode: 1,000 train the
  probe, 200 decide when to stop (validation), 300 test.
- Early stopping: train up to --max-epochs, keep the probe with the lowest validation
  loss, stop after --patience epochs without improvement.
- Pair concepts get one read of memory per token (what does memory say about X, and
  about Y?), then a comparison, instead of one read with both tokens mixed in the query.

Everything else as version 1: the network frozen and never trained on the labels;
soft targets (oracle probabilities); balanced accuracy on determined items (prior-
corrected choice); distance to the oracle on open items vs a constant prior; controls =
the same architecture untrained, and shuffled labels for the trained attention network.

usage: python 11_concept_probe_v2.py --out output/stage_a/concept_probe_v2.txt
"""
import argparse
import copy
import importlib
import json
import pickle
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from model_tf import build

train = importlib.import_module("03_train")

ap = argparse.ArgumentParser()
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_1500.pkl")
ap.add_argument("--max-epochs", type=int, default=40)
ap.add_argument("--patience", type=int, default=4)
ap.add_argument("--out", default=None)
ap.add_argument("--json", default=None)
args = ap.parse_args()

torch.set_num_threads(8)
NETS = [  # name, arch, checkpoint (None = untrained), shuffled-label control
    ("attention (trained)", "tf", r"E:\alchemy-s08\TF_s0.pt", False),
    ("attention, shuffled labels", "tf", r"E:\alchemy-s08\TF_s0.pt", True),
    ("attention (untrained)", "tf", None, False),
    ("spreading, easy start", "spread", r"E:\alchemy-s08\N32_easy_s0.pt", False),
    ("spreading, 90 min", "spread", r"E:\alchemy-s08\N32_s0.pt", False),
    ("spreading (untrained)", "spread", None, False),
]
BUCKETS = ((0, 0), (1, 3), (4, 6), (7, 9), (10, 12), (13, 16), (17, 28))

eps, labels = pickle.load(open(args.probe, "rb"))
N = len(eps)
N_TR, N_VA = int(N * 2 / 3), int(N * 2 / 15)          # 1,000 / 200 / 300 for 1,500 episodes
bt = train.probe_tensors(eps)


def items(concept):
    rows = []
    for i, ep in enumerate(eps):
        st, pt = ep["st"], ep["pt"]
        for t, lab in enumerate(labels[i]):
            if concept == "seen":
                for x in range(8):
                    s = float(lab["seen"][x])
                    rows.append((i, t, st[x], st[x], [1 - s, s], True))
            elif concept == "partner":
                for p in range(6):
                    for q in range(p + 1, 6):
                        v = float(lab["partner"][p, q])
                        rows.append((i, t, pt[p], pt[q], [1 - v, v], v in (0.0, 1.0)))
            else:
                for x in range(8):
                    for y in range(x + 1, 8):
                        d = lab["distance"][x, y]
                        rows.append((i, t, st[x], st[y], list(d), bool(d.max() == 1)))
    ep_i = torch.tensor([r[0] for r in rows])
    split = torch.where(ep_i < N_TR, 0, torch.where(ep_i < N_TR + N_VA, 1, 2))
    return {"ep": ep_i, "t": torch.tensor([r[1] for r in rows]), "a": torch.tensor([r[2] for r in rows]),
            "b": torch.tensor([r[3] for r in rows]), "y": torch.tensor(np.array([r[4] for r in rows]), dtype=torch.float32),
            "det": torch.tensor([r[5] for r in rows]), "split": split}


class Probe(nn.Module):
    """One attention read of memory per asked token, then a small MLP."""

    def __init__(self, d, n_cls, pair, dp=64):
        super().__init__()
        self.pair, self.dp = pair, dp
        self.q, self.k, self.v = nn.Linear(d, dp), nn.Linear(d, dp), nn.Linear(d, dp)
        din = (2 * dp + 2 * d) if pair else (dp + d)
        self.mlp = nn.Sequential(nn.Linear(din, 128), nn.GELU(), nn.Linear(128, n_cls))

    def read(self, e, k, v, mask):
        att = torch.einsum("nd,nkd->nk", self.q(e), k) / self.dp ** 0.5
        return torch.einsum("nk,nkd->nd", att.masked_fill(mask, float("-inf")).softmax(-1), v)

    def forward(self, ea, eb, mem, mask):
        k, v = self.k(mem), self.v(mem)
        ra = self.read(ea, k, v, mask)
        if not self.pair:
            return self.mlp(torch.cat([ra, ea], -1))
        rb = self.read(eb, k, v, mask)
        return self.mlp(torch.cat([ra + rb, ra * rb, ea + eb, ea * eb], -1))


def memory_fn(arch, model):
    """Frozen states for all episodes (computed in chunks) -> get(episodes, steps)."""
    chunks = []
    with torch.no_grad():
        for j in range(0, N, 250):
            sub = {k: v[j:j + 250] for k, v in bt.items()}
            chunks.append(model(sub, keep_states=True)["states"])
    states = torch.cat(chunks)
    if arch == "tf":                                   # (n, T+1, d): START + events
        T1 = states.shape[1]
        return lambda ep, t: (states[ep], torch.arange(T1).view(1, -1) > t.view(-1, 1))

    def get(ep, t):                                    # (n, T+1, N, d): nodes after step t
        m = states[ep, t]
        return m, torch.zeros(m.shape[:2], dtype=torch.bool)
    return get


def bal_acc(pred, true):
    if len(true) == 0:
        return None
    return float(np.mean([(pred[true == c] == c).float().mean().item() for c in true.unique()]))


def predict(probe, get, ea, eb, it, idx):
    out = []
    for j in range(0, len(idx), 4096):
        b = idx[j:j + 4096]
        mem, mask = get(it["ep"][b], it["t"][b])
        out.append(probe(ea[b], eb[b], mem, mask))
    return torch.cat(out)


def run(arch, ckpt, shuffle, concept, it):
    torch.manual_seed(0)
    model = build(arch)
    if ckpt:
        model.load_state_dict(torch.load(ckpt, map_location="cpu"))
    model.eval()
    for p_ in model.parameters():
        p_.requires_grad_(False)
    get = memory_fn(arch, model)
    emb = model.potion if concept == "partner" else model.stone
    with torch.no_grad():
        ea, eb = emb(it["a"]), emb(it["b"])
    probe = Probe(model.d, it["y"].shape[1], pair=concept != "seen")
    opt = torch.optim.Adam(probe.parameters(), lr=1e-3)
    tr = torch.nonzero(it["split"] == 0).squeeze(1)
    va = torch.nonzero(it["split"] == 1).squeeze(1)
    te = torch.nonzero(it["split"] == 2).squeeze(1)
    y_tr = it["y"][tr]
    if shuffle:
        y_tr = y_tr[torch.randperm(len(tr), generator=torch.Generator().manual_seed(1))]
    pos = torch.full((len(it["ep"]),), -1, dtype=torch.long)
    pos[tr] = torch.arange(len(tr))
    g = torch.Generator().manual_seed(0)
    best, best_state, bad, ep_used = float("inf"), None, 0, 0
    for epoch in range(args.max_epochs):
        probe.train()
        perm = tr[torch.randperm(len(tr), generator=g)]
        for j in range(0, len(perm), 1024):
            idx = perm[j:j + 1024]
            mem, mask = get(it["ep"][idx], it["t"][idx])
            logits = probe(ea[idx], eb[idx], mem, mask)
            loss = -(y_tr[pos[idx]] * F.log_softmax(logits, -1)).sum(-1).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        probe.eval()
        with torch.no_grad():
            lv = float(-(it["y"][va] * F.log_softmax(predict(probe, get, ea, eb, it, va), -1)).sum(-1).mean())
        if lv < best - 1e-4:
            best, best_state, bad, ep_used = lv, copy.deepcopy(probe.state_dict()), 0, epoch + 1
        else:
            bad += 1
            if bad >= args.patience:
                break
    probe.load_state_dict(best_state)
    probe.eval()
    with torch.no_grad():
        pr = predict(probe, get, ea, eb, it, te).softmax(-1)
    y, det, t = it["y"][te], it["det"][te], it["t"][te]
    prior = y_tr.mean(0) if not shuffle else it["y"][tr].mean(0)
    adj = pr / prior.clamp_min(1e-9)
    adj[:, prior == 0] = -1.0
    pred, true = adj.argmax(-1), y.argmax(-1)
    res = {"det_acc": bal_acc(pred[det], true[det]), "by_step": {}, "epochs": ep_used, "val_loss": best}
    for lo, hi in BUCKETS:
        m = det & (t >= lo) & (t <= hi)
        res["by_step"]["%d-%d" % (lo, hi)] = bal_acc(pred[m], true[m])
    op = ~det
    res["open_tv"] = float(0.5 * (pr[op] - y[op]).abs().sum(-1).mean()) if op.any() else None
    return res


def baselines(it):
    tr, te, det = it["split"] == 0, it["split"] == 2, it["det"]
    y = it["y"].argmax(-1)
    m = te & det
    const = torch.full_like(y, int(y[tr & det].bincount().argmax()))
    base = {"det_acc": bal_acc(const[m], y[m]), "by_step": {}, "epochs": None}
    for lo, hi in BUCKETS:
        mm = m & (it["t"] >= lo) & (it["t"] <= hi)
        base["by_step"]["%d-%d" % (lo, hi)] = bal_acc(const[mm], y[mm])
    op_tr, op_te = tr & ~det, te & ~det
    base["open_tv"] = float(0.5 * (it["y"][op_tr].mean(0) - it["y"][op_te]).abs().sum(-1).mean()) if op_te.any() else None
    base["n_det_test"], base["n_open_test"] = int(m.sum()), int(op_te.sum())
    base["det_test_per_class"] = y[m].bincount(minlength=it["y"].shape[1]).tolist()
    return base


fmt = lambda v: "%6.3f" % v if v is not None else "     -"
results = {}
lines = ["Concept probes v2 on frozen networks (%d episodes: %d train, %d validation, %d test)"
         % (N, N_TR, N_VA, N - N_TR - N_VA), "balanced accuracy on determined test items (chance = 1 / classes present); "
         "open TV = distance to the oracle on open items (lower is better; must beat the constant prior)", ""]
t0 = time.time()
for concept in ("seen", "partner", "distance"):
    it = items(concept)
    base = baselines(it)
    results[concept] = {"baseline": base}
    lines.append("== %s ==  (test: %d determined, per class %s; %d open)"
                 % (concept, base["n_det_test"], base["det_test_per_class"], base["n_open_test"]))
    lines.append("%-28s %6s | %s | %7s %6s" % ("", "all", " ".join("%6s" % b for b in base["by_step"]), "open TV", "epochs"))

    def row(name, r):
        return "%-28s %6s | %s | %7s %6s" % (name, fmt(r["det_acc"]), " ".join(fmt(v) for v in r["by_step"].values()),
                                             fmt(r["open_tv"]), r["epochs"] if r["epochs"] else "-")
    lines.append(row("chance / constant prior", base))
    for name, arch, ckpt, shuffle in NETS:
        r = run(arch, ckpt, shuffle, concept, it)
        results[concept][name] = r
        lines.append(row(name, r))
        print(lines[-1], "  (%.0f s)" % (time.time() - t0), flush=True)
    lines.append("")
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
if args.json:
    json.dump(results, open(args.json, "w"), indent=1)
