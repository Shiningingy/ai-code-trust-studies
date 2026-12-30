# Round 2C design: the ink pool (one step at a time, every step readable, keep the branches, go back)

Status: design draft 3, 2026-12-30 ~03:45, written by Claude on Allen's go ("sure, go ahead, i need to get
my 20watt model some rest, the night is yours to play the show"). Draft 2 had a blind review, applied (see
the end). Draft 3 follows his two objections to draft 2 (below). Builds on round 2A (POOL_PROCESS_DESIGN.md,
model_pool.py) and on AUTONOMOUS_LOG entries 17-18.

## His ideas behind it (recorded by Claude from Allen's own words, 2026-12-30)

- After entry 18 (the 2A model votes in parallel and does not run derive's chain): "actually we are
  approaching something like attention or COT. we need a step as internal result and the final one is
  actually derived base on perivous results."
- His decision: "how human work currently is somehow a good reference, despite model do have advantage on
  remember things, but people also put higher standard on models as well." The context window is the
  model's problem: in a very long session it misses things from early on. "so i do think we still work on
  the step by step and trying to see how to interprete each step and if model can correct errors. as
  Alchemy is small and easy but if we are facing a wide task even corss-fields, this may help."
- Against softmax (draft 2's read): "softmax is something will lost trace". When the answer at step tn is
  wrong, he goes back through t-1 to step 1. The logic from t0 to tn may be right, and the error may be
  that he took the wrong direction at t0: "the chain itself is good, but the method at beginning is wrong.
  so if we use the softmax, we only got the trace itself, but what's other possibilites at each step? its
  something unknow, and how can we explore other branches if we dont know what exsiting there when we make
  choice?"
- Claude's reading, which he accepted: the loss is not softmax's output (a full distribution) but keeping
  only the chosen value (a hard write) or blending the options into one vector (a soft write). So every
  decision point keeps a branch record: the top candidates and their confidence.
- Biology Claude offered (his question "how brain make such a decision from multiple choices?"):
  - Choosing when to commit: evidence accumulates to a threshold (LIP; Shadlen & Newsome 2001, Roitman &
    Shadlen 2002, Gold & Shadlen 2007), with competing accumulators (Usher & McClelland 2001). The bound
    falls with time, an urgency signal (Churchland et al. 2008, Cisek et al. 2009).
  - Keeping branches: hippocampal sequences sweep down each arm at a choice point (Johnson & Redish 2007)
    and cycle between possible futures (Kay et al. 2020). Frontopolar cortex monitors two or three
    alternative strategies and switches when the current one fails (Donoso, Collins & Koechlin 2014).
    Orbitofrontal and prefrontal cortex code hypothetical outcomes (Abe & Lee 2011).

## What we know already (entries 17-18)

- 2A's pool rewrites all 48 entries in pencil every round. Rounds help a lot (inferred 0.81 to 0.90
  outcome-only, 0.95 step-supervised). But they do it as a broad parallel vote: each question reads all 47
  other guesses.
- derive's derivation tree is neither enough nor needed. Corrupting it whole moves the answer about 1% of
  the time. 2A's scratch read is a linear β-weighted average, so it can only vote.
- W, read in 3 hops, answers most derive-reachable questions alone (0.90-0.92). At closure depth 3 or more
  it gets 0.71-0.75, and that is where the working can matter.

## The mechanism

After the cut (one random cut per sample, as in 2A; W frozen at the cut):

- **Exam and scratch.** An exam set E of 8 facts among those not shown. Every other fact is scratch.
- **Givens.** Shown scratch facts are written at round 0 as their true outcome token, with gate strength 1.
- **The read (main: sigmoid gates, no competition, no normalisation).**
  - Inside each of the 3 hops, a reader adds Σ_f g_f v_f to the W read, with
    g_f = β_f · σ(s_h · cos(q, k_f) + b_h).
  - s_h and b_h are learned per head; b starts at -3, so most gates start closed.
  - Keys and values come from 2A's `embed_fact`.
  - Each entry is switched on or off on its own evidence. Nothing forces the gates to sum to one, so a
    reader with nothing relevant reads nothing.
  - Contrast arm, the softmax read: g_f ∝ β_f exp(s_h cos), with a null entry.
- **Writing: evidence to a threshold, with urgency.**
  - Rounds t = 1..10. Every unwritten non-shown scratch fact reads W + ink.
  - Those whose max probability reaches θ_t are written. θ_t falls linearly from 0.9 at t = 1 to 0 at t = 10,
    so everything is written by round 10.
  - The rule is fixed: no selection is learned, and the choice carries no gradient.
  - Easy facts are written early, many at once. Hard ones wait.
- **Ink content (main: hard).** The argmax stone's embedding, with β = max probability **detached**, so no
  gradient path runs through a write: a token, as in CoT. Contrast arm, soft ink: the probability-weighted
  stone embedding, with β keeping its gradient. That is the "blended options" write.
- **Branch record (his point).** Every write also stores its top 3 stones and their probabilities, and the
  round it was written in. The record is not read by the model; it is what going back uses.
- **Pencil (the control for commitment).** The same 10 rounds and the same read, but every non-shown
  scratch entry is rewritten (soft) each round from its latest readout, as in 2A.
- **The answer.** After round 10, every exam fact reads W + ink once, and that read is its answer.

## Arms (data stream identical across arms; 20k steps; per-event loss kept; seeds below)

| arm | scratch | read | loss after the cut | seeds |
|---|---|---|---|---|
| pencil-O | rewritten every round, soft | sigmoid | exam CE | 3 |
| ink-O | ink, hard | sigmoid | exam CE | 3 |
| pencil-S | rewritten every round, soft | sigmoid | exam CE + 0.5 x step CE | 3 |
| ink-S | ink, hard | sigmoid | exam CE + 0.5 x step CE | 3 |
| pencil-th-S | appears by threshold, then rewritten every round, soft | sigmoid | exam CE + 0.5 x step CE | 3 |
| ink-soft-S | ink, soft | sigmoid | exam CE + 0.5 x step CE | 3 |
| ink-S-softmax | ink, hard | softmax + null | exam CE + 0.5 x step CE | 3 |

(Table as built, after the draft-3 review: 7 arms x 3 seeds. Hard writes are straight-through, β detached. θ_t
runs from 0.9 at t = 1 to 0.2 at t = 9, and round 10 writes the rest. The read has a learned scale gc.)

- Step CE: the mean over the batch's derive-reachable non-shown scratch facts, against the truth. In ink
  arms it is taken at the round each fact is written; in pencil arms at the last round. Open facts get no
  step loss.
- In ink-O the writes get no direct gradient. But scratch readouts and exam reads are the same function (a
  fact query reading W + ink), so exam CE still trains how steps are made. This is CoT with outcome
  supervision only.
- Comparisons:
  - **ink vs pencil (O and S): does commitment change anything?** The rounds and reads are matched.
  - ink-soft-S vs ink-S: explicit choices against blended ones.
  - ink-S-softmax vs ink-S: the read.
- Compare within 2C only.
- Cost is measured in the smoke test before the queue is fixed. The minor arms got 2 seeds to fit the
  night.

**Pre-registered primary metric:** exam accuracy on facts at closure depth 2 or more, last checkpoint, mean
over seeds, with depth 3 or more beside it. Every checkpoint also gets the W-only exam read (ink removed).

## Tests

All tests run after the last event. T1, T2 and T5 use probe_norew_300. T3, T4, T7 and T8 also use a larger
probe (2000 episodes, new seed, truth and derive only) and the 10k snapshots. Minimum 200 items per arm, or
the result is reported as unresolved.

At test time every non-shown fact is an exam question once. Per episode, the non-shown facts are split
into groups of 8 (fixed seed). A short last group is filled up with facts already examined, which are not
scored.

- **T1 accuracy.** Exam answers by group (closure depth, ELIM, open), the written values, and the W-only
  exam read.
- **T2 order.** Non-shown facts only. Rank correlation between write round and closure depth. "Chain-valid"
  share: written facts whose derive premises were written earlier (shown premises count as round 0).
- **T3 does a step matter?**
  - Corrupt one written entry with a wrong stone at the same β: the entry g's exam read gated most, and
    separately a derive premise of g.
  - Control: an unrelated written entry from the same round.
  - The order is either frozen (the clean run's write rounds) or free.
  - Measured: exam answers that change, and later writes that change (the error spreading).
- **T4 his first-wrong-step correction.**
  - Items: wrong exam answers with a wrong written entry in the derivation tree.
  - Replace the earliest wrong one (by write round, then closure depth, then index) with the truth, and
    rerun. Up to 3 times, with the order frozen and free.
  - Measured: the share made right, and the cascade.
  - Contrasts from the same set: a random wrong entry, and the last one.
- **T7 where is the wrong turn? (his t0 question).**
  - For each wrong exam answer, flip each written non-shown step in turn to its recorded second choice, and
    rerun (order free). Which flips make the answer right?
  - Reported:
    - the share of wrong answers that one flip fixes;
    - where the fixing flips sit: early, middle or late by write round, and inside or outside derive's
      tree;
    - whether the truth was among the recorded top 3 at the wrong steps (are 3 branches enough?).
- **T8 going back.**
  - Strategies, each try flipping one step to its second choice (the previous try reverted), up to 10 tries,
    stopping when the answer is right (the truth is used only to stop and score):
    - earliest first (his);
    - most hesitant first (the smallest gap between first and second choice);
    - last first;
    - random.
  - Measured: success rate and mean tries.
  - Also: does the exam answer's own confidence flag the wrong answers (AUROC)? Without the truth, that is
    what would trigger going back.
- **T5 a readable trace.** For three episodes, the steps in order: "round t: stone s + potion p -> stone o
  (2nd: o2, p2), gated mostly from ...", with the share of gated entries that are derive premises.

## Decisions (Claude's, his to change)

1. The writing threshold θ_t runs linearly from 0.9 to 0 over 10 rounds.
2. Sigmoid read as the main read (his objection to softmax); softmax only as a contrast arm.
3. Three branches kept per write: the frontopolar "two or three alternatives".
4. Hard ink as the main write, so branches are distinct choices.
5. 8 exam questions per sample; shown facts written at round 0 as their true tokens.

## Later variants (not in this round)

- **The context window (his point):** the ink holds only the last C writes.
- **A learned going-back policy:** which step to revisit, trained with reinforcement learning, after T8
  shows which simple strategy works.
- **Trained self-checking**, and teacher forcing from derive's order.
- **Scale:** the 4-cube family (HYPERCUBE_FAMILY_DESIGN.md).

## Review of draft 1 (blind design review, 2026-12-30), applied in drafts 2 and 3

- Must-fix 1, rounds confounded with commitment: pencil arms with the same 10 rounds and the same read.
- Must-fix 2: 3 seeds for the main arms, paired on the data seed, with the primary metric pre-registered
  and the W-only read per checkpoint.
- Must-fix 3, the hard arm's gradient path through β: β detached.
- Must-fix 4, order changes confound spreading: frozen and free order in T3/T4.
- Must-fix 5, too few items: larger probe, 10k snapshots, minimum 200 items.
- Should-fix, the answer as one linear vote: draft 2 used softmax; draft 3 uses sigmoid gates (his
  objection), which can also rest on a few entries, with softmax as a contrast.
- Should-fixes on shown facts (round 0), test groups (filled up), T3 controls (same write round), T4's
  "earliest wrong" (defined), and exam facts inside trees (logged): applied.

## Review of draft 3 (blind design review, 2026-12-30 ~04:00): applied in the build

- **Must-fix 1: ink vs pencil was confounded four ways** (freezing, visibility, hard vs soft, gradient).
  - Added the arm **pencil-th-S**: entries become visible by the same threshold rule as ink, but stay
    rewritable (soft) every round.
  - The S chain now changes one thing per step:
    - pencil-S to pencil-th-S: visibility;
    - pencil-th-S to ink-soft-S: freezing, the commitment question proper;
    - ink-soft-S to ink-S: hard vs soft.
  - **All 7 arms get 3 seeds (21 runs).** The smoke test measured 0.14 s per step, the same as 2A, so it
    fits.
- **Must-fix 2: in ink-O nothing assigned credit to a write.** Hard writes are now **straight-through**:
  the forward pass uses the argmax stone's embedding, the backward pass the gradient of the soft embedding.
  β stays detached. The write is still a token, but it gets credit.
- **Must-fix 3: T7/T8 need null baselines.** Added to T7: the same step flipped to a random stone outside
  its top 2. Added to T8: a "random step + random stone" strategy. For each fixing flip, the test also
  reports whether the flipped step went from wrong to right, or from right to wrong ("right for the wrong
  reason").
- Should-fix, the unnormalised sigmoid sum: a learned constant read scale gc per head, init 1/8. It does
  not depend on the number of entries, so there is still no competition. At init the scratch read is
  0.33-0.94 of the W read, rising over the rounds.
- Should-fix, gate sharpness: gs starts at 10.
- Should-fix, threshold degeneracy: θ_t now falls linearly from 0.9 at t = 1 to 0.2 at t = 9, and round 10
  writes the rest.
- Should-fix, calibration drives the schedule: the tests report write accuracy by round, writes per round,
  and the ECE of the scratch readouts.
- Should-fix, T7 defined:
  - a rerun is a full rerun with the flipped entry overridden, which equals keeping the earlier writes,
    since the run is deterministic;
  - the flipped entry keeps its original β;
  - inside vs outside the tree is normalised per flip;
  - results are also stratified by the gap between first and second choice.
- Should-fix, T8 defined:
  - the candidates are every written non-shown step;
  - "earliest" breaks ties by the smallest gap;
  - random uses 3 draws per item.
- Nice-to-have, adopted:
  - a T8 variant that stops on the exam confidence instead of the truth;
  - the primary metric also for exam facts whose derive premises are not exam facts.

## Code review of the build (2026-12-30 ~03:50)

- No correctness bug. The reviewer checked by script:
  - readability per round in all 7 arms;
  - shown and exam handling;
  - the threshold;
  - frozen order reproducing the clean run exactly;
  - identical data and init across arms;
  - fy indexing;
  - every non-shown probe fact scored exactly once.
- Must-fix: the trainer did not log the W-only exam read at each eval. The queue was stopped about 6 minutes
  in, the fix and the logging of per-round write counts and gc were added, and all 21 runs were restarted
  at 03:53.
- Should-fix, an override in soft arms also hardens the entry. T7 now has an "own token" null for soft arms;
  T3's control is hardened the same way.
- Should-fix, pencil-th-S vs ink-soft-S also moves where the step loss lands and where the branch is
  recorded (last round vs write round). Noted; read that contrast with it in mind.
- Note: "T51 open" in eval_exam scores a hit on the sampled truth, not the posterior probability used in
  51/54. Unbiased but noisier, so it is not placed beside earlier rounds.

## Compute change (2026-12-30 ~04:10)

- At 20k steps the plan did not fit one night. One step takes 0.17 s alone on the GPU (10 rounds x 3 hops
  launch many small kernels). With 5-6 processes in parallel, the aggregate throughput fell below one
  process alone. 21 runs x 20k steps would have taken 20+ hours.
- Changed to **10k steps** per run, a snapshot at 5k (the "weaker checkpoint" for the item counts of
  T3/T4/T7/T8), and 3 runs in parallel (about 43 min per run).
- Seeds 0 and 1 of all 7 arms run first (14 runs, about 3.6 h). Seed 2 of all arms is chained after them.
- Comparisons stay within 2C, all at the same step count.

## Exploratory arm added after the results (2026-12-30 ~08:10, not pre-registered)

- Seeds 0-1 put ink-S-softmax first on the primary metric (0.922 vs ink-S 0.862). The training logs show a
  confound: in every sigmoid arm the gate parameters stayed near their init (gs ~8-10, gb ~-2.3 to -4.1),
  while the softmax arm moved its scale from 10 to 3-7, a wider read.
- Added **ink-S-sig5**: ink-S with a wider initial gate, gs 5 and gb -1.5 (the same cos cut, 0.3). Only the
  init changes (InkPool gs0/gb0; the 7 planned arms build exactly as before, checked). Seeds 0 and 1, 10k
  steps, the same tests, written to output/stage_a/ink/tests_sig5/ so the two test runs cannot overwrite each
  other's json.
- It answers one question only: is the sigmoid deficit the init? It is reported apart from the
  pre-registered comparison.
