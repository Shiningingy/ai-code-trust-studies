"""K-node model with learned soft assignment (Zili Luo's 8-node hypothesis, trial).

Pipeline per episode:
1. Observations: each of the 16 support moves gives two stone observations (start
   and end): 32 observations, duplicates included. The model is NOT told that there
   are 8 stones or which observations are the same stone.
2. Soft assignment (slot-attention style, Locatello et al. 2020): K nodes, each with
   its own learned starting state, compete for the observations. Softmax over nodes,
   so each observation spreads one unit of mass over the K nodes. No penalty pushes
   nodes to be used or unused.
3. Soft state machine: T[p, k, l] = sum over support moves with potion p of
   (start mass on node k) x (end mass on node l).
4. Message passing: R rounds; node k receives potion-specific messages along T in both
   directions, then updates with its OWN private MLP (weights not shared across nodes).
5. Query: the start stone is assigned to nodes the same way; with the potion it forms a
   query vector; a pointer (softmax over nodes) picks the answer node; heads read the
   answer's 3 appearance features and the reward slot (4 values or "_") from it.

Everything is permutation-invariant over the support moves, so move order cannot leak.
"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F


class PrivateMLP(nn.Module):
    """K independent two-layer MLPs applied node-wise: x (B, K, din) -> (B, K, dout)."""

    def __init__(self, k, din, dhid, dout):
        super().__init__()
        self.w1 = nn.Parameter(torch.randn(k, din, dhid) / math.sqrt(din))
        self.b1 = nn.Parameter(torch.zeros(k, dhid))
        self.w2 = nn.Parameter(torch.randn(k, dhid, dout) / math.sqrt(dhid) * 0.5)
        self.b2 = nn.Parameter(torch.zeros(k, dout))

    def forward(self, x):
        h = F.gelu(torch.einsum("bki,kih->bkh", x, self.w1) + self.b1)
        return torch.einsum("bkh,kho->bko", h, self.w2) + self.b2


class NodeNet(nn.Module):
    def __init__(self, k=8, d=64, slot_iters=3, rounds=3):
        super().__init__()
        self.k, self.d, self.slot_iters, self.rounds = k, d, slot_iters, rounds
        self.feat = nn.ModuleList([nn.Embedding(3, d) for _ in range(3)])
        self.rew = nn.Embedding(5, d)
        self.obs_mlp = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        self.potion = nn.Embedding(6, d)
        # slot attention
        self.slot_init = nn.Parameter(torch.randn(k, d) * 0.5)
        self.ln_in, self.ln_slot = nn.LayerNorm(d), nn.LayerNorm(d)
        self.to_q, self.to_k, self.to_v = (nn.Linear(d, d, bias=False) for _ in range(3))
        self.gru = nn.GRUCell(d, d)
        self.slot_ffn = PrivateMLP(k, d, 2 * d, d)
        self.ln_ffn = nn.LayerNorm(d)
        # message passing along the soft state machine
        self.w_out = nn.Parameter(torch.randn(6, d, d) / math.sqrt(d))
        self.w_in = nn.Parameter(torch.randn(6, d, d) / math.sqrt(d))
        self.ln_mp = nn.LayerNorm(2 * d)
        self.node_update = nn.ModuleList([PrivateMLP(k, 2 * d, 2 * d, d) for _ in range(rounds)])
        # query and readout
        self.q_mlp = nn.Sequential(nn.Linear(3 * d, 2 * d), nn.GELU(), nn.Linear(2 * d, d))
        self.ptr_q, self.ptr_k = nn.Linear(d, d, bias=False), nn.Linear(d, d, bias=False)
        self.app_head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, 9))
        self.rew_head = nn.Sequential(nn.LayerNorm(2 * d), nn.Linear(2 * d, d), nn.GELU(), nn.Linear(d, 5))

    def embed(self, app, rew):
        x = sum(self.feat[f](app[..., f]) for f in range(3)) + self.rew(rew)
        return x + self.obs_mlp(x)

    def assign_logits(self, x, slots):
        q = self.to_q(self.ln_slot(slots))                  # (B, K, d)
        kk = self.to_k(self.ln_in(x))                        # (B, N, d)
        return torch.einsum("bnd,bkd->bnk", kk, q) / math.sqrt(self.d)

    def forward(self, batch, node_mask=None):
        """batch: dict of LongTensors (see episodes.build). node_mask: (K,) bool, False = node removed."""
        B = batch["s_src"].shape[0]
        app, rs = batch["app"], batch["rew_in_support"]
        gather = lambda t, idx: torch.gather(t, 1, idx.unsqueeze(-1).expand(-1, -1, t.shape[-1]))
        src_app, dst_app = gather(app, batch["s_src"]), gather(app, batch["s_dst"])
        src_rew = torch.gather(rs, 1, batch["s_src"])
        dst_rew = torch.gather(rs, 1, batch["s_dst"])
        x = self.embed(torch.cat([src_app, dst_app], 1), torch.cat([src_rew, dst_rew], 1))  # (B, 32, d)
        v = self.to_v(self.ln_in(x))
        neg = None
        if node_mask is not None:
            neg = torch.zeros(self.k).masked_fill(~node_mask, float("-inf"))
        slots = self.slot_init.unsqueeze(0).expand(B, -1, -1)
        for _ in range(self.slot_iters):
            logits = self.assign_logits(x, slots)
            if neg is not None:
                logits = logits + neg
            attn = logits.softmax(-1)                                  # over nodes
            w = attn / (attn.sum(1, keepdim=True) + 1e-6)              # over observations
            upd = torch.einsum("bnk,bnd->bkd", w, v)
            slots = self.gru(upd.reshape(-1, self.d), slots.reshape(-1, self.d)).view(B, self.k, self.d)
            slots = slots + self.slot_ffn(self.ln_ffn(slots))
        a_src, a_dst = attn[:, :16], attn[:, 16:]                      # (B, 16, K)
        pot = F.one_hot(batch["s_pot"], 6).float()                     # (B, 16, 6)
        T = torch.einsum("bmp,bmk,bml->bpkl", pot, a_src, a_dst)       # (B, 6, K, K)
        h = slots
        if node_mask is not None:
            h = h * node_mask.view(1, -1, 1).float()
        for r in range(self.rounds):
            ho = torch.einsum("bkd,pde->bpke", h, self.w_out)          # (B, 6, K, d)
            hi = torch.einsum("bkd,pde->bpke", h, self.w_in)
            msg = torch.einsum("bpkl,bple->bke", T, ho) + torch.einsum("bplk,bple->bke", T, hi)
            h = h + self.node_update[r](self.ln_mp(torch.cat([h, msg], -1)))
            if node_mask is not None:
                h = h * node_mask.view(1, -1, 1).float()
        # queries
        q_app = gather(app, batch["q_src"])                            # (B, 8, 3)
        qx = self.embed(q_app, batch["rew_in_query"])                  # (B, 8, d)
        q_logits = self.assign_logits(qx, h)
        if neg is not None:
            q_logits = q_logits + neg
        a_q = q_logits.softmax(-1)                                     # (B, 8, K)
        start = torch.einsum("bqk,bkd->bqd", a_q, h)
        u = self.q_mlp(torch.cat([start, self.potion(batch["q_pot"]), qx], -1))
        p_logits = torch.einsum("bqd,bkd->bqk", self.ptr_q(u), self.ptr_k(h)) / math.sqrt(self.d)
        if neg is not None:
            p_logits = p_logits + neg
        ptr = p_logits.softmax(-1)
        ans = torch.einsum("bqk,bkd->bqd", ptr, h)
        app_logits = self.app_head(ans).view(B, 8, 3, 3)
        rew_logits = self.rew_head(torch.cat([ans, u], -1))
        return {"app_logits": app_logits, "rew_logits": rew_logits,
                "assign": attn, "assign_q": a_q, "pointer": ptr}
