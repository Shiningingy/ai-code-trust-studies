"""Is "the cube" in the attention network? Two tests on the probe set, no probe training.

1. Implied world (behaviour). After every step, take the network's answer (most likely
   outcome) to all 48 questions; "P turns S into S'" (S' != S) is a move. A cube world has:
     - each stone moved by exactly 3 potions, each potion moving exactly 4 stones
     - every move undone by some potion
     - the stones joined by moves form the cube graph: 12 edges, every stone with 3
       neighbours, two halves with edges only between them (the only such graph on 8
       stones is the cube)
   Reported by events shown: share of steps meeting each property ("is it a cube?"), and
   share where all 48 answers are right ("is it the right cube?"). Shown next to the
   oracle's most likely world and a copy-only rule (repeat shown moves, else "nothing
   happens").

2. Geometry of memory (representational similarity). A stone's vector = mean of the
   encoder's final states at the events involving it (as the stone or the outcome);
   for potions, the events using them. Stones with at least one event are compared by
   cosine distance, grouped by their true cube distance (1, 2, 3 axes apart); potions by
   same axis (opposite) vs different axis. Also the rank correlation (Spearman) between
   vector distance and cube distance, per step, averaged. Controls: the same averages on
   the raw embedded events before any processing (co-occurrence alone already puts
   neighbours close), and the untrained network.

usage: python 14_cube_tests.py --out output/stage_a/TF_s0/cube_tests.txt
"""
import argparse
import importlib
import pickle

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--out", default=None)
ap.add_argument("--arch", default="tf", help="tf, or fw-delta / fw-hebb[-h<hops>]; test 2 runs for tf only")
args = ap.parse_args()
torch.set_num_threads(8)

eps, labels = pickle.load(open(args.probe, "rb"))
bt = train.probe_tensors(eps)
BUCKETS = ((1, 3), (4, 6), (7, 9), (10, 12), (13, 16), (17, 28))


def bucket(t):
    for lo, hi in BUCKETS:
        if lo <= t <= hi:
            return "%d-%d" % (lo, hi)


def cube_props(nxt):
    """nxt: (8, 6) outcome stone index per (stone, potion). Returns the property checks."""
    moves = nxt != np.arange(8)[:, None]
    per_stone = moves.sum(1)
    per_potion = moves.sum(0)
    undo = all(any(nxt[nxt[s, p], q] == s for q in range(6)) for s in range(8) for p in range(6) if moves[s, p])
    edges = {tuple(sorted((s, int(nxt[s, p])))) for s in range(8) for p in range(6) if moves[s, p]}
    adj = np.zeros((8, 8), bool)
    for a, b in edges:
        adj[a, b] = adj[b, a] = True
    color = -np.ones(8, int)
    bip = True
    for s0 in range(8):
        if color[s0] >= 0:
            continue
        color[s0], stack = 0, [s0]
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(adj[u]):
                if color[v] < 0:
                    color[v] = 1 - color[u]
                    stack.append(v)
                elif color[v] == color[u]:
                    bip = False
    graph = len(edges) == 12 and bool((adj.sum(1) == 3).all()) and bip and (color == 0).sum() == 4
    return {"3 potions per stone": bool((per_stone == 3).all()), "4 stones per potion": bool((per_potion == 4).all()),
            "every move undone": undo, "cube graph": graph}


# ---------- 1. implied world ----------
m = build(args.arch)
m.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
m.eval()
with torch.no_grad():
    logits = m(bt)["logits"]                          # (n, T+1, 48, POOL)
props = ["3 potions per stone", "4 stones per potion", "every move undone", "cube graph"]
rows = {who: {} for who in ("network", "oracle's most likely world", "copy-only rule")}
for i, ep in enumerate(eps):
    tok2stone = {int(tk): s for s, tk in enumerate(ep["st"])}
    true = np.array([[orc.outcome(ep["sigma"], ep["pmap"], s, p) for p in range(6)] for s in range(8)])
    shown = {}
    for t in range(1, len(labels[i])):
        kind, s_, p_ = ep["events"][t - 1]
        if kind == 0:
            shown[(s_, p_)] = orc.outcome(ep["sigma"], ep["pmap"], s_, p_)
        b = bucket(t)
        # network: most likely token among the episode's stones (other tokens count as "no stone")
        lg = logits[i, t][:, ep["st"]].numpy()            # (48, 8) restricted to this episode's stones
        net = lg.argmax(1).reshape(8, 6)
        orac = labels[i][t]["outcome"].argmax(1).reshape(8, 6)
        copy = np.array([[shown.get((s, p), s) for p in range(6)] for s in range(8)])
        for who, nxt in (("network", net), ("oracle's most likely world", orac), ("copy-only rule", copy)):
            r = rows[who].setdefault(b, {k: 0 for k in props + ["all 48 right", "n"]})
            c = cube_props(nxt)
            for k in props:
                r[k] += c[k]
            r["all 48 right"] += bool((nxt == true).all())
            r["n"] += 1


# ---------- 2. geometry of memory ----------
def encoder_states(model):
    with torch.no_grad():
        B, T = bt["typ"].shape
        e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        x = torch.cat([model.start.view(1, 1, -1).expand(B, 1, -1), e], 1)
        h = model.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
    return x.numpy(), h.numpy()


def geometry(states):
    """Per step: cosine distance between stone vectors by cube distance, potion vectors by
    same / different axis, and Spearman correlation for stones."""
    out = {"stone": {}, "potion": {}, "rho": {}}
    for i, ep in enumerate(eps):
        corner = ep["sigma"]                                    # stone -> corner (3-bit)
        for t in range(1, len(labels[i])):
            b = bucket(t)
            sv = {s: [] for s in range(8)}
            pv = {p: [] for p in range(6)}
            for j in range(t):
                kind, s_, p_ = ep["events"][j]
                vec = states[i, j + 1]
                sv[s_].append(vec)
                if kind == 0:
                    sv[orc.outcome(ep["sigma"], ep["pmap"], s_, p_)].append(vec)
                    pv[p_].append(vec)
            S = {s: np.mean(v, 0) for s, v in sv.items() if v}
            P = {p: np.mean(v, 0) for p, v in pv.items() if v}
            ks = sorted(S)
            dists, cube = [], []
            for a_ in range(len(ks)):
                for c_ in range(a_ + 1, len(ks)):
                    x, y = S[ks[a_]], S[ks[c_]]
                    cd = 1 - x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9)
                    hd = bin(int(corner[ks[a_]]) ^ int(corner[ks[c_]])).count("1")
                    out["stone"].setdefault(b, {1: [], 2: [], 3: []})[hd].append(cd)
                    dists.append(cd)
                    cube.append(hd)
            if len(set(cube)) > 1 and len(ks) >= 4:
                rd = np.argsort(np.argsort(dists))
                rc = np.argsort(np.argsort(cube))
                out["rho"].setdefault(b, []).append(np.corrcoef(rd, rc)[0, 1])
            kp = sorted(P)
            for a_ in range(len(kp)):
                for c_ in range(a_ + 1, len(kp)):
                    x, y = P[kp[a_]], P[kp[c_]]
                    cd = 1 - x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9)
                    same = orc_axis(ep, kp[a_]) == orc_axis(ep, kp[c_])
                    out["potion"].setdefault(b, {"same axis": [], "different axis": []})["same axis" if same else "different axis"].append(cd)
    return out


def orc_axis(ep, p):
    """Axis (0..2) of potion p in this episode's world."""
    return int(ep["pmap"][p]) // 2


lines = ["Cube tests on %s (probe set, 300 episodes)" % args.ckpt, "", "1. IMPLIED WORLD: share of steps whose 48 answers form ...", ""]
for who, r in rows.items():
    lines.append(who)
    lines.append("  %-8s %6s  %s  %12s" % ("events", "n", "  ".join("%20s" % k for k in props), "all 48 right"))
    for b in [("%d-%d" % bb) for bb in BUCKETS]:
        if b in r:
            x = r[b]
            lines.append("  %-8s %6d  %s  %12.3f" % (b, x["n"], "  ".join("%20.3f" % (x[k] / x["n"]) for k in props), x["all 48 right"] / x["n"]))
    lines.append("")

geo = []
if args.arch == "tf":
    torch.manual_seed(0)
    untrained = build("tf")
    raw, h_tr = encoder_states(m)
    _, h_un = encoder_states(untrained)
    lines += ["2. GEOMETRY OF MEMORY: mean cosine distance between vectors (higher = further apart)", ""]
    geo = (("raw events (before any processing)", raw), ("attention, trained", h_tr), ("attention, untrained", h_un))
else:
    lines += ["2. GEOMETRY OF MEMORY: skipped (the fast-weight memory keeps no processed per-event states)", ""]
for name, st in geo:
    g = geometry(st)
    lines.append(name)
    lines.append("  %-8s | stones 1 / 2 / 3 axes apart | Spearman rho | potions same axis / different axis" % "events")
    for b in [("%d-%d" % bb) for bb in BUCKETS]:
        sd = g["stone"].get(b)
        pd = g["potion"].get(b)
        rho = g["rho"].get(b)
        s_txt = " / ".join("%.3f" % np.mean(sd[k]) if sd and sd[k] else "  -  " for k in (1, 2, 3))
        p_txt = " / ".join("%.3f" % np.mean(pd[k]) if pd and pd[k] else "  -  " for k in ("same axis", "different axis"))
        lines.append("  %-8s | %27s | %12s | %s" % (b, s_txt, "%.3f" % np.mean(rho) if rho else "-", p_txt))
    lines.append("")
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
