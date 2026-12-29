# Step 3 v1 (draft, not built): structure apart from symbols, TEM-style

Written by Claude 2026-12-28 night for Allen to decide on. Follows v0.2 (the mushroom-body / dentate-gyrus
layer, AUTONOMOUS_LOG entry 12). Nothing here is run.

## Why

v0.2 can hold *shown* facts (a KC conjunction code plus fast KC -> cell weights). It has no route to
*inferred* facts: nothing in it knows that the eight stones sit on a cube and that a potion moves a stone
along one axis. In the bit count (PLAN.md, 2026-12-27) an episode is 22.2 bits of structure plus 32.5 bits
of which tokens stand for what. v0.2 stores only token-to-token links, so the structure has to be found
again in every episode, which it cannot do.

TEM (Whittington et al. 2020, on the reading list) splits the same two parts in the brain:
- **g**, a structure code from medial entorhinal cortex (grid-like): *where am I in the structure*. Learned
  slowly across many environments; moved by actions (path integration).
- **x**, the sensory code from lateral entorhinal cortex: *what is here*. Changes per environment.
- **p**, the hippocampal code: the conjunction g x x, stored by fast plasticity in each environment.
  Inference = move g by the action, then retrieve the x bound to the new g.

## Mapping onto Alchemy

| TEM | Alchemy | Changes per episode? |
|---|---|---|
| position g | a stone's cube corner (3 bits) | no, the cube is the same |
| action | a potion = "set axis a to value d" (6 of them) | which **token** is which action: yes |
| sensory x | the stone token (pool 24) | yes |
| hippocampal p | "token s7 is at corner 101" | yes, fast weights |

The hard part, unlike TEM's rooms: the **actions are symbols too**. Which potion token moves along which
axis is part of the hidden structure (oracle.py: 120 potion maps once the axis order is fixed, 6.9 of the
22.2 bits; stone -> corner is the other 15.3). So v1 must bind two things per episode:
token -> corner and potion token -> (axis, value).

## Three ways to build it (smallest first)

1. **Hand the structure, learn the binding.** Fix g as the 8 corners and the 6 actions as known moves.
   Per episode a small fast memory binds tokens to corners and potion tokens to actions, from observed
   transitions (prediction error drives the binding). Shows whether symbol-free structure + per-episode
   binding gives inferred facts. Weak: the cube is given, not formed.
2. **Learn g across episodes, bind per episode.** g is a small learned module (slow weights, gradient
   across many episodes), moved by an action code; p = KC-like conjunction of g and x (the v0.2 layer
   reused); fast weights bind. The structure must form in the slow weights. Closest to TEM; this is "the
   concept formed" in his sense, if it works.
3. **v0.2 plus slow learning on the KC -> cell weights** across episodes (no explicit g). Tests whether a
   structure appears without being given a place for it. Most likely to fail; cheapest to try.

Claude's recommendation: 2, with 1 run first as a short check (if 1 cannot answer inferred questions, 2
cannot either). Before building: a blind review of the design against this note.

## Questions for Allen

- Is a *given* cube (option 1) acceptable as a check, or does it break the point of the study?
- Should g be allowed to be learned by gradient (slow, across episodes), or only by local rules?
- His hypercube family (HYPERCUBE_FAMILY_DESIGN.md) would test whether g is really a cube code: same g
  module, 2- to 4-cubes. Run that with v1, or later?

## Decisions (2026-12-28 evening; recorded by Claude from Allen's own words)

1. Given cube as a check: "agreed". Option 1 runs first, as a check, not as the claim.
2. "we can try using gradient first, as non-gradient method is still a very open area": the slow part (g,
   the moves) may be learned by gradient across episodes. Claude's addition, not his words: the fast
   per-episode binding stays a local rule, as in v0.3, so that a later swap of the slow gradient for a local
   rule changes one part only.
3. Hypercube family "later, so we need to have something work in the baseline then check if we can somehow
   make it scale". Claude keeps the cube size a parameter in the code, so the later run is cheap.

## v1.0 = option 1, concrete design (Claude, 2026-12-28; not built until the blind review)

**What it asks.** With the cube and the six moves given, can a fast, local, per-episode binding learned
from the shown events answer the *inferred* questions? The exact oracle (given structure + exact
inference) gets 1.0 there by definition, so v1.0 measures how far a soft, local learner is from exact
inference, and which parts it needs. If v1.0 cannot reach inferred facts, option 2 (learned moves)
cannot either.

**Parts.**
- Structure (given, fixed): corners c in {0..7}; move k = (axis a, side d), 6 of them; T_k is the 8x8
  0/1 matrix "set bit a to d" (oracle.outcome). Cube size n_axes is a parameter (default 3).
- Fast binding A (8 corners x 24 stone tokens): column A[:, t] = belief over corners for stone token t.
- Fast binding B (6 moves x 16 potion tokens): column B[:, p] = belief over moves for potion token p.
- Both start uniform plus small random noise (seeded), which breaks the symmetry: from exact uniform
  the updates below stay uniform. Reset every episode (fast weights only live within an episode).
- Token code: one id per token, shared across roles (v0.3b showed a shared code works once events have
  an order and a boundary; here each event is one update, so the boundary is built in).

**Local update for one event (s, p, o)** (s, o stone tokens; p potion token), learning rate eta:
- forward guess for o's corner: f = sum_k B[k,p] T_k A[:,s]
- backward guess for s's corner: r = normalise(sum_k B[k,p] T_k^T A[:,o])
- move evidence: e_k = A[:,o] . T_k A[:,s]
- A[:,o] += eta (f - A[:,o]); A[:,s] += eta (r - A[:,s]); B[:,p] += eta (normalise(e) - B[:,p])
Each update reads only the columns of the three tokens in the event: a delta rule towards a target
that the structure computes. It is a mean-field message passing step, not exact inference.

**Competition (switch `excl`, default on).** Eight stones fill eight corners once each, and six potions
are six different moves. After each update, alternate normalising A over corners (per token) and over
the tokens seen so far (per corner), a few rounds (Sinkhorn); the same for B. This is the k-WTA / lateral
inhibition of v0.2 in another form. Off = column normalisation only. Expected to matter for the
counting rules (derive.py CNT_S, CNT_P).

**Replay (switch `replay` = number of extra passes, default 0).** Online = each event updates once, in
arrival order, as in v0.3. Replay K = after the last event, K more passes over the stored events (the
event store is taken as perfect; v0.3b stores shown events at 0.93-0.96). Early events are learned
while the binding is still open, and only replay lets later events fix them. This is Allen's
"memorise first, then consolidate" made testable: if inferred facts need replay, consolidation is
doing the inference.

**Readout (no training).** Question (s, p): q = sum_k B[k,p] T_k A[:,s]; score each stone token t seen
in the episode by A[:,t] . q; answer = best token; the asked stone s if no token has been seen.
Also report "stays" when q is flat (tie), so a flat answer cannot pass as knowledge.

**Rewards.** Off in v1.0 (reward events skipped). Probe groups come from the oracle *with* rewards, so
a second ceiling is reported: the oracle rerun on the same episodes without rewards (inferred facts that
only rewards make certain are counted apart).

**Measures.** Probe set probe_300.pkl, shown / inferred / open as in 48_reservoir.py, with the votes,
last-outcome and stays baselines; plus the no-reward oracle group; plus how often the learned A is a
consistent world (every corner one token, every observed event reproduced). Seeds 0-2 (noise only).

**Runs (each a few seconds on CPU).** online vs replay 1, 3, 10; excl on/off; eta 0.3, 0.6, 1.0 on a
dev set (make_episode, seed 7, 300 episodes) first; probe set only with the tuned eta.

**Then option 2 (sketch).** The same loop with T_k replaced by learned matrices W_k on a learned g space
(dimension a parameter), trained by gradient across episodes through the unrolled fast updates (outer
loop slow, inner loop local). v1.0 code is written so T_k is one argument.
