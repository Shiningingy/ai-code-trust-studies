"""Step 2a (2026-12-25): concept first, then a translator that explains. Design: STEP2_CONCEPT_DESIGN.md.

Events are written into a fast-weight memory M exactly as in step 1 (model_fw.py, delta rule).
Then K concept slots read M in R rounds and attend to each other, WITHOUT the question: the
concept z (K x d) is formed before anything is asked. Two heads see only z and the question's
two tokens, never M or the events:
  direct answer head  question attends to z -> outcome stone (same output as step 1, so every
                      existing test runs on it)
  translator          small causal decoder over a grammar: lines "stone potion outcome RULE",
                      then "= answer" (or "NOPROOF = answer"); see derive.py and explain_data.py

forward(bt) -> {"logits": (B, T+1, Q, STONE_POOL), "z": (B, T+1, K, d)}
aux_loss(bt, out) -> translator cross-entropy on bt["tr_*"] (teacher forcing)
"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F

from data import EV_EXP, EV_PAD, POTION_POOL, REWARD_POOL, STONE_POOL
import explain_data as XD


class Block(nn.Module):
    """Pre-norm attention block: optional causal self-attention, optional cross-attention, feed-forward."""

    def __init__(self, d, heads, self_attn=True, cross=True, ff=256):
        super().__init__()
        self.sa = nn.MultiheadAttention(d, heads, batch_first=True) if self_attn else None
        self.ca = nn.MultiheadAttention(d, heads, batch_first=True) if cross else None
        self.n1, self.n2, self.n3 = nn.LayerNorm(d), nn.LayerNorm(d), nn.LayerNorm(d)
        self.ff = nn.Sequential(nn.Linear(d, ff), nn.GELU(), nn.Linear(ff, d))

    def forward(self, x, mem=None, causal=None):
        if self.sa is not None:
            h = self.n1(x)
            x = x + self.sa(h, h, h, attn_mask=causal, need_weights=False)[0]
        if self.ca is not None:
            x = x + self.ca(self.n2(x), mem, mem, need_weights=False)[0]
        return x + self.ff(self.n3(x))


class ConceptNet(nn.Module):
    def __init__(self, d=128, heads=4, slots=8, rounds=3, ans_layers=2, dec_layers=2, translator=True, bottleneck=0):
        super().__init__()
        self.d, self.H, self.K, self.R = d, heads, slots, rounds
        self.dk = self.dv = d // heads
        self.stone = nn.Embedding(STONE_POOL, d)
        self.potion = nn.Embedding(POTION_POOL, d)
        self.reward = nn.Embedding(REWARD_POOL, d)
        self.role = nn.Parameter(torch.randn(5, d, d) / math.sqrt(d))
        self.ev_mlp = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        self.wk = nn.Linear(d, heads * self.dk, bias=False)
        self.wv = nn.Linear(d, heads * self.dv, bias=False)
        self.wb = nn.Linear(d, heads)
        # concept formation: slots read the memory, then exchange (no question)
        self.slot0 = nn.Parameter(torch.randn(slots, d) * 0.5)
        self.s_ln = nn.ModuleList([nn.LayerNorm(d) for _ in range(rounds)])
        self.s_wq = nn.ModuleList([nn.Linear(d, heads * self.dk, bias=False) for _ in range(rounds)])
        self.s_wo = nn.ModuleList([nn.Linear(heads * self.dv, d) for _ in range(rounds)])
        self.s_blk = nn.ModuleList([Block(d, heads, self_attn=True, cross=False) for _ in range(rounds)])
        # step 2d (2026-12-27): a tight concept. Each slot is squeezed to `bottleneck` numbers and expanded
        # back; the heads see only the expansion, so the concept holds at most K x bottleneck numbers.
        self.bottleneck = bottleneck
        if bottleneck:
            self.b_down = nn.Linear(d, bottleneck)
            self.b_up = nn.Linear(bottleneck, d)
        # direct answer head
        self.q_mlp = nn.Sequential(nn.Linear(2 * d, 2 * d), nn.GELU(), nn.Linear(2 * d, d))
        self.a_blk = nn.ModuleList([Block(d, heads, self_attn=False, cross=True) for _ in range(ans_layers)])
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        # translator
        self.translator = translator
        if translator:
            self.special = nn.Embedding(XD.N_SPECIAL, d)
            self.pos = nn.Embedding(XD.MAX_LEN, d)
            self.t_blk = nn.ModuleList([Block(d, heads, self_attn=True, cross=True) for _ in range(dec_layers)])
            self.t_out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d))

    # ---- memory (as model_fw.FastMem) ----
    def embed_event(self, typ, a, b, c):
        rs = lambda i, x: torch.einsum("btd,de->bte", x, self.role[i])
        e_exp = rs(0, self.stone(a)) + rs(1, self.potion(b.clamp(max=POTION_POOL - 1))) + rs(2, self.stone(c))
        e_rew = rs(3, self.stone(a)) + rs(4, self.reward(b.clamp(max=REWARD_POOL - 1)))
        e = torch.where((typ == EV_EXP).unsqueeze(-1), e_exp, e_rew)
        return e + self.ev_mlp(e)

    def concept(self, M):
        """M: (B, H, dv, dk) -> z: (B, K, d). No question involved."""
        B = M.shape[0]
        z = self.slot0.unsqueeze(0).expand(B, -1, -1)
        for r in range(self.R):
            q = F.normalize(self.s_wq[r](self.s_ln[r](z)).view(B, self.K, self.H, self.dk), dim=-1)
            rd = torch.einsum("bhvk,bqhk->bqhv", M, q).reshape(B, self.K, self.H * self.dv)
            z = z + self.s_wo[r](rd)
            z = self.s_blk[r](z)
        if self.bottleneck:
            z = self.b_up(self.b_down(z))
        return z

    def forward(self, bt):
        B, T = bt["typ"].shape
        e = self.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        k = F.normalize(self.wk(e).view(B, T, self.H, self.dk), dim=-1)
        v = self.wv(e).view(B, T, self.H, self.dv)
        beta = torch.sigmoid(self.wb(e)) * (bt["typ"] != EV_PAD).unsqueeze(-1).float()
        M = e.new_zeros(B, self.H, self.dv, self.dk)
        zs = []
        for t in range(T + 1):
            zs.append(self.concept(M))
            if t < T:
                kt, vt = k[:, t], v[:, t]
                vt = vt - torch.einsum("bhvk,bhk->bhv", M, kt)
                M = M + beta[:, t, :, None, None] * torch.einsum("bhv,bhk->bhvk", vt, kt)
        z = torch.stack(zs, 1)                                                     # (B, T+1, K, d)
        Q = bt["qs"].shape[2]
        x = self.q_mlp(torch.cat([self.stone(bt["qs"]), self.potion(bt["qp"])], -1))  # (B, T+1, Q, d)
        x = x.reshape(B * (T + 1), Q, self.d)
        zm = z.reshape(B * (T + 1), self.K, self.d)
        for blk in self.a_blk:
            x = blk(x, zm)
        x = x.reshape(B, T + 1, Q, self.d)
        logits = torch.einsum("btqd,sd->btqs", self.out(x), self.stone.weight)
        return {"logits": logits, "z": z}

    # ---- translator ----
    def tok_embed(self, ids):
        """Unified vocabulary: stones [0, S), potions [S, S+P), specials after."""
        S, P = STONE_POOL, POTION_POOL
        es = self.stone(ids.clamp(0, S - 1))
        ep = self.potion((ids - S).clamp(0, P - 1))
        ex = self.special((ids - S - P).clamp(0, XD.N_SPECIAL - 1))
        return torch.where((ids < S).unsqueeze(-1), es, torch.where((ids < S + P).unsqueeze(-1), ep, ex))

    def decode_logits(self, zm, inp):
        """zm: (N, K, d) concepts; inp: (N, L) input token ids -> (N, L, V) next-token logits."""
        N, L = inp.shape
        x = self.tok_embed(inp) + self.pos(torch.arange(L, device=inp.device))
        causal = torch.triu(torch.ones(L, L, dtype=torch.bool, device=inp.device), 1)
        for blk in self.t_blk:
            x = blk(x, zm, causal)
        W = torch.cat([self.stone.weight, self.potion.weight, self.special.weight], 0)
        return self.t_out(x) @ W.t()

    def aux_loss(self, bt, out):
        if not self.translator or "tr_in" not in bt:
            return None
        zm = out["z"][bt["tr_ep"], bt["tr_t"]]                                      # (N, K, d)
        lg = self.decode_logits(zm, bt["tr_in"])
        m = bt["tr_mask"]
        return F.cross_entropy(lg[m], bt["tr_tgt"][m])

    @torch.no_grad()
    def generate(self, zm, qs_tok, qp_tok, max_len=None):
        """Greedy decoding. zm (N, K, d); qs_tok/qp_tok (N,) token ids (stone / potion pools).
        Returns (N, L) generated ids (after BOS)."""
        max_len = max_len or XD.MAX_LEN - 3
        N = zm.shape[0]
        seq = torch.stack([qs_tok, qp_tok + STONE_POOL, torch.full_like(qs_tok, XD.tok("BOS"))], 1)
        outs = []
        done = torch.zeros(N, dtype=torch.bool, device=zm.device)
        for _ in range(max_len):
            nxt = self.decode_logits(zm, seq)[:, -1].argmax(-1)
            nxt = torch.where(done, torch.full_like(nxt, XD.tok("EOS")), nxt)
            outs.append(nxt)
            seq = torch.cat([seq, nxt[:, None]], 1)
            done |= nxt == XD.tok("EOS")
            if bool(done.all()):
                break
        return torch.stack(outs, 1)


def parse_arch(arch):
    """'cn' (concept + translator) or 'cn-notr' (concept only); optional '-k<slots>' '-r<rounds>'
    '-b<numbers per slot>' (step 2d bottleneck)."""
    parts = arch.split("-")
    kw = {"translator": True}
    for p in parts[1:]:
        if p == "notr":
            kw["translator"] = False
        elif p[0] == "k":
            kw["slots"] = int(p[1:])
        elif p[0] == "r":
            kw["rounds"] = int(p[1:])
        elif p[0] == "b":
            kw["bottleneck"] = int(p[1:])
        else:
            raise ValueError(arch)
    return kw
