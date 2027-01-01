"""Round 3A (CANVAS_DRAFT_DESIGN.md draft 4): the ink pool with a free draft canvas.

His idea (2026-12-31 night): give the model a visible space it can draw on and read back. His correction: no
limitations on the canvas; what to draw, where, and how to read it is the model's task. The one built-in choice
(his "good", ~22:50): positions are values the model can get back ("find" returns coordinates) and use ("look at"
takes them).

Canvas: per episode a blank grid (B, C=16, 32, 32). Nothing on it means anything until the model draws.

Drawing. A mark = position (x, y) in [0,1]^2, ink (C), size (1..6 cells, starts near 2), strength in [0,1], added as a
Gaussian blot. Its input is [embed_fact(stone, potion, outcome) ; the entry's read state], so a mark can be placed
relative to marks already there.
  - shown facts: one at a time, in a random order per episode (in eval a fixed order computed from the episode's own
    tokens; the design said event order, but events are shuffled by the generator anyway), each first reading W and
    the canvas as it stands;
  - inked scratch facts: after each round's commit, all entries committed in that round draw together, from that
    round's read state (which already includes this round's canvas read). Entries committed in the same round do not
    see each other's marks (a stated limit, draft 4 "Drawing").

Reading, once per read after the pool's hops (every scratch round and the exam), for every reader:
  glance   the whole canvas through a small CNN to a coarse 8 x 8 map, flattened to one vector shared by all readers
           (the only view of the shape as a whole)
  K = 2 steps, each:
    find     attention of the reader's pattern over the 1024 fine cells -> expected coordinates + what is there
    look at  a position from an MLP of [state, find coordinates, find content] -> bilinear sample of the fine map
  The results enter the reader's state through an output projection initialised at zero.

Arms (built by model_ink.build_ink): c-base (canvas off), canvas, W-exam (canvas off, pool entries hidden at the exam
read), canvas-exam, scrambled-exam (a fixed permutation of the 1024 cells between drawing and reading).

Test hooks: ov_mark = {"erase": (B, Q) bool, "pos": (B, Q, 2) float, NaN = keep} applied to every mark drawn;
keep_canvas = True returns the final canvas. Records per entry: mark_pos, mark_ink, mark_size, mark_str, mark_round
(-1 = no mark, 0 = shown), and the norm of the canvas read against the pool read ("canvas_norm", "pool_norm").
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

from model_ink import InkPool

G, CH, DC, COARSE, K = 32, 16, 32, 8, 2


class CanvasPool(InkPool):
    def __init__(self, canvas=None, **kw):
        super().__init__(**kw)
        c = dict(on=False, exam_hide=False, scramble=False) if canvas is None else canvas
        self.canvas_on, self.exam_hide, self.scramble = c["on"], c["exam_hide"], c["scramble"]
        self.ov_mark, self.keep_canvas = None, False
        if not self.canvas_on:
            return
        d = self.d
        e_dim = self.embed_fact_dim()
        self.draw = nn.Sequential(nn.Linear(e_dim + d, d), nn.GELU(), nn.Linear(d, 2 + CH + 2))
        with torch.no_grad():
            self.draw[-1].bias.zero_()
            self.draw[-1].bias[2 + CH] = -1.386                  # size: 1 + 5 * sigmoid(-1.386) = 2 cells
        self.conv = nn.Sequential(nn.Conv2d(CH, DC, 3, padding=1), nn.GELU(), nn.Conv2d(DC, DC, 3, padding=1))
        self.coarse = nn.Sequential(nn.Conv2d(DC, DC, 3, padding=1), nn.GELU())
        self.glance = nn.Linear(DC * COARSE * COARSE, d)
        self.find_q = nn.ModuleList([nn.Linear(d, DC) for _ in range(K)])
        self.find_s = nn.Parameter(torch.zeros(K))              # log scale of the find logits
        self.look = nn.ModuleList([nn.Sequential(nn.Linear(d + 2 + DC, d), nn.GELU(), nn.Linear(d, 2)) for _ in range(K)])
        self.step_in = nn.ModuleList([nn.Linear(2 + 2 * DC, d) for _ in range(K)])
        self.c_out = nn.Linear(d + K * (2 + 2 * DC), d)
        nn.init.zeros_(self.c_out.weight)
        nn.init.zeros_(self.c_out.bias)
        ax = (torch.arange(G) + 0.5) / G
        gy, gx = torch.meshgrid(ax, ax, indexing="ij")
        self.register_buffer("gxy", torch.stack([gx, gy], -1).view(1, G * G, 2), persistent=False)
        gen = torch.Generator().manual_seed(3_000_001)
        self.register_buffer("perm", torch.randperm(G * G, generator=gen), persistent=True)

    def embed_fact_dim(self):
        with torch.no_grad():
            z = torch.zeros(1, 1, dtype=torch.long)
            return self.embed_fact(z, z, torch.zeros(1, 1, self.stone.weight.shape[1])).shape[-1]

    # ---- canvas primitives ----
    def _view(self, cv):
        """What the readers see: the canvas, or its cells under a fixed permutation (scrambled arm)."""
        if not self.scramble:
            return cv
        B = cv.shape[0]
        return cv.flatten(2)[:, :, self.perm].view(B, CH, G, G)

    def _features(self, cv):
        f = self.conv(self._view(cv))                                              # (B, DC, G, G)
        co = self.coarse(F.avg_pool2d(f, G // COARSE))                             # (B, DC, 8, 8)
        return f, self.glance(co.flatten(1))                                       # fine map, gist (B, d)

    def _canvas_read(self, cv, x, feats=None):
        """x (B, Q, d) reader states -> (B, Q, d) contribution (zero at init)."""
        B, Q, _ = x.shape
        f, gist = self._features(cv) if feats is None else feats
        cells = f.flatten(2).transpose(1, 2)                                       # (B, 1024, DC)
        s = x + gist[:, None]
        outs = [gist[:, None].expand(-1, Q, -1)]
        for k in range(K):
            q = self.find_q[k](s)                                                  # (B, Q, DC)
            a = torch.softmax(torch.einsum("bqc,bnc->bqn", q, cells) * self.find_s[k].exp() / DC ** 0.5, -1)
            xy = a @ self.gxy.expand(B, -1, -1)                                    # (B, Q, 2)
            what = a @ cells                                                       # (B, Q, DC)
            pos = torch.sigmoid(self.look[k](torch.cat([s, xy, what], -1)))        # (B, Q, 2) in [0, 1]
            seen = F.grid_sample(f, (pos * 2 - 1)[:, :, None, :], align_corners=False,
                                 padding_mode="border")[..., 0].transpose(1, 2)        # code review: no zero fade at edges
            r = torch.cat([xy, what, seen], -1)                                    # (B, Q, 2 + 2 DC)
            outs.append(r)
            s = s + self.step_in[k](r)
        return self.c_out(torch.cat(outs, -1))

    def _marks(self, fs, fp, o_emb, x):
        h = self.draw(torch.cat([self.embed_fact(fs, fp, o_emb), x], -1))
        pos = torch.sigmoid(h[..., :2])
        ink = h[..., 2:2 + CH]
        size = 1.0 + 5.0 * torch.sigmoid(h[..., 2 + CH])                           # cells, floor 1, cap 6
        strength = torch.sigmoid(h[..., 3 + CH])
        return pos, ink, size, strength

    def _splat(self, cv, pos, ink, size, strength, mask):
        """Add the masked marks (B, n) to the canvas (B, CH, G, G)."""
        B = cv.shape[0]
        d2 = ((self.gxy[:, None] - pos[:, :, None]) ** 2).sum(-1)                  # (B, n, 1024)
        sig = size / G
        blot = torch.exp(-d2 / (2 * sig[..., None] ** 2))
        w = (strength * mask.float())[..., None] * blot                            # (B, n, 1024)
        return cv + torch.einsum("bnp,bnc->bcp", w, ink).view(B, CH, G, G)

    def _apply_ov(self, idx, pos, strength):
        """Test hook: erase / move marks of the given entries. idx (B, n) entry indices."""
        if self.ov_mark is None:
            return pos, strength
        if "erase" in self.ov_mark:
            strength = torch.where(self.ov_mark["erase"].gather(1, idx), torch.zeros_like(strength), strength)
        if "pos" in self.ov_mark:
            op = self.ov_mark["pos"].gather(1, idx[..., None].expand(-1, -1, 2))
            pos = torch.where(torch.isnan(op), pos, op)
        return pos, strength

    def _record(self, ctx, idx, mask, pos, ink, size, strength, t):
        o = ctx["out"]
        keep = torch.zeros_like(o["mark_round"], dtype=torch.bool).scatter(1, idx, mask)   # (B, Q)
        for name, v in (("mark_pos", pos), ("mark_ink", ink), ("mark_size", size[..., None]),
                        ("mark_str", strength[..., None])):
            cur = o[name]
            upd = cur.scatter(1, idx[..., None].expand(-1, -1, cur.shape[-1]), v.detach().to(cur.dtype))
            o[name] = torch.where(keep[..., None], upd, cur)
        o["mark_round"] = torch.where(keep, torch.full_like(o["mark_round"], t), o["mark_round"])

    # ---- hooks of InkPool.think ----
    def _begin(self, B, dev, want):
        ctx = {}
        if self.canvas_on:
            Q = 48
            ctx["cv"] = torch.zeros(B, CH, G, G, device=dev)
            ctx["out"] = {"mark_pos": torch.full((B, Q, 2), float("nan"), device=dev),
                          "mark_ink": torch.zeros(B, Q, CH, device=dev),
                          "mark_size": torch.zeros(B, Q, 1, device=dev),
                          "mark_str": torch.zeros(B, Q, 1, device=dev),
                          "mark_round": torch.full((B, Q), -1, dtype=torch.long, device=dev),
                          "canvas_norm": [], "pool_norm": []}
        return ctx

    def _after_shown(self, ctx, M, q0, fs, fp, o_emb, shown):
        if not self.canvas_on:
            return
        B, Q = shown.shape
        dev = shown.device
        x_w, _ = self.read_ink(M, q0)                                              # W-only read, all entries
        if self.training:
            keys = torch.rand(B, Q, device=dev)
        else:                                    # code review: a fixed order per EPISODE (from its own tokens), not per
            # row position in a chunk, so any test script draws the same canvas for the same episode
            f = torch.arange(Q, device=dev, dtype=torch.float64)[None]
            keys = torch.frac(torch.sin(fs.double() * 12.9898 + fp.double() * 78.233 + f * 0.37719) * 43758.5453).float()
        order = torch.argsort(torch.where(shown, keys, keys + 2.0), 1)             # shown facts first, random order
        n_sh = shown.sum(1)
        for k in range(int(n_sh.max().item()) if B else 0):
            idx = order[:, k:k + 1]                                                # (B, 1)
            valid = (k < n_sh)[:, None]
            xk = x_w.gather(1, idx[..., None].expand(-1, -1, x_w.shape[-1]))
            xk = xk + self._canvas_read(ctx["cv"], xk)
            ek = o_emb.gather(1, idx[..., None].expand(-1, -1, o_emb.shape[-1]))
            pos, ink, size, st = self._marks(fs.gather(1, idx), fp.gather(1, idx), ek, xk)
            pos, st = self._apply_ov(idx, pos, st)
            ctx["cv"] = self._splat(ctx["cv"], pos, ink, size, st, valid)
            self._record(ctx, idx, valid, pos, ink, size, st, 0)

    def _after_commit(self, ctx, commit, x, fs, fp, o_emb, t):
        if not self.canvas_on or not bool(commit.any()):
            return
        B, Q = commit.shape
        idx = torch.arange(Q, device=commit.device)[None].expand(B, -1)
        pos, ink, size, st = self._marks(fs, fp, o_emb, x)
        pos, st = self._apply_ov(idx, pos, st)
        ctx["cv"] = self._splat(ctx["cv"], pos, ink, size, st, commit)
        self._record(ctx, idx, commit, pos, ink, size, st, t)

    def _read(self, ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, tau, want=False, bias=None):
        if self.exam_hide and tau == self.T + 1:
            written = torch.zeros_like(written)                                    # pool entries hidden at the exam read
        x, ws = super()._read(ctx, M, q0, fs, fp, o_emb, beta, written, wround, not_self, tau, want=want, bias=bias)
        if self.canvas_on:
            c = self._canvas_read(ctx["cv"], x)
            if not self.training and tau == self.T + 1:
                ctx["out"]["canvas_norm"] = c.norm(dim=-1).mean().item()
                ctx["out"]["pool_norm"] = (x - q0).norm(dim=-1).mean().item()
                if self.keep_canvas:
                    ctx["out"]["canvas"] = ctx["cv"].detach()
            x = x + c
        return x, ws
