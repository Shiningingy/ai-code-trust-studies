# Overnight report, 2027-01-02 (written for Allen)

What you asked before sleeping (AUTONOMOUS_LOG entry 47): finish the two-teacher tests, explore the spiking-network
way with the script learner as a reference core, report what happened and the possible causes, and go back to the
Study 06 follow-up if time allowed. All three were done. Details and every correction are in AUTONOMOUS_LOG.md
entries 48-50; numbers marked "provisional" were not yet through a blind review when this was written (see the last
section).

## 1. Two teachers: trust read out from how often it experiments (entries 46, 48)

**Setup (your design).** Teacher A is right 98% on closure-type questions and 70% on the rest, B the reverse; one
teacher per entry; experiments are the only ground truth; no budget and no rule for when to test; a learned
propensity per (teacher, own category, agree / disagree / no own answer).

**What happened.**
- The experiment rate follows the teachers' true error rates by type (e.g. L8-L10: A-other tested 0.31-0.33 where A
  is wrong 31% of the time; A-closure 0.12-0.16 where A is wrong 2%).
- It tests 89-92% of disagreements and about 10% of agreements. Every disagreement was a teacher error, because all
  its rules are sound.
- The cost is probability matching. It tests at about the teacher's error rate, so roughly 490-610 wrong teacher
  answers per seed were followed untested and stayed in memory. Test accuracy fell (L10 0.26-0.50, against about
  0.65 with a clean teacher).

**What the review changed.**
- "It learned who is reliable on what" was too strong. Within one state the rate ignores the teacher. The per-type
  pattern comes from two places:
  - disagreement, which means "the teacher is wrong" whoever the teacher is;
  - the "no own answer" cell, which is keyed by teacher only and holds almost only "other" questions.
  On closure questions it cannot answer itself, it tests the wrong teacher more.
- A bug of mine (in 75's `judge`) blamed a new rule for disagreements it did not cause, and then banned it for good.
  This blocked sound rules such as STAYS. Fixed: only answers the rule changes count, and a rejected rule cools down
  for 25 entries instead of being banned.
- The fixed 3-conflict cap was replaced by a bound that scales with support.

Reruns with the fixes: back to the clean-teacher level. L8 / L9 / L10 0.87-0.88 / 0.84 / 0.65-0.66, 0 wrong. About
300 teacher errors are still stored, yet sound rules with enough support get in. So the earlier collapse was mostly my
bug, not probability matching. The experiment-rate pattern did not change.

**Possible cause, in your terms.** Trust "about what" needs a representation of the "what" that reaches beyond the
learner's own competence. Questions it cannot prove all fall into one bucket, so it cannot tell whose weak topic they
are.

## 2. Spiking networks (entry 49)

### S1: a plain spiking learner (`80_snn_binding.py`)

**Setup.**
- 600 excitatory and 150 inhibitory LIF neurons, Poisson token inputs.
- A per-episode STDP tag on the E-to-E connections.
- A slow local readout, reached after four rules:
  - teacher current plus STDP: the weights flattened;
  - a covariance rule: untrained outputs won;
  - ReSuMe-like (desired minus actual) times the pre trace: worked.

**What happened.**
- Fixed world (one cube, memorising is enough): recall 0.50, inferred 0.00.
- Fresh worlds (the real task): about 0.
- An offline linear probe on the core's spike counts found the same ceiling (recall 0.49 / inferred 0.00, and
  0.05 / 0.06 in fresh worlds).

**Cause (corrected by the review).**
- My first diagnosis was "no conjunctive code". That was wrong.
- With the tag switched off, the fixed world is learned perfectly (probe 1.00 / 1.00). With it on, the recurrent
  network runs away: E cells fire at 318 Hz, near the refractory ceiling, and 95% of cells are active. The input is
  washed out.
- The 0.50 meant "always give the most common answer".
- In fresh worlds, a weak tag that does not run away still gives no retrievable memory (0.06-0.09).

### S1b: test that cause (`81_snn_conj.py`)

**Setup.**
- A conjunction layer: each neuron fires only for one stone AND one potion (the dentate-gyrus / granule-cell idea).
- An answer layer with a fixed sparse code per stone. Stones drive it only in a fact's outcome phase, never during
  questions: a phase gate, the thalamus-like idea.
- A one-shot local tag from the conjunction layer to the answer layer.

**What happened.**
- S1b changed three things at once: the conjunction layer, the phase gate and a separate answer layer. So which of
  them is needed is not isolated.
- Memory works: recall decoded from the answer layer is 0.78-0.80 across 3,200 episodes and two seeds.
- Inferred questions: the answer layer is silent 100% of the time.
  - This is a sanity check, not a finding. The hidden move is never presented, and the conjunction cells never
    fire on one token alone (0 of 29,184 windows). The real point is that nothing in a tag-only network derives it.
- The learned readout reached 0.75 after 640 episodes, then fell to 0.05-0.08: a local supervised rule with no
  homeostasis drifts.
  - A lower-rate rerun settled it: at rate 0.01 (instead of 0.1) the readout learned more slowly and then held
    0.78-0.80. That equals the answer-layer decoding, the memory's own ceiling.

**Cause of the drift.** The learning rate was too high, not the rule: large ReSuMe-like steps overshoot and the
winner-take-all then picks a drifting output. A per-output weight normalisation or an adaptive threshold would make it
robust to the rate. Not tried.

### S2: your idea, the script learner as the reasoning core on spiking memory (`82_snn_hybrid.py`)

**Setup.** Facts go into the S1b tag, all 48 pairs are asked, and the recalled facts go to the learned rules.

**What happened.**
- Memory recalls 78% of shown facts right, 22% missed, 0.1% wrong. It falsely "remembers" 0.1% of pairs never shown.
- Rules on recalled facts: L1-L7 0.93-1.00, because the rules rebuild forgotten facts from the others. L8-L10
  0.41-0.65 (0.71-0.91 on true facts): sparse facts leave nothing to rebuild from.
- A handful of wrong answers came from the rare false memories. "Never wrong" holds only with a memory that makes no
  false recalls.

**Reading.** In this design a spiking substrate can do the memory (with conjunctive codes) but not the structure. The
script core supplies the structure and repairs memory gaps. The open question for a fully spiking version is how
rules like SQUARE could be learned as circuits that apply to any symbols (weight sharing or routing), with local
rules only.

**What the literature check said** (entry 48's SNN paragraph).
- Backprop-trained spiking networks come close on reasoning.
- Hand-built spiking models (Spaun) reason.
- Local-rule spiking learning of multi-step reasoning is largely unsolved. S1's failure is in line with that.
- Ponulak & Hopfield (wave + STDP) and SHRUTI (binding by phase) are the best leads for a version where the spiking
  process shows the reasoning.

## 3. Study 06 follow-up, step 6 (entry 50; G:/PhD-Prototype-s06f, branch study-06-followup, committed, not pushed)

**Question.** Does the learned parsing library know when it does not know (Study 08's "unknown" routing)?

**Step 6: which flags point at its errors.**
- Flag U (unparsed clauses about near-miss people) carries little information.
  - With surname matching it fired on all 46 instances.
  - With full names (the review's rerun) it fires on 25 of 46: 7 of 12 wrong, 18 of 34 right.
- Flag Q (a near-miss person passes when a qualifier the training never settled is dropped) fires on 7 of 12 wrong
  instances and 0 of 34 right ones.

**Step 6b: the fair version.** From the 4 training documents alone, the library tested its own 6 qualifier
requirements.
- 3 were confirmed.
- 3 were never tested: `this year` (taught), `currently` (evening course), `genuinely` (prefers train). This set
  includes both qualifiers Study 06 had named only after seeing its errors.
- The flag built from these alone: 7 of 12 wrong instances, 0 of 34 right, 8 people sent in total.

**Step 6c: the cascade, measured.**
- The 8 flagged people, each with their clauses, went to claude-sonnet-5-6 over the API (about $0.003).
- Code alone 34/46, cascade **40/46** (step 5's best arm, with a model in every session, was 36/46).
- Caveat: all 8 flagged people were truly in the answer, so "always yes" would score the same. This tests the flag
  (no false alarms), not the model.

**Reading.** A learner that knows which of its own assumptions its data never tested can point at its errors almost
exactly. In Study 06 that turns 34/46 into 40/46 for a few cents. This is the "self-representation" thread in a
concrete, practical form.

## 4. For your reading today

`E:/ideas/study-08-reading-order-2027-01-02.md`: about 3 hours, six topics:
- Marr's levels;
- binding (ESBN, TEM);
- learning without backprop;
- impasse learning (Soar, VanLehn);
- spiking reasoning;
- trust and belief revision (marked unverified).

## 5. Open decisions for you

1. Two teachers: should a test cost something? And how should the learner get a "what" for questions it cannot
   answer?
2. Spiking: stabilise the readout (normalisation or homeostasis), then try a structure mechanism: a wave or replay,
   or SHRUTI-style phase binding. Or keep the hybrid, with spikes for memory and the script core for structure.
3. Study 06: push step 6 to the branch, and write it up as a step of the follow-up?
4. The conversation rule about answering in Mandarin was kept only in the summary and slipped several times. Put it
   in a project CLAUDE.md if you want it to hold.

## Review status
- Blind-reviewed: the trust runs (corrections applied, reruns done), the spiking runs and Study 06 step 6
  (corrections above).
- Not yet reviewed: the _fix2 trust reruns themselves; they use the reviewed 77 with the reviewed-then-fixed 75.
