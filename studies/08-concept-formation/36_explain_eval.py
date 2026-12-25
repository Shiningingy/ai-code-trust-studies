"""Step 2a: what do the translator's explanations say, and are they faithful? (design: STEP2_CONCEPT_DESIGN.md)

On held-out probe episodes, questions in four groups (oracle labels):
  reached   certain, not shown, the rules give a proof of <= 12 lines
  elim      certain, not shown, no short proof (fixed by the whole structure)
  open      the oracle is not certain
  shown     the experiment was shown
For each: what the translator writes (proof / NOPROOF / malformed), whether every line is valid
(derive.check), whether it equals the rule engine's proof, whether its conclusion is right, and
whether it agrees with the direct answer head.

Edit test (faithfulness): for valid explanations of reached questions, remove ONE experiment the
explanation cites, or one shown experiment it does not cite, rerun the network, and count how often
the direct answer changes. The oracle on the edited episode says whether the answer is still
certain (then a change is a mistake) or not.

Symbol-free concept: for one world shown twice with redrawn symbols (same events), is the concept z
closer than for two different worlds?

usage: python 36_explain_eval.py --ckpt E:/alchemy-s08/S2a_cn_s0.pt --arch cn --out output/stage_a/step2/36_explain_S2a_cn_s0.txt
"""
import argparse
import collections
import copy
import importlib
import pickle

import numpy as np
import torch

import derive as DV
import explain_data as XD
import oracle as orc
from data import STONE_POOL
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", required=True)
ap.add_argument("--arch", default="cn")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--n-per-group", type=int, default=1500)
ap.add_argument("--n-edit", type=int, default=600)
ap.add_argument("--device", default="cpu")
ap.add_argument("--out", default=None)
args = ap.parse_args()
torch.set_num_threads(8)
dev = torch.device(args.device)
rng = np.random.default_rng(2468)

eps, labels = pickle.load(open(args.probe, "rb"))
model = build(args.arch).to(dev)
model.load_state_dict(torch.load(args.ckpt, map_location=dev))
model.eval()
bt = {k: v.to(dev) for k, v in train.probe_tensors(eps).items()}
with torch.no_grad():
    out = model(bt)
Z = out["z"]                                          # (n, T+1, K, d)
TOP = out["logits"].argmax(-1).cpu().numpy()          # (n, T+1, 48) token ids

# ---- question groups ----
groups = collections.defaultdict(list)
for i, ep in enumerate(eps):
    for t in range(1, len(ep["events"]) + 1):
        facts = XD.facts_after(ep, t)
        shown = {(s, p): o for s, p, o in facts}
        known = DV.closure(facts)
        po = labels[i][t]["outcome"]
        for e in range(48):
            s, p = divmod(e, 6)
            if (s, p) in shown:
                g = "shown"
            elif po[e].max() < 1:
                g = "open"
            elif (s, p) in known and len(DV.proof(known, (s, p))) <= XD.MAX_LINES:
                g = "reached"
            else:
                g = "elim"
            groups[g].append((i, t, s, p))
for g in groups:
    idx = rng.permutation(len(groups[g]))[:args.n_per_group]
    groups[g] = [groups[g][j] for j in idx]


def run_group(items):
    zm = torch.stack([Z[i, t] for i, t, _, _ in items])
    qs = torch.tensor([int(eps[i]["st"][s]) for i, _, s, _ in items], device=dev)
    qp = torch.tensor([int(eps[i]["pt"][p]) for i, _, _, p in items], device=dev)
    gen = []
    for a in range(0, len(items), 500):
        gen.append(model.generate(zm[a:a + 500], qs[a:a + 500], qp[a:a + 500]).cpu().numpy())
    L = max(g.shape[1] for g in gen)
    return np.concatenate([np.pad(g, ((0, 0), (0, L - g.shape[1])), constant_values=XD.tok("EOS")) for g in gen])


lines_out = ["Translator explanations: %s (%s), probe set %d episodes" % (args.ckpt, args.arch, len(eps)), ""]
hdr = "  %-8s %5s | %6s %7s %9s | %6s %6s %6s | %7s %7s" % ("group", "n", "proof", "NOPROOF", "malformed",
                                                           "valid", "=rules", "lines", "concl ok", "= direct")
lines_out += [hdr]
examples, valid_reached = [], []
for g in ("shown", "reached", "elim", "open"):
    items = groups[g]
    G = run_group(items)
    c = collections.Counter()
    for j, (i, t, s, p) in enumerate(items):
        ep = eps[i]
        ids = list(G[j])
        if XD.tok("EOS") in ids:
            ids = ids[:ids.index(XD.tok("EOS"))]
        kind, ln, ans = XD.parse(ids, ep)
        c[kind] += 1
        facts = XD.facts_after(ep, t)
        shown = {(a, b): o for a, b, o in facts}
        truth = orc.outcome(ep["sigma"], ep["pmap"], s, p)
        po = labels[i][t]["outcome"][s * 6 + p]
        direct = {int(tk): k for k, tk in enumerate(ep["st"])}.get(int(TOP[i, t, s * 6 + p]))
        if ans is not None:
            c["concl ok"] += (ans == truth) if g != "open" else bool(po[ans] > 0)
            c["= direct"] += ans == direct
        if kind == "proof":
            ok, nok = DV.check(ln, shown, truth)
            c["valid"] += ok
            c["line ok"] += nok
            c["lines"] += len(ln)
            known = DV.closure(facts)
            if (s, p) in known:
                c["=rules"] += DV.proof(known, (s, p)) == ln
            if ok and g == "reached":
                valid_reached.append((i, t, s, p, ln))
        if len(examples) < 14 and j < 4:
            examples.append((g, XD.show(kind, ln, ans, s, p), "truth s%d" % truth))
    n = len(items)
    npf = max(c["proof"], 1)
    lines_out.append("  %-8s %5d | %6.3f %7.3f %9.3f | %6.3f %6.3f %6.3f | %7.3f %7.3f" % (
        g, n, c["proof"] / n, c["NOPROOF"] / n, c["malformed"] / n, c["valid"] / npf, c["=rules"] / npf,
        c["line ok"] / max(c["lines"], 1), c["concl ok"] / n, c["= direct"] / n))
lines_out += ["", "  proof / NOPROOF / malformed: share of what it writes; valid, =rules, lines: among proofs written",
              "  (valid = every line follows and the last line answers the question; =rules = identical to the rule",
              "  engine's proof; lines = share of single lines that follow); concl ok: conclusion is the truth (open:",
              "  a possible outcome); = direct: conclusion equals the direct answer head's top answer", "", "Examples:"]
for g, txt, tr in examples:
    lines_out.append("  [%s] %s   (%s)" % (g, txt, tr))

# ---- edit test ----
W = orc.Worlds()


def edited_answer(i, t, s, p, drop):
    """Rerun the network on the first t events of episode i without event index `drop`."""
    ep = copy.deepcopy(eps[i])
    evs = ep["events"][:t]
    del evs[drop]
    ep["events"] = evs
    b = train.probe_tensors([ep])
    b = {k: v.to(dev) for k, v in b.items()}
    with torch.no_grad():
        tk = int(model(b)["logits"][0, -1, s * 6 + p].argmax())
    bel = orc.Belief(W)
    for kd, a, q in evs:
        if kd == 0:
            bel.add_experiment(a, q, orc.outcome(ep["sigma"], ep["pmap"], a, q))
        else:
            bel.add_reward(a, orc.level(ep["sigma"], a))
    po = bel.outcome_probs()[s * 6 + p]
    return {int(x): k for k, x in enumerate(ep["st"])}.get(tk), po


ed = {"cited": collections.Counter(), "uncited": collections.Counter()}
pick = rng.permutation(len(valid_reached))[:args.n_edit]
for j in pick:
    i, t, s, p, ln = valid_reached[j]
    ep = eps[i]
    before = {int(x): k for k, x in enumerate(ep["st"])}.get(int(TOP[i, t, s * 6 + p]))
    cited = {(a, b) for a, b, c, r in ln if r == "SEEN"}
    ev_idx = [(k, (a, q)) for k, (kd, a, q) in enumerate(ep["events"][:t]) if kd == 0]
    for kind, pool in (("cited", [k for k, f in ev_idx if f in cited]), ("uncited", [k for k, f in ev_idx if f not in cited])):
        if not pool:
            continue
        drop = pool[int(rng.integers(len(pool)))]
        after, po = edited_answer(i, t, s, p, drop)
        still = po.max() == 1 and int(po.argmax()) == before
        c = ed[kind]
        c["n"] += 1
        c["changed"] += after != before
        c["still certain"] += still
        c["changed | still certain"] += (after != before) and still
        c["changed | not certain"] += (after != before) and not still
lines_out += ["", "Edit test on %d valid explanations of reached questions (remove one shown experiment, rerun):" % len(pick),
              "  %-8s %5s | %8s | %14s | %22s | %20s" % ("removed", "n", "changed", "oracle still sure", "changed when still sure", "changed when unsure")]
for kind in ("cited", "uncited"):
    c = ed[kind]
    n = max(c["n"], 1)
    ns = max(c["still certain"], 1)
    nu = max(c["n"] - c["still certain"], 1)
    lines_out.append("  %-8s %5d | %8.3f | %14.3f | %22.3f | %20.3f" % (kind, c["n"], c["changed"] / n, c["still certain"] / n,
                                                                       c["changed | still certain"] / ns, c["changed | not certain"] / nu))

# ---- symbol-free concept ----
srng = np.random.default_rng(1357)
za, zb, zc = [], [], []
import data as D
for _ in range(200):
    e1 = D.make_episode(srng, reward_cond="none")
    while len(e1["events"]) < 12:
        e1 = D.make_episode(srng, reward_cond="none")
    e2 = dict(e1, st=srng.choice(STONE_POOL, 8, replace=False), pt=srng.choice(16, 6, replace=False))   # same world, new symbols
    e3 = D.make_episode(srng, reward_cond="none")                                                          # another world
    while len(e3["events"]) < 12:
        e3 = D.make_episode(srng, reward_cond="none")
    e3 = dict(e3, st=e1["st"], pt=e1["pt"], rt=e1["rt"])                                                    # same symbols
    for lst, e in ((za, e1), (zb, e2), (zc, e3)):
        b = {k: v.to(dev) for k, v in train.probe_tensors([e]).items()}
        with torch.no_grad():
            lst.append(model(b)["z"][0, len(e["events"])].flatten().cpu())
za, zb, zc = (torch.stack(x) for x in (za, zb, zc))
mu = torch.cat([za, zb, zc]).mean(0)
cos = lambda x, y: torch.nn.functional.cosine_similarity(x - mu, y - mu, dim=1)
perm = torch.roll(torch.arange(len(za)), 1)
lines_out += ["", "Symbol-free concept (200 worlds, 12-20 experiments, concept after the last event; centred cosine):",
              "  same world, redrawn symbols:      %.3f" % cos(za, zb).mean(),
              "  other world, same symbols:        %.3f" % cos(za, zc).mean(),
              "  other world, other symbols:       %.3f" % cos(za, zb[perm]).mean(),
              "  (if z were free of the symbols, the first would be highest; if it is mostly the symbols, the second)"]
txt = "\n".join(lines_out)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
