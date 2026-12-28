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

Step 3 v0.2 (2026-12-28), switch kc (off by default, so v0.1 runs are unchanged): a mushroom-body /
dentate-gyrus-like expansion layer between the input and the reservoir (PLAN.md, his fly-brain question).
  PN    one channel per (role, token), 72 in all, with a short trace (pn_decay) so that the tokens of one
        event overlap in time even when they arrive one after another (like persistent PN activity).
  KC    n_kc cells; each takes k_claw random PN channels with fixed random weights (never trained). A KC
        whose claws match several tokens of one event is a detector of that conjunction (e.g. stone A +
        potion B + outcome C), which is the binding the v0 reservoir lacked.
  APL   global inhibition: only the kc_frac most driven KCs fire (k-WTA), and only above kc_theta.
        Switch apl=False: every KC above kc_theta fires (dense code).
  KC -> reservoir E cells: fast Hebbian weights Wk, zero at the start of every episode (eta_k, decay_k,
        wk_max), used but not changed during a question. A question (A, B) re-activates the KCs that
        contain A and B; through Wk they drive the cells that fired with them during the event, among
        them the outcome's input cells. No role is singled out: every KC -> E pair is plastic.
  kc_gate (default on): a KC -> E synapse changes only while that E cell gets sensory input in the same
        round (like plasticity gated by a strong teaching input: entorhinal plateaus in CA1, dopamine at
        the fly's MBONs). Off: plain Hebbian on all firing cells.
  rec_scale: multiplies the recurrent weights (0 = no recurrence; a control, not biology).
Defaults chosen on development episodes (not the probe), 2026-12-28 01:10-01:25, by recall of shown facts
with no trained readout; the sweep and the reasons are in AUTONOMOUS_LOG entry 12. The cfg 'kc' in
48_reservoir.py also turns the reservoir's own fast Hebb off: with it on, recall fell from 0.60 to 0.27.

Step 3 v0.3 (2026-12-28 afternoon; AUTONOMOUS_LOG entry 13), two switches, off by default (v0.2 unchanged):
  kc_rule="delta": a directed prediction-error rule for Wk instead of the trace Hebb. Learning happens only
        at a slot onset (a cell starts to receive sensory input it did not receive the round before: the
        first round of each token in the sequential schedule). pre = the KC trace before this round (earlier
        slots only, so the rule has a direction); target = which E cells now receive input (1/0);
        prediction = Wk . pre; dWk = eta_d * (target - prediction) x pre / |pre|^2 (normalised: eta_d = 1
        stores the slot in one step, like one-shot BTSP). The error sits on the cell's input, not its spike
        (a dendritic / plateau teaching signal). A cue whose outcome is already predicted learns nothing
        (blocking), so pure-stone KCs should stop acting as votes. kc_gate does not apply to this rule.
  shared_id=True: the outcome role uses the stone role's input cells and PN channel: one code per stone
        token, roles told apart only by order (his polysemy point). KC wiring is unchanged, so the 24
        outcome channels stay silent.
  kc_err="pos": the error only on cells that now receive input (potentiation toward the target, no
        depression elsewhere; still blocking: an outcome already predicted learns nothing). "full": all E cells.
  beta_kc: decay of the KC trace (0 = the reservoir's beta, as in v0.2); shorter = less carry-over from
        the previous event into the next slot's prediction.
  kc_reset_gap=n (0 = off): after n silent rounds (no sensory input), the PN and KC traces are cleared
        before the next round: an event boundary, like the start of a new theta cycle. Then nothing from
        the previous event predicts the next one (review finding: "previous outcome -> next stone").
        The boundary is given by the schedule (the rest rounds are the only silent rounds), not found by
        the network.
  run() with questions also returns "pred": Wk . (KC trace at the end of the question's last token slot),
        what the network expects to come next.
  Review (2026-12-28): with kc_rule=delta neither the learning (target = input, pre = KC trace) nor "pred"
        uses any reservoir state: pred is bit-identical at any reservoir gain. The delta store is a
        PN -> KC -> Wk associative memory; the reservoir supplies only the random input-cell indices.
        The clamp at 0 also cuts the depression of kc_err="full", so full vs pos partly measures the clamp.
"""
import numpy as np
import torch

from data import EV_EXP, POTION_POOL, REWARD_POOL, STONE_POOL

DEFAULT = dict(grid=8, refractory=2, set_dev=40, fast_hebb=True, sequential=True, lif=True, inhib=True,
               k_in=12, tok_rounds=2, rest_rounds=2, q_rest=3, alpha=0.8, theta=1.0, beta=0.85,
               leak_tanh=0.5, eta_f=0.05, decay_f=0.01, wf_max=1.0, rate_target=0.05, hebb_all=False,
               kc=False, n_kc=2000, k_claw=6, kc_frac=0.02, kc_theta=0.5, apl=True, pn_decay=0.5,
               eta_k=0.05, decay_k=0.002, wk_max=0.3, gain_kc=0.2, kc_gate=True, rec_scale=1.0,
               kc_rule="hebb", eta_d=1.0, shared_id=False, kc_err="full", beta_kc=0.0, kc_reset_gap=0)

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
        self.P = sum(ROLE_SIZES)
        self.role_off = np.cumsum([0] + ROLE_SIZES[:-1])
        if c["kc_rule"] == "delta" and not c["sequential"]:   # review 2026-12-28: onsets undefined when all tokens arrive at once
            raise ValueError("kc_rule='delta' needs sequential=True")
        if c["kc_reset_gap"] and c["rest_rounds"] < c["kc_reset_gap"]:   # review: else it silently never fires
            raise ValueError("kc_reset_gap needs rest_rounds >= kc_reset_gap")
        if c["shared_id"]:                      # v0.3: one code per stone token for both the stone and outcome roles
            self.in_cells[2] = self.in_cells[0]                # drawn above as before, so the rng stream is unchanged
            self.role_off[2] = self.role_off[0]
        if c["kc"]:                           # v0.2: PN -> KC expansion, fixed random claws
            krng = np.random.default_rng(seed + 7919)          # own stream: the reservoir wiring above is unchanged
            Wkc = np.zeros((c["n_kc"], self.P), np.float32)
            for j in range(c["n_kc"]):
                ch = krng.choice(self.P, c["k_claw"], replace=False)
                Wkc[j, ch] = krng.gamma(2.0, 0.5, c["k_claw"])
            self.Wkc = torch.tensor(Wkc, device=self.dev)
            self.k_act = max(1, int(round(c["kc_frac"] * c["n_kc"])))
            tgt = (typ == E) if c["inhib"] else np.ones(N, bool)
            self.kc_tgt = torch.tensor(tgt.astype(np.float32), device=self.dev)[:, None]   # (N, 1): KC -> E only

    # ---- input schedules ----
    def _vec(self, role, tok):
        v = np.zeros(self.N, np.float32)
        if int(tok) >= 0:                       # tok -1: a blank question (no input), the recall row's baseline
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

    # ---- v0.2: PN channel schedules, same rounds as schedule() / q_schedule() ----
    def _chan(self, role, tok):
        v = np.zeros(self.P, np.float32)
        if int(tok) >= 0:
            v[self.role_off[role] + int(tok)] = 1.0
        return v

    def chan_schedule(self, ep):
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
                    rounds += [self._chan(r, t)] * c["tok_rounds"]
            else:
                rounds += [sum(self._chan(r, t) for r, t in toks)] * c["tok_rounds"]
            rounds += [np.zeros(self.P, np.float32)] * c["rest_rounds"]
        return rounds

    def q_chan_schedule(self, stone_tok, potion_tok):
        c = self.c
        a, b = self._chan(0, stone_tok), self._chan(1, potion_tok)
        r = [a] * c["tok_rounds"] + [b] * c["tok_rounds"] if c["sequential"] else [a + b] * c["tok_rounds"]
        return r + [np.zeros(self.P, np.float32)] * c["q_rest"]

    def _inputs(self, eps):
        """Right-aligned inputs (T, B, N) for the reservoir and, with kc on, (T, B, P) PN channels."""
        scheds = [self.schedule(e) for e in eps]
        B = len(eps)
        T = max(1, max(len(s) for s in scheds))
        U = np.zeros((T, B, self.N), np.float32)
        for i, s in enumerate(scheds):
            if s:
                U[T - len(s):, i] = np.stack(s)
        CH = None
        if self.c["kc"]:
            CH = np.zeros((T, B, self.P), np.float32)
            for i, e in enumerate(eps):
                s = self.chan_schedule(e)
                assert len(s) == len(scheds[i])
                if s:
                    CH[T - len(s):, i] = np.stack(s)
            CH = torch.tensor(CH, device=self.dev)
        L = torch.tensor([len(s) for s in scheds], device=self.dev)
        return torch.tensor(U, device=self.dev), CH, L, T

    # ---- dynamics ----
    def init_state(self, shape):
        z = torch.zeros(*shape, self.N, device=self.dev)
        st = {"v": z.clone(), "ref": z.clone(), "tr": z.clone(), "s": z.clone()}
        if self.c["kc"]:
            st["pn"] = torch.zeros(*shape, self.P, device=self.dev)
            st["kc"] = torch.zeros(*shape, self.c["n_kc"], device=self.dev)
            st["kctr"] = torch.zeros(*shape, self.c["n_kc"], device=self.dev)
            if self.c["kc_rule"] == "delta":
                st["u"] = z.clone()             # last round's sensory input, to find slot onsets
            if self.c["kc_reset_gap"]:
                st["quiet"] = torch.zeros(*shape, 1, device=self.dev)    # silent rounds so far
        return st

    def kc_step(self, st, ch):
        """PN trace -> KC drive -> APL (k-WTA) -> KC spikes and trace. Returns (pn, kc, kctr)."""
        c = self.c
        pn = st["pn"] * c["pn_decay"] + ch
        drive = pn @ self.Wkc.t()
        if c["apl"]:
            kth = drive.topk(self.k_act, dim=-1).values[..., -1:]
            kc = ((drive >= kth) & (drive > c["kc_theta"])).float()
        else:
            kc = (drive > c["kc_theta"]).float()
        return pn, kc, st["kctr"] * (c["beta_kc"] or c["beta"]) + kc     # beta_kc 0: the reservoir's beta

    def step(self, st, u, W, Wf=None, learn=False, ch=None, Wk=None):
        """One round. st: state dict of (..., N); u: input (..., N); Wf: (B, N, N) fast weights or None.
        v0.2: ch (..., P) PN channels and Wk (B, N, n_kc) fast KC -> reservoir weights (kc on)."""
        c = self.c
        rec = st["s"] @ W.t()
        if Wf is not None:
            if st["s"].dim() == 2:
                rec = rec + torch.einsum("bij,bj->bi", Wf, st["s"])
            else:
                rec = rec + torch.einsum("bij,bqj->bqi", Wf, st["s"])
        kcs = None
        if c["kc"] and c["kc_reset_gap"]:       # v0.3: event boundary after kc_reset_gap silent rounds
            keep = (st["quiet"] < c["kc_reset_gap"]).float()
            st = dict(st, pn=st["pn"] * keep, kctr=st["kctr"] * keep)
        if c["kc"]:
            kcs = self.kc_step(st, ch)          # feedforward: the KC code of this round's input
            if Wk is not None:
                if kcs[1].dim() == 2:
                    rec = rec + c["gain_kc"] * torch.einsum("bij,bj->bi", Wk, kcs[1])
                else:
                    rec = rec + c["gain_kc"] * torch.einsum("bij,bqj->bqi", Wk, kcs[1])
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
        if kcs is not None:
            new["pn"], new["kc"], new["kctr"] = kcs
            if c["kc_reset_gap"]:
                new["quiet"] = torch.where((u > 0).any(-1, keepdim=True), torch.zeros_like(st["quiet"]), st["quiet"] + 1)
            if c["kc_rule"] == "delta":
                new["u"] = u
                if learn and Wk is not None:    # v0.3: directed prediction error, at slot onsets only
                    tgt = self.kc_tgt[:, 0]                                     # (N,) E cells
                    inp = (u > 0).float() * tgt                                 # target: E cells with input now
                    onset = ((u > 0) & ~(st["u"] > 0)).any(-1).float()          # (B,) a new token started
                    pre = st["kctr"]                                            # KC trace of earlier rounds only
                    pred = torch.einsum("bij,bj->bi", Wk, pre)
                    err = (inp - pred) * (inp if c["kc_err"] == "pos" else tgt)   # pos: only cells with input now
                    scl = c["eta_d"] * onset / (pre * pre).sum(-1).clamp(min=1e-6)
                    Wk.mul_(1 - c["decay_k"]).add_(scl[:, None, None] * err[:, :, None] * pre[:, None, :])
                    Wk.clamp_(0.0, c["wk_max"])
            elif learn and Wk is not None:      # post: reservoir activity now; pre: KC trace (this round included)
                post = new["s"] * (u > 0).float() if c["kc_gate"] else new["s"]   # kc_gate: only cells with sensory input now
                dK = c["eta_k"] * post[:, :, None] * kcs[2][:, None, :] * self.kc_tgt
                Wk.mul_(1 - c["decay_k"]).add_(dK).clamp_(0.0, c["wk_max"])
        return new

    def new_Wk(self, B):
        if not self.c["kc"]:
            return None
        return torch.zeros(B, self.N, self.c["n_kc"], device=self.dev)

    def W(self):
        return self.W0 * self.gain * self.c["rec_scale"]

    @torch.no_grad()
    def run(self, eps, questions=None, return_rate=False):
        """eps: list of B episodes. questions: (B, Q, 2) token ids (stone, potion) or None.
        Returns the concept trace (B, N) before the question and, with questions, the evoked
        trace (B, Q, N) after each question."""
        B, c = len(eps), self.c
        U, CH, L, T = self._inputs(eps)                                        # right-aligned: all end together
        W = self.W()
        st = self.init_state((B,))
        Wf = torch.zeros(B, self.N, self.N, device=self.dev) if c["fast_hebb"] else None
        Wk = self.new_Wk(B)
        rate, nr, krate = 0.0, 0.0, 0.0
        for t in range(T):
            st = self.step(st, U[t], W, Wf, learn=True, ch=None if CH is None else CH[t], Wk=Wk)
            act = (t >= T - L).float()                                         # review fix: only rounds the episode has started
            if c["lif"]:
                rate += float((st["s"].mean(-1) * act).sum())
            if c["kc"]:
                krate += float((st["kc"].mean(-1) * act).sum())
            nr += float(act.sum())
        concept = st["tr"].clone()
        out = {"concept": concept, "rate": rate / max(nr, 1.0)}
        if c["kc"]:
            out["kc_rate"] = krate / max(nr, 1.0)
        if questions is not None:
            Q = questions.shape[1]
            qst = {k: v[:, None].expand(B, Q, v.shape[-1]).clone() for k, v in st.items()}
            qs = [[self.q_schedule(*questions[i, q]) for q in range(Q)] for i in range(B)]
            qc = [[self.q_chan_schedule(*questions[i, q]) for q in range(Q)] for i in range(B)] if c["kc"] else None
            Lq = len(qs[0][0])
            for t in range(Lq):
                u = torch.tensor(np.stack([[qs[i][q][t] for q in range(Q)] for i in range(B)]), device=self.dev)
                ch = None
                if qc is not None:
                    ch = torch.tensor(np.stack([[qc[i][q][t] for q in range(Q)] for i in range(B)]), device=self.dev)
                qst = self.step(qst, u, W, Wf, learn=False, ch=ch, Wk=Wk)
                if c["kc"] and t == Lq - c["q_rest"] - 1:       # v0.3: end of the question's last token slot
                    out["pred"] = torch.einsum("bij,bqj->bqi", Wk, qst["kctr"])   # what the network expects next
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
            U, CH, _, T = self._inputs(eps)
            st = self.init_state((B,))
            Wf = torch.zeros(B, self.N, self.N, device=self.dev) if c["fast_hebb"] else None
            Wk = self.new_Wk(B)
            C = torch.zeros(self.N, self.N, device=self.dev)
            for t in range(T):
                prev_tr = st["tr"]
                st = self.step(st, U[t], self.W(), Wf, learn=True, ch=None if CH is None else CH[t], Wk=Wk)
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
