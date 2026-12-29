# The cube given indirectly: pre-train on other worlds, post-train briefly on Alchemy (draft, not built)

Written by Claude 2026-12-28 late evening on Allen's go ("go with A first"); revised after a blind review;
reshaped into two stages on his go ("sure, go ahead") after the pre-training / post-training discussion.
Nothing here is run. Decisions that are his are marked **[his call]**.

## Why (recorded by Claude from Allen's own words)

After v1.0 (cube given as a table, inferred 0.97 by a solver, 0.73 by a local learner): "how the model solve
alchemy depends on how we teach it, as it can't know what we do not present to them. so the cube raise the
accuracy, and i thought we need to present the cube in a non-direct way. and that's where I think the
concept part comes in."

Then, on how large models do it: "it requires some level of intelligence existing in the model already (as
nowadays the post-training). the pre-training is like load the model with huge concepts in mind and
post-training is the direct process. but in this small network, can we somehow do the same thing? like if we
can make it understand this information first and then ultize it to solve the problem?" And on ways of
learning: "natually is like mixed ... the bp is more like the 4 [being taught], as the internal is adjuested
to make the result more close to the correct prediction. while if we dont require the answer its more like
123 [experience, meta-learning, innate structure]."

The question: **can a small network be loaded with structure concepts by pre-training on other worlds, and
then use them on Alchemy after a short post-training?**

Supporting evidence (Claude's addition):
- Small networks can learn to infer new tasks in context when pre-training tasks are diverse enough: Garg et
  al. 2022 (linear functions), Chan et al. 2022 (data properties, not size, drive in-context learning),
  Raventós et al. 2023 (a task-diversity threshold: below it the network memorises the pre-training tasks,
  above it it learns a general inference method).
- The LLM subject (README, `26_llm_subject.py`): a reasoner with the concept names the cube from three
  examples and uses it as a tool, 24/24.
- Stage a: the 20-hour transformer learned local rules first; its cube is rebuilt per episode.
- Constantinescu, O'Reilly & Behrens 2016; TEM (Whittington et al. 2020): structure learned across many
  environments, reused.

## Two stages

**Stage 1, pre-training (load concepts).** A stream of experiments from many worlds; at each step the network
predicts the outcomes of the *next k = 4 experiments* of the episode (their stone and potion tokens are given;
the outcomes are what the world is about to show; all are still unshown at that step). No questions on other
pairs, no hidden truth, no reward. This is the miniature of next-token prediction. k = 4 keeps the number of
targets per step near stage a's (one target per event gave about 1.3k per step against stage a's 5.6k, so
40k steps would carry what 9k stage-a steps carry). With probability 0.3 the world repeats an experiment
already shown (the target is still "what the world shows next"): this gives recall a reason to be learned
early, which stage a needed against the stall at "one of this episode's stones", and makes the zero-shot
recall point meaningful. Cost: stage-1 streams contain repeats; stage 2 (Alchemy) does not.

**Stage 2, post-training (direct the use).** Alchemy without rewards in the stage-a format: after each event,
questions on random (stone, potion) pairs, shown ones included, target = true outcome. Short by design.
Main measure: **how many post-training steps until a given level**; large-model pre-training shows itself as
cheap post-training.

Honest note on the targets (Claude): the pair order is a permutation that does not depend on the world, so at
each step the next pair is a uniformly random not-yet-shown pair, and its outcome is an unbiased sample of the
teacher's target on unshown questions *at that step*. Not overall: stage 1 weights step t by P(n_exp > t),
stage 2 by P(n_exp >= t); episodes with no experiment give no stage-1 target; in small worlds (2-cube: 16
pairs; rings 10-18) late targets are nearly forced by elimination. Targets per step per family are logged.
What really differs between the stages:
1. **Recall**: rare in stage 1 (only the 0.3 repeats), regular in stage 2.
2. **Target choice**: the next experiments of the stream vs random questions.
3. **Diversity**: stage 1 spans many worlds; stage 2 is one family.
4. A real "experience vs teacher" contrast would need targets the world never reveals (or the agent choosing
   its experiments); not in this design.

## What "held out" means

The 3-dimensional cube is held out; its pieces are shown. The 2-cube is a face of the 3-cube and every 4-cube
contains eight 3-cube faces. So this tests **generalisation across dimension**, not a new structure.
Containment is the point (a child knows squares and boxes before this puzzle). P-scramble removes the
global cube while keeping everything local.

## Format stays Alchemy's

Models need no change: `model_tf.py` and `model_fw.py` are sized to the token pools (24 / 16) and score all 24
stone tokens, so any world with up to 24 states and 16 actions fits. Code changes: `data.py` gets a
per-episode transition table (make_episode, encode, batch and probe_set hard-code 8 / 6 / 48 and the oracle)
and a "next experiment" query mode; `03_train.py` hard-codes 48 questions in probe_tensors and calibration.
Regression test: family "alchemy", rewards on, teacher queries, reproduces the old batches for a given seed.

## Worlds

| family | states / actions | semantics | stays share | used in |
|---|---|---|---|---|
| set-bit 2-cube | 4 / 4 | set coordinate a to d | 0.5 | P-cube |
| set-bit 4-cube | 16 / 8 | same | 0.5 | P-cube |
| set-bit 3-cube = Alchemy, no rewards | 8 / 6 | same | 0.5 | **stage 2 and tests only** |
| scrambled set-worlds, 4/4 and 16/8 | as the cubes | each action a one-to-one matching of half the states onto the other half, its partner undoes it; stays 0.5; random matchings so moves do not commute and there is no global cube (at 4 states only edge directions can be scrambled) | 0.5 | P-scramble |
| bounded grids 3x3, 3x4 | 9-12 / 4 | one step, stays at a wall | 0.29-0.33 | P-graph |
| rings 5-9 | 5-9 / 2 | one step, never stays | 0 | P-graph |

- 2xC grids dropped (part-cube). Every bounded grid contains commuting squares: SQUARE is not cube-specific.
- Scrambled worlds: generalise the generator in `33_world_violation.py` to 4/4 and 16/8.
- Lengths: P-cube and P-scramble get **identical** lengths per world size (matching on determined share would
  give P-scramble longer episodes, because cube structure is what makes questions determined; and determined
  share for 16-state scrambled worlds cannot be enumerated). Determined share is logged where it can be
  computed, and used only to set P-graph lengths. Fixed 2-cube : 4-cube (and 4/4 : 16/8) mix per batch.
- Loss normalised per episode (mean over its targets, then over episodes); `03_train.py` does not do this
  today. Events and targets seen are logged.

## Arms (equal optimiser steps at the same batch size in stage 1)

| arm | stage 1 | contrast |
|---|---|---|
| P0 | none | floor only: Alchemy from scratch, no-reward protocol (stage-a curves had rewards); also untrained question interface |
| P-random | per-action random outcome tables, stays share 0.5, no partners, no set semantics, same lengths and steps | **the interface control**: a trained question head and binding with no structure |
| P-cube | 2-cube + 4-cube | the cube across dimension |
| P-scramble | scrambled set-worlds, same counts, stays share, partner and one-to-one rules | **P-cube vs P-scramble isolates the global cube** (conservative: 4/4 scrambled worlds still form a square graph, only edge directions differ) |
| P-graph | grids + rings | a general "structure from experiments" skill, wrong stays prior |
| round 2 | diversity sweep: 1, 2, 4, 8 families in stage 1 | is there a diversity threshold (Raventós) at this size? |
| later | P-alch: stage 1 on Alchemy itself (next-experiment target) | is the stage-1 compute better spent on Alchemy? Not a ceiling |

## Model (the 3-read memory first; Claude's reading of his question "why we need to reuse the transformer?", to confirm)

Delta memory with 3 reads (`model_fw.py`, step 1b; 0.58M parameters): faster start than the transformer (cube
graph 0.10-0.14 vs 0.02-0.03 at 20k steps; level by about 65k steps, README step 1d), and the gain comes from
reading again, not size (step 1c). The transformer only if the first pass shows a difference, to see whether
the result depends on the memory type.

## Protocol fixed in advance

- Budgets in steps (`--batches`). Adam state reset between stages for every arm: today `03_train.py
  --init-from X.pt` silently loads `X_opt.pt` when it exists, so a `--fresh-opt` flag is added and the log
  prints which happened.
- Stage 1: 40k steps, after a 2k-step stall check per arm. **Gate** at the end of stage 1: per-rule accuracy on
  held-out 2- and 4-cube worlds must show SQUARE and SIDE in use (needs derive.py generalised to n-cubes);
  if not, there is nothing to transfer and stage 2 is reported as such.
- Stage 2: 10k steps, checkpoints 0 (zero-shot), 100, 250, 500, 1k, 2k, 5k, 10k (`--snapshot-at`, since
  eval-every is 1000); P0 runs to 50k, so a point with equal total steps (stage 1 + stage 2) exists. Same easy
  start for every arm (repeat-frac 0.5, first 500 steps; checkpoints 100-500 fall inside it for all arms).
  Same stage-2 data seed in every arm (paired comparison). Report each point and the area under the curve.
- Wiring tests before any run: the stage-1 target at step t is events t..t+3 (0-based; model_fw reads before
  writing event t, model_tf's query at step t attends to START plus t events); assert the query tokens equal
  those events' tokens and that steps past the last event are not valid (today `batch()` marks L+1 steps
  valid, which would train the last step on a dummy target). Leak test: 500 steps on worlds with random
  outcome tables must stay at chance.
- The Alchemy probe is logged during stage 1 as a zero-shot curve, never used to pick checkpoints.
- New probe set without rewards (reward condition none), oracle labels without rewards.
- After stage 2, re-test stage-1 worlds (forgetting).
- 3 seeds if the budget allows, else 2 (stage-a seeds differ by 0.005-0.01); stalls flagged.

## Measures

1. **Post-training cost**: stage-2 steps to reach fixed levels of inferred accuracy and of the cube-specific
   groups below; area under the curve 0-10k.
2. **Before post-training, "does it understand"**: zero-shot Alchemy (checkpoint 0) and the transfer probe
   (5). Zero-shot needs a recall interface the network never trained (no recall questions in stage 1), so a
   low zero-shot recall is expected and not a failure of the concept.
3. **Reference lines**: always-stays; recall + stays; the `27_lookup_solver.py` rules (stage a: 1.00 shown,
   0.626 fixed-not-shown). Set semantics alone should approach the lookup solver with no cube.
   P-cube never saw 8 states or 6 actions; P-graph saw 9.
4. **Solution fingerprint** (his "different angles"): accuracy per derive.py rule. Checked by the reviewer on
   scrambled and twisted worlds: STAYS, UNDO, PSTAY, CNT_S, CNT_P were never wrong there and PAIR holds by
   construction, so those are **set-semantics rules, taught by P-scramble too**. SQUARE failed 150/160 and
   SIDE 385/773 there. **Cube signal = SQUARE, SIDE, ELIM and lookup-unclosed questions**; SQUARE alone could
   mean "moves commute" (grids have that), so a cube is claimed only if P-cube beats P-scramble on SIDE and
   ELIM; otherwise the finding is "commuting moves under set semantics". Count rules depend on dimension (a
   stone is moved by 2, 3 or 4 potions), so CNT transfer would need the dimension inferred.
5. **Transfer probe** (his classification idea): a linear probe on pairs of state representations, trained to
   predict "one edge apart" / Hamming distance on 2- and 4-cube episodes, tested on 3-cube episodes. Family
   classification only on count-matched families (8/6 cube vs scrambled vs other graph), against a probe on
   surface counts alone.
6. Cube in the answers: `14_cube_tests.py`, `18_directions.py`.

## What would mean what

Ladder: P0 < P-random (interface) < P-scramble (set semantics, partners, counts) < P-cube (squares, sides).
- P-cube clearly cheaper in stage 2 than P-scramble on SIDE, ELIM and lookup-unclosed questions: a cube
  concept was loaded in stage 1 and used on the 3-cube it never saw. His "understand first, then use" works
  at this size.
- P-cube ~ P-scramble > P-random: what was loaded is set semantics and local rules.
- P-scramble ~ P-random > P0: only the question interface was loaded.
- Head starts may fade (step 1d: "a head start is not a better end point"): the equal-total-steps point
  against P0 at 50k is reported.
- No arm beyond P-random: this network keeps no reusable structure; next is the diversity sweep, then an
  explicit structure slot (TEM-style g, option 2 of V1_TEM_DESIGN.md).

## Cost (one discrete GPU: RX 9070 XT, cuda:1; cuda:0 is integrated)

Stage a: about 65 min per 20k steps for the 3-read memory with 4 runs sharing the card, at Alchemy lengths.
The memory loops over events one at a time, so 4-cube episodes (longer) cost more; k = 4 targets add a little.
- 2 seeds: stage 1, 4 arms x 2 = 8 runs x 40k, about 5-6 h; stage 2, 8 runs x 10k plus P0 2 x 50k, about
  3 h. About 8-9 h: one long night.
- 3 seeds: about 12-13 h: a night and a morning.
- A timing run at the real lengths first; these are estimates. Round 2 (diversity sweep) only if round 1
  shows a difference.

## Questions for Allen

1. Is "2- and 4-cube shown, 3-cube held out, with a scrambled contrast" indirect enough?
2. Round 1 with 2 seeds (one long night) or 3 seeds (a night and a morning)?

## Blind review of the first draft (2026-12-28 late evening), applied

- P-cube vs grids/rings compared action semantics (stays 0.5 / 0.29-0.42 / 0; STAYS and PAIR hold only under
  set semantics): P-scramble added as the clean contrast.
- "Held out" restated as generalisation across dimension; 2xC grids dropped; SQUARE not cube-specific.
- Stage-a curves cannot serve as P0 (rewards): P0 rerun, new no-reward probe set.
- Reference lines: lookup solver; cube signal = lookup-unclosed questions and ELIM.
- Information matched by determined share; loss normalised per episode.
- Classification probe reworked into a cross-dimension transfer probe.
- One discrete GPU (first draft said two); budgets in steps; 2 seeds; stall flags.
- Adam reset, log-spaced checkpoints with area under the curve, no checkpoint picking on the Alchemy probe,
  forgetting test; P-alch not a ceiling.

## Blind review of the two-stage version (2026-12-28 late evening), applied

- CNT and PAIR hold in scrambled worlds too (reviewer's check: 0 failures for STAYS, UNDO, PSTAY, CNT_S,
  CNT_P; PAIR by construction): cube signal narrowed to SQUARE, SIDE, ELIM, lookup-unclosed; a cube claimed
  only if P-cube beats P-scramble on SIDE and ELIM.
- Adam was not really reset (`--init-from` loads `_opt.pt`): `--fresh-opt` flag.
- Stall risk without recall targets: experiments repeat with probability 0.3 in stage 1; 2k-step stall check.
- Target wiring and masking: asserts and a leak test written into the protocol (the valid mask today marks one
  step too many).
- "Unbiased" holds per step only: stated, targets logged per step and family, per-episode loss normalisation
  added to the code changes.
- Zero-shot and early stage 2 measure the interface: P-random arm added; P0 is a floor only.
- P-cube and P-scramble get identical lengths (not matched on determined share); fixed world mix.
- Too little signal at one target per event: next k = 4 experiments; a gate at the end of stage 1.
- P0 to 50k for an equal-total-steps point; paired stage-2 data seed; checkpoints via `--snapshot-at`;
  3 seeds if affordable; cost recomputed (event loop scales with episode length).

## Code review before round 1 (2026-12-28 late night), applied

No leak found; the post path, eval_gate indexing, per-episode loss and seeding were checked. Fixed: scr2 had duplicate actions in 16% and non-square move graphs in 35% of worlds (now resampled until axes share no matched pair: 0 duplicates, 2000/2000 squares). P-graph families changed to grid3x3, grid3x4, ring7, ring9 (rings 5-9 took 5 of 7 batches with tiny episodes). Unnameable answers are logged (78 of 5206 inferred, 114 of 6346 open). Deviations kept and noted: P-graph lengths use share 0.4, not matched on determined share; the 2k-step stall check is replaced by the 1000-step timing runs (no stall in any arm); the forgetting test is run afterwards from the saved stage-2 weights. The "open" score is expected accuracy (as 50_bind.py), not comparable with stage-a "open" numbers.
