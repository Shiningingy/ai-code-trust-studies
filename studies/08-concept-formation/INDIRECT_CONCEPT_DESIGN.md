# The cube given indirectly: learn structure on other tasks, then meet Alchemy (draft, not built)

Written by Claude 2026-12-28 late evening on Allen's go ("go with A first"); revised the same evening after a
blind review (findings at the end). Nothing here is run. Decisions that are his are marked **[his call]**.

## Why (recorded by Claude from Allen's own words)

After v1.0 (cube given as a table, inferred 0.97 by a solver, 0.73 by a local learner): "how the model solve
alchemy depends on how we teach it, as it can't know what we do not present to them. so the cube raise the
accuracy, and i thought we need to present the cube in a non-direct way. and that's where I think the
concept part comes in." He proposed training the same model on another task, checking that it learns
different shapes, then seeing whether it uses those concepts in Alchemy.

The question becomes: **does a structure concept learned on other tasks transfer to Alchemy?**

Supporting evidence (Claude's addition):
- The LLM subject (README, `26_llm_subject.py`): a reasoner that already has the concept names the cube from
  three examples and uses it as a tool, 24/24. Its concept came from earlier experience.
- Stage a: the 20-hour transformer learned local rules first; its cube is rebuilt per episode, axes not
  shared across episodes (README, `18_directions.py`, `22_where_is_the_cube.py`).
- Constantinescu, O'Reilly & Behrens 2016 (Science): a grid-like signal while people move through an abstract
  2-d concept space. TEM (Whittington et al. 2020) transfers because it trains across many environments that
  share one structure.

## What "held out" means here

The 3-dimensional instance is held out; its pieces are shown. The 2-cube is a face of the 3-cube, and every
4-cube contains eight 3-cube faces (fix one coordinate, keep 6 of the 8 actions). So this tests
**generalisation across dimension**, not a new structure. Containment is the point: a child learns squares
and boxes before meeting this puzzle. A separate arm (P-scramble) removes the global cube while keeping
everything local.

## Format stays Alchemy's

Every task: "experiments" on a hidden transition structure with random symbols per episode (state token +
action token -> outcome state token), questions on (state, action) pairs, target = true outcome. Models need
no change: `model_tf.py` and `model_fw.py` are sized to the token pools (24 / 16) and score all 24 stone
tokens, so any family with up to 24 states and 16 actions fits. Code changes: `data.py` gets a per-episode
transition table (make_episode, encode, batch and probe_set hard-code 8 / 6 / 48 and the oracle);
`03_train.py` hard-codes 48 questions in probe_tensors and calibration. A regression test: family "alchemy"
with rewards on reproduces the old batches for a given seed.

A static shape-classification task (an image labelled "cube") is not used: it carries a label, not the move
structure. His classification idea returns as a transfer probe (Measure 5).

## Families

| family | states / actions | semantics | stays share | used in |
|---|---|---|---|---|
| set-bit 2-cube | 4 / 4 | set coordinate a to d | 0.5 | P-cube |
| set-bit 4-cube | 16 / 8 | same | 0.5 | P-cube |
| set-bit 3-cube = Alchemy, no rewards | 8 / 6 | same | 0.5 | **test only** |
| scrambled set-worlds, 4/4 and 16/8 | as the cubes | each action: a one-to-one matching of half the states onto the other half, partner action undoes it; stays 0.5; matchings random so moves do not commute and no global cube (at 4 states two matchings always form a square, so only edge directions are scrambled there) | 0.5 | P-scramble |
| bounded grids 3x3, 3x4 | 9-12 / 4 | one step, stays at a wall | 0.29-0.33 | P-graph |
| rings 5-9 | 5-9 / 2 | one step, never stays | 0 | P-graph |

- 2xC grids are dropped (one axis of a 2xC grid is a set-bit axis: part-cube). Every bounded grid contains
  commuting squares, so the SQUARE rule is in P-graph as well; it is not cube-specific.
- Scrambled worlds reuse the generator in `33_world_violation.py` ("cube graph, non-commuting" / "other
  graph"), generalised from 8/6 to 4/4 and 16/8.
- Information per episode: matched on the **share of questions that become determined** (estimated with a
  solver per family), not on the share of pairs shown (7 of 16 nearly pins a 2-cube; 50 of 128 leaves much of
  a 4-cube open). Loss normalised per episode, so long episodes do not get more gradient. Events and query
  targets seen are logged per arm.
- Rewards off everywhere.

## Arms (equal optimiser steps at the same batch size)

| arm | pretraining | contrast |
|---|---|---|
| P0 | none | baseline, **rerun** under the no-reward protocol (stage-a curves had rewards in 2/3 of episodes) |
| P-cube | 2-cube + 4-cube | the cube across dimension |
| P-scramble | scrambled set-worlds, same counts, same stays share, same partner and one-to-one rules | **the clean contrast: P-cube vs P-scramble isolates the global cube** |
| P-graph | grids + rings | a general "structure from experiments" skill, with the wrong stays prior |
| later: P-all, P-alch | all families; Alchemy itself for the same steps | P-alch answers "is the pretraining compute better spent on Alchemy?"; it is not a ceiling |

## Model **[his call]**

Recommendation: the delta memory with 3 reads (`model_fw.py`, step 1b; 0.58M parameters). At 20k Alchemy steps
its answers form the cube graph in 0.10-0.14 of late steps, against 0.02-0.03 for the transformer, so a
difference can show within one night. The transformer second, if the first pass shows anything. The
brain-like line (reservoir + KC, given-cube binder) has no slow weights that could carry a concept across
tasks yet; it joins once option 2 (learned moves) exists.

## Protocol fixed in advance

- Budgets in steps (`--batches`), not minutes. Adam state reset at the switch, for every arm.
- Alchemy phase: same easy start for every arm (repeat-frac 0.5, first 500 steps), at least 40k steps.
- Alchemy checkpoints log-spaced: 0 (zero-shot), 500, 1k, 2k, 5k, 10k, 20k, 40k; report area under the curve
  as well as each point (early gains often fade).
- The Alchemy probe is logged during pretraining as a zero-shot curve, never used to pick checkpoints.
- New probe set without rewards (reward condition fixed to none), oracle labels without rewards.
- After the Alchemy phase, re-test the pretraining families (forgetting). Pure switching is the main
  protocol; mixing is optional.
- At least 2 seeds. Stage a showed seed-dependent stalls at the "stays" level, and pretraining at stays 0.5
  may change the stall risk by arm, so stalls are flagged (determined accuracy flat near the stays rate).

## Measures

1. **Zero-shot** (checkpoint 0) and the whole curve on the new probe set: shown / inferred / open.
2. **Reference lines**: always-stays; recall + stays; the `27_lookup_solver.py` rules (stage a: 1.00 shown,
   0.626 on fixed-not-shown). An arm that learned set semantics and nothing else should get near the lookup
   solver with no cube at all, so **the cube signal is the gain on questions the lookup solver cannot close**
   (stage a: stays 0.497 there, the 20-hour network 0.836) **and on ELIM**. Note that P-cube never saw
   8 states or 6 actions, while P-graph saw 8- and 9-state worlds.
3. **Solution fingerprint** (his "different angles"): accuracy per derive.py rule. Local-rule groups (STAYS,
   UNDO, PSTAY) vs SQUARE (in every arm's pretraining except rings) vs cube-specific groups (CNT, SIDE, PAIR,
   ELIM, lookup-unclosed).
4. **Cube in the answers**: `14_cube_tests.py`, `18_directions.py`.
5. **Transfer probe (his classification idea, reworked)**: train a linear probe on pairs of state
   representations to predict "one edge apart" / Hamming distance on 2- and 4-cube episodes; test it on
   3-cube episodes. Shared coordinates would show as transfer. Family classification itself only on
   families matched in counts (8/6 cube vs scrambled vs other graph, same k), against a probe on surface
   counts alone.

## What would mean what

- P-cube > P-scramble on lookup-unclosed questions and ELIM (zero-shot or area under the curve): the global
  cube concept formed from 2- and 4-cubes and was used on the 3-cube.
- P-cube ~ P-scramble > P-graph, P0: what transfers is set semantics and local rules (stays, partners,
  one-to-one), not the cube.
- No arm > P0: this network keeps no reusable structure across tasks; that points to an explicit structure
  slot (TEM-style g, option 2 of V1_TEM_DESIGN.md).

## Cost (one discrete GPU: the RX 9070 XT, cuda:1; cuda:0 is the integrated GPU)

Measured in stage a: about 65 min per 20k steps for the 3-read memory with 4 runs sharing the card.
First pass: 3-read memory, arms P0 / P-cube / P-scramble / P-graph, 2 seeds.
- Pretraining 20k steps: 6 runs, about 2 h (zero-shot answer after this stage).
- Alchemy 40k steps: 8 runs, about 4-5 h.
- About 7 h in all: one night. The full version (transformer, P-all, P-alch, more steps) only if the first
  pass shows a difference. Estimates to be checked on a short timing run.

## Questions for Allen

1. Model for the first pass: the 3-read memory (recommended), the transformer, or both?
2. Is "2- and 4-cube shown, 3-cube held out, with a scrambled-world contrast" indirect enough, or should the
   cube be even less direct (only grids and rings)?
3. First pass as above (one night, 2 seeds)?

## Blind review of this design (2026-12-28 late evening), applied

- P-cube vs grids/rings mainly compared action semantics (stays share 0.5 in cubes, 0.29-0.42 in grids, 0 in
  rings; STAYS and PAIR rules hold only under set semantics). Added P-scramble as the clean contrast.
- "Held out" restated as generalisation across dimension; 2xC grids dropped (part-cube); SQUARE noted as not
  cube-specific.
- Stage-a curves cannot serve as P0 (rewards in 2/3 of episodes; probe_300 contains reward events): P0
  rerun, new no-reward probe set.
- Zero-shot reference lines: the lookup solver; cube signal = gain on lookup-unclosed questions and ELIM.
- Information matched by determined share, loss normalised per episode.
- Classification probe reworked into a cross-dimension transfer probe.
- Compute: one discrete GPU (Claude's first draft said two); budgets in steps; 3-read memory, at least 40k
  Alchemy steps, at least 2 seeds, stall flags.
- Protocol: Adam reset at the switch, log-spaced checkpoints with area under the curve, no checkpoint
  picking on the Alchemy probe, forgetting test. P-alch reworded: not a ceiling.
