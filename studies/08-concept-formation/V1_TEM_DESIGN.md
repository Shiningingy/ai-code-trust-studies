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
