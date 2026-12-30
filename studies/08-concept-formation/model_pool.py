"""Round 2A (POOL_PROCESS_DESIGN.md, draft 3): the pool thinks in rounds and writes its own conclusions back.

Same network as fw-delta-h3 (model_fw.FastMem), with NO new parameters. After the events up to a cut, the 48
fact queries (stone, potion) are read in R model rounds:

  round 1   plain read of W (the fast-weight memory of the real events), as fw-delta-h3 answers now
  round r   read of W + D_r, where D_r is a scratch matrix per head rebuilt from round r-1's readouts:
              D_r = sum_f beta_f v_f k_f^T / (sum_f beta_f + 1)
            v_f, k_f = the value and key of fact f written as if it were an experiment (same event embedding,
            role matrices, ev_mlp, wk, wv as real experiments), with the outcome = the readout's
            probability-weighted stone embedding; beta_f = the readout's max probability.
            A fact never reads its own entry: fact g reads (W + D_r without f = g), whose normaliser is
            (sum_{f != g} beta_f + 1).
Every round restarts from the same fact query q0, so W and D are the only channel between rounds. Gradients
flow through the rounds (nothing detached). Writes use the model's own readouts, never targets.

Overrides (tests only): ov_tok[b, r, f] >= 0 replaces fact f's entry in D_r (r = 0-indexed model round, so
r >= 1) by the stone token ov_tok with strength ov_beta[b, r, f]: "the pool's conclusion for this step is
corrected". Fact f itself still never reads its own entry.

Amplitude ("I don't know" without a class, his normalisation point): the size of what the pool returns before
LayerNorm, ||(W + D) q|| over heads, per hop and round.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

from data import EV_EXP, EV_PAD
from model_fw import FastMem


class PoolRounds(FastMem):
    def __init__(self, rounds=4, **kw):
        super().__init__(**kw)
        self.R = rounds

    # ------------------------------------------------------------------ events
    def write_events(self, bt, cut=None, per_event=True):
        """Returns (per-event logits (B, T+1, Q, S) or None, W at the cut (B, H, dv, dk) or None)."""
        B, T = bt["typ"].shape
        e = self.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        k = F.normalize(self.wk(e).view(B, T, self.H, self.dk), dim=-1)
        v = self.wv(e).view(B, T, self.H, self.dv)
        beta = torch.sigmoid(self.wb(e)) * (bt["typ"] != EV_PAD).unsqueeze(-1).float()
        q0 = self.q_mlp(torch.cat([self.stone(bt["qs"]), self.potion(bt["qp"])], -1)) if per_event else None
        M = e.new_zeros(B, self.H, self.dv, self.dk)
        Mcut = e.new_zeros(B, self.H, self.dv, self.dk) if cut is not None else None
        xs = []
        for t in range(T + 1):
            if per_event:
                x, _ = self.read(M, q0[:, t])
                xs.append(x)
            if cut is not None:
                Mcut = torch.where((cut == t)[:, None, None, None], M, Mcut)
            if t < T:
                kt, vt = k[:, t], v[:, t]
                if self.rule == "delta":
                    vt = vt - torch.einsum("bhvk,bhk->bhv", M, kt)
                M = M + beta[:, t, :, None, None] * torch.einsum("bhv,bhk->bhvk", vt, kt)
        logits = None
        if per_event:
            logits = torch.einsum("btqd,sd->btqs", self.out(torch.stack(xs, 1)), self.stone.weight)
        return logits, Mcut

    # ------------------------------------------------------------------ rounds
    def embed_fact(self, fs, fp, o_emb):
        rs = lambda i, x: torch.einsum("bqd,de->bqe", x, self.role[i])
        e = rs(0, self.stone(fs)) + rs(1, self.potion(fp)) + rs(2, o_emb)
        return e + self.ev_mlp(e)

    def read_pool(self, M, x, Kf=None, Vf=None, bf=None):
        """x: (B, Q, d); Kf (B, Q, H, dk), Vf (B, Q, H, dv), bf (B, Q): the scratch entries, one per fact, in
        the same order as the queries. Returns new x and amplitudes (B, Q, hops)."""
        B, Q, _ = x.shape
        amps = []
        if Kf is not None:
            not_self = ~torch.eye(Q, dtype=torch.bool, device=x.device)
            denom = bf.sum(1, keepdim=True) - bf + 1.0                          # (B, Q) per reading fact g
            wf = bf[:, None, None, :] * not_self[None, None]                     # (B, 1, g, f)
        for h in range(self.hops):
            q = F.normalize(self.wq[h](self.ln[h](x)).view(B, Q, self.H, self.dk), dim=-1)
            r = torch.einsum("bhvk,bqhk->bqhv", M, q)
            if Kf is not None:
                sim = torch.einsum("bfhk,bghk->bhgf", Kf, q) * wf                # (B, H, g, f)
                r = r + torch.einsum("bhgf,bfhv->bghv", sim, Vf) / denom[:, :, None, None]
            amps.append(r.flatten(2).norm(dim=-1))
            x = x + self.wo[h](r.reshape(B, Q, self.H * self.dv))
            x = x + self.ff[h](x)
            for j in range(self.ff_blocks - 1):
                x = x + self.ff_extra[h * (self.ff_blocks - 1) + j](x)
        return x, torch.stack(amps, -1)

    def rounds(self, M, fs, fp, R=None, ov_tok=None, ov_beta=None):
        """M: W at the cut; fs, fp: (B, Q) stone / potion tokens of the facts. Returns dict with
        'logits' list of R tensors (B, Q, S), 'amp' (B, R, Q, hops), 'beta' list of R-1 tensors (B, Q)."""
        R = R or self.R
        B, Q = fs.shape
        q0 = self.q_mlp(torch.cat([self.stone(fs), self.potion(fp)], -1))
        Kf = Vf = bf = None
        outs, amps, betas = [], [], []
        for r in range(R):
            x, amp = self.read_pool(M, q0, Kf, Vf, bf)
            lg = torch.einsum("bqd,sd->bqs", self.out(x), self.stone.weight)
            outs.append(lg)
            amps.append(amp)
            if r < R - 1:
                p = lg.softmax(-1)
                o_emb = p @ self.stone.weight
                b = p.max(-1).values
                if ov_tok is not None:
                    m = ov_tok[:, r + 1] >= 0
                    o_emb = torch.where(m[..., None], self.stone.weight[ov_tok[:, r + 1].clamp(min=0)], o_emb)
                    b = torch.where(m, ov_beta[:, r + 1].to(b.dtype), b)
                e = self.embed_fact(fs, fp, o_emb)
                Kf = F.normalize(self.wk(e).view(B, Q, self.H, self.dk), dim=-1)
                Vf = self.wv(e).view(B, Q, self.H, self.dv)
                bf = b
                betas.append(b)
        return {"logits": outs, "amp": torch.stack(amps, 1), "beta": betas}

    def forward(self, bt, keep_states=False):
        """Per-event answers exactly as fw-delta-h3 ('logits'); if bt has 'cut', 'fs', 'fp', also the rounds at
        the cut ('rounds')."""
        cut = bt.get("cut")
        logits, Mcut = self.write_events(bt, cut=cut, per_event="qs" in bt)
        out = {"logits": logits}
        if cut is not None:
            out["rounds"] = self.rounds(Mcut, bt["fs"], bt["fp"])
        return out


class FinalAtEnd(nn.Module):
    """For scripts that read model(bt)['logits'][i, len(events)] over the 48 probe questions (51 / 53): the
    pool's final round after the last event, copied to every position."""

    def __init__(self, pool, R=None):
        super().__init__()
        self.pool, self.R_ = pool, R

    def forward(self, bt):
        L = (bt["typ"] != EV_PAD).sum(1)
        _, M = self.pool.write_events(bt, cut=L, per_event=False)
        fs, fp = bt["qs"][:, 0], bt["qp"][:, 0]
        lg = self.pool.rounds(M, fs, fp, R=self.R_)["logits"][-1]
        T1 = bt["qs"].shape[1]
        return {"logits": lg[:, None].expand(-1, T1, -1, -1)}


def build_pool(rounds=4):
    return PoolRounds(rounds=rounds, d=128, heads=4, rule="delta", hops=3)
