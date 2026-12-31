"""Round 2D-s tests (SLICE_POOL_DESIGN.md draft 2): do the heads split the work? Inference only, exam read,
probe_norew_300.

Items: scored exam facts g with closure depth >= 1 that are clean (no other exam fact of the pass in g's derivation
tree). The exam read's weights per hop and head over {null = 1 - sum, entries} are kept for every item. Under a hard
read they are one-hot; under a soft read the argmax may hold a small share, so the main measures use weight MASS per
class (review must-fix 4) and report the top weight and entropy beside them.

Classes of an entry f against g = (s, p): null, same stone, same potion, answer stone (f's stone = g's true outcome
stone), neither (first match in this order; the overlap "answer stone and same potion" is reported).

T13a roles. Per hop: weight mass per class per head; MI (bits) between head and class from the joint mass, with a
     floor that permutes the head labels within each item (10 draws); MI without the null column; null mass, mean top
     weight and mean entropy (bits) per head; argmax class shares beside.
T13b coverage. Depth >= 2 clean items with >= 2 distinct written direct premises (of the one derivation the closure
     keeps). Share where the distinct non-null argmax entries of the heads include >= 2 premises, at the last hop and
     over all hops; null: for each chosen entry, a random readable entry of the SAME class (review must-fix 3), 10
     draws. Readable = written and not g.
T13c ablation and rotation, exam read only (rounds unchanged). One head's entry read zeroed at every hop: accuracy
     (depth >= 1, >= 2), and, per hop, by the argmax class that head chose in the intact run, the share of right
     answers turned wrong. hard-head only: rotation (head a reads its slice of the entry head a+1 chose; same
     entries, broken slicing; review should-fix 6).
T13d accuracy by g's derive rule and by its number of direct premises (1-2, 3, >= 4): the counting rules (CNT_S,
     CNT_P, PAIR) pool many entries (review must-fix 1).

usage: python 60_slice_tests.py --only hard-head_s0,...  (writes output/stage_a/ink/tests_slice/tests_slice.json)
"""
import argparse
import importlib.util
import json
import os
import time

import numpy as np
import torch

import pool_common as C
import ink_common as IC

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("INK_CACHE", "E:/alchemy-s08/ink")
OUT = os.path.join(HERE, "output", "stage_a", "ink", "tests_slice")
NF = C.NF
_s = importlib.util.spec_from_file_location("t58", os.path.join(HERE, "58_ink_tests.py"))
T58 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T58)
CLASSES = ["null", "same stone", "same potion", "answer stone", "neither"]
NC = len(CLASSES)


def prem_of(info, f):
    k = (f // 6, f % 6)
    return [s * 6 + p for s, p in info["clo"][k][2]] if k in info["clo"] else []


def mean_or_none(x):
    x = np.asarray(x, float)
    return float(x.mean()) if x.size else None


def items_of(infos, rows):
    out = []                                                            # (row j, fact g)
    for j, (i, ex, sc) in enumerate(rows):
        inf = infos[i]
        exs = set(ex.tolist())
        for q, g in enumerate(ex):
            if not sc[q] or inf["cr"][g] < 1:
                continue
            tree = set(np.flatnonzero(inf["S"][g]).tolist())
            if tree & (exs - {g}):
                continue
            out.append((j, int(g)))
    return out


@torch.no_grad()
def run(model, kind, eps, infos, rows, items, dev, chunk=256):
    """Answers (n_rows, 48), write rounds (n_rows, 48), and per item the exam-read weights over {null, 48 entries}:
    (n_items, hops, H, 49)."""
    model.eval()
    by_row = {}
    for k, (j, g) in enumerate(items):
        by_row.setdefault(j, []).append((k, g))
    ans, wr = [], []
    W = None
    for a in range(0, len(rows), chunk):
        ch = rows[a:a + chunk]
        bt, exam, shown, stok = IC.row_tensors(eps, infos, ch, dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"], want=True)
        w = torch.stack(r["weights"], 1).float()                       # (B, hops, H, g, f)
        w = torch.cat([1 - w.sum(-1, keepdim=True), w], -1).clamp(min=0).cpu().numpy()
        if W is None:
            W = np.zeros((len(items),) + w.shape[1:3] + (w.shape[-1],), np.float32)
        for jj in range(len(ch)):
            for k, g in by_row.get(a + jj, []):
                W[k] = w[jj, :, :, g]
        ans.append(r["exam"].argmax(-1).cpu().numpy())
        wr.append(r["wround"].cpu().numpy())
    return np.concatenate(ans), np.concatenate(wr), W


def class_row(g, ans_stone):
    """Class of every entry f (index 1..48 in the weight vector; index 0 = null) against g."""
    c = np.full(NF + 1, NC - 1)
    c[0] = 0
    f = np.arange(NF)
    cf = np.full(NF, 4)
    cf[f // 6 == ans_stone] = 3
    cf[f % 6 == g % 6] = 2
    cf[f // 6 == g // 6] = 1
    c[1:] = cf
    return c


def mi_from_joint(joint):
    joint = joint / joint.sum()
    ph, pc = joint.sum(1, keepdims=True), joint.sum(0, keepdims=True)
    nz = joint > 0
    return float((joint[nz] * np.log2(joint[nz] / (ph @ pc)[nz])).sum())


def t13(model, kind, eps, infos, rows, dev, rng):
    assert not hasattr(model, "c"), "T13c hooks are not wired into CompressPool"
    items = items_of(infos, rows)
    ans, wr, W = run(model, kind, eps, infos, rows, items, dev)
    n, hops, H, _ = W.shape
    cls = np.stack([class_row(g, int(infos[rows[j][0]]["truth"][g])) for j, g in items])      # (n, 49)
    avail = np.stack([np.r_[False, (wr[j] >= 0) & (np.arange(NF) != g)] for j, g in items])   # (n, 49), null excluded
    mass = np.zeros((n, hops, H, NC))
    for c in range(NC):
        mass[..., c] = (W * (cls == c)[:, None, None]).sum(-1)
    am = W.argmax(-1)                                                   # (n, hops, H) index in 0..48
    amc = np.take_along_axis(np.broadcast_to(cls[:, None, None], W.shape), am[..., None], -1)[..., 0]
    right = np.array([ans[j, g] == infos[rows[j][0]]["tok"][g] for j, g in items])
    depth = np.array([infos[rows[j][0]]["cr"][g] for j, g in items])
    out = {"n": n, "acc depth>=1": float(right.mean()), "acc depth>=2": mean_or_none(right[depth >= 2])}
    ov = [((np.arange(NF) % 6 == g % 6) & (np.arange(NF) // 6 == infos[rows[j][0]]["truth"][g]) & avail[k, 1:]).sum()
          / max(avail[k, 1:].sum(), 1) for k, (j, g) in enumerate(items)]
    out["overlap answer stone & same potion, share of readable"] = float(np.mean(ov))
    out["class share of readable entries"] = {CLASSES[c]: float(((cls[:, 1:] == c) & avail[:, 1:]).sum() / avail[:, 1:].sum())
                                              for c in range(1, NC)}
    # T13a
    a = {}
    for h in range(hops):
        m = mass[:, h]                                                  # (n, H, NC)
        mi = mi_from_joint(m.sum(0))
        floor = np.mean([mi_from_joint(np.stack([m[k, rng.permutation(H)] for k in range(n)]).sum(0)) for _ in range(10)])
        mi_nn = mi_from_joint(m[..., 1:].sum(0))
        wt = W[:, h]
        ent = -(wt * np.log2(np.clip(wt, 1e-12, None))).sum(-1)       # (n, H)
        per = {}
        for x in range(H):
            per["head %d" % x] = {"mass": {CLASSES[c]: float(m[:, x, c].mean()) for c in range(NC)},
                                  "argmax class": {CLASSES[c]: float((amc[:, h, x] == c).mean()) for c in range(NC)},
                                  "premise mass": float(np.mean([W[k, h, x, [1 + p for p in prem_of(infos[rows[j][0]], g)]].sum()
                                                                 for k, (j, g) in enumerate(items)])),
                                  "top weight": float(wt[:, x].max(-1).mean()), "entropy bits": float(ent[:, x].mean())}
        a["hop %d" % h] = {"MI bits": mi, "MI floor": float(floor), "MI without null": mi_nn, "per head": per}
    out["T13a"] = a
    # T13b
    cov = {"last hop": [], "all hops": [], "null last hop": [], "null all hops": []}
    for k, (j, g) in enumerate(items):
        inf = infos[rows[j][0]]
        if inf["cr"][g] < 2:
            continue
        ps = {p for p in prem_of(inf, g) if wr[j, p] >= 0}
        if len(ps) < 2:
            continue
        for key, hs in (("last hop", [hops - 1]), ("all hops", list(range(hops)))):
            ch = sorted({int(am[k, h, x]) for h in hs for x in range(H)} - {0})          # weight index, 1..48
            cov[key].append(len({c - 1 for c in ch} & ps) >= 2)
            draws = []
            for _ in range(10):
                pick = set()
                for c in ch:
                    pool = [f for f in np.flatnonzero(avail[k] & (cls[k] == cls[k, c])) if f - 1 not in pick]
                    if pool:
                        pick.add(int(rng.choice(pool)) - 1)
                draws.append(len(pick & ps) >= 2)
            cov["null " + key].append(np.mean(draws))
    out["T13b"] = {k: mean_or_none(v) for k, v in cov.items()}
    out["T13b"]["n"] = len(cov["last hop"])
    # T13c
    def acc_with(**hook):
        for k_, v_ in hook.items():
            setattr(model, k_, v_)
        try:
            a2, _, _ = run(model, kind, eps, infos, rows, items[:1], dev)
        finally:
            model.ablate_head, model.rotate = None, False
        return np.array([a2[j, g] == infos[rows[j][0]]["tok"][g] for j, g in items])
    c = {}
    for x in range(H):
        r2 = acc_with(ablate_head=x)
        by = {}
        for h in range(hops):
            by["hop %d" % h] = {}
            for cc in range(NC):
                sel = right & (amc[:, h, x] == cc)
                by["hop %d" % h][CLASSES[cc]] = {"n right": int(sel.sum()), "turned wrong": mean_or_none(~r2[sel])}
        c["head %d" % x] = {"acc depth>=1": float(r2.mean()), "acc depth>=2": mean_or_none(r2[depth >= 2]),
                            "by argmax class in the intact run": by}
    if getattr(model, "sel", "soft") == "hard-head":
        r2 = acc_with(rotate=True)
        c["rotated"] = {"acc depth>=1": float(r2.mean()), "acc depth>=2": mean_or_none(r2[depth >= 2])}
    out["T13c"] = c
    # T13d
    rule = np.array([infos[rows[j][0]]["clo"][(g // 6, g % 6)][1] for j, g in items])
    npr = np.array([len(prem_of(infos[rows[j][0]], g)) for j, g in items])
    out["T13d"] = {"by rule": {r_: {"n": int((rule == r_).sum()), "acc": mean_or_none(right[rule == r_])}
                               for r_ in sorted(set(rule.tolist()))},
                   "by premises": {nm: {"n": int(s_.sum()), "acc": mean_or_none(right[s_])}
                                   for nm, s_ in (("1-2", npr <= 2), ("3", npr == 3), (">=4", npr >= 4))}}
    return out


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--only", required=True)
    pa.add_argument("--snap", action="store_true", help="the 5k snapshots")
    pa.add_argument("--out", default=OUT)
    args = pa.parse_args()
    os.makedirs(args.out, exist_ok=True)
    dev = torch.device(args.device)
    probe = C.T51.build_probe(os.path.join(os.path.dirname(CACHE), "transfer", "probe_norew_300.pkl"))
    eps = probe["eps"]
    infos = [IC.episode_info(e) for e in eps]
    rows = IC.build_rows(infos, seed=0)
    path = os.path.join(args.out, "tests_slice%s.json" % ("_snap" if args.snap else ""))
    res = json.load(open(path)) if os.path.exists(path) else {}
    for tag in [t for t in args.only.split(",") if t]:
        t0 = time.time()
        model, kind = T58.load(tag, dev, snap=args.snap)
        res[tag] = {"T13": t13(model, kind, eps, infos, rows, dev, np.random.default_rng(60)),
                    "gs": model.gs.detach().cpu().tolist()}
        json.dump(res, open(path, "w"), indent=1, default=float)
        print(tag, "%.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
