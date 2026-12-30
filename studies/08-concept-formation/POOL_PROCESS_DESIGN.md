# Round 2A design: the process inside the pool (thinking rounds, evidence, correcting a wrong step)

Status: design draft 2, 2026-12-29, written by Claude on Allen's go ("Sure, you can proceed with that").
Not built. A blind review comes next. Round 2B (the language views) is MULTIVIEW_LANGUAGE_DESIGN.md. Its
first blind review is recorded there; the fixes are applied in that file's "Draft 2 changes" section.

## His ideas behind it (recorded by Claude from Allen's own words, 2026-12-29)

- The process belongs inside the pool: "the resonable place is the Pool right? as its something internal
  and natually sequencial. but how can we derive interprate this?"
- Normalisation (softmax summing to one, LayerNorm) throws away how confident each step was. He asked
  whether brain cells work that way, and whether combined waves could be separated again by a transform.
  Claude's answer: the brain normalises too (divisive normalisation, Carandini & Heeger 2012), but the
  total activity carries confidence; waves keep phase (which) and amplitude (how much). This gives the
  phase pool, a later variant (see the end of this file).
- "I don't know" should not be a hand-made output class: "if we manually put a unknown there, it is not
  the case that the model asking the result."
- Correct the process, not only the answer: "if we find one process is wrong, can we somehow making the
  model follow the correct process? Like we apply the loss function in a middle step instead, and we only
  correct what was wrong before. And by doing that, can the model actually be steered to the right
  answer?"
- His scaling rule: get the baseline working first, then scale.

## What we know already

- The 3-read delta memory `fw-delta-h3` is the pool of 12-13. Each event writes v kᵀ into a matrix W with
  strength β. Keys and queries are L2-normalised (`F.normalize`), and LayerNorm comes before every read.
  The network answers after every event with a fixed number of reads, with no extra thinking.
- In v1.0, replay of 10 rounds raised soft BP's inferred accuracy from 0.58 to 0.73. Repeated settling
  helps a local learner.
- Step 2a (Entry 8): writing derive.py proofs as tokens competed with the answers. The lines worked as a
  scratchpad, and the final answer followed its own last line only 34-39% of the time.
- Entries 15-16: the probability of a right answer can be low (P-random says "stays" with p about 0.34),
  so confidence alone does not show whether there was reasoning. Premise ablation does.
- Decision 4 of stage a: the network is never trained to say "unknown". Its confidence is read
  (15_knows_what_it_knows), and asking = testing its most uncertain pair (16_asking). Only the step-2a
  translator had a dedicated NOPROOF path.
- derive.closure on the 300 probe episodes: of the derived facts, 1822 come in round 1, 582 in round 2,
  251 in round 3, 160 in round 4, 54 in round 5, and 19 in rounds 6-8. Six rounds cover 99.3%.

## The model: a pool that thinks in rounds and writes its own conclusions back

After the events of an episode, the pool runs R = 6 thinking rounds. Each round:
1. **Read.** All 48 fact queries (stone, potion) are read from W as now, giving one state per fact and
   a readout per fact.
2. **Write back.** Each fact is written into W again, as if it were an experiment. It uses the same event
   embedding, key and value functions as real experiments (stone s, potion p, outcome = the readout's
   probability-weighted stone embedding), with a write strength β from the fact's confidence. So a fact
   concluded in round r is in the pool for round r+1, like derive.closure's loop: SQUARE needs moves
   that UNDO produced one round earlier.

Every round has a readout, so every round can be inspected and every round can be given a loss. That is
the "middle step" he asks for, inside the pool rather than as written words.

**Evidence instead of probabilities (his normalisation point).**
- Readout per fact: Dirichlet evidence α = softplus(z) ≥ 0 over the 24 stone tokens.
- Answer = α / S, where S = Σα is the total evidence.
- S is kept, not normalised away: it is the step's confidence.
- Write strength β = S / (S + c): a fact with little evidence writes weakly.
- Loss: the evidential loss (expected cross-entropy under the Dirichlet, plus an annealed KL term that
  shrinks evidence on wrong stones; Sensoy et al. 2018, cited from memory).
- "I don't know" is then low S, which needs no output class. On open questions the right stone differs
  between worlds that look the same, so the loss can only be lowered by keeping S small there. Whether a
  network learns this is a measured result, not an assumption (risk 3).
- Capped by construction (β ≤ 1; S enters the write only through β), so repeated paths cannot blow it up.
- The softmax arm keeps the plain answer head and β from a sigmoid, as now.

## Arms (3 seeds each, same data seeds, Alchemy training as stage a: rewards none, targets = true outcomes)

| arm | rounds | loss | question |
|---|---|---|---|
| R0 | 0 (the current model) | answers after every event | baseline |
| O | 6 | answers after every event + final-round answers at one random cut per episode | do rounds help on their own (outcome supervision)? |
| S-all | 6 | O + every round r: the facts derive.closure has by round r get their answer as target; facts not yet derived get no target (softmax) | does teaching every step help? |
| S-wrong (his) | 6 | O + every round r: loss only on facts derived by round r whose readout is wrong (argmax ≠ derive's answer) | does correcting only the wrong steps help, and steer? |
| E-wrong | 6, evidence readout | S-wrong with Dirichlet evidence; facts not yet derived get the KL term toward no evidence ("not yet known") | does keeping confidence change the process? |

- Round targets use the facts derivable from the experiments shown up to the cut. The oracle is never run
  in training; closure is precomputed per episode prefix on the CPU.
- ELIM facts (certain, no short chain) get only the final outcome loss in every arm.
- Same total steps. Every arm gets the per-event answer loss of R0, so arms differ only in the rounds and
  the round losses. Round losses are averaged per round and then weighted 0.5 in total, so they cannot take
  over (step 2a lesson).

## Tests (probe_norew_300; nothing chosen on the probe)

1. **Answers**, as in 51_transfer: inferred, lookup-unclosed, the per-rule groups, ELIM, and open as
   expected accuracy, after R0's single read and after each round.
2. **Chain or settling** (his "how can we interpret this"). Per round r, the accuracy of the facts grouped
   by derivation depth d.
   - Chain: facts of depth d become right at round about d, and not before.
   - Settling: all depths rise together, round after round.
   - ELIM facts: when do they become right, if ever?
   - In S-all and S-wrong the chain is taught. In O it can only appear by itself. O is the arm where a
     chain would be a finding.
3. **Does the answer follow the process (steering, his last question)?** Test time, no training.
   - **Fix:** take a question whose final answer is wrong while derive has a derivation. At the earliest
     round where a premise of that derivation is wrong in the readout, write the correct fact into the pool
     with β = 1, the way an experiment is written. Then run the remaining rounds. Is the final answer now
     right?
   - **Control:** write a correct but unrelated fact (not in the question's derivation) the same way.
   - **Negative control:** write a wrong value for the premise.
   - Steerability = (fix − control) right-rate, and (control − negative) for the drop.
   - If the answer follows the corrected step, the process is causal. If not, the rounds are decoration and
     the answer comes by another route (as step 2a's 34-39%).
4. **Premise dependence** (53_premise_ablation) on the final answers of every arm.
5. **Knowing it doesn't know**, without a class: AUROC of confidence (S in E-wrong, max probability
   elsewhere) separating inferred from open questions, per round (15_knows_what_it_knows).
6. **Asking**, without a class: 16_asking with "test the pair of lowest evidence" (E-wrong) or "highest
   entropy" (others): experiments needed until the oracle is certain, against random 11.9, oracle-greedy
   8.2 and the floor 6.4 (step 2 numbers; recomputed on this probe).

## What would mean what

- O > R0: thinking rounds help without any process teaching (settling, as v1.0 replay).
- S-wrong ≥ S-all on answers, with less constraint: correcting only wrong steps is enough. His exam
  analogy: mark the wrong line, leave the right ones.
- S-wrong steerable and O not: teaching the steps makes the answer depend on them. That is the condition for
  "steer to the right answer by fixing a step".
- Steering works in O too: the network built a causal chain on its own.
- E-wrong separates inferred from open better than the softmax arms: keeping confidence gives "I don't
  know" for free.
- A round arm worse than R0 on ELIM: teaching chains costs the global part, as step 2a found (the direct
  head was far better where no chain exists).

## Risks

1. **Write-back loops amplify errors.** A wrong fact written in round 1 feeds round 2. This is exactly what
   the steering test measures, but it can also stall training. Watch per-round accuracy. If round 6 is
   worse than round 1 in O, lower β or use fewer rounds.
2. **Teaching derive's order may fight the network's own order** (step 2a). S-wrong is the milder form, and
   O shows the network's own order.
3. **Evidential losses have known failure modes**: evidence that does not shrink on open questions, and
   sensitivity to the KL weight. Read S, do not assume it. The softmax arms stay as the reference.
4. **One cut per episode for the rounds** gives far fewer round targets than per-event answers. If the round
   heads learn too slowly, use 2-4 cuts per episode.
5. **Base-rate stall** (stage a, step 2a seed 0). Easy start (repeats) as in round 1; watch the 0.5 plateau.

## Cost (cuda:1, 4 runs in parallel)

- Build:
  - the rounds in model_fw (a new class, `fw-delta-h3` untouched);
  - the evidence head;
  - precomputed closure rounds per prefix;
  - the trainer (a new script);
  - tests 2, 3, 5 and 6 (1, 4 reuse 51 and 53).
  - About 3 h, then a blind code review.
- Runs: 5 arms × 3 seeds = 15 runs of 20k steps. The rounds cost about 1.5× per step. Estimated 6-8 h;
  timed on 1000 steps for the slowest arm before launch.
- Inside his 10-12 h. GPU-only: games on the machine are fine.

## Later variants (after this works; his scaling rule)

- **Phase pool:** complex fast weights, with phase for binding (which stone, which potion) and amplitude
  for evidence. Binding by phase addition, unbinding by conjugate multiplication: his "separate the combined
  waves by a transform". Related: holographic reduced representations (Plate 1995), FHRR, Artificial
  Kuramoto Oscillatory Neurons (Miyato et al., ICLR 2025).
- Normalisation as a variable: keys not L2-normalised, LayerNorm replaced by DyT (Zhu et al., CVPR 2025).
- Learned stopping: the pool decides when it has settled (ACT, PonderNet), so the number of rounds becomes
  a readable "length of working".
- Trained asking: the value of a question = how much the answers improve after its outcome.
- Round 2B: the language views, with this pool as the middle space.

## Added 2026-12-29: correct the first wrong step; wrong working, right answer (his idea, PLAN.md same date)

- **Test 3 becomes iterative (first-error steering).** For a question whose derivation exists: find the first wrong step, i.e. the earliest round, and within it the shallowest premise of the question's derivation that the readout gets wrong. Write the correct fact, rerun the rounds after it, and look again for the first wrong step. Repeat until the final answer is right or 5 fixes have been made. Measures:
  - the number of fixes needed;
  - the cascade rate: how often one early fix also repairs later wrong steps that were never touched (his "a wrong initial step will usually lead to a chain of wrong steps");
  - the same with the fix applied to the last wrong step instead of the first, as the contrast.
- **Right answer, wrong working.** Count the questions answered right whose derivation has a wrong step in some round (his calculus case). Check with premise ablation whether such answers rest on the derivation at all (right for another reason) or on a wrong path that happens to land on the truth.
- **Arm S-first (his).** Like S-wrong, but the round loss falls only on each question's first wrong step, and it applies even when the final answer is right: the professor corrects the method, not only the result. It is compared against S-wrong (all wrong steps) and S-all (every step). The number of arms is decided after the blind review, which is still running on the draft without S-first.

## Draft 3: blind review applied (2026-12-29); where this section differs from the sections above, it wins

Review: 4 must-fix, 3 should-fix (checks by the reviewer: fw-delta-h3 is d = 128, 4 heads, so W is 32 x 32 per head; at most 20 real experiments per episode).

**Mechanism (must-fix 2).**
- The rounds do not write into W. A separate scratch matrix D per head holds the pool's own conclusions. It is reset per episode and **rebuilt each round** from the previous round's readouts: D_r = Σ_f β_f v_f k_fᵀ / (Σ_f β_f + 1). It is a parallel, normalised write, so it is stable. The reviewer measured that a parallel delta write with β near 1 diverges (step size β·λmax(KKᵀ), λmax 4.4-14), and that sequential writes wipe the real events (recall error 0.54 to 1.05-1.59).
- A fact reads W + D with **its own entry excluded**, so there is no self-echo.
- Each round's read restarts from q0, so W and D are the only channel between rounds. There is no carried state, unlike step 2a's second route.
- The write uses the model's own readouts, never the targets. Gradients flow through the rounds (not detached).
- β = the fact's max probability (softmax).
- Model round 1 sees no conclusions yet; round r sees the conclusions of round r-1.
- R = 4 rounds, covering 97.5% of the derived facts (cost).

**Arms (must-fix 1, 3; his S-first added). 16 runs.**

| arm | seeds | rounds | loss on top of the per-event answer loss |
|---|---|---|---|
| R0-cut | 3 | 0 | all 48 facts at one random cut, no rounds: the same targets as O, so O vs R0-cut isolates the rounds |
| O | 3 | 4 | final-round answers for all 48 facts at the cut (outcome only) |
| S-flat | 2 | 4 | O + every round: every fact the closure reaches by the end gets its target (no order) |
| S-all | 2 | 4 | O + round r: the facts the closure has by round r (derive's order); S-all vs S-flat = does the order teach anything |
| S-wrong | 3 | 4 | O + round r: only the facts derived by round r whose readout is wrong |
| S-first (his) | 3 | 4 | O + round r: per question, only the first wrong step of its derivation, also when the final answer is right |

- The round loss is averaged over **all** facts derived by that round in every S arm, so S-wrong and S-first get less total gradient as they improve. The count of active targets per round is logged; it acts as a curriculum and is reported.
- Total round-loss weight 0.5. The probe runs the rounds after the last event only.
- **E-wrong is cut** (must-fix 3): its "not yet derived" KL term would teach low evidence on open facts, a hand-made unknown label against his own principle. It also changed four things at once, and the expected-CE term pushes evidence up even on ambiguous facts (Bengs et al. NeurIPS 2022; Shen et al. NeurIPS 2023, cited from memory by the reviewer).
- **"I don't know" without a class** is read in every arm instead of trained:
  - (a) the size of what the pool returns before LayerNorm, ‖(W + D) q‖ (his "amplitude": near 0 when nothing relevant was written);
  - (b) the entropy of the answer, round by round.
  - Test 5 uses both.
  - The evidence / no-normalisation idea moves to the later variants, with the phase pool, where amplitude is part of the representation.

**Steering and first-error tests (must-fix 4).**
- **Fix vs control, crossed:**
  - within one episode, the fix for question A is the control for question B;
  - the control is a fact the readout also got wrong, also derived, from the same closure round;
  - the question itself is never written.
- **Premises split** into shown (re-showing evidence) and derived (doing a step for the model). Only the derived case answers "fix a step". Both are reported.
- **Write strength:** the fix is written into D with β at the arm's typical self-write value (median max-probability), not 1.
- Both reported: written once (one-shot) and re-written every round, since later rounds can rebuild the old wrong value.
- **Negative control:**
  - on questions answered right with right premises, corrupt one derived premise;
  - score whether the answer becomes derive's output under the corrupted premise (closure recomputed with that fact changed).
- First-error iterative test (his):
  - the same rules;
  - up to 5 fixes;
  - number of fixes, cascade rate, and first-error vs last-error as the contrast.
- n reported per arm. With 3 seeds, answer gaps under about 0.02-0.03 are not resolved, and steering n will be small; read it as paired within-arm contrasts.

**Chain or settling (should-fix 1).**
- A fact's closure round is its smallest depth under derive's rules. Use it, not proof length.
- Criterion, per closure round d: the model round at which half of the fact's final gain is reached.
- Stratified by rule.
- The share of answers changing per round is logged, to catch rounds doing nothing.
- The model has 3 hops per read and may route outside the rules, so being right before round d is not evidence against a chain.

**Cost (should-fix 3).** Closure takes 0.04 ms per prefix, so it is computed on the fly with no precompute. The parallel write keeps the 1.5x estimate; this is checked by timing the slowest arm on 1000 steps first. 16 runs x 20k steps, estimated 6-8 h.

## Build notes (2026-12-29 evening, on Allen's go "sure, go ahead with 2a and push")

Code: `model_pool.py` (PoolRounds = fw-delta-h3 plus the rounds, no new parameters; R = 1 is the plain read), `pool_common.py`, `54_pool_train.py`, `run_pool_queue.py`, `55_pool_tests.py`. Checkpoints in E:/alchemy-s08/pool, logs in output/stage_a/pool/<tag>/.

Checks before launch (scratchpad smoke test):
- With fw-delta-h3 weights, the per-event answers and round 1 are identical to the old model (max difference 0.0).
- derive.closure values equal the true outcomes: 0 mismatches of 5736 probe facts and of 1325 on a training batch.
- One step takes about 0.1 s alone. With 4 in parallel, 1000 steps take about 2.5 min.

Blind code review (after launch, before any number counts): no must-fix.
- The reviewer checked the exclusion and normalisation of read_pool against a brute-force D without fact g, in float64 (difference 1e-15).
- It also checked the round mapping, the denominators, the first_wrong edge cases, the arm pairing (same data stream, cuts and init per seed) and probe/train separation.
- Should-fix, applied:
  - the queue prints FAILED with the exit code;
  - the trainer logs `active_shown`, the share of selected steps that are shown facts. The reviewer notes S-first may mostly correct recall of shown facts, so this is read before calling S-first "correcting a derivation". Seed 0 of R0-cut / O / S-flat / S-all started before this line, which is logging only;
  - the round loss pools sums and counts over the batch (not per episode); this is the same in every S arm and is stated in the trainer;
  - S-flat's target set is closure round <= R.
- Notes kept for reading the results:
  - the S arms' round loss includes the last round, so S vs O also adds weight on final answers of closure facts (S-all vs S-flat is clean);
  - excluding the own entry stops only the direct echo (g -> f -> D -> g remains);
  - gradient clipping at 1.0 scales arms with more loss terms a little more.

Test decisions made on a trial checkpoint (O_s0 and R0-cut_s0 at 1000 steps; no result read for an arm comparison):
- **Steering control.** The strictly crossed pairing (A's fix = B's control) left 5 pairs of 435 fixable questions. The test uses the matched control instead: for the same question, another fact of the same episode, also wrong at that round, of the same kind and closure round, and not a step of the question.
- **"Last wrong step" contrast.** This is the wrong premise with the largest closure round, written from the round where it first went wrong. Writing from the last wrong round made 96% of items "too late".
- **Right answer, wrong working.** It uses the same question set in every arm: closure round <= 4. The last round counts as due, so R0-cut is comparable.
- **Amplitude.** On the trial checkpoint, the amplitude separated inferred from open far better than max probability (AUROC 0.92 vs 0.62). It may only count how often the asked stone or potion was touched. T5 therefore adds two trivial baselines (touch count, episode length) and an AUROC computed within strata of the same length and touch count.
