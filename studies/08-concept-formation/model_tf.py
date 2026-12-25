"""Positive control for stage (a): the same task with attention over past events.

The question it answers: is the task learnable by backprop on this data and budget when
the network can look back at every earlier event (attention), instead of holding them
in a running activity state (SpreadNet)?

Events are embedded exactly as in SpreadNet. A learned START token stands for "nothing
shown yet". Encoder: causal self-attention over [START, e1, ..., eT], no positional
encoding (the order of facts carries no information here; the causal mask alone decides
what has been seen). Query (stone, potion) after step t: cross-attention layers over
encoder states 0..t, then scores every stone token, as SpreadNet does.

Same interface as SpreadNet: forward(bt) -> {"logits": (B, T+1, Q, STONE_POOL)}.
"""
import math

import torch
import torch.nn as nn

from data import POTION_POOL, REWARD_POOL, STONE_POOL, EV_EXP


class CrossBlock(nn.Module):
    def __init__(self, d, heads, ff):
        super().__init__()
        self.ln1, self.ln2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.att = nn.MultiheadAttention(d, heads, batch_first=True)
        self.ff = nn.Sequential(nn.Linear(d, ff), nn.GELU(), nn.Linear(ff, d))

    def forward(self, q, mem, mask):
        q = q + self.att(self.ln1(q), mem, mem, attn_mask=mask, need_weights=False)[0]
        return q + self.ff(self.ln2(q))


class EvTransformer(nn.Module):
    def __init__(self, d=128, heads=4, ff=256, enc_layers=3, dec_layers=2):
        super().__init__()
        self.d = d
        self.stone = nn.Embedding(STONE_POOL, d)
        self.potion = nn.Embedding(POTION_POOL, d)
        self.reward = nn.Embedding(REWARD_POOL, d)
        self.role = nn.Parameter(torch.randn(5, d, d) / math.sqrt(d))
        self.ev_mlp = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        self.start = nn.Parameter(torch.randn(d) * 0.1)
        layer = nn.TransformerEncoderLayer(d, heads, ff, dropout=0.0, activation="gelu",
                                           batch_first=True, norm_first=True)
        self.enc = nn.TransformerEncoder(layer, enc_layers, enable_nested_tensor=False)
        self.q_mlp = nn.Sequential(nn.Linear(2 * d, 2 * d), nn.GELU(), nn.Linear(2 * d, d))
        self.dec = nn.ModuleList([CrossBlock(d, heads, ff) for _ in range(dec_layers)])
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))

    def embed_event(self, typ, a, b, c):
        rs = lambda i, x: torch.einsum("btd,de->bte", x, self.role[i])
        e_exp = rs(0, self.stone(a)) + rs(1, self.potion(b.clamp(max=POTION_POOL - 1))) + rs(2, self.stone(c))
        e_rew = rs(3, self.stone(a)) + rs(4, self.reward(b.clamp(max=REWARD_POOL - 1)))
        e = torch.where((typ == EV_EXP).unsqueeze(-1), e_exp, e_rew)
        return e + self.ev_mlp(e)

    def forward(self, bt, keep_states=False):
        B, T = bt["typ"].shape
        Q = bt["qs"].shape[-1]
        e = self.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])                 # (B, T, d)
        x = torch.cat([self.start.view(1, 1, -1).expand(B, 1, -1), e], 1)          # (B, T+1, d)
        dev = x.device
        causal = torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool, device=dev), 1)  # True = blocked
        h = self.enc(x, mask=causal)                                               # pads sit after the real events, so never seen
        q = self.q_mlp(torch.cat([self.stone(bt["qs"]), self.potion(bt["qp"])], -1))  # (B, T+1, Q, d)
        q = q.reshape(B, (T + 1) * Q, self.d)
        step = torch.arange(T + 1, device=dev).repeat_interleave(Q)                # step of each query
        qmask = torch.arange(T + 1, device=dev).view(1, -1) > step.view(-1, 1)     # query at t sees 0..t
        for blk in self.dec:
            q = blk(q, h, qmask)
        logits = torch.einsum("bnd,sd->bns", self.out(q), self.stone.weight)
        out = {"logits": logits.view(B, T + 1, Q, STONE_POOL)}
        if keep_states:
            out["states"] = h
        return out


def build(arch, n_nodes=32, d=None, rounds=2):
    """One place to construct either network, used by training and every check script."""
    if arch == "tf":
        return EvTransformer(d=d or 128)
    if arch.startswith("fw-"):                       # step 1 of the brain-area plan (model_fw.py)
        from model_fw import FastMem, parse_arch
        rule, hops, blocks = parse_arch(arch)
        return FastMem(d=d or 128, rule=rule, hops=hops, ff_blocks=blocks)
    if arch == "cn" or arch.startswith("cn-"):       # step 2a: concept first + translator (model_concept.py)
        from model_concept import ConceptNet, parse_arch as cn_arch
        return ConceptNet(d=d or 128, **cn_arch(arch))
    from model import SpreadNet
    return SpreadNet(n_nodes, d or 64, rounds)
