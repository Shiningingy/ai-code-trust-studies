# Round 2D-s: no mixing inside a head (draft 2, 2026-12-30 night, after the blind review)

## Where it comes from

His idea, recorded by Claude from Allen's own words (AUTONOMOUS_LOG, after the 2D preview): what he mainly wants to explore is no mixing. Perhaps it should still mix, but in a different way. Example: we see a red door, and the two contributing memories are "red rabbit" and "blue door"; we take "red" and "door" out. The current linear combination is flat: it takes a share of each whole memory instead of a reasonable slicing.

His go: "agreed with your suggestion" (run this small arm after round 2D, before the teacher round).

## What the current read already does

ink-S-softmax (round 2C, the best arm, depth>=2 0.921) reads the written entries with 4 heads. Each head has its own query and key and carries back only its own 32-dimensional value slice (`wv(e).view(B, Q, H, dv)`), so slicing already exists. Inside a head, the read is a softmax-weighted sum over {null, entries}: a mix of every entry the head looks at.

So the two parts of his idea can be separated:
- **no mixing**: a head takes one entry whole (its own slice of it), never a blend;
- **slicing**: different heads may take different entries, and their slices are combined (concatenated, then `wo`).

## Arms (3 seeds each, 10k steps, every other setting = ink-S-softmax; paired on seed with the reused ink-S-softmax runs)

| Arm | Read inside each hop | Mixing | Slicing |
|---|---|---|---|
| ink-S-softmax (reused) | each head: softmax over {null, entries} | yes | yes |
| hard-head | each head: the one top entry (or null), straight-through | no | yes |
| hard-shared | one choice for all heads: argmax of the summed head logits (or null); every head reads that entry | no | no (whole winner) |
| top3-head (added, review must-fix 1) | each head: softmax over null + its own 3 best entries (exact gradient, no straight-through) | among 3 only | yes |

- Forward: one-hot on the argmax of {null (logit 0), log beta_f + gs_h cos(q, k_f)} over the available entries; null = read nothing from the entries this hop (W is still read).
- Backward (straight-through): `w = onehot + w_soft - w_soft.detach()`. hard-head: w_soft = the head's own softmax. hard-shared: w_soft = softmax of the summed logits, the same for every head (review should-fix 5; draft 1 used each head's own softmax, which pushed heads toward entries the shared choice never takes).
- Writes, thresholds, step loss, W: unchanged. Same read at every round and at the exam read. No new parameters (all arms 584,592).
- The fast-weight read W q is a superposition of every event and stays as it is: the change is only to the read of the written entries. Stated as a limit, not hidden.

## Pre-registered (draft 2)

**Primary outcome:** exam accuracy at depth>=2 (depth>=3 beside it), from 58's T1 on probe_norew_300, paired on seed.

**Two primary comparisons**, both at depth>=2:
1. hard-head vs ink-S-softmax (no mixing, given slicing);
2. hard-head vs hard-shared (slicing, given no mixing).

Everything else is secondary and labelled exploratory. There is no multiplicity correction for the two primary comparisons.

**Decision rule.** A difference is claimed only when all three hold:
- the paired difference has the same sign in all 3 seeds;
- the 95% CI excludes 0. The CI comes from a bootstrap over episodes: resample the probe's episodes, which are the same set for every seed, and average the per-seed paired differences;
- the seed-mean gap is at least 3 points.

The bootstrap ignores the variation between seeds. With 3 seeds, all three having the same sign happens by chance with probability 1/4 per direction (correction 2026-12-31, after the runs: 1/8 per direction, 1/4 for either direction), so a claim stays "suggestive" (review). A gap under 3 points is reported as unresolved.

**The aggregation confound (review must-fix 1).** The softmax read is mostly broad pooling: at the exam read a head's top weight averages 0.04-0.32 and its entropy is 3.3-5.1 bits (about 10-35 entries). It is not a blend of two memories. The counting rules (CNT_S, CNT_P, PAIR) and SIDE pool many premises. A loss of hard-head against softmax therefore says "pooling helps" before it says "blending helps". The test is stated in advance: if pooling is the cause, hard-head's loss against softmax is larger on items with >= 4 direct premises than on items with 3 (T13d). top3-head reads at most 3 entries per head and blends only those.

**Zero-training reference (review).** ink-S-softmax_s0 switched to a hard read at test, without retraining (first 120 probe episodes, the reviewer's check):

| Read at test | depth>=1 | depth>=2 |
|---|---|---|
| soft (as trained) | 0.970 | 0.938 |
| hard-head | 0.479 | 0.409 |
| hard-shared | 0.498 | 0.256 |

**Stall criterion, fixed before training (review must-fix 2).** A hard-arm run counts as stalled if either holds:
- its 5k-snapshot depth>=2 accuracy in the training log is below 0.41, the zero-training reference;
- at 10k, any head's null mass at any exam hop is above 0.9.

If a run stalls, a soft-to-hard curriculum run is ADDED beside it and reported as a change; it does not replace the run. gs per head is reported for every run: a hard read's forward ignores gs except through the null-vs-beta trade-off, so gs can drift.

**Predictions** (1-4 written in draft 1 before any run; 5-7 added in draft 2 after the review and the trial below, before any training):
1. hard-head > hard-shared (given no mixing, slicing helps).
2. hard-head vs ink-S-softmax: no direction predicted. If hard-head is within 3 points, mixing inside a head is not needed here. If it is clearly lower, read it through the aggregation test above.
3. Heads specialise more under hard-head than under softmax (T13a, measured as weight mass, not argmax).
4. The heads' chosen entries cover two direct premises of a depth>=2 fact more often than a class-matched random choice (T13b). Against hard-shared at the last hop this is true by construction (one entry), so that comparison is dropped (review should-fix 7).
5. hard-shared < ink-S-softmax.
6. top3-head lies between hard-head and ink-S-softmax.
7. Under hard-head, rotation (each head reads its slice of another head's entry) costs accuracy. If it costs nothing, the slices are interchangeable and "slicing" is not doing work.

## Tests

All of 58 (T1-T4, T7, T8; final and 5k snapshot) and 59's T12 (mediation: p corrupted with its intermediate m free vs frozen) run unchanged on the new arms.

**New: 60_slice_tests.py.** Exam read on probe_norew_300, scored clean exam facts at depth>=1. Run on every new arm and on ink-S-softmax s0-2; the 5k snapshots go to a separate file.

**Classes.** An entry f is classed against the question g = (s, p):
- null;
- same stone;
- same potion;
- answer stone: f's stone is g's true outcome stone;
- neither.

The first match in this order wins. The overlap "answer stone and same potion" is reported; it is 0.5% of readable entries.

**T13a roles (review must-fix 4, should-fix 9).** Per hop and head:
- weight mass per class;
- MI (bits) between head and class from the joint mass, with a floor that permutes head labels within each item (10 draws);
- MI without the null column;
- null mass, premise mass, mean top weight and mean entropy;
- argmax class shares, beside the above only.

**T13b coverage (review must-fix 3, should-fix 8).** Items: depth>=2, with >= 2 distinct written direct premises. Premises come from the one derivation the closure keeps; alternative premise sets are not counted.

Measured: the share where the distinct non-null argmax entries of the heads include >= 2 premises, at the last hop and over all 3 hops.

Null: each chosen entry is replaced by a random readable entry of the same class, 10 draws. Readable means written and not g. Premises are concentrated in "same potion": 51% of premises against 15% of entries.

**T13c ablation and rotation (review should-fix 6, 10).** Exam read only; the rounds are unchanged.
- Zero one head's entry read at every hop. Report accuracy at depth>=1 and depth>=2. Per hop, group items by the argmax class that head chose in the intact run, and report the share of right answers that turn wrong. Descriptive, with no decision rule.
- hard-head only, rotation: head a reads its slice of the entry head a+1 chose. Same entries, same count, broken slicing.

**T13d.** Accuracy by g's derive rule and by its number of direct premises (1-2 = STAYS, 3, >= 4).

## Order of events (stated so the predictions can be judged)


The predictions above were written first. Then 60_slice_tests.py was trial-run once on ink-S-softmax_s0 (the baseline, already trained in round 2C), before any hard arm was trained. That trial showed the softmax heads already specialise (argmax classes: hop 0 head 3 "same stone" 0.97; hop 1 head 2 "same potion" 1.00; MI 0.68 bits at hop 0 against a floor of 0.00). Prediction 3 is kept as written, but it now asks whether hard reading makes heads even more specialised than an already specialised baseline. After the trial, the class "answer stone" was added (the last hop's argmax was "neither" 0.7-0.97 of the time).

## Caveats stated in advance

- 10k steps, as 2C; not converged.
- Straight-through bias is severe here: the backward follows a soft read whose top weight is about 0.1-0.3, while the forward reads one entry. The hard arms are handicapped by the estimator as well as by the constraint. No Gumbel noise or temperature schedule in the main arms; the stall criterion above decides any addition.
- The cube axes are not identified across episodes (symbols redrawn), so "a head for axis 1" cannot be tested directly; T13 uses invariant classes instead.

**Trial revised after the review.** Measured by weight mass instead of argmax, the softmax baseline still specialises, but far less: MI 0.19 bits at hop 0 and 0.15 at hop 1 (floor 0.00), 0.01 at hop 2. Hop 0 head 3 puts 0.58 of its mass on "same stone" (base rate 0.11 of readable entries); hop 1 head 2 puts 0.57 on "same potion" (base rate 0.15). Most heads have entropy 3.3-5 bits, i.e. they pool. The draft-1 statement "0.97 / 1.00" was an argmax artefact.

## Blind review of draft 1 (2026-12-30 night) and handling

| Item | Handling |
|---|---|
| M1 aggregation, not mixing | top3-head arm; T13d by rule and premise count; the test stated in advance |
| M2 straight-through bias | stall criterion and addition rule fixed before training; gs reported; zero-training reference |
| M3 T13b null too easy | class-matched null |
| M4 argmax misrepresents soft heads | mass-based T13a; top weight and entropy reported; trial statement corrected |
| S5 hard-shared backward | surrogate = softmax of the summed logits |
| S6 slicing vs count of entries | rotation control on hard-head |
| S7 prediction 4 vacuous vs hard-shared | that comparison dropped |
| S8 design and code disagree | "top head" null removed; "all hops" documented |
| S9 dead heads inflate MI | MI without null; null mass per head |
| S10 T13c last hop only | grouped per hop; stated as descriptive |
| Nits | empty-set guard; overlap rate reported; one-derivation premises stated; T13 asserts it is not run on CompressPool |
| Pre-registration gaps | decision rule (episode bootstrap of the seed mean; 1/4 chance noted), two primary comparisons, predictions 5-7 |
