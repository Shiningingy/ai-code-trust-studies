"""Step 2c (2026-12-27, his idea): the translator as a MONITOR of the answer head, not a second solver.

His framing: "the translator is used to monitor the answer head's reasoning process... we need to check
what's happened before the final answer." Step 2a's translator read the concept z and was trained to
give the true answer itself, so it became its own answer pathway (39_translator_as_answer.py).

Here:
  - the base network is a trained concept-only network (cn-notr), FROZEN; nothing flows back into it
  - mode "head":    the monitor reads only the answer head's internal states for the question
                    (x0 = question embedding, x1 / x2 = after answer layers 1 / 2), 3 vectors
  - mode "concept": the monitor reads the 8 concept slots z instead (control: what is readable from the
                    concept vs from what the answer head computed)
  - target: the rule engine's proof, then "EQ <the answer HEAD's answer>"; when the head is wrong or the
    rules have no proof within 12 lines: "NOPROOF EQ <the head's answer>". So the monitor reports the
    head's answer and gives an account only for a right answer the rules can derive.

Train, then evaluate on the probe set (shown / reached / elim / open questions): format, validity,
reports the head's answer, and what it writes when the head is wrong.

usage: python 40_monitor.py --base E:/alchemy-s08/S2a_cnnotr_s0.pt --mode head --tag M2c_head_s0
"""
import argparse
import collections
import importlib
import json
import os
import pickle
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

import data as D
import derive as DV
import explain_data as XD
import oracle as orc
from data import POTION_POOL, STONE_POOL
from model_concept import Block
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--base", required=True)
ap.add_argument("--mode", choices=["head", "concept"], required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--steps", type=int, default=8000)
ap.add_argument("--bs", type=int, default=32)
ap.add_argument("--nq", type=int, default=6)
ap.add_argument("--lr", type=float, default=1e-3)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--device", default="cuda:1")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--n-eval", type=int, default=1000)
ap.add_argument("--outdir", default="output/stage_a/step2")
args = ap.parse_args()
torch.manual_seed(args.seed)
dev = torch.device(args.device)
V = STONE_POOL + POTION_POOL + XD.N_SPECIAL

base = build("cn-notr").to(dev)
base.load_state_dict(torch.load(args.base, map_location=dev))
base.eval()
for prm in base.parameters():
    prm.requires_grad_(False)


def head_states(zm, qs_tok, qp_tok):
    """Answer head on single questions: zm (N,K,d), token ids (N,) -> states (N,3,d), answer token (N,)."""
    x = base.q_mlp(torch.cat([base.stone(qs_tok), base.potion(qp_tok)], -1))[:, None]
    st = [x]
    for blk in base.a_blk:
        x = blk(x, zm)
        st.append(x)
    ans = (base.out(x[:, 0]) @ base.stone.weight.t()).argmax(-1)
    return torch.cat(st, 1), ans


class Monitor(nn.Module):
    def __init__(self, d=128, heads=4, layers=2, n_mem=3):
        super().__init__()
        self.emb = nn.Embedding(V, d)
        self.pos = nn.Embedding(XD.MAX_LEN, d)
        self.mem_ln = nn.LayerNorm(d)
        self.mem_proj = nn.Linear(d, d)
        self.mem_type = nn.Parameter(torch.zeros(n_mem, d))
        self.blk = nn.ModuleList([Block(d, heads, self_attn=True, cross=True) for _ in range(layers)])
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, V))

    def logits(self, mem, inp):
        m = self.mem_proj(self.mem_ln(mem)) + self.mem_type
        L = inp.shape[1]
        x = self.emb(inp) + self.pos(torch.arange(L, device=inp.device))
        causal = torch.triu(torch.ones(L, L, dtype=torch.bool, device=inp.device), 1)
        for b in self.blk:
            x = b(x, m, causal)
        return self.out(x)

    @torch.no_grad()
    def generate(self, mem, qs_tok, qp_tok):
        seq = torch.stack([qs_tok, qp_tok + STONE_POOL, torch.full_like(qs_tok, XD.tok("BOS"))], 1)
        done = torch.zeros(len(qs_tok), dtype=torch.bool, device=mem.device)
        outs = []
        for _ in range(XD.MAX_LEN - 3):
            nxt = self.logits(mem, seq)[:, -1].argmax(-1)
            nxt = torch.where(done, torch.full_like(nxt, XD.tok("EOS")), nxt)
            outs.append(nxt)
            seq = torch.cat([seq, nxt[:, None]], 1)
            done |= nxt == XD.tok("EOS")
            if bool(done.all()):
                break
        return torch.stack(outs, 1)


def memory(z_rows, qs_tok, qp_tok):
    """The monitor's input for each row, and the head's answer token."""
    hs, ans = head_states(z_rows, qs_tok, qp_tok)
    return (hs if args.mode == "head" else z_rows), ans


def target_ids(ep, known, s, p, head_tok):
    truth_tok = int(ep["st"][orc.outcome(ep["sigma"], ep["pmap"], s, p)])
    lines = DV.proof(known, (s, p)) if (s, p) in known else None
    if head_tok != truth_tok or lines is None or len(lines) > XD.MAX_LINES:
        return [XD.tok("NOPROOF"), XD.tok("EQ"), head_tok, XD.tok("EOS")]
    ids = []
    for a, b, c, r in lines:
        ids += [int(ep["st"][a]), STONE_POOL + int(ep["pt"][b]), int(ep["st"][c]), XD.tok(r)]
    return ids + [XD.tok("EQ"), head_tok, XD.tok("EOS")]


mon = Monitor(n_mem=3 if args.mode == "head" else base.K).to(dev)
opt = torch.optim.AdamW(mon.parameters(), lr=args.lr, weight_decay=0.01)
rng = np.random.default_rng(1000 + args.seed)
os.makedirs(args.outdir, exist_ok=True)
logf = open(os.path.join(args.outdir, "%s.log" % args.tag), "w", encoding="utf-8")
t0 = time.time()
hist = []
for step in range(args.steps + 1):
    nb, eps = D.batch(rng, args.bs, return_eps=True)
    bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
    with torch.no_grad():
        Z = base(bt)["z"]
    rows = []
    for i, ep in enumerate(eps):
        t = int(rng.integers(0, len(ep["events"]) + 1))
        facts = XD.facts_after(ep, t)
        known = DV.closure(facts)
        shown = [(s, p) for s, p, _ in facts]
        reached = [k for k in known if k not in set(shown)]
        for _ in range(args.nq):
            u = rng.random()
            if u < 0.5 and reached:
                s, p = reached[int(rng.integers(len(reached)))]
            elif u < 0.7 and shown:
                s, p = shown[int(rng.integers(len(shown)))]
            else:
                s, p = int(rng.integers(8)), int(rng.integers(6))
            rows.append((i, t, s, p, known))
    zr = torch.stack([Z[i, t] for i, t, _, _, _ in rows])
    qs = torch.tensor([int(eps[i]["st"][s]) for i, _, s, _, _ in rows], device=dev)
    qp = torch.tensor([int(eps[i]["pt"][p]) for i, _, _, p, _ in rows], device=dev)
    with torch.no_grad():
        mem, hans = memory(zr, qs, qp)
    seqs = []
    for j, (i, t, s, p, known) in enumerate(rows):
        seqs.append([int(qs[j]), STONE_POOL + int(qp[j]), XD.tok("BOS")] + target_ids(eps[i], known, s, p, int(hans[j])))
    L = max(len(x) for x in seqs) - 1
    inp = torch.full((len(seqs), L), XD.tok("EOS"), dtype=torch.long)
    tgt = torch.full((len(seqs), L), XD.tok("EOS"), dtype=torch.long)
    msk = torch.zeros((len(seqs), L), dtype=torch.bool)
    for j, x in enumerate(seqs):
        n = len(x) - 1
        inp[j, :n], tgt[j, :n] = torch.tensor(x[:-1]), torch.tensor(x[1:])
        msk[j, 2:n] = True
    inp, tgt, msk = inp.to(dev), tgt.to(dev), msk.to(dev)
    loss = F.cross_entropy(mon.logits(mem, inp)[msk], tgt[msk])
    opt.zero_grad()
    loss.backward()
    nn.utils.clip_grad_norm_(mon.parameters(), 1.0)
    opt.step()
    hist.append(loss.item())
    if step % 500 == 0:
        line = "step %5d %5.1fm loss %.3f" % (step, (time.time() - t0) / 60, np.mean(hist[-500:]))
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()
torch.save(mon.state_dict(), r"E:\alchemy-s08\%s.pt" % args.tag)

# ---------------- evaluation on the probe set ----------------
mon.eval()
peps, labels = pickle.load(open(args.probe, "rb"))
with torch.no_grad():
    pout = base({k: v.to(dev) for k, v in train.probe_tensors(peps).items()})
PZ, PLOG = pout["z"], pout["logits"]
groups = collections.defaultdict(list)
for i, ep in enumerate(peps):
    for t in range(1, len(ep["events"]) + 1):
        facts = XD.facts_after(ep, t)
        shown = {(s, p) for s, p, _ in facts}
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
erng = np.random.default_rng(2468)
res = {"tag": args.tag, "mode": args.mode, "base": args.base}
lines_out = ["Monitor %s (mode %s, base %s), probe set" % (args.tag, args.mode, args.base), "",
             "  %-8s %5s | %6s %7s %9s | %6s %6s | %9s | %9s %14s %14s" % (
                 "group", "n", "proof", "NOPROOF", "malformed", "valid", "=rules", "head ok", "= head",
                 "head wrong: n", "-> NOPROOF")]
examples = []
for g in ("shown", "reached", "elim", "open"):
    items = [groups[g][j] for j in erng.permutation(len(groups[g]))[:args.n_eval]]
    zr = torch.stack([PZ[i, t] for i, t, _, _ in items])
    qs = torch.tensor([int(peps[i]["st"][s]) for i, _, s, _ in items], device=dev)
    qp = torch.tensor([int(peps[i]["pt"][p]) for i, _, _, p in items], device=dev)
    with torch.no_grad():
        mem, hans = memory(zr, qs, qp)
    parts = [mon.generate(mem[a:a + 500], qs[a:a + 500], qp[a:a + 500]).cpu() for a in range(0, len(items), 500)]
    Lm = max(x.shape[1] for x in parts)
    gen = torch.cat([F.pad(x, (0, Lm - x.shape[1]), value=XD.tok("EOS")) for x in parts])
    c = collections.Counter()
    for j, (i, t, s, p) in enumerate(items):
        ep = peps[i]
        s_of = {int(x): k for k, x in enumerate(ep["st"])}
        ids = gen[j].tolist()
        if XD.tok("EOS") in ids:
            ids = ids[:ids.index(XD.tok("EOS"))]
        kind, ln, ans = XD.parse(ids, ep)
        truth = orc.outcome(ep["sigma"], ep["pmap"], s, p)
        head = s_of.get(int(hans[j]))
        po = labels[i][t]["outcome"][s * 6 + p]
        head_ok = (head is not None and po[head] > 0) if g == "open" else head == truth
        c[kind] += 1
        c["head ok"] += head_ok
        c["= head"] += ans is not None and ans == head
        if not head_ok:
            c["head wrong"] += 1
            c["wrong -> NOPROOF"] += kind == "NOPROOF"
        if kind == "proof":
            facts = XD.facts_after(ep, t)
            ok, _ = DV.check(ln, {(a, b): o for a, b, o in facts}, truth)
            c["valid"] += ok
            known = DV.closure(facts)
            c["=rules"] += (s, p) in known and DV.proof(known, (s, p)) == ln
        if j < 3:
            examples.append("  [%s] %s   (truth s%d, head s%s)" % (g, XD.show(kind, ln, ans, s, p), truth, head))
    n, npf, nw = len(items), max(c["proof"], 1), max(c["head wrong"], 1)
    res[g] = {k: int(v) for k, v in c.items()}
    res[g]["n"] = n
    lines_out.append("  %-8s %5d | %6.3f %7.3f %9.3f | %6.3f %6.3f | %9.3f | %9.3f %14d %14.3f" % (
        g, n, c["proof"] / n, c["NOPROOF"] / n, c["malformed"] / n, c["valid"] / npf, c["=rules"] / npf,
        c["head ok"] / n, c["= head"] / n, c["head wrong"], c["wrong -> NOPROOF"] / nw))
lines_out += ["", "  valid/=rules among proofs written; head ok = the answer head is right (open: a possible outcome);",
              "  = head: the monitor's reported answer equals the head's answer; head wrong -> NOPROOF: share of the",
              "  head's wrong answers for which the monitor writes no account (its training target)", "", "Examples:"] + examples
txt = "\n".join(lines_out)
print(txt)
open(os.path.join(args.outdir, "40_monitor_%s.txt" % args.tag), "w", encoding="utf-8").write(txt + "\n")
json.dump(res, open(os.path.join(args.outdir, "40_monitor_%s.json" % args.tag), "w"), indent=1)
