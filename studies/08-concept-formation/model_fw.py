"""Step 1 of the brain-area plan (2026-12-24): a fast-mapping memory in place of attention.

Zili Luo's order: first fast mapping, then relating it to what is known, then deeper
with exposure. This network does only the first part. Every event is written ONCE into
a fixed-size fast-weight memory M (cleared at the start of each episode); a question
reads M, not the event history. Only the slow parts (embeddings, write/read projections,
answer layers) are trained by backprop across episodes.

Write rules (per head, keys L2-normalised, write strength beta in (0, 1) set by the
network from the event itself):
  hebb   M <- M + beta * v k^T                      plain Hebbian outer product
  delta  M <- M + beta * (v - M k) k^T              writes only what M does not already
                                                    return for k (Widrow-Hoff; as in TEM's
                                                    memory and Schlag et al. 2021)
Reads ("hops"): x <- x + W_o M q(x), then a small feed-forward step. One hop can give
recall and one-step answers; a second hop can use what the first returned as the next
query (chaining). "Depth" here = number of reads.

Related to linear attention (a linear-attention layer is a Hebbian fast-weight memory),
but unlike softmax attention it keeps no event list and does not look back over it.

Same interface as EvTransformer: forward(bt) -> {"logits": (B, T+1, Q, STONE_POOL)}.
"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F

from data import EV_EXP, EV_PAD, POTION_POOL, REWARD_POOL, STONE_POOL


class FastMem(nn.Module):
    def __init__(self, d=128, heads=4, rule="delta", hops=1, ff=256, ff_blocks=1):
        super().__init__()
        assert rule in ("delta", "hebb")
        self.d, self.H, self.rule, self.hops = d, heads, rule, hops
        self.dk = self.dv = d // heads
        # event embedding exactly as in EvTransformer
        self.stone = nn.Embedding(STONE_POOL, d)
        self.potion = nn.Embedding(POTION_POOL, d)
        self.reward = nn.Embedding(REWARD_POOL, d)
        self.role = nn.Parameter(torch.randn(5, d, d) / math.sqrt(d))
        self.ev_mlp = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        # write side
        self.wk = nn.Linear(d, heads * self.dk, bias=False)
        self.wv = nn.Linear(d, heads * self.dv, bias=False)
        self.wb = nn.Linear(d, heads)
        # read side
        self.q_mlp = nn.Sequential(nn.Linear(2 * d, 2 * d), nn.GELU(), nn.Linear(2 * d, d))
        self.ln = nn.ModuleList([nn.LayerNorm(d) for _ in range(hops)])
        self.wq = nn.ModuleList([nn.Linear(d, heads * self.dk, bias=False) for _ in range(hops)])
        self.wo = nn.ModuleList([nn.Linear(heads * self.dv, d) for _ in range(hops)])
        self.ff = nn.ModuleList([nn.Sequential(nn.LayerNorm(d), nn.Linear(d, ff), nn.GELU(), nn.Linear(ff, d))
                                 for _ in range(hops)])
        # extra feed-forward blocks after each read (size control for step 1b: depth of processing
        # without more reads). Only created when ff_blocks > 1, so older checkpoints still load.
        self.ff_blocks = ff_blocks
        if ff_blocks > 1:
            self.ff_extra = nn.ModuleList([nn.Sequential(nn.LayerNorm(d), nn.Linear(d, ff), nn.GELU(), nn.Linear(ff, d))
                                           for _ in range(hops * (ff_blocks - 1))])
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))

    def embed_event(self, typ, a, b, c):
        rs = lambda i, x: torch.einsum("btd,de->bte", x, self.role[i])
        e_exp = rs(0, self.stone(a)) + rs(1, self.potion(b.clamp(max=POTION_POOL - 1))) + rs(2, self.stone(c))
        e_rew = rs(3, self.stone(a)) + rs(4, self.reward(b.clamp(max=REWARD_POOL - 1)))
        e = torch.where((typ == EV_EXP).unsqueeze(-1), e_exp, e_rew)
        return e + self.ev_mlp(e)

    def read(self, M, x):
        """x: (B, Q, d) question states; M: (B, H, dv, dk). Returns new x and the per-hop reads."""
        B, Q, _ = x.shape
        reads = []
        for h in range(self.hops):
            q = F.normalize(self.wq[h](self.ln[h](x)).view(B, Q, self.H, self.dk), dim=-1)
            r = torch.einsum("bhvk,bqhk->bqhv", M, q).reshape(B, Q, self.H * self.dv)
            reads.append(r)
            x = x + self.wo[h](r)
            x = x + self.ff[h](x)
            for j in range(self.ff_blocks - 1):
                x = x + self.ff_extra[h * (self.ff_blocks - 1) + j](x)
        return x, reads

    def forward(self, bt, keep_states=False):
        B, T = bt["typ"].shape
        e = self.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])                      # (B, T, d)
        k = F.normalize(self.wk(e).view(B, T, self.H, self.dk), dim=-1)
        v = self.wv(e).view(B, T, self.H, self.dv)
        beta = torch.sigmoid(self.wb(e)) * (bt["typ"] != EV_PAD).unsqueeze(-1).float()  # pads write nothing
        q0 = self.q_mlp(torch.cat([self.stone(bt["qs"]), self.potion(bt["qp"])], -1))  # (B, T+1, Q, d)
        M = e.new_zeros(B, self.H, self.dv, self.dk)
        xs, mems = [], []
        for t in range(T + 1):
            x, _ = self.read(M, q0[:, t])                                               # questions after t events
            xs.append(x)
            if keep_states:
                mems.append(M)
            if t < T:
                kt, vt = k[:, t], v[:, t]
                if self.rule == "delta":
                    vt = vt - torch.einsum("bhvk,bhk->bhv", M, kt)
                M = M + beta[:, t, :, None, None] * torch.einsum("bhv,bhk->bhvk", vt, kt)
        x = torch.stack(xs, 1)                                                          # (B, T+1, Q, d)
        logits = torch.einsum("btqd,sd->btqs", self.out(x), self.stone.weight)
        out = {"logits": logits}
        if keep_states:
            out["mem"] = torch.stack(mems, 1)                                           # (B, T+1, H, dv, dk)
            out["q_states"] = x
        return out


def parse_arch(arch):
    """'fw-delta' / 'fw-hebb', optionally with '-h<hops>' (e.g. 'fw-delta-h2') and '-f<blocks>'
    (feed-forward blocks per read, default 1; e.g. 'fw-delta-h1-f3')."""
    parts = arch.split("-")
    rule = parts[1]
    hops, blocks = 1, 1
    for p in parts[2:]:
        if p[0] == "h":
            hops = int(p[1:])
        elif p[0] == "f":
            blocks = int(p[1:])
        else:
            raise ValueError(arch)
    return rule, hops, blocks
