# Round 2D: compress while going forward, open the original when relevant (draft 2, 2026-12-30: draft 1 + blind review)

Builds on round 2C (STEP_POOL_DESIGN.md, AUTONOMOUS_LOG entry 19). Base arm: ink-S-softmax (hard ink, softmax
read, step loss), the best 2C arm. After 2D comes the teacher round (2E, sketched at the end, not built here).

## His idea, recorded by Claude from Allen's own words

- Entry 19's risk (the model barely uses the premises) shows the design has no sequential flavour. When humans
  work on a problem they compact while going forward instead of keeping the full context, perhaps because of
  the brain's limited capacity. Make each step a whole part, and treat the compacted parts as concentrated
  information. Like AGENTS.md rules injected with the prompt every time, have a space for those blocks that is
  not involved in the normal attention weight calculation.
- His correction to Claude's accuracy worry: "the original text is still there, so when its relevant, the model
  can actually go back to the full original context instead of just stick with the compacted information."
- Order he set: compression first, then the teacher.

## Question

If older working is only visible as one compact block per step, with the raw entries still retrievable when a
block is relevant, does the model start to reason in sequence (later steps depending on earlier ones, a wrong
early step mattering more), and what does that cost in accuracy?

## What stays the same as 2C

Data, probe, the fast-weight memory W (the "original text" of the episode: every observed event, always read),
the exam/shown/scratch split, rounds t = 1..10, threshold + urgency writes, hard ink with straight-through, the
branch record, the step loss (0.5), 10k steps, batch 128, lr 1e-3, data seeds 0-2. ink-S-softmax's 2C runs are
the full-context baseline (same code path when compression is off: checked in the smoke test).

## The model (CompressPool, a subclass of InkPool)

A **step** is a round. Shown facts form step 0 (they are also in W). The entries written in round t form step t.

At a read at time tau (round t reads at tau = t; the exam reads at tau = T + 1):
- **Window.** The raw entries of the most recent step that has any entries (per episode) are read as in 2C:
  one softmax over {null, raw entries}.
- **Blocks.** Every earlier non-empty step s is one block: per head, a key and a value pooled from its entries,
  B_s = sum_f a_f e_f with a = softmax over the step's entries of (u . e_f), e_f = embed_fact(stone, potion,
  outcome), plus a learned step-index embedding; K_s = normalize(Wbk B_s), V_s = Wbv B_s.
- **Block channel (his "own space").** A separate softmax over {null, blocks}: w_s. r += gcb * sum_s w_s V_s.
  Blocks do not compete with the raw entries for weight.
- **Open the original (his correction).** Per reader and hop, the block with the largest w_s (summed over heads)
  is opened: its raw entries join the window's softmax with logit + log w_s (the Landmark attention factorisation,
  Mohtashami & Jaggi 2023). Budget: 1 block per reader per hop (3 hops, so up to 3 different steps per read). The
  selection is hard; the gradient reaches the block keys through w_s in the channel and in the opened logits.
- **Rule space (the AGENTS.md slot).** One persistent vector z per episode: z_0 learned, z_t = GRU(B_t, z_{t-1})
  after each round's writes. Read with no attention at all: r += gcz * Wz z at every hop of every read.

## Arms (3 seeds each, ink-S-softmax settings)

| arm | window | blocks | open | rule space |
|---|---|---|---|---|
| full (2C ink-S-softmax, reused) | all entries | - | - | - |
| cmp-win | recent steps (C = 8) | - | - | - |
| cmp | recent steps | own channel | - | - |
| cmp-open | recent steps | own channel | top-1 | - |
| cmp-open-mixed | recent steps | in the same softmax as raw entries | top-1 | - |
| cmp-open-rule | recent steps | own channel | top-1 | yes |

- win vs full: what losing old working costs.
- cmp vs win: what compact blocks give back.
- cmp-open vs cmp: does opening the original recover the rest (his correction)?
- cmp-open vs cmp-open-mixed: does a separate space matter (his AGENTS.md point)?
- cmp-open-rule vs cmp-open: does an always-present summary help?

5 new arms x 3 seeds = 15 runs, 10k steps, 3 in parallel: about 3.5-4 h.

**Pre-registered primary metric:** exam accuracy at closure depth >= 2 (depth >= 3 beside it), last checkpoint,
mean over seeds, paired on the data seed. **Pre-registered sequential test:** T3's derive-premise corruption
(answer changed, target minus control) and T4's earliest-minus-random fix rate, cmp-open vs full.

## Predictions (written before any run)

1. Accuracy: win < cmp < cmp-open <= full.
2. Sequence: in cmp-open, corrupting a derive premise changes the answer more than its control by a clearly
   larger margin than in full (2C: 3.4-5.8% vs 3.0-4.2%), and fixing the earliest wrong step beats fixing a random
   one (2C: no difference for the answer).
3. Opening: the opened block contains a derive premise of the reader more often than a random non-window block.
4. cmp-open-mixed below cmp-open. No prediction for the rule space.

## Tests (58_ink_tests.py runs unchanged on the new arms, plus a new 59 script)

- T1-T4, T7, T8 as 2C.
- **T9 opening.** Per read: which step was opened (age), whether it holds a derive premise of the reader
  (against a random non-window block, same count), and how often the null block wins.
- **T10 what a block holds.** A linear probe, trained on half of the probe episodes and tested on the other half:
  from block B_s and a fact's (stone, potion) query, predict the outcome of each fact written in step s. Report
  per step age. A random-init model of the same arm is the floor.
- **T11 rule space.** Linear probes from z_T to each potion's axis and direction and each stone's corner
  coordinates (truth from the world in the episode), against the same probe on a random-init model. This is the
  cube representation test of entry 18, done on the one vector meant to hold it.

## Risks

- The block pooling may squash a step to whichever entry the pool prefers; T10 shows whether the rest is lost.
- Opening only the top-1 block may lock on step 0 (the shown facts, often the largest step); T9 reports it.
- The step-0 block mixes 10-20 shown facts into one vector; W holds them anyway.

## After this: the teacher (round 2E, sketch only)

His idea: the model needs to know when it is right, but through a teacher with the standard answer, not a
trained self-check; humans also cannot tell when they correct a wrong step or break a right one, and the process
involves understanding why and how each step is derived, not remembering answers. With blocks, a step is a unit
the teacher can mark: "step 3 is wrong: from premises X and Y by rule R it should be Z." Arms by feedback form:
answer only / per-step right or wrong / per-step with the reason / a hint of where to look. Measure which one
lets the model correct itself after the teacher leaves. Designed after 2D's results.

## Review of draft 1 (blind reviewer, given only the design, model_ink.py, the 2C design and entry 19)

Applied in the build (model_cmp.py docstring is the spec):
- **Must-fix 1, the exam's window was round 10's leftovers** (the worst writes, 0.2-0.3 right). Now the window is
  a context window: the most recent whole steps, newest first, while fewer than C = 8 entries are newer. Window
  size is logged per read.
- **Must-fix 2, the sequential test could not pin the cause.** T3/T4 run on every arm (win, cmp, mixed too). The
  margin is reported as a difference and as a ratio (target / control), with the most-gated effect as the
  ceiling. Decision rule, fixed now: "more sequential than full" needs the paired per-seed margin difference
  > 0 in all 3 seeds and a bootstrap 95% CI over items (pooled seeds) that excludes 0. Plus the mediation test
  (T12 below), which the reviewer proposed as the better measure.
- **Must-fix 3, top-1 opening has no signal toward unselected blocks.** At test time, every exam read of the open
  arms is bracketed: model's choice, open nothing, a random block, a size-matched random block, and the oracle
  block (the one holding most of the reader's direct derive premises). Training stays hard top-1 (Gumbel or
  top-2: not now, noted).
- **Must-fix 4, T9's null was not size-matched.** Nulls: a block drawn with probability proportional to its
  entry count, "always step 0", "always the largest block"; plus the per-entry premise rate.

Should-fixes:
- Applied: T12 mediation. Corrupt a premise p of an intermediate written fact m that is itself a direct premise
  of exam fact g. Compare free order (m may change) with m frozen at its clean token. The share of p's effect on
  g that disappears when m is frozen is the mediated share. In the same runs, "later writes changed" is split
  into p's derive descendants vs non-descendants. Run on every arm including full.
- Applied: pooling logits include log beta. Opening: null excluded (if the null beats the best block, nothing
  is opened); round 1 has no blocks; log w_s per head, clamped; T9 reports distinct steps opened over 3 hops.
- Applied: in the mixed arm the block values are scaled by gcb inside the shared softmax; the selection still
  uses the block-only softmax. gcb and gcz init 0.1 (small), so the cmp arms start near cmp-win.
- Applied: T10 is a bilinear probe (B_s^T A q) with the written token as target, stratified by step size, with
  the floor from blocks of shuffled episodes (same query, another episode's block).
- Applied: T11 on the 2000-episode probe, symmetry-invariant pair targets (two potions on the same axis; two
  stones' Hamming distance), floors: z from a shuffled episode, and z of a random-init model.
- Applied: step 0 enters the GRU at the first read. Parameter counts: full / cmp-win 584,592; cmp, cmp-open,
  cmp-open-mixed 618,904 (+6%); cmp-open-rule 734,492 (+26%). The rule arm's extra capacity is a confound; a
  running-mean-z control is noted, not run.
- Partly: the opened block can flip under T3/T4 corruption. T12 logs whether the exam read's opened block
  changed; forcing the clean selection is done at the exam read only (the rounds' selections stay free).
- Checked: the reused full baseline. Data come from the numpy stream seeded by the run seed, untouched by the new
  modules (created after the base ones, so base inits are the same). With compression off, CompressPool equals
  InkPool exactly (difference 0.0 for exam and step logits, overrides and W-only).

Notes taken: report the ink-removed (W-only) drop, writes per round and step sizes per arm beside every T3/T4
comparison, and the window age. Measured cost: 0.15-0.19 s per step alone (2C: 0.17), so about the 2C budget.
Stated in advance: with 2C's seed spread, a gap under about 3 points between two 2D arms stays unresolved.
