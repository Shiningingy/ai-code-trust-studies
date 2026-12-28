"""Step 3 v0 (2026-12-27): a reservoir with biology built in, as the concept area. Design discussion:
PLAN.md, discussion notes 2026-12-27 (his five points) and AUTONOMOUS_LOG entry 11.

Area 1 (this file): N cells on a 3D grid. Nothing in it is trained by gradient. Events enter one token
at a time; the state before the question is the concept. A question is injected as input too, and the
evoked state is read by a trained readout (area 3, in 48_reservoir.py). Area 2 (concept cells that
group co-firing patterns) is not in v0.

Switches, one per biological point (cfg keys), so each can be turned off alone:
  1 refractory  n rounds a cell cannot fire after it fired (LIF only; 0 = off)
  2 set_dev     a development phase before any readout: slow Hebbian change of E->E weights, then
                prune the weakest and regrow at random (SET), with synaptic scaling. 0 = off.
                Spiking cells only (skipped for tanh cells, where co-activity is signed).
     fast_hebb  within-episode Hebbian change of E->E synapses (the facts of this episode; like the
                fast memory M of step 1). Reset every episode. Not one of his five; needed for memory.
  3 sequential  tokens of an event arrive one after another (else all three at once)
  4 lif         leaky integrate-and-fire spiking cells with a synaptic trace (else tanh rate cells)
  5 inhib       typed cells on the grid: 80% excitatory, 10% PV (local, strong), 10% SST (wider
                reach, surround suppression), Dale's law, connection probability falling with distance.
                Off: one random sparse signed matrix with no types and no space (classic ESN).
Baseline (classic ESN): all off.
"""
import numpy as np
import torch

from data import EV_EXP, POTION_POOL, REWARD_POOL, STONE_POOL

DEFAULT = dict(grid=8, refractory=2, set_dev=40, fast_hebb=True, sequential=True, lif=True, inhib=True,
               k_in=12, tok_rounds=2, rest_rounds=2, q_rest=3, alpha=0.8, theta=1.0, beta=0.85,
               leak_tanh=0.5, eta_f=0.05, decay_f=0.01, wf_max=1.0, rate_target=0.05, hebb_all=False)

# input roles: stone in an experiment / potion / outcome stone / reward token
ROLE_SIZES = [STONE_POOL, POTION_POOL, STONE_POOL, REWARD_POOL]
E, PV, SST = 0, 1, 2


def baseline_cfg():
    c = dict(DEFAULT)
    c.update(refractory=0, set_dev=0, fast_hebb=False, sequential=False, lif=False, inhib=False)
    return c


class Reservoir:
    def __init__(self, cfg, device="cpu", seed=0):
        self.c = dict(DEFAULT, **cfg)
        c = self.c
        self.dev = torch.device(device)
        rng = np.random.default_rng(seed)
        g = c["grid"]
        N = self.N = g ** 3
        pos = np.stack(np.meshgrid(np.arange(g), np.arange(g), np.arange(g), indexing="ij"), -1).reshape(N, 3)
        typ = np.zeros(N, np.int64)
        perm = rng.permutation(N)
        typ[perm[: N // 10]] = PV
        typ[perm[N // 10: N // 5]] = SST
        self.typ = typ
        if c["inhib"]:
            d = np.linalg.norm(pos[:, None] - pos[None], axis=-1)              # (post, pre)
            lam = np.array([2.0, 1.5, 3.0])[typ][None, :]                     # reach by presynaptic type
            C = np.array([[0.3, 0.5, 0.4],                                     # post E   <- pre E, PV, SST
                          [0.4, 0.2, 0.1],                                     # post PV
                          [0.3, 0.1, 0.0]])                                    # post SST
            p = C[typ[:, None], typ[None, :]] * np.exp(-(d / lam) ** 2)
            mask = rng.random((N, N)) < p
            np.fill_diagonal(mask, False)
            mag = rng.gamma(2.0, 0.5, (N, N))
            sign = np.where(typ == E, 1.0, -1.0)[None, :]
            scale = np.array([1.0, 3.0, 2.0])[typ][None, :]                    # inhibition stronger per synapse
            W = mask * mag * sign * scale
            self.ee_mask = mask & (typ[:, None] == E) & (typ[None, :] == E)
            self.dist_p = p
        else:
            mask = rng.random((N, N)) < 0.05
            np.fill_diagonal(mask, False)
            W = mask * rng.normal(0, 1, (N, N))
            self.ee_mask = mask.copy()                                         # no types: every synapse plastic
            self.dist_p = np.full((N, N), 0.05)
        if not c["lif"]:
            W = W / max(abs(np.linalg.eigvals(W)).max(), 1e-6)                 # spectral radius 1, then gain
        self.W0 = torch.tensor(W, dtype=torch.float32, device=self.dev)
        self.gain = 0.9
        self.gain_in = 1.5
        fm = self.ee_mask.copy()
        if c["hebb_all"]:                       # fast plasticity on every E->E pair, not only existing synapses
            fm = (typ[:, None] == E) & (typ[None, :] == E) if c["inhib"] else np.ones((N, N), bool)
            np.fill_diagonal(fm, False)
        self.ee_mask_t = torch.tensor(self.ee_mask, device=self.dev)
        self.fast_mask_t = torch.tensor(fm, device=self.dev)
        # input cells: excitatory cells for each (role, token)
        cand = np.where(typ == E)[0] if c["inhib"] else np.arange(N)
        self.in_cells = [[rng.choice(cand, c["k_in"], replace=False) for _ in range(n)] for n in ROLE_SIZES]
        self.rng = rng

    # ---- input schedules ----
    def _vec(self, role, tok):
        v = np.zeros(self.N, np.float32)
        v[self.in_cells[role][int(tok)]] = 1.0
        return v

    def schedule(self, ep):
        """List of (N,) input vectors, one per round, for the episode's events."""
        c, rounds = self.c, []
        for kind, s, p in ep["events"]:
            if kind == EV_EXP:
                from oracle import outcome
                toks = [(0, ep["st"][s]), (1, ep["pt"][p]), (2, ep["st"][outcome(ep["sigma"], ep["pmap"], s, p)])]
            else:
                from oracle import level
                toks = [(0, ep["st"][s]), (3, ep["rt"][level(ep["sigma"], s)])]
            if c["sequential"]:
                for r, t in toks:
                    rounds += [self._vec(r, t)] * c["tok_rounds"]
            else:
                rounds += [sum(self._vec(r, t) for r, t in toks)] * c["tok_rounds"]
            rounds += [np.zeros(self.N, np.float32)] * c["rest_rounds"]
        return rounds

    def q_schedule(self, stone_tok, potion_tok):
        c = self.c
        a, b = self._vec(0, stone_tok), self._vec(1, potion_tok)
        if c["sequential"]:
            r = [a] * c["tok_rounds"] + [b] * c["tok_rounds"]
        else:
            r = [a + b] * c["tok_rounds"]
        return r + [np.zeros(self.N, np.float32)] * c["q_rest"]

    # ---- dynamics ----
    def init_state(self, shape):
        z = torch.zeros(*shape, self.N, device=self.dev)
        return {"v": z.clone(), "ref": z.clone(), "tr": z.clone(), "s": z.clone()}

    def step(self, st, u, W, Wf=None, learn=False):
        """One round. st: state dict of (..., N); u: input (..., N); Wf: (B, N, N) fast weights or None."""
        c = self.c
        rec = st["s"] @ W.t()
        if Wf is not None:
            if st["s"].dim() == 2:
                rec = rec + torch.einsum("bij,bj->bi", Wf, st["s"])
            else:
                rec = rec + torch.einsum("bij,bqj->bqi", Wf, st["s"])
        if c["lif"]:
            v = st["v"] * c["alpha"] + rec + self.gain_in * u
            can = st["ref"] <= 0 if c["refractory"] > 0 else torch.ones_like(v, dtype=torch.bool)
            v = torch.where(can, v, torch.zeros_like(v))       # review fix: no integration while refractory
            spk = ((v > c["theta"]) & can).float()
            v = torch.where(spk > 0, torch.zeros_like(v), v).clamp(min=-2.0)
            ref = torch.where(spk > 0, torch.full_like(v, c["refractory"]), (st["ref"] - 1).clamp(min=0))
            tr = st["tr"] * c["beta"] + spk
            new = {"v": v, "ref": ref, "tr": tr, "s": spk}
        else:
            x = (1 - c["leak_tanh"]) * st["s"] + c["leak_tanh"] * torch.tanh(rec + self.gain_in * u)
            new = {"v": x, "ref": st["ref"], "tr": x, "s": x}
        if learn and Wf is not None:
            post, pre = new["s"], st["tr"]
            dW = c["eta_f"] * post[:, :, None] * pre[:, None, :] * self.fast_mask_t
            lo = 0.0 if c["lif"] else -c["wf_max"]
            Wf.mul_(1 - c["decay_f"]).add_(dW).clamp_(lo, c["wf_max"])
        return new

    def W(self):
        return self.W0 * self.gain

    @torch.no_grad()
    def run(self, eps, questions=None, return_rate=False):
        """eps: list of B episodes. questions: (B, Q, 2) token ids (stone, potion) or None.
        Returns the concept trace (B, N) before the question and, with questions, the evoked
        trace (B, Q, N) after each question."""
        B, c = len(eps), self.c
        scheds = [self.schedule(e) for e in eps]
        T = max(1, max(len(s) for s in scheds))
        U = np.zeros((T, B, self.N), np.float32)
        for i, s in enumerate(scheds):                                         # right-aligned: all end together
            if s:
                U[T - len(s):, i] = np.stack(s)
        U = torch.tensor(U, device=self.dev)
        W = self.W()
        st = self.init_state((B,))
        Wf = torch.zeros(B, self.N, self.N, device=self.dev) if c["fast_hebb"] else None
        L = torch.tensor([len(s) for s in scheds], device=self.dev)
        rate, nr = 0.0, 0.0
        for t in range(T):
            st = self.step(st, U[t], W, Wf, learn=True)
            if c["lif"]:
                act = (t >= T - L).float()                                     # review fix: only rounds the episode has started
                rate += float((st["s"].mean(-1) * act).sum())
                nr += float(act.sum())
        concept = st["tr"].clone()
        out = {"concept": concept, "rate": rate / max(nr, 1.0)}
        if questions is not None:
            Q = questions.shape[1]
            qst = {k: v[:, None].expand(B, Q, self.N).clone() for k, v in st.items()}
            qs = [[self.q_schedule(*questions[i, q]) for q in range(Q)] for i in range(B)]
            Lq = len(qs[0][0])
            for t in range(Lq):
                u = torch.tensor(np.stack([[qs[i][q][t] for q in range(Q)] for i in range(B)]), device=self.dev)
                qst = self.step(qst, u, W, Wf, learn=False)
            out["evoked"] = qst["tr"]
        return out

    # ---- calibration and development ----
    @torch.no_grad()
    def calibrate(self, eps):
        """LIF: choose the recurrent gain whose mean firing rate is closest to the target and that
        does not run away. tanh: keep gain 0.9 (spectral radius 0.9)."""
        if not self.c["lif"]:
            return {"gain": self.gain}
        # review fix: bisection on log gain (rate rises with gain), flag if far from the target
        lo, hi = np.log(0.005), np.log(5.0)
        tried = []
        for _ in range(14):
            mid = (lo + hi) / 2
            self.gain = float(np.exp(mid))
            r = self.run(eps)["rate"]
            tried.append((abs(np.log((r + 1e-5) / self.c["rate_target"])), self.gain, r))
            if r > self.c["rate_target"]:
                hi = mid
            else:
                lo = mid
        score, g, r = min(tried)
        self.gain = g
        return {"gain": round(g, 4), "rate": round(r, 4), "off_target": bool(r > 1.5 * self.c["rate_target"] or r < self.c["rate_target"] / 1.5)}

    @torch.no_grad()
    def develop(self, ep_batches, frac=0.05, eta=0.2):
        """Point 2 (slow): Hebbian change of E->E weights over many episodes, then SET (prune the
        weakest frac of plastic synapses, regrow as many at random, distance-weighted), then scale
        each cell's total incoming excitation back to what it was."""
        if not self.c["set_dev"] or not self.c["lif"]:      # review fix: undefined for signed tanh rates; skipped
            return []
        W0 = self.W0.clone()
        m = self.ee_mask_t
        pos_in = (W0.clamp(min=0) * m).sum(1, keepdim=True)
        log = []
        for eps in ep_batches:
            B, c = len(eps), self.c
            scheds = [self.schedule(e) for e in eps]
            T = max(len(s) for s in scheds)
            U = np.zeros((T, B, self.N), np.float32)
            for i, s in enumerate(scheds):
                if s:
                    U[T - len(s):, i] = np.stack(s)
            U = torch.tensor(U, device=self.dev)
            st = self.init_state((B,))
            Wf = torch.zeros(B, self.N, self.N, device=self.dev) if c["fast_hebb"] else None
            C = torch.zeros(self.N, self.N, device=self.dev)
            for t in range(T):
                prev_tr = st["tr"]
                st = self.step(st, U[t], self.W(), Wf, learn=True)
                C += (st["s"].t() @ prev_tr) / B
            C = C / T
            Cm = C[m]
            W = self.W0
            # Hebbian: strengthen synapses whose pre fires before post more than average
            sg = torch.sign(W[m])
            sg[sg == 0] = 1.0
            W[m] = sg * (W[m].abs() + eta * W[m].abs().mean() * (Cm / (Cm.mean() + 1e-8) - 1).clamp(-1, 3)).clamp(min=0)
            # SET: prune weakest, regrow at random
            idx = m.nonzero()
            k = int(frac * len(idx))
            weak = W[m].abs().argsort()[:k]
            pr = idx[weak]
            m[pr[:, 0], pr[:, 1]] = False
            W[pr[:, 0], pr[:, 1]] = 0.0
            if self.c["inhib"]:
                cand = (~m) & torch.tensor((self.typ[:, None] == E) & (self.typ[None, :] == E), device=self.dev)
            else:
                cand = ~m
            cand.fill_diagonal_(False)
            p = torch.tensor(self.dist_p, dtype=torch.float32, device=self.dev) * cand
            new = torch.multinomial(p.flatten(), k, replacement=False)
            r_, c_ = new // self.N, new % self.N
            m[r_, c_] = True
            W[r_, c_] = W0[W0 > 0].mean() if self.c["inhib"] else W0[W0 != 0].abs().mean() * torch.sign(torch.randn(k, device=self.dev))
            # synaptic scaling of incoming excitation
            if self.c["inhib"]:
                now = (W.clamp(min=0) * m).sum(1, keepdim=True)
                fac = torch.where(now > 0, pos_in / now, torch.ones_like(now))
                W.copy_(torch.where(m, W * fac, W))
            log.append(float(Cm.mean()))
        if not self.c["hebb_all"]:
            self.fast_mask_t = m.clone()                        # review fix: fast plasticity on the rewired synapses
        return log
