"""Stage (a) network: N nodes whose activity carries what has been derived so far.

Per event:
1. The event (stone, potion, outcome) or (stone, reward token) is embedded.
2. Injection: each node decides how much of it to take in (its own sigmoid gate from
   its current state and the event) and adds it to its state.
3. Spreading: R rounds; node k receives messages from the others through a learned
   N x N connection matrix (fixed within an episode, learned across episodes), and
   updates with its own private MLP.
Before the first event the nodes hold their learned starting states (step 0).

Query (stone, potion): attention over the node states gives a readout, which scores
every stone token in the pool; trained with cross-entropy on the true outcome token.

Gates for stage (c) are already in: `node_on` switches nodes off (no injection, no
messages sent or received, not read). All on in stage (a).
"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F

from data import POTION_POOL, REWARD_POOL, STONE_POOL, EV_EXP, EV_REW


class PrivateMLP(nn.Module):
    def __init__(self, k, din, dhid, dout):
        super().__init__()
        self.w1 = nn.Parameter(torch.randn(k, din, dhid) / math.sqrt(din))
        self.b1 = nn.Parameter(torch.zeros(k, dhid))
        self.w2 = nn.Parameter(torch.randn(k, dhid, dout) / math.sqrt(dhid) * 0.5)
        self.b2 = nn.Parameter(torch.zeros(k, dout))

    def forward(self, x):
        h = F.gelu(torch.einsum("bki,kih->bkh", x, self.w1) + self.b1)
        return torch.einsum("bkh,kho->bko", h, self.w2) + self.b2


class SpreadNet(nn.Module):
    def __init__(self, n_nodes=32, d=64, rounds=2):
        super().__init__()
        self.n, self.d, self.rounds = n_nodes, d, rounds
        self.stone = nn.Embedding(STONE_POOL, d)
        self.potion = nn.Embedding(POTION_POOL, d)
        self.reward = nn.Embedding(REWARD_POOL, d)
        self.role = nn.Parameter(torch.randn(5, d, d) / math.sqrt(d))   # exp: stone, potion, outcome; rew: stone, token
        self.ev_mlp = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        self.h0 = nn.Parameter(torch.randn(n_nodes, d) * 0.1)
        self.gate_q = nn.Linear(d, d, bias=False)
        self.gate_k = nn.Linear(d, d, bias=False)
        self.gate_b = nn.Parameter(torch.zeros(n_nodes))
        self.inject = nn.Linear(d, d)
        self.A = nn.Parameter(torch.randn(n_nodes, n_nodes) / math.sqrt(n_nodes))
        self.msg = nn.Linear(d, d)
        self.upd = PrivateMLP(n_nodes, 2 * d, 2 * d, d)
        self.ln_u, self.ln_h = nn.LayerNorm(2 * d), nn.LayerNorm(d)
        self.q_mlp = nn.Sequential(nn.Linear(2 * d, 2 * d), nn.GELU(), nn.Linear(2 * d, d))
        self.r_k = nn.Linear(d, d, bias=False)
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        self.register_buffer("node_on", torch.ones(n_nodes, dtype=torch.bool))

    def embed_event(self, typ, a, b, c):
        rs = lambda i, x: torch.einsum("bd,de->be", x, self.role[i])
        e_exp = rs(0, self.stone(a)) + rs(1, self.potion(b.clamp(max=POTION_POOL - 1))) + rs(2, self.stone(c))
        e_rew = rs(3, self.stone(a)) + rs(4, self.reward(b.clamp(max=REWARD_POOL - 1)))
        e = torch.where((typ == EV_EXP).unsqueeze(-1), e_exp, e_rew)
        return e + self.ev_mlp(e)

    def step(self, h, e, active):
        """One event into states h (B, N, d); rows with active=False are left unchanged."""
        on = self.node_on.float().view(1, -1, 1)
        g = torch.sigmoid(torch.einsum("bkd,bd->bk", self.gate_q(h), self.gate_k(e)) / math.sqrt(self.d)
                          + self.gate_b)
        hn = h + on * g.unsqueeze(-1) * self.inject(e).unsqueeze(1)
        A = self.A * (self.node_on.float().view(-1, 1) * self.node_on.float().view(1, -1))
        for _ in range(self.rounds):
            m = torch.einsum("kj,bjd->bkd", A, torch.tanh(self.msg(hn)))
            hn = self.ln_h(hn + on * self.upd(self.ln_u(torch.cat([hn, m], -1))))
        return torch.where(active.view(-1, 1, 1), hn, h), g

    def readout(self, h, qs, qp):
        """h (B, N, d); qs, qp (B, Q) tokens -> logits over stone tokens (B, Q, STONE_POOL)."""
        q = self.q_mlp(torch.cat([self.stone(qs), self.potion(qp)], -1))          # (B, Q, d)
        att = torch.einsum("bqd,bkd->bqk", q, self.r_k(h)) / math.sqrt(self.d)
        att = att.masked_fill(~self.node_on.view(1, 1, -1), float("-inf")).softmax(-1)
        r = self.out(torch.einsum("bqk,bkd->bqd", att, h))
        return torch.einsum("bqd,sd->bqs", r, self.stone.weight)

    def forward(self, bt, keep_states=False):
        """bt: dict of tensors from data.batch. Returns logits (B, T+1, Q, STONE_POOL)
        and, if asked, node states after every step (B, T+1, N, d)."""
        B, T = bt["typ"].shape
        h = self.h0.unsqueeze(0).expand(B, -1, -1)
        logits = [self.readout(h, bt["qs"][:, 0], bt["qp"][:, 0])]
        states = [h] if keep_states else None
        for t in range(T):
            active = bt["typ"][:, t] != 2
            e = self.embed_event(bt["typ"][:, t], bt["a"][:, t], bt["b"][:, t], bt["c"][:, t])
            h, _ = self.step(h, e, active)
            logits.append(self.readout(h, bt["qs"][:, t + 1], bt["qp"][:, t + 1]))
            if keep_states:
                states.append(h)
        out = {"logits": torch.stack(logits, 1)}
        if keep_states:
            out["states"] = torch.stack(states, 1)
        return out
