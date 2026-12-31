# Round 2E: the teacher (draft 2 = draft 1 + blind review, 2026-12-31 night)

## Where it comes from

Allen's reply to entry 19 (recorded by Claude from his own words): the model needs to know when it is right, but
instead of training that alone, a teacher can be involved. Humans also cannot tell by themselves whether a change
fixed a wrong step or broke a right one; that needs a reference answer. And the process should be reasoning:
understand why and how each step is derived, instead of remembering the answer.

His order (2026-12-30): "compress first and then teacher". Rounds 2D and 2D-s are done (entries 20, 21). Both
point here:
- 2D: limiting the context did not make the model more sequential. The model works by broad pooling. A
  sequential flavour must come from the training signal.
- 2D-s: a head that reads one entry cannot use the written ink at all (gain 0 vs +16 points), and the loss sits in
  the relational rules (PAIR, SQUARE, UNDO), which need two entries tied through a shared stone.

So far the "teacher" in every S arm gives the right ANSWER of each written step (step CE, weight 0.5). It never
says WHY: which earlier facts a step comes from, or by which rule. This round adds the why, and compares weaker
and stronger forms of feedback. On 12-31 ~02:00 Allen said to go ahead with the original plan overnight.

## Arms (3 seeds each, 10k steps, softmax read, hard ink; everything else = ink-S-softmax)

| arm | per-step feedback from the teacher |
|---|---|
| ink-O-softmax | none (exam answers only) |
| teach-RW | right / wrong of the written token, never the right token |
| teach-S | the right token (step CE): ink-S-softmax retrained under this code, the paired baseline |
| teach-R | right token + reason: the step's direct premises (read loss) and its rule (rule loss) |
| teach-Rc | teach-R with the read targets replaced by matched NON-premises (control) |
| teach-H | right token + a hint of where to look: a bonus on the premises' read logits, fading out |

All arms keep the per-event answer loss and the exam CE. The data stream is identical across arms for a seed
(57's make_batch; the premise mask and the control targets draw nothing from the data rng). Snapshots at 5k and
7.5k. The 2C ink-S-softmax runs serve as a reproducibility check of teach-S (review S8: GPU nondeterminism and
environment; the code path for teach=None was checked identical, max difference 0.0 on 5 old arms).

**Premises.** derive.closure gives each reachable fact ONE derivation (rule, direct premises): the first found.
Only premises WRITTEN at the moment of the read count (shown facts at round 0; scratch facts once committed).
Targets include premises whose written token is wrong (the teacher names the facts a step comes from, not their
content); the share of such targets is logged (review S2).

**teach-R, read loss.** For a scratch fact g committed at round t (closure round >= 1, at least one direct premise
written before round t), take g's read weights at round t: the mean over the 3 hops and 4 heads of the absolute
weights (mass-weighted), null left out, renormalised over the entries: a_f. Share = sum of a_f over g's written
premises. Loss = max(0, log 0.5 - log(share + 1e-4)): a hinge that stops pushing once half the entry mass is on
premises, so the pooling the model relies on is not squeezed out (review S4). The same at the exam read for exam
facts (closure round >= 1) with a written premise; both kinds pooled in one mean (at the exam read almost every
reachable exam fact qualifies). Weight 0.5. A fact committed before any of its premises is written gets no read
supervision, so the loss cannot teach "wait for the premises" (review N1).

**teach-R, rule loss.** Linear head (d -> 8 derive rules) on the readout at the commit round; CE against the
closure's rule (the first rule in code order when several apply: label noise, review N3); weight 0.1. Not read by
the answer path.

**teach-Rc (control, review M4).** teach-R exactly (same read weight, hinge, rule loss), but per premise f of g the
target is a random fact that is not a premise of g and not g, with the same shown status and the same class
against g (same stone / same potion / other); where a category runs short, same shown status, then any
non-premise. The same number of targets per fact (checked: 0 slots unfilled, no overlap with the premises).
Matching achieved on one batch: shown share 0.76 vs premises 0.77; class "same potion" 0.34 vs 0.59 (same-potion
non-premises run out among the shown facts; shown status was preferred because shown facts have beta 1 and are
always available). Drawn from a separate rng. teach-R vs teach-Rc tests premise identity; teach-R vs teach-S
tests the whole package.

**teach-H, hint.** During training, the read logit of each written direct premise of the reader gets +b; b falls
linearly from 3 at batch 0 to 0 at batch 7500 and is exactly 0 after (the trainer passes no bias). At test the
model refuses teacher input unless it is the measure mode with b = 0.

**teach-RW, right/wrong.** At the commit round, with p = the step's softmax and k = the written token: right ->
-log p_k, wrong -> -log(1 - p_k) (unlikelihood), weight 0.5. Check head sigmoid(linear(x)) at commit, BCE on
right / wrong, weight 0.1. The label is one bit, the same information as the unlikelihood term (no leak). On right
steps the arm gets exactly step CE; it differs from teach-S on wrong steps and through the check head.

**Per-term gradient norms** (answer, step, read, rule) every 500 batches (review M4): clipping at 1.0 is always
active (pre-clip norm 1.2-2.0 in 2C), so extra losses shrink the effective step on the answer losses.

**The teacher leaves / stays (review S5).** From each 10k checkpoint, 2500 more batches, fresh Adam, same lr,
data seed + 100, no easy start:
- `-left` (teach-S, teach-R, teach-Rc, teach-H): exam and per-event losses only;
- `-cont` (teach-S, teach-R): the same continuation with the teacher's losses kept.
Persistence = left - cont within an arm; the -left arms are also compared with each other. teach-RW-left and
ink-O-softmax-left were dropped for compute (overnight budget).

## Keep-K (his learned-compression idea): NOT in this round

The keep-K factor waits for his yes (asked 12-31 ~02:00). It is not designed or built here.

## Pre-registered (draft 2)

**Primary 1, chain effect** (new T15 in 63_teach_tests.py, big probe 2000 episodes, review M1-M3):
- Items: every (g, m, p) with g a scored exam fact at closure depth >= 2; m a direct premise of g, not shown,
  written at round >= 1; p a direct premise of m, not shown, written at round >= 1 and before m; p NOT a direct
  premise of g (so g cannot read p directly). Write rounds frozen to the arm's clean run.
- Conditions: p corrupted (a wrong stone) with m free; p corrupted with m frozen at its clean token; control: a
  written non-shown entry of p's round outside g's derivation tree, corrupted.
- Outcome per item: drop in the probability of the clean answer (continuous; the binary "answer changed" is
  reported beside it). Chain effect = drop(p, m free) - drop(p, m frozen): the part of p's effect that passes
  through m.
- Comparison: teach-R - teach-S, per seed on the items both arms have (intersection of keys; write order differs
  by arm), paired; a bootstrap over episodes with the same draws for every seed; seed mean.
- Claimed when: same sign in all 3 seeds, 95% CI excludes 0, seed-mean gap >= 0.5 points (the CI half-width
  measured on 2D's T12 items is about 0.45 points for the binary version, so an "unresolved" result means no effect
  larger than about 1 point, not no effect).
- "Premise-specific" only if teach-R - teach-Rc passes the same rule; otherwise the claim is "read supervision of
  any kind".

**Primary 2, accuracy** at depth >= 2 on probe_norew_300 (58's T1 "exam" value), teach-R - teach-S, paired on seed,
episode bootstrap (as 62_decide_2ds.py), claimed at a gap >= 3 points with the same sign and CI rules.

Same sign in 3 seeds happens by chance with probability 1/8 per direction, so a passed claim is "suggestive".
Everything else is secondary and labelled exploratory under the same rule.

**Manipulation check (not a finding):** 63's T14a premise share (the trained quantity) of teach-R above teach-S in
all 3 seeds, at the commit round and at the exam read. 60's absolute premise mass and null mass are reported
beside it (review S3).

**Predictions:**
1. teach-R > teach-S on the chain effect (primary 1), and teach-R > teach-Rc.
2. teach-R vs teach-S accuracy: no direction.
3. teach-R's T3 derive-premise margin (free order) above teach-S's.
4. teach-H: premise share above teach-S at 7.5k (hint just ended); at 10k lower than at 7.5k, still above teach-S.
5. Accuracy order: ink-O-softmax < teach-RW < teach-S.
6. teach-RW's check head separates right from wrong exam answers better than a linear head fitted after training
   on teach-S's detached exam readouts (half the probe episodes to fit, half to test; review S6).
7. Conditional on primary 1: teach-R-left keeps a premise share and chain effect above teach-S-left; and
   teach-R-left - teach-R-cont (what is lost when the teacher leaves) is smaller than teach-R - teach-S at 10k.

## Tests (inference only, no teacher information at test)

- 58 (T1-T8) on every 10k, 7.5k (INK_SNAP=7500), -left and -cont checkpoint.
- 60 T13 (roles, absolute premise mass, null mass, coverage, ablation).
- 63_teach_tests.py: T14a premise share at the commit round and at the exam read, with a uniform-read floor;
  T14b check head AUROC (teach-RW) vs raw confidence and vs a post-hoc linear head on teach-S; T15 chain effect
  (above), saving per-item arrays with keys.
- 64_decide_2e.py: the primaries, the control comparison, the predictions table, the -left / -cont comparisons;
  over-control computed on valid items only, paired (review M2); item counts per arm; the ratio p free / p ctrl
  beside the difference (review N5).

## Caveats stated in advance

- 10k steps, not converged (every 2C arm was still rising).
- The read target is one derivation; equally valid premises of another derivation count as non-premises (review
  S1, not applied: needs a derive variant that keeps every premise set).
- The hinge leaves facts above 0.5 share unsupervised; a model may meet the target with some hops and pool with
  others. 60's per-hop mass shows where the mass goes.
- teach-H's hint may act as a crutch (little gradient to aim the read while the hint does it). A failed
  prediction 4 does not show hints teach nothing.
- teach-Rc's class match is partial (above).
- Compute: 18 runs of 10k (about 4.7 h at 3 in parallel), 18 continuation runs of 2.5k (about 1.2 h), tests 1 h.

## Blind review of draft 1 (2026-12-31 ~02:20) and handling

| item | handling |
|---|---|
| M1 over-control insensitive, not chain-specific | primary 1 = mediated chain effect in probability units; p not a direct premise of g; MDE stated |
| M2 over-control on mismatched item sets | 64 computes it on valid items only, paired |
| M3 item set depends on write order | T15 enumerates every valid triple with keys; pairwise intersection per seed; counts reported |
| M4 no read-supervision control; clipping | teach-Rc added; per-term gradient norms logged |
| S1 one derivation | not applied (caveat) |
| S2 wrong premises as targets | kept, stated, share logged |
| S3 manipulation check quantity | T14a (the trained quantity), all 3 seeds; T13a absolute mass beside |
| S4 loss fights pooling | hinge at share 0.5 |
| S5 -left confounds restart | -cont arms added (teach-S, teach-R); persistence = left - cont |
| S6 check-head prediction near-guaranteed | baseline = post-hoc linear head on teach-S readouts |
| S7 teach-H snapshot | 7.5k snapshots for all new arms; INK_SNAP loader option |
| S8 baseline reuse | teach-S retrained under this code; 2C ink-S-softmax as a reproducibility check |
| N1-N8 | N1, N2, N3, N5, N6 stated above; N4 episode bootstrap used; N7 uniform floor kept, teach-S is the real comparison; N8 accepted |

## Blind code review (2026-12-31 ~02:45) and handling

Verdict: no bug in the training path; the running training was not restarted. Checked by the reviewer: teach=None
identical to the old code (loss difference 0.0); the read share, hinge, exam term, rule labels, control targets,
hint schedule (exactly 0 from batch 7500), unlikelihood, continuations and leak guards as designed; the read
loss reaches the read parameters.

| item | handling |
|---|---|
| must-fix 1: "m frozen" froze m's token but not its beta (log beta enters every read) | test-only `ov_beta` hook in think() and run_rows (default off; identity rechecked, max difference 0.0); T15's frozen condition passes m's clean beta. On ink-S-softmax_s0 the chain effect moves from 0.46 to 0.59 points |
| should-fix 2: post-hoc baseline overfits (~50 wrong answers, 128 features) | L2 chosen by 3-fold CV over episodes within the even half; raw confidence also reported as a bar |
| should-fix 3: continuations had no parent check | the queue skips a -left/-cont job whose parent run is not done |
| should-fix 4: no commit-round floor | uniform floor at the commit round added (entries written before the commit round); floors ignore the log beta term (stated) |
| should-fix 5: check head tested off its training distribution | AUROC of the check head and of raw confidence on written scratch steps added |
| notes | the read loss also reaches premise content through the straight-through embedding (teach-R and teach-Rc alike); T15's drop is against the model's own clean answer; target_wrong counts premises written by the end of the rounds; teach-H's logged shares include the hint; gradient norms are of unweighted terms; n wrong reported beside every AUROC |
