# Round 2C design: the ink pool (one step at a time, every step readable, can errors be corrected?)

Status: design draft 2, 2026-12-30, written by Claude after Allen chose the step-by-step direction. Draft
1 had a blind review; every must-fix and should-fix is applied (see "Review of draft 1" at the end). Not
built. Builds on round 2A (POOL_PROCESS_DESIGN.md, model_pool.py) and on AUTONOMOUS_LOG entries 17-18.

## His ideas behind it (recorded by Claude from Allen's own words, 2026-12-30)

- After entry 18 (the 2A model votes in parallel and does not run derive's chain): "actually we are
  approaching something like attention or COT. we need a step as internal result and the final one is
  actually derived base on perivous results."
- He asked whether he was too narrow on the sequential view, "as human obviously cannot remember all 48
  facts at once, but the model can and draft on them?"
- His decision: "how human work currently is somehow a good reference, despite model do have advantage on
  remember things, but people also put higher standard on models as well." The context window is the
  model's problem: in a very long session it misses things from early on, and people want that solved.
  "so i do think we still work on the step by step and trying to see how to interprete each step and if
  model can correct errors. as Alchemy is small and easy but if we are facing a wide task even corss-fields,
  this may help."

## What we know already (entries 17-18)

- 2A's pool rewrites all 48 entries in pencil every round. Rounds help a lot (inferred 0.81 to 0.90
  outcome-only, 0.95 step-supervised). But they do it as a broad parallel vote: each question reads all 47
  other guesses, with the most weight on facts that share its potion or its stone.
- derive's derivation tree is neither enough nor needed. Corrupting the whole tree with a coherent wrong
  world moves the answer about 1% of the time.
- W, read in 3 hops, answers most derive-reachable questions alone (0.90-0.92). Only at closure depth 3 or
  more (0.71-0.75) is there room for the working to matter.

What CoT has that 2A lacks (Claude's reading):
1. Commitment: a written step is not rewritten.
2. One step at a time.
3. A sharp read: softmax attention can rest on a few earlier steps.

2A's scratch read is a linear β-weighted sum over every entry, so it can only vote. Continuous "thinking"
without commitment tends to keep several candidates at once (Coconut, Hao et al. 2024, found
breadth-first search in continuous thoughts), which matches the vote we measured.

## The mechanism

After the cut (as in 2A, one random cut per sample, W frozen at the cut):

- **Exam and scratch.** Draw an exam set E of 8 facts among those not shown. The other facts are scratch.
- **Givens first.** Shown scratch facts are written at round 0 in every arm, as their true outcome token
  with β = 1 ("copy what you were given onto the paper"). No step is spent on them.
- **The ink read (new in 2C, all arms).** A reader's scratch term is a β-weighted softmax attention over
  the written entries, per head: weight_f ∝ β_f · exp(s_h · cos(q, k_f)), with a learned scale s_h and a
  null entry (logit 0, value 0), so the reader can also attend to nothing. It is added to the W read inside
  each of the 3 hops, as in 2A. Keys and values come from 2A's `embed_fact`. Unlike 2A's linear sum, this
  read can rest on one or two entries, so a single step can carry an answer if the model learns to use it
  that way.
- **A step (rounds t = 1..10).** Every unwritten non-shown scratch fact reads W + ink. In the ink arms, the
  k with the highest max probability are written and never change ("most sure first", a fixed rule:
  nothing discrete is learned; the selection carries no gradient, the content does). When nothing is left,
  the remaining rounds are idle. Every multi-round arm runs exactly 10 rounds, so the number of reads is
  matched.
- **Ink content.** Soft: the probability-weighted stone embedding, with β = max probability; the gradient
  flows back into the readout that wrote it. Hard: the argmax stone's embedding with β = max probability
  **detached**, so no gradient path runs through a hard commit (a token, as in CoT).
- **Pencil (the control for commitment).** The same 10 rounds, but every non-shown scratch entry is
  rewritten each round from its latest readout, as in 2A.
- **The answer.** After round 10, every exam fact reads W + ink once. That read is its answer. A scratch
  fact's answer is its written value.

## Arms (3 seeds each, paired on the data seed; data stream identical across arms; 20k steps; per-event loss kept)

| arm | rounds | scratch | loss after the cut |
|---|---|---|---|
| P-O | 1 | everything written once from the W-only read (soft) | CE on the 8 exam answers |
| pencil-O | 10 | rewritten every round (soft) | exam CE |
| K4-O | 10 | ink, 4 per round, soft | exam CE |
| pencil-S | 10 | rewritten every round (soft) | exam CE + 0.5 x step CE |
| K4-S | 10 | ink, 4 per round, soft | exam CE + 0.5 x step CE |
| K4-hard-S | 10 | ink, 4 per round, hard (β detached) | exam CE + 0.5 x step CE |

- Step CE: the mean over the batch's derive-reachable non-shown scratch facts, against the truth. In ink
  arms it is taken at the round each fact is written; in pencil arms at the last round. Open facts get no
  step loss.
- Comparisons:
  - pencil-O vs P-O: the rounds question (expected to repeat 2A);
  - **K4-O vs pencil-O: the commitment question**, with outcome supervision only;
  - K4-S vs pencil-S: the same with supervised steps;
  - K4-hard-S vs K4-S: a token-like commitment.
- Compare within 2C only. 2A had 48 cut targets per sample; 2C has 8 exam targets.
- Cost: P-O is fast. The 15 ten-round runs take about 1.7-2 h each, so all 18 runs take about 7-8 h on the
  GPU, 4 at a time. Gradient norms are logged, because soft backprop runs about 30 hops deep.

**Pre-registered primary metric:** exam accuracy on facts at closure depth 2 or more, last checkpoint, mean
over 3 seeds, with depth 3 or more reported beside it. Every checkpoint also gets the W-only exam read (ink
removed), so whether the ink is used is measured, not assumed.

## Tests

Tests run on probe_norew_300. T3 and T4 also run on a larger probe (2000 episodes, new seed, truth and
derive only) and on the 10k snapshots, to have enough items. Minimum: 200 items per arm, or the result is
reported as unresolved, decided before reading any result.

At test time every non-shown fact is an exam question once. Per episode, the non-shown facts are split
into groups of 8 (fixed seed). A short last group is filled up to 8 with facts already examined, which are
not scored, so the scratch size and the 10 rounds match training. The test also logs how often an exam
fact lies inside another exam fact's derivation tree, which can cut a chain.

- **T1 accuracy.** Exam answers by group (by closure depth, ELIM, open), the written scratch values, and
  the W-only exam read.
- **T2 order.** Non-shown facts only. Rank correlation between write round and closure depth. "Chain-valid"
  share: written facts whose derive premises were already written. Shown premises count as written at
  round 0.
- **T3 does a step matter?**
  - Item: an exam question g. Corrupt one written entry with a wrong stone at the same β: the entry g reads
    most, and separately a derive premise of g if one is written. Control: an unrelated written entry
    matched on write round and β. For soft ink, also replace the entry by the one-hot right stone at the
    same β, to separate "hardened" from "wrong".
  - Each intervention runs twice: the clean run's write order frozen, and the order free (recomputed).
  - Measured: exam answers that change, later entries that change (the error spreading), and each
    corrupted entry's attention weight when read.
  - Compared within 2C (P-O, pencil, K4) at matched β.
- **T4 his first-wrong-step correction.**
  - Item: a wrong exam answer with a wrong written entry in its derivation tree.
  - "Earliest wrong" = in the tree, by write round, then closure depth, then index (as
    pool_common.first_wrong). Replace it with the truth and rerun, up to 3 times, with the order frozen
    and free.
  - Measured: the share made right, and the cascade (other wrong entries fixed without being touched).
  - Contrasts from the same set: a random wrong entry, and the last one.
- **T5 a readable trace.** For each written fact, the entries it attended to most, and the share of them
  that are derive premises. Three example traces printed as steps: "round t: stone s + potion p -> stone o,
  read mostly from ...".
- **T6 can the model check its own work?** Inference only. After round 10, each written fact re-reads
  W + ink without its own entry and overwrites where its answer differs and its confidence is higher.
  Control: simply exam-read every scratch fact with the full ink. Confidence rises with more ink anyway, so
  the control tells "review" from "more context". Measured: wrong entries caught, right entries broken, and
  exam answers after the review.

## Decisions (Claude's recommendation first; his to change)

1. k = 4: between the parallel control and full sequence, near half a working-memory span. A sweep over k
   in {1, 2, 8} comes later.
2. Selection by confidence, a fixed rule. A learned selection needs RL or straight-through and is a later
   variant.
3. 8 exam questions per sample, uniform over the facts not shown.
4. The softmax ink read in every 2C arm. This departs from 2A on purpose: with a linear read, the final
   answer can only vote over the entries, so T3 would be near null by construction.
5. Shown facts written at round 0 as their true tokens.

## Later variants (not in this round)

- **The context window (his point).** The ink holds only the last C writes (C = 8, say). Earlier steps
  fall out, as early turns do in a long session. Does the model still answer, and what does it lose? Also
  a version where it may re-derive a lost step. The reviewer suggested it as an arm now, since it forces
  the answer onto a few steps. Kept for the next round, to see first whether the softmax read alone makes
  steps matter.
- **Trained self-checking**, if T6 shows the untrained review helps.
- **Teacher forcing from derive's order** (CoT-style supervision of the chain, with scheduled sampling).
- **Exam questions as the last steps:** an exam fact commits when it is most sure, instead of a separate
  final read.
- **Scale.** The 4-cube family (HYPERCUBE_FAMILY_DESIGN.md): 16 stones, 8 potions, 128 facts, where a
  parallel vote may stop being enough.

## Review of draft 1 (blind design review, 2026-12-30): what changed

- Must-fix 1, rounds confounded with commitment: added the pencil arms (10 rounds, rewritten every round).
- Must-fix 2, two seeds too few: 3 seeds, paired, with a pre-registered primary metric at closure depth 2
  or more, and the W-only exam read per checkpoint.
- Must-fix 3, the hard arm kept a gradient path through β: β is detached in the hard arm.
- Must-fix 4, reruns confound error spreading with a changed order: every T3/T4 intervention runs with the
  order frozen and free.
- Must-fix 5, too few T4 items: added the larger probe and the 10k snapshots, with a minimum of 200 items
  fixed in advance.
- Should-fix, the exam answer is still one linear vote: the softmax ink read with a null entry (decision 4).
  The window cap is kept for the next round.
- Should-fix, shown facts committing first: written at round 0 as givens. T2 counts non-shown facts only.
- Should-fix, the 2A comparison point does not carry over: T3 compared within 2C at matched β, with each
  corrupted entry's attention weight reported.
- Should-fix, unmatched T3 control: matched on write round and β, plus a one-hot right-stone replacement
  for soft ink.
- Should-fix, short test groups: filled up with already examined, unscored facts.
- Should-fix, T4's "earliest wrong" undefined: defined as in pool_common.first_wrong, with contrasts from
  the same set.
- Should-fix, exam facts inside other exam facts' trees: logged.
- Nice-to-have: the T6 control, comparisons within 2C only, and gradient-norm logging, all added.
