"""Round 2C (STEP_POOL_DESIGN.md, draft 3): the ink pool. One step at a time, every step readable, branches kept.

Same base as round 2A (model_pool.PoolRounds = fw-delta-h3 + embed_fact), plus 12 new parameters per head set:
a gate scale, bias and read scale per head (gs, gb, gc). After the events up to a cut (W frozen there), 48 fact queries (stone, potion):

  exam      8 facts not shown; answered by one read of W + ink after the last round
  shown     facts shown before the cut; written at round 0 as their true token, beta 1 (the givens)
  scratch   the other facts; written during rounds 1..T

The read of a fact g (each of the 3 hops): r = W q + sum_f g_f v_f over the WRITTEN entries f != g, with
  sigmoid read (main)   g_f = gc_h * beta_f * sigmoid(gs_h * cos(q, k_f) + gb_h)   no competition, no
                        normalisation by the entries (gc_h a learned constant scale, init 1/8; review)
  softmax read          g_f = softmax over {null (logit 0), log beta_f + gs_h * cos(q, k_f)}, null dropped
k_f, v_f from embed_fact(stone, potion, outcome embedding), as 2A.

Rounds t = 1..T. Every scratch fact reads W + ink. Then
  mode "ink"     unwritten scratch facts whose max probability >= theta_t are written and never change;
                 theta_t falls linearly from theta0 (t = 1) to theta1 (t = T - 1); at t = T all remaining
                 are written.
                 hard: outcome = argmax stone's embedding, beta = max probability DETACHED (a token); the
                 embedding is straight-through (backward = gradient of the soft embedding), so a write gets
                 credit (review must-fix 2)
                 soft: outcome = probability-weighted stone embedding, beta = max probability (with gradient)
  mode "pencil"  every scratch entry is rewritten (soft) from this round's readout, as 2A; readable from the
                 next round on
  mode "pencil-th"  entries become visible by the same threshold rule as ink, but stay rewritable (soft) every
                 round afterwards: ink-soft minus the freezing (review must-fix 1)
Branch record per write: the top 3 stones and their probabilities, and the round. Not read by the model.
Selection is a fixed rule (no gradient through it).

Test overrides: ov_tok (B, Q) >= 0 replaces fact f's outcome token whenever it is written (in pencil: every
round), keeping its own beta; ov_round (B, Q) freezes the write round per fact (ink mode).
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

from model_pool import PoolRounds

RULES = ["STAYS", "UNDO", "PSTAY", "SQUARE", "CNT_S", "CNT_P", "SIDE", "PAIR"]     # derive.closure's derive rules


class InkPool(PoolRounds):
    def __init__(self, read="sigmoid", T=10, theta0=0.9, theta1=0.2, gs0=10.0, gb0=-3.0, sel="soft", extra=(), **kw):
        super().__init__(rounds=1, **kw)
        # round 2E (TEACHER_POOL_DESIGN.md): heads used only by the teacher's losses, never by the answer path
        if "rule" in extra:
            self.rule_head = nn.Linear(self.d, len(RULES))
        if "check" in extra:
            self.check_head = nn.Linear(self.d, 1)
        assert sel in ("soft", "hard-head", "hard-shared", "top3-head") and (sel == "soft" or read == "softmax")
        self.read_kind, self.T, self.theta0, self.theta1, self.sel = read, T, theta0, theta1, sel
        self.ablate_head = None                      # test hook: zero this head's entry read at the exam read only
        self.rotate = False                          # test hook (hard-head), exam read only: head a reads head a+1's entry
        self.gs = nn.Parameter(torch.full((self.H,), gs0))
        self.gb = nn.Parameter(torch.full((self.H,), gb0))
        self.gc = nn.Parameter(torch.full((self.H,), 0.125))

    def theta(self, t):
        return self.theta1 + (self.theta0 - self.theta1) * (self.T - 1 - t) / (self.T - 2)

    def kv(self, fs, fp, o_emb):
        B, Q = fs.shape
        e = self.embed_fact(fs, fp, o_emb)
        return F.normalize(self.wk(e).view(B, Q, self.H, self.dk), dim=-1), self.wv(e).view(B, Q, self.H, self.dv)

    def read_ink(self, M, x, Kf=None, Vf=None, bf=None, avail=None, want=False, ablate=None, rotate=False, bias=None,
                 qstart=(), qswap=()):
        """x (B, Q, d); avail (B, g, f) bool: entries reader g may read. Returns x and, if want, the gate weights
        per hop (B, H, g, f). ablate: a head index whose entry read is zeroed at every hop (W kept; test hook).
        self.sel (softmax read only, SLICE_POOL_DESIGN.md): "soft" (2C), "hard-head" (each head one entry or null),
        "hard-shared" (one entry or null for all heads, from the summed head logits; surrogate = softmax of the sum),
        "top3-head" (each head: softmax over null + its 3 best entries; exact gradient); hard = straight-through.
        rotate (test hook, hard-head): at every hop, head a takes its slice of the entry head a+1 chose.
        qstart (test hook, entry 22e): hops listed here form their query from the read's input x (as hop 0 does),
        not from the x the earlier hops built; what they read is still added to x as usual.
        qswap (test hook, entry 22e review): hops listed here form their query from x with hop 0's contribution replaced
        by hop 0's contribution of another row (rolled by half the batch, so another episode); reads still go to x."""
        B, Q, _ = x.shape
        ws = []
        x_in = x
        for h in range(self.hops):
            xq = x_in if h in qstart else (x + shift if h in qswap else x)
            q = F.normalize(self.wq[h](self.ln[h](xq)).view(B, Q, self.H, self.dk), dim=-1)
            r = torch.einsum("bhvk,bqhk->bqhv", M, q)
            if Kf is not None:
                cos = torch.einsum("bfhk,bghk->bhgf", Kf, q)
                av = avail[:, None]
                if self.read_kind == "sigmoid":
                    w = self.gc[None, :, None, None] * bf[:, None, None, :] * torch.sigmoid(
                        self.gs[None, :, None, None] * cos + self.gb[None, :, None, None]) * av
                else:
                    lo = self.gs[None, :, None, None] * cos + torch.log(bf.clamp(min=1e-6))[:, None, None, :]
                    if bias is not None:                                            # 2E hint (training only)
                        lo = lo + bias[:, None]
                    lo = lo.masked_fill(~av, float("-inf"))
                    lo = torch.cat([torch.zeros_like(lo[..., :1]), lo], -1)          # index 0 = null
                    if self.sel == "soft":
                        w = torch.softmax(lo, -1)[..., 1:]
                    elif self.sel == "top3-head":                                   # null + the 3 best entries, renormalised
                        kth = lo[..., 1:].topk(min(3, lo.shape[-1] - 1), -1).values[..., -1:]
                        keep = torch.cat([torch.ones_like(lo[..., :1], dtype=torch.bool), lo[..., 1:] >= kth], -1)
                        w = torch.softmax(lo.masked_fill(~keep, float("-inf")), -1)[..., 1:]
                    else:
                        if self.sel == "hard-head":
                            ws_ = torch.softmax(lo, -1)
                            idx = lo.argmax(-1)                                     # (B, H, g)
                            if rotate:                                              # test: head a reads head a+1's choice
                                idx = idx.roll(-1, dims=1)
                        else:                                                       # -inf stays -inf in the sum
                            ls = lo.sum(1, keepdim=True)
                            ws_ = torch.softmax(ls, -1).expand(-1, self.H, -1, -1)  # shared surrogate (review 5)
                            idx = ls.argmax(-1).expand(-1, self.H, -1)
                        oh = F.one_hot(idx, lo.shape[-1]).to(ws_.dtype)
                        w = (oh + ws_ - ws_.detach())[..., 1:]
                re = torch.einsum("bhgf,bfhv->bghv", w, Vf)
                if ablate is not None:
                    re = re.clone()
                    re[:, :, ablate] = 0
                r = r + re
                if want:
                    ws.append(w)
            x = x + self.wo[h](r.reshape(B, Q, self.H * self.dv))
            x = x + self.ff[h](x)
            for j in range(self.ff_blocks - 1):
                x = x + self.ff_extra[h * (self.ff_blocks - 1) + j](x)
            if h == 0 and qswap:
                d0 = x - x_in
                shift = d0.roll(max(1, B // 2), dims=0) - d0
        return x, ws

    def logits(self, x):
        return torch.einsum("bqd,sd->bqs", self.out(x), self.stone.weight)

    def think(self, M, fs, fp, exam, shown, shown_tok, mode="ink", ink="hard", ov_tok=None, ov_round=None,
              no_ink=False, want=False, teach=None, ov_beta=None):
        """M: W at the cut; fs, fp (B, Q) tokens; exam, shown (B, Q) bool (disjoint); shown_tok (B, Q) outcome token
        of shown facts. Returns dict: exam (B, Q, S) logits of the final read (valid at exam facts), step (B, Q, S)
        logits at write time (ink) or last round (pencil) (valid at scratch facts), tok (B, Q) written token
        (-1 = never), wround (B, Q) (-1 = never, 0 = shown), top_tok / top_p (B, Q, 3), beta (B, Q), weights."""
        B, Q = fs.shape
        S = self.stone.weight
        dev = fs.device
        # 2E teacher: teach = {"P": (B, Q, Q) bool direct premises of each reader, "b": hint bonus (float)}; training only
        # measure=True (63_teach_tests.py): premise shares on the probe, no hint, no loss; allowed in eval mode
        assert teach is None or ((self.training or (teach.get("measure") and not teach.get("b")))
                                 and not no_ink and self.read_kind == "softmax"), "teacher input at test"
        if teach is not None:
            P = teach["P"]
            hint_b = float(teach.get("b", 0.0))
            ps_step = torch.zeros(B, Q, device=dev)
            pav_step = torch.zeros(B, Q, dtype=torch.bool, device=dev)
            x_step = torch.zeros(B, Q, self.d, device=dev)
        q0 = self.q_mlp(torch.cat([self.stone(fs), self.potion(fp)], -1))
        scratch = ~exam & ~shown
        written = shown.clone()
        o_emb = torch.where(shown[..., None], S[shown_tok.clamp(min=0)], torch.zeros(B, Q, S.shape[1], device=dev))
        beta = shown.float()
        tok = torch.where(shown, shown_tok, torch.full_like(shown_tok, -1))
        wround = torch.where(shown, torch.zeros_like(shown_tok), torch.full_like(shown_tok, -1))
        step = torch.zeros(B, Q, S.shape[0], device=dev)
        top_tok = torch.full((B, Q, 3), -1, dtype=torch.long, device=dev)
        top_p = torch.zeros(B, Q, 3, device=dev)
        not_self = ~torch.eye(Q, dtype=torch.bool, device=dev)[None]
        has_ov = ov_tok is not None
        ctx = self._begin(B, dev, want)
        if not no_ink:
            self._after_shown(ctx, M, q0, fs, fp, o_emb, shown)       # round 3A hook (canvas); no-op here
            for t in range(1, self.T + 1):
                if teach is None:
                    x, _ = self._read(ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, t)
                else:
                    x, ws_t = self._read(ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, t, want=True,
                                         bias=(hint_b * P.float()) if hint_b > 0 else None)
                    ps_t, pav_t = self._premise_share(ws_t, P, written, not_self)
                lg = self.logits(x)
                p = lg.softmax(-1)
                conf = p.max(-1).values
                tp = p.topk(3, -1)
                new_tok = p.argmax(-1)
                if has_ov:
                    new_tok = torch.where(ov_tok >= 0, ov_tok, new_tok)
                if mode in ("ink", "pencil-th"):
                    cand = scratch & ~written
                    if ov_round is not None:
                        commit = cand & (ov_round == t)
                    elif t == self.T:
                        commit = cand
                    else:
                        commit = cand & (conf >= self.theta(t))
                    if mode == "pencil-th":                  # visible ones rewritten, new ones appear
                        visible = written | commit
                        commit_w = visible & scratch
                    if ink == "hard":
                        soft = p @ S
                        e_new, b_new = S[new_tok] + soft - soft.detach(), conf.detach()
                    else:
                        e_new = p @ S
                        if has_ov:
                            e_new = torch.where((ov_tok >= 0)[..., None], S[new_tok], e_new)
                        b_new = conf
                    if mode == "pencil-th":
                        new_now = commit
                        commit = commit_w
                    written = written | commit
                else:                                        # pencil: rewrite every scratch entry
                    commit = scratch
                    e_new = p @ S
                    if has_ov:
                        e_new = torch.where((ov_tok >= 0)[..., None], S[new_tok], e_new)
                    b_new = conf
                    written = shown | scratch
                o_emb = torch.where(commit[..., None], e_new, o_emb)
                self._after_commit(ctx, commit, x, fs, fp, o_emb, t)   # round 3A hook (canvas); no-op here
                if ov_beta is not None:                      # test only (63 T15): freeze a fact's beta, -1 = off
                    b_new = torch.where(ov_beta >= 0, ov_beta, b_new)
                beta = torch.where(commit, b_new, beta)
                tok = torch.where(commit, new_tok, tok)
                if mode == "pencil-th":                      # wround = when it first became visible
                    wround = torch.where(new_now, torch.full_like(wround, t), wround)
                else:
                    wround = torch.where(commit, torch.full_like(wround, t), wround)
                step = torch.where(commit[..., None], lg, step)
                if teach is not None:
                    ps_step = torch.where(commit, ps_t, ps_step)
                    pav_step = torch.where(commit, pav_t, pav_step)
                    x_step = torch.where(commit[..., None], x, x_step)
                top_tok = torch.where(commit[..., None], tp.indices, top_tok)
                top_p = torch.where(commit[..., None], tp.values, top_p)
        if no_ink:
            x, ws = self.read_ink(M, q0)
        elif teach is None:
            x, ws = self._read(ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, self.T + 1, want=want)
        else:
            x, ws = self._read(ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, self.T + 1, want=True,
                               bias=(hint_b * P.float()) if hint_b > 0 else None)
        out = {"exam": self.logits(x), "step": step, "tok": tok, "wround": wround, "top_tok": top_tok,
               "top_p": top_p, "beta": beta, "weights": ws if (want or teach is None) else []}
        if teach is not None:
            ps_x, pav_x = self._premise_share(ws, P, written, not_self)
            out.update(ps_step=ps_step, pav_step=pav_step, x_step=x_step, ps_exam=ps_x, pav_exam=pav_x, x_exam=x)
        elif not no_ink:
            out["x_exam"] = x
        out.update(ctx.get("out", {}))
        return out

    @staticmethod
    def _premise_share(ws, P, written, not_self):
        """2E: read weights per hop (B, H, g, f) -> share of the entry read (null left out, mean over hops and heads,
        renormalised over the entries) that falls on the reader's written direct premises; and whether any is written."""
        a = torch.stack(ws, 1).mean((1, 2))                                   # (B, g, f)
        pw = P & written[:, None, :] & not_self
        share = (a * pw.float()).sum(-1) / a.sum(-1).clamp(min=1e-9)
        return share, pw.any(-1)

    # hooks for round 2D (model_cmp.CompressPool); here exactly the 2C read over every written entry
    def _begin(self, B, dev, want):
        return {}

    def _after_shown(self, ctx, M, q0, fs, fp, o_emb, shown):     # round 3A (model_canvas.CanvasPool)
        pass

    def _after_commit(self, ctx, commit, x, fs, fp, o_emb, t):    # round 3A (model_canvas.CanvasPool)
        pass

    def _read(self, ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, tau, want=False, bias=None):
        Kf, Vf = self.kv(fs, fp, o_emb)
        return self.read_ink(M, q0, Kf, Vf, beta, written[:, None, :] & not_self, want=want,
                             ablate=self.ablate_head if tau == self.T + 1 else None,
                             rotate=self.rotate and tau == self.T + 1, bias=bias,
                             qstart=getattr(self, "qstart", ()) if tau == self.T + 1 else (),
                             qswap=getattr(self, "qswap", ()) if tau == self.T + 1 else ())


ARMS = {
    "pencil-O": dict(mode="pencil", ink="soft", read="sigmoid", step=False),
    "ink-O": dict(mode="ink", ink="hard", read="sigmoid", step=False),
    "pencil-S": dict(mode="pencil", ink="soft", read="sigmoid", step=True),
    "ink-S": dict(mode="ink", ink="hard", read="sigmoid", step=True),
    "pencil-th-S": dict(mode="pencil-th", ink="soft", read="sigmoid", step=True),
    "ink-soft-S": dict(mode="ink", ink="soft", read="sigmoid", step=True),
    "ink-S-softmax": dict(mode="ink", ink="hard", read="softmax", step=True),
    # exploratory, added after the night's results (not pre-registered): the sigmoid gates stayed at their init
    # (gs ~10) while the softmax arm moved gs to 3-7; same arm as ink-S with a wider initial gate (same cos cut 0.3)
    "ink-S-sig5": dict(mode="ink", ink="hard", read="sigmoid", step=True, gs0=5.0, gb0=-1.5),
}


# round 2D (COMPRESS_POOL_DESIGN.md): ink-S-softmax settings + compression; built by model_cmp.CompressPool
for _name, _c in {"cmp-win": dict(window="recent", blocks=None, open=False, rule=False),
                  "cmp": dict(window="recent", blocks="own", open=False, rule=False),
                  "cmp-open": dict(window="recent", blocks="own", open=True, rule=False),
                  "cmp-open-mixed": dict(window="recent", blocks="mixed", open=True, rule=False),
                  "cmp-open-rule": dict(window="recent", blocks="own", open=True, rule=True)}.items():
    ARMS[_name] = dict(mode="ink", ink="hard", read="softmax", step=True, cmp=_c)

# round 2D-s (SLICE_POOL_DESIGN.md): ink-S-softmax with no mixing inside a head
ARMS["hard-head"] = dict(mode="ink", ink="hard", read="softmax", step=True, sel="hard-head")
ARMS["hard-shared"] = dict(mode="ink", ink="hard", read="softmax", step=True, sel="hard-shared")
ARMS["top3-head"] = dict(mode="ink", ink="hard", read="softmax", step=True, sel="top3-head")   # review must-fix 1


# round 2E (TEACHER_POOL_DESIGN.md): softmax read, hard ink; the teacher's per-step feedback differs
ARMS["ink-O-softmax"] = dict(mode="ink", ink="hard", read="softmax", step=False)
ARMS["teach-RW"] = dict(mode="ink", ink="hard", read="softmax", step=False, teach="RW", extra=("check",))
ARMS["teach-R"] = dict(mode="ink", ink="hard", read="softmax", step=True, teach="R", extra=("rule",))
ARMS["teach-H"] = dict(mode="ink", ink="hard", read="softmax", step=True, teach="H")
ARMS["teach-S"] = dict(ARMS["ink-S-softmax"])                          # ink-S-softmax retrained under the 2E code (review S8)
ARMS["teach-Rc"] = dict(ARMS["teach-R"], teach="Rc")                    # control: class-matched non-premise targets (review M4)
for _a in ("teach-RW", "teach-S", "teach-R", "teach-Rc", "teach-H", "ink-O-softmax"):   # the teacher leaves: answer losses only
    ARMS[_a + "-left"] = dict(ARMS[_a], step=False, teach=None, left_of=_a)
for _a in ("teach-S", "teach-R"):                                       # same continuation, teacher kept (review S5)
    ARMS[_a + "-cont"] = dict(ARMS[_a], left_of=_a)


# round 3A (CANVAS_DRAFT_DESIGN.md draft 4): ink-S-softmax + a free draft canvas; built by model_canvas.CanvasPool
for _name, _c in {"c-base": dict(on=False, exam_hide=False, scramble=False),
                  "canvas": dict(on=True, exam_hide=False, scramble=False),
                  "W-exam": dict(on=False, exam_hide=True, scramble=False),
                  "canvas-exam": dict(on=True, exam_hide=True, scramble=False),
                  "scrambled-exam": dict(on=True, exam_hide=True, scramble=True)}.items():
    ARMS[_name] = dict(ARMS["ink-S-softmax"], canvas=_c)


def build_ink(arm):
    k = ARMS[arm]
    if "canvas" in k:
        from model_canvas import CanvasPool
        return CanvasPool(canvas=k["canvas"], read=k["read"], gs0=k.get("gs0", 10.0), gb0=k.get("gb0", -3.0),
                          sel=k.get("sel", "soft"), extra=k.get("extra", ()), d=128, heads=4, rule="delta", hops=3)
    if "cmp" in k:
        from model_cmp import CompressPool
        return CompressPool(cmp=k["cmp"], read=k["read"], d=128, heads=4, rule="delta", hops=3)
    return InkPool(read=k["read"], gs0=k.get("gs0", 10.0), gb0=k.get("gb0", -3.0), sel=k.get("sel", "soft"),
                   extra=k.get("extra", ()), d=128, heads=4, rule="delta", hops=3)
