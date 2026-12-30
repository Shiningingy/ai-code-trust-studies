"""Round 2D (COMPRESS_POOL_DESIGN.md, draft 2 = draft 1 + blind review): compress while going forward, open the
original when relevant.

CompressPool = model_ink.InkPool (ink-S-softmax settings) with a different read. A step is a round: shown facts
are step 0, the entries written in round t are step t (wround). At a read at time tau (round t: tau = t; exam:
tau = T + 1), per episode:

  window   the raw entries of the most recent whole steps, newest first, while fewer than C = 8 entries are newer
           (review must-fix 1: a fixed-size context window, not round 10's leftovers); read as in 2C: one softmax
           over {null, raw entries}
  blocks   every other non-empty step s is one block: B_s = sum_f a_f e_f + step_emb[s], a = softmax over the
           step's entries of (u . e_f + log beta_f), e_f = embed_fact(stone, potion, outcome); per head
           K_s = normalize(Wbk B_s), V_s = Wbv B_s
  "own"    blocks read in a separate softmax over {null, blocks}: r += gcb_h * sum_s w_s V_s (no competition with
           the raw entries); gcb init 0.1
  "mixed"  block values (times gcb_h) join the raw softmax as extra entries (logit gsb_h cos); the selection
           weights w_s still come from the block-only softmax
  open     per reader and hop: if the best block's weight (summed over heads) beats the null's, that block is
           opened: its raw entries join the window softmax with logit + log w_s (per head; Landmark
           factorisation). At most 1 block per reader per hop.
  rule     one persistent vector z per episode: z = GRU(B_s, z) for each step s once it is complete (step 0 at the
           first read); r += gcz_h * (Wz z)_h at every hop of every read; gcz init 0.1

Test hook: model.force_open = (B, Q) long tensor applied at the exam read only: -1 = the model's own choice,
-2 = open nothing, s >= 0 = open step s if it is a block for that episode (else nothing).
Everything else (writes, branch record, overrides) is InkPool.think.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

from model_ink import InkPool

NEG = float("-inf")


class CompressPool(InkPool):
    def __init__(self, cmp, C=8, **kw):
        super().__init__(**kw)
        self.c = dict(cmp)
        assert self.c["blocks"] in (None, "own", "mixed") and self.c["window"] in ("all", "recent")
        assert (not self.c["open"] or self.c["blocks"]) and (not self.c["rule"] or self.c["blocks"])
        self.C = C
        self.force_open = None
        self.force_full = False                   # test only: a forced open drops the log w_s factor
        d, H = self.d, self.H
        if self.c["blocks"] is not None:
            self.u = nn.Parameter(torch.zeros(d))
            self.step_emb = nn.Embedding(self.T + 1, d)
            nn.init.normal_(self.step_emb.weight, std=0.02)
            self.wbk = nn.Linear(d, H * self.dk, bias=False)
            self.wbv = nn.Linear(d, H * self.dv, bias=False)
            self.gsb = nn.Parameter(torch.full((H,), 10.0))
            self.gcb = nn.Parameter(torch.full((H,), 0.1))
        if self.c["rule"]:
            self.z0 = nn.Parameter(torch.zeros(d))
            self.gru = nn.GRUCell(d, d)
            self.wz = nn.Linear(d, H * self.dv, bias=False)
            self.gcz = nn.Parameter(torch.full((H,), 0.1))

    # ------------------------------------------------------------------ hooks
    def _begin(self, B, dev, want):
        ctx = {"want": want, "out": {}}
        if self.c["rule"]:
            ctx["z"] = self.z0[None].expand(B, -1)
            ctx["z_done"] = 0                     # steps 0 .. z_done-1 folded into z
        return ctx

    def _steps(self, written, wround):
        """mem (B, S, Q): entry f belongs to step s; n (B, S) entry counts; in_win (B, S) step is in the window."""
        S = self.T + 1
        sid = torch.arange(S, device=written.device)
        mem = written[:, None, :] & (wround[:, None, :] == sid[None, :, None])
        n = mem.sum(-1)
        newer = n.flip(-1).cumsum(-1).flip(-1) - n                                        # entries in steps > s
        if self.c["window"] == "all":
            in_win = n > 0
        else:
            in_win = (n > 0) & (newer < self.C)
        return mem, n, in_win

    def _pool(self, e, beta, mem):
        B, S, Q = mem.shape
        lo = (e @ self.u + torch.log(beta.clamp(min=1e-6)))[:, None, :].expand(B, S, Q).masked_fill(~mem, NEG)
        nonempty = mem.any(-1)
        a = torch.softmax(lo.masked_fill(~nonempty[..., None], 0.0), -1) * mem            # empty rows -> 0
        return a @ e + self.step_emb.weight[None] if hasattr(self, "step_emb") else a @ e

    def _read(self, ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, tau, want=False):
        B, Q = fs.shape
        H, dk, dv = self.H, self.dk, self.dv
        e = self.embed_fact(fs, fp, o_emb)
        Kf = F.normalize(self.wk(e).view(B, Q, H, dk), dim=-1)
        Vf = self.wv(e).view(B, Q, H, dv)
        mem, n, in_win = self._steps(written, wround)
        win = (mem & in_win[..., None]).any(1)                                            # (B, f)
        use_b = self.c["blocks"] is not None
        if use_b or self.c["rule"]:
            pooled = self._pool(e, beta, mem)
        if use_b:
            bmask = (n > 0) & ~in_win                                                     # (B, S)
            Kb = F.normalize(self.wbk(pooled).view(B, -1, H, dk), dim=-1)
            Vb = self.wbv(pooled).view(B, -1, H, dv)
        zv = None
        if self.c["rule"]:
            z = ctx["z"]
            for s in range(ctx["z_done"], min(tau, self.T + 1)):                         # steps < tau are complete
                upd = self.gru(pooled[:, s], z)
                z = torch.where((n[:, s] > 0)[:, None], upd, z)
            ctx["z"], ctx["z_done"] = z, max(ctx["z_done"], min(tau, self.T + 1))
            zv = self.wz(z).view(B, 1, H, dv) * self.gcz[None, None, :, None]
        exam_read = tau == self.T + 1
        log = want and use_b and exam_read
        opened_log, wnull_log = [], []
        x = q0
        ws = []
        avail_win = win[:, None, :] & not_self                                            # (B, g, f)
        for h in range(self.hops):
            q = F.normalize(self.wq[h](self.ln[h](x)).view(B, Q, H, dk), dim=-1)
            r = torch.einsum("bhvk,bqhk->bqhv", M, q)
            cos = torch.einsum("bfhk,bghk->bhgf", Kf, q)
            lo = self.gs[None, :, None, None] * cos + torch.log(beta.clamp(min=1e-6))[:, None, None, :]
            lo_raw = lo.masked_fill(~avail_win[:, None], NEG)
            extra_lo, extra_v = None, None
            if use_b:
                cb = torch.einsum("bshk,bghk->bhgs", Kb, q)                               # (B, H, g, S)
                lb = (self.gsb[None, :, None, None] * cb).masked_fill(~bmask[:, None, None, :], NEG)
                lwb = torch.log_softmax(torch.cat([torch.zeros_like(lb[..., :1]), lb], -1), -1)  # null first
                wnull, wb, lwb = lwb[..., 0].exp(), lwb[..., 1:].exp(), lwb[..., 1:]
                if self.c["blocks"] == "own":
                    r = r + self.gcb[None, None, :, None] * torch.einsum("bhgs,bshv->bghv", wb, Vb)
                else:                                                                      # mixed
                    extra_lo, extra_v = lb, Vb * self.gcb[None, None, :, None]
                if self.c["open"]:
                    tot = wb.sum(1)                                                       # (B, g, S)
                    best, sel = tot.max(-1)
                    ok = best > wnull.sum(1)                                              # block beats null
                    forced = None
                    if exam_read and self.force_open is not None:
                        fo = self.force_open
                        assert int(fo.max()) <= self.T
                        forced = fo >= 0
                        fsel = fo.clamp(min=0)
                        valid = torch.gather(bmask, 1, fsel)                              # (B, g)
                        sel = torch.where(forced, fsel, sel)
                        ok = torch.where(forced, valid, torch.where(fo == -2, torch.zeros_like(ok), ok))
                    opened = (mem[torch.arange(B, device=fs.device)[:, None], sel]       # (B, g, f)
                              & not_self & ok[..., None] & ~avail_win)
                    lsel = torch.gather(lwb, 3, sel[:, None, :, None].expand(B, H, Q, 1))  # (B, H, g, 1) log w_s
                    if forced is not None and self.force_full:
                        lsel = torch.where(forced[:, None, :, None], torch.zeros_like(lsel), lsel)
                    lo_raw = torch.where(opened[:, None], lo + lsel, lo_raw)               # disjoint masks
                    if log:
                        opened_log.append(torch.where(ok, sel, torch.full_like(sel, -1)))
                if log:
                    wnull_log.append(wnull.mean(1))
            parts = [torch.zeros_like(lo_raw[..., :1]), lo_raw] + ([extra_lo] if extra_lo is not None else [])
            w_all = torch.softmax(torch.cat(parts, -1), -1)
            nf = lo_raw.shape[-1]
            w = w_all[..., 1:1 + nf]
            r = r + torch.einsum("bhgf,bfhv->bghv", w, Vf)
            if extra_lo is not None:
                r = r + torch.einsum("bhgs,bshv->bghv", w_all[..., 1 + nf:], extra_v)
            if zv is not None:
                r = r + zv
            if want:
                ws.append(w)
            x = x + self.wo[h](r.reshape(B, Q, H * dv))
            x = x + self.ff[h](x)
            for j in range(self.ff_blocks - 1):
                x = x + self.ff_extra[h * (self.ff_blocks - 1) + j](x)
        if exam_read:
            ctx["out"]["window"] = win
            if log:
                ctx["out"]["opened"] = torch.stack(opened_log, -1) if opened_log else None    # (B, g, hops)
                ctx["out"]["block_null"] = torch.stack(wnull_log, -1)                         # (B, g, hops)
                ctx["out"]["block_mask"] = bmask
            if use_b:
                ctx["out"]["blocks"] = pooled
            if self.c["rule"]:
                ctx["out"]["z"] = ctx["z"]
        return x, ws
