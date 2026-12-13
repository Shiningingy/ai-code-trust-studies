"""Concept probes on frozen networks (PLAN.md, method 2).

Question: after each event, can a small readout recover a concept from the network's
memory, and does it succeed where the oracle says the concept is determined?

Memory read by the probe (the network is frozen, never trained on these labels):
  attention network   its encoder states at positions 0..t (START + events so far)
  spreading network   its 32 node states after step t
The same probe for both: one attention read over the memory, with the query made from
the asked tokens' embeddings (the network's own, frozen), then a small MLP.

Concepts (oracle labels, cached probe set: 300 episodes, every step):
  seen       has stone X appeared in any event?                 (2 classes, always known)
  partner    does potion Q undo potion P (an opposite pair)?    (2 classes)
  distance   how many cube axes apart are stones X and Y?       (4 classes: 0..3)
Targets are the oracle's probabilities (soft labels), so the probe is never told an
answer that the episode cannot support. Episodes 0-199 train the probe, 200-299 test it.

Scored on the test episodes:
  determined   items the oracle is certain about: probe accuracy, by step, vs the
               majority class
  open         items the oracle is unsure about: distance (TV) between the probe's and
               the oracle's distribution, vs a constant prior
Controls: the same architecture untrained (random weights); and, for the attention
network, the probe trained on shuffled labels.

usage: python 09_concept_probe.py --out output/stage_a/concept_probe.txt
"""
import argparse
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
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--epochs", type=int, default=30)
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
N_TRAIN = 200

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)


def items(concept):
    """(episode, step, token a, token b, soft target, determined) for every item."""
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
    return {"ep": ep_i, "t": torch.tensor([r[1] for r in rows]), "a": torch.tensor([r[2] for r in rows]),
            "b": torch.tensor([r[3] for r in rows]), "y": torch.tensor(np.array([r[4] for r in rows]), dtype=torch.float32),
            "det": torch.tensor([r[5] for r in rows]), "train": ep_i < N_TRAIN}


class Probe(nn.Module):
    def __init__(self, d, n_cls, dp=64):
        super().__init__()
        self.q, self.k, self.v = nn.Linear(2 * d, dp), nn.Linear(d, dp), nn.Linear(d, dp)
        self.mlp = nn.Sequential(nn.Linear(dp + 2 * d, 128), nn.GELU(), nn.Linear(128, n_cls))
        self.dp = dp

    def forward(self, f, mem, mask):
        att = torch.einsum("nd,nkd->nk", self.q(f), self.k(mem)) / self.dp ** 0.5
        att = att.masked_fill(mask, float("-inf")).softmax(-1)
        r = torch.einsum("nk,nkd->nd", att, self.v(mem))
        return self.mlp(torch.cat([r, f], -1))


def memory_fn(arch, model):
    """Returns a function (episode idx, step idx) -> (memory vectors, mask), and embeddings."""
    with torch.no_grad():
        states = model(bt, keep_states=True)["states"]
    if arch == "tf":                                   # (n, T+1, d): positions
        T1 = states.shape[1]

        def get(ep, t):
            return states[ep], torch.arange(T1).view(1, -1) > t.view(-1, 1)
    else:                                              # (n, T+1, N, d): nodes per step
        def get(ep, t):
            m = states[ep, t]
            return m, torch.zeros(m.shape[:2], dtype=torch.bool)
    return get


def feats(model, concept, a, b):
    emb = model.potion if concept == "partner" else model.stone
    ea, eb = emb(a), emb(b)
    if concept == "seen":
        return torch.cat([ea, torch.zeros_like(ea)], -1)
    return torch.cat([ea + eb, ea * eb], -1)


def run(name, arch, ckpt, shuffle, concept, it):
    torch.manual_seed(0)
    model = build(arch)
    if ckpt:
        model.load_state_dict(torch.load(ckpt, map_location="cpu"))
    model.eval()
    for p_ in model.parameters():
        p_.requires_grad_(False)
    get = memory_fn(arch, model)
    with torch.no_grad():
        f_all = feats(model, concept, it["a"], it["b"])
    d = model.d
    probe = Probe(d, it["y"].shape[1])
    opt = torch.optim.Adam(probe.parameters(), lr=1e-3)
    tr = torch.nonzero(it["train"]).squeeze(1)
    y_tr = it["y"][tr]
    if shuffle:
        y_tr = y_tr[torch.randperm(len(tr), generator=torch.Generator().manual_seed(1))]
    g = torch.Generator().manual_seed(0)
    pos = torch.full((len(it["ep"]),), -1, dtype=torch.long)
    pos[tr] = torch.arange(len(tr))
    for _ in range(args.epochs):
        perm = tr[torch.randperm(len(tr), generator=g)]
        for j in range(0, len(perm), 1024):
            idx = perm[j:j + 1024]
            mem, mask = get(it["ep"][idx], it["t"][idx])
            logits = probe(f_all[idx], mem, mask)
            tgt = y_tr[pos[idx]]
            loss = -(tgt * F.log_softmax(logits, -1)).sum(-1).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
    te = torch.nonzero(~it["train"]).squeeze(1)
    with torch.no_grad():
        out = []
        for j in range(0, len(te), 4096):
            idx = te[j:j + 4096]
            mem, mask = get(it["ep"][idx], it["t"][idx])
            out.append(probe(f_all[idx], mem, mask).softmax(-1))
        pr = torch.cat(out)
    y, det, t = it["y"][te], it["det"][te], it["t"][te]
    prior = it["y"][tr].mean(0)                       # class frequencies in training targets
    adj = pr / prior.clamp_min(1e-9)
    adj[:, prior == 0] = -1.0                         # a class that never occurs (distance 0 between two stones)
    pred, true = adj.argmax(-1), y.argmax(-1)         # prior-corrected choice, for balanced accuracy
    res = {"det_acc": bal_acc(pred[det], true[det]), "by_step": {}}
    for lo, hi in BUCKETS:
        m = det & (t >= lo) & (t <= hi)
        res["by_step"]["%d-%d" % (lo, hi)] = bal_acc(pred[m], true[m])
    op = ~det
    res["open_tv"] = float(0.5 * (pr[op] - y[op]).abs().sum(-1).mean()) if op.any() else None
    return res


def bal_acc(pred, true):
    """Balanced accuracy: mean over the classes present of the share predicted right.
    Chance (or any constant guess) = 1 / number of classes present."""
    if len(true) == 0:
        return None
    return float(np.mean([(pred[true == c] == c).float().mean().item() for c in true.unique()]))


def baselines(it):
    """Constant guess (balanced accuracy = 1 / classes present); constant prior for open items."""
    tr, te = it["train"], ~it["train"]
    det = it["det"]
    m = te & det
    y = it["y"].argmax(-1)
    const = torch.full_like(y, int(y[tr & det].bincount().argmax()))   # always the most common class
    base = {"det_acc": bal_acc(const[m], y[m]), "by_step": {}}
    for lo, hi in BUCKETS:
        mm = m & (it["t"] >= lo) & (it["t"] <= hi)
        base["by_step"]["%d-%d" % (lo, hi)] = bal_acc(const[mm], y[mm])
    op_tr, op_te = tr & ~det, te & ~det
    if op_te.any():
        prior = it["y"][op_tr].mean(0)
        base["open_tv"] = float(0.5 * (prior - it["y"][op_te]).abs().sum(-1).mean())
    else:
        base["open_tv"] = None
    base["n_det_test"], base["n_open_test"] = int(m.sum()), int(op_te.sum())
    base["det_test_per_class"] = y[m].bincount(minlength=it["y"].shape[1]).tolist()
    return base


results = {}
lines = ["Concept probes on frozen networks (probe trained on episodes 0-199, tested on 200-299)", ""]
t0 = time.time()
for concept in ("seen", "partner", "distance"):
    it = items(concept)
    base = baselines(it)
    results[concept] = {"baseline": base}
    lines.append("== %s ==  (test items: %d determined, per class %s; %d open)"
                 % (concept, base["n_det_test"], base["det_test_per_class"], base["n_open_test"]))
    hdr = "%-28s %8s | %s | %8s" % ("balanced acc, determined", "all"," ".join("%6s" % b for b in base["by_step"]), "open TV")
    lines.append(hdr)
    fmt = lambda v: "%6.3f" % v if v is not None else "     -"

    def row(name, r):
        return "%-28s %8s | %s | %8s" % (name, fmt(r["det_acc"]), " ".join(fmt(v) for v in r["by_step"].values()),
                                         fmt(r["open_tv"]))
    lines.append(row("chance / constant prior", base))
    for name, arch, ckpt, shuffle in NETS:
        r = run(name, arch, ckpt, shuffle, concept, it)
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
