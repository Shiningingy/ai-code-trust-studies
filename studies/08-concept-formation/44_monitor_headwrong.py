"""44: monitors from 40_monitor.py, evaluated on ALL questions of the probe set where the rules give a
proof (shown or reached) but the answer head is WRONG, against an equal sample where the head is right.
Does the monitor notice a wrong head answer (writes NOPROOF), or explain it anyway?

Copied setup from 40 below.

Step 2c (2026-12-27, his idea): the translator as a MONITOR of the answer head, not a second solver.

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
ap.add_argument("--n-right", type=int, default=600)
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
mon.load_state_dict(torch.load(r"E:\alchemy-s08\%s.pt" % args.tag, map_location=dev))
mon.eval()
peps, labels = pickle.load(open(args.probe, "rb"))
with torch.no_grad():
    pout = base({k: v.to(dev) for k, v in train.probe_tensors(peps).items()})
PZ, PLOG = pout["z"], pout["logits"]
wrong, right = [], []
for i, ep in enumerate(peps):
    s_of = {int(x): k for k, x in enumerate(ep["st"])}
    for t in range(1, len(ep["events"]) + 1):
        facts = XD.facts_after(ep, t)
        known = DV.closure(facts)
        for (s, p) in known:
            if len(DV.proof(known, (s, p))) > XD.MAX_LINES:
                continue
            h = s_of.get(int(PLOG[i, t, s * 6 + p].argmax()))
            (right if h == known[(s, p)][0] else wrong).append((i, t, s, p))
rng = np.random.default_rng(3)
right = [right[j] for j in rng.permutation(len(right))[:args.n_right]]
out = ["Monitor %s (mode %s): questions with a rule proof, head wrong vs head right (whole probe set)" % (args.tag, args.mode),
       "  %-11s %5s | %7s %7s %9s | %9s %16s" % ("head", "n", "proof", "NOPROOF", "malformed", "= head", "proof is valid")]
for name, items in (("wrong", wrong), ("right", right)):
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
        ids = gen[j].tolist()
        if XD.tok("EOS") in ids:
            ids = ids[:ids.index(XD.tok("EOS"))]
        kind, ln, ans = XD.parse(ids, ep)
        c[kind] += 1
        c["= head"] += ans is not None and ans == {int(x): k for k, x in enumerate(ep["st"])}.get(int(hans[j]))
        if kind == "proof":
            facts = XD.facts_after(ep, t)
            c["valid"] += DV.check(ln, {(a, b): o for a, b, o in facts}, orc.outcome(ep["sigma"], ep["pmap"], s, p))[0]
    n = len(items)
    out.append("  %-11s %5d | %7.3f %7.3f %9.3f | %9.3f %16.3f" % (name, n, c["proof"] / n, c["NOPROOF"] / n, c["malformed"] / n,
                                                                  c["= head"] / n, c["valid"] / max(c["proof"], 1)))
txt = "\n".join(out)
print(txt)
open(os.path.join(args.outdir, "44_monitor_headwrong_%s.txt" % args.tag), "w", encoding="utf-8").write(txt + "\n")
