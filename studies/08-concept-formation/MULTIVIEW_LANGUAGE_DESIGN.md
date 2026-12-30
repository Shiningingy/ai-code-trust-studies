# Multi-view design: a small symbolic language, geometry, behaviour and working, meeting in one middle space

Status: design draft, 2026-12-29, written by Claude on Allen's go ("go with 2"). Not built yet. A blind
review comes next, before any code.

## Where it comes from

His ideas, recorded in PLAN.md (recorded by Claude from Allen's own words):
- 12-28: the cube must be presented indirectly; "the model can't know what we do not present to them".
- 12-28: not an LLM, but "some easy language, or symbolic things, like we can say a = line and the model
  can somehow draw a line, maybe in a form of algrebra as f(x) = x ... input arbitrary and the model can
  output arbitraray. so the encoder-decoder is still the fundamental but we need to play with the middle
  structure."
- 12-28: pre-training loads concepts, post-training directs them.
- 12-29: an exam answer is worth little without its working ("the process itself worth 80%").
- His rule for scaling: get something working in the baseline first, then scale (the hypercube comes later).

What we know already:
- Round 1 (Entry 15): pre-training on 2- and 4-cube behaviour carries over to the 3-cube. P-cube's zero-shot
  "stays" on SIDE rests on SIDE's premises (Entry 16), while P-scramble's identical answer does not. So a
  concept can travel between worlds of the same kind of behaviour.
- Step 2a (Entry 8): a translator trained jointly to write derive.py proofs hurt the answers (seed 0 stuck
  on the base rate, seed 1 behind). Its lines worked as a scratchpad (recall 0.47 without lines, 0.85-0.97
  after the SEEN line). Its final answer followed its own last line only partly (34-39%). Where no short
  chain exists, the direct head was far better.

The open question this design asks: **can a concept taught only as a description (a sentence and a
drawing, never as experiments) be used when the model meets the thing as behaviour?** The second question
is whether the model can write its working, and whether its answer depends on that working.

## Four views of one world

Every world (a cube, a scrambled set-world, a grid, a ring, a random table) can be presented in four
views. All of them are token sequences in one vocabulary.

| view | what it is | example for the 3-cube | made from |
|---|---|---|---|
| L, law | a sentence in a tiny formal language: the family's algebra, no instance | `SPACE BIT 3 ; ACT SET` (states x in {0,1}^3, a potion sets one coordinate) | family name |
| G, geometry ("draw it") | the canonical structure, written out: vertices as coordinates, then the action table in coordinates | `V 000 V 001 ... ; A 0 0: 000>000 001>001 100>000 ...` | the generator's own numbering |
| B, behaviour | experiments with episode symbols (what Alchemy is now) | `stone_17 potion_5 -> stone_3 ...` | world instance |
| P, working | derive.py lines in his grammar, then the answer | `s p o SEEN ; o p o STAYS ; EQ o` | derive.proof |

The law grammar, for all families:
- `SPACE BIT n ; ACT SET`: an n-cube with set potions;
- `SPACE BIT n ; ACT SPLIT`: a scrambled set-world, with n binary splits and no product structure;
- `SPACE INT r c ; ACT STEP WALL`: a grid;
- `SPACE MOD n ; ACT STEP`: a ring;
- `SPACE ANY n ; ACT ANY`: a random table.

Number tokens 2-12 are shared. The token `3` is well known from grids (3x3, 3x4) and rings. Only the
combination `BIT 3` is new. Alchemy is `SPACE BIT 3 ; ACT SET`.

G is written in the generator's numbering, never with episode symbols. So G for `BIT 3` says what a
3-cube is, but nothing about any Alchemy episode.

## Tasks (view to view; input any view, output any view)

One encoder reads the input views, a middle space holds the result, and one decoder writes the requested
view. A task token says which view to write.

| task | input | output | in training for |
|---|---|---|---|
| T1 answer | B (+ question) | answer | every family except the 3-cube |
| T2 answer with law | L + B (+ question) | answer | every family except the 3-cube |
| T3 name it (his classification idea) | B | L | every family except the 3-cube |
| T4 draw from law | L | G | every family; `BIT 3` only in arm A-full |
| T5 name from drawing | G | L | every family; `BIT 3` only in arm A-full |
| T6 distances | B | hidden distance for asked pairs of stones (true value, as in stage a) | cube and scrambled families except the 3-cube |
| T7 working | B (+ question) | P, then the answer | 2- and 4-cubes and scrambled worlds (set-semantics rules only) |

Lesson from step 2a: T7 trains with a small weight (0.1), so it cannot take over. Its effect on the answers
is measured against an arm without T7.

## Middle space (fixed in this round, the thing to vary later)

K = 16 latent slots, filled from the encoder by cross-attention (Perceiver style). The decoder reads only
the slots. This bottleneck makes "the middle" a real place every view must pass through.

Kept fixed on purpose, by his rule (baseline first). Later variants: no bottleneck, one slot per entity
(stone), a discrete code, and coordinates as the latent.

Size: about 1M parameters (encoder 3 layers, decoder 2 layers, d = 128). That is close to the 0.58-0.92M
networks used so far.

## Arms (3 seeds each)

| arm | what it has | question it answers |
|---|---|---|
| A-full | T1-T7; `BIT 3` appears only in T4/T5 (sentence and drawing) | main |
| A-no3 | T1-T7; `BIT 3` appears nowhere | is the description needed, or does interpolation from 2 and 4 suffice? |
| A-noP | A-full without T7 | does writing working help or hurt? |
| A-B | T1 only, on the same worlds and steps | do the extra views add anything over behaviour alone (round 1's P-cube plus other families)? |

Same steps and same behaviour episodes for every arm, with paired data seeds.

## Tests on Alchemy (the 3-cube as behaviour, never trained in any arm)

All on probe_norew_300; scores as in 51_transfer (inferred, lookup-unclosed, the per-rule groups, ELIM,
open as expected accuracy).
1. **Zero-shot answers with no law (T1)**, and **with the law (T2)** given three ways: correct
   (`BIT 3 SET`), wrong (`BIT 2 SET`, `BIT 4 SET`, `BIT 3 SPLIT`), absent. If the correct law helps and the
   wrong law hurts, the model uses the sentence. That is process at the level of the concept.
2. **Name it (T3)**: does the model call Alchemy `BIT 3 SET`? In A-full, `BIT 3` was only ever read and
   drawn. In A-no3, `BIT 3` is a combination it has never produced.
3. **Distances (T6)** on pairs the oracle is certain of: does the model know which stones are one edge
   apart?
4. **Working (T7)**: are the lines correct (checked by derive.check)? Is the answer after the lines the
   lines' answer? Is the answer premise-dependent (53_premise_ablation on the T7 route against the direct
   T1 route)?
5. **Short post-training** on Alchemy (5k steps, T1 only, no rewards, as round 1's stage 2): head start
   and area under the curve against A-B and against round 1's P-cube.

## What would mean what

- A-full with the correct law beats A-full without it, and beats A-no3 with it: **a concept taught only as
  a description is used on behaviour.** This is the result his idea aims at.
- A-full ≈ A-no3: the sentence is decoration. What works is interpolation between the 2- and 4-cubes, the
  same thing round 1 showed.
- The wrong law hurts only in A-full: the model reads the law as a premise.
- A-full names Alchemy `BIT 3 SET` and A-no3 does not: recognition of something known only from a
  description (his "classification" idea).
- A-noP beats A-full on answers: writing working still competes, as in step 2a. The reverse would be the
  first time working helped in this study.
- A-B ≈ A-full on everything: the extra views add nothing at this size. That is a negative result worth
  having.

## Risks

- **Lookup instead of a concept.** T4 can memorise `BIT 3` → a printed list without linking it to behaviour.
  The link can only come through the middle space shared with `BIT 2` and `BIT 4`, where every task exists.
  Test 1 is designed to catch the lookup.
- **Law leakage in T1.** Families differ in episode statistics (stays share, numbers of states and actions).
  T3 can name a family from counts alone. Report a counts-only baseline (a logistic model on counts of
  distinct stones, potions and stays) beside T3.
- **Stall.** The base-rate trap, seen in stage a and in step 2a seed 0. Use the easy start (repeat share) as
  in round 1, and watch for the 0.5 plateau.
- **Cost of the views.** G for `BIT 4` is 16 vertices plus 8 x 16 transitions. Shorten it to the action
  table only for changed states (moves). Cap the decoder length at about 160 tokens.

## Cost on one GPU (cuda:1, 4 runs in parallel)

- Build: model (encoder, slots, decoder), view generators (L, G, P for every family), tests. About 3-4 h of
  Claude's work, then a blind code review.
- Runs: 4 arms x 3 seeds = 12 runs of 30k steps. Estimated 1.5-2.5 h each, so about 6-8 h for the queue.
  Timed on 1000 steps before launch, as before.
- Inside his 10-12 h sweet spot. GPU-only, so games on the machine are fine.

## Decisions for him (Claude's recommendation first)

1. **The geometry view writes coordinates (`V 000 ...`).** Recommended: yes. It is literally "draw the
   cube", in the generator's numbering. Alternative: only distances between vertices, which is less
   direct.
2. **Working (T7) in the main arm at weight 0.1.** Recommended: yes, with A-noP as the check. Alternative:
   leave T7 to a later round and keep this round about the language view only.
3. **One fixed middle (16 slots) this round.** Recommended: yes, by his "baseline first" rule. Middle
   variants come after something works.

## Blind review of this draft (2026-12-29), not yet applied

Must-fix:
- M1. T4 (law to drawing) is impossible for SPLIT and ANY worlds (random per world); keep T4/T5 for cube, grid, ring. G is too long (BIT 4 as moves only is about 580 tokens): use per-axis edge lists with one token per vertex (about 80-160), count lengths first. Only about 10 distinct (L, G) pairs exist, so T4/T5 memorise a few strings.
- M2. A-full vs A-no3 differ in more than the description: A-no3 never writes or reads `BIT 3`, so naming and law tests favour A-full by construction. Fix: scr3 behaviour (`BIT 3 SPLIT`) in every arm, so the only difference is SET-at-3 as a description; then naming is SET vs SPLIT at 8 states (counts at chance). Option: A-fake3 (`BIT 3 SET` paired with a wrong G). Report the law effect as an interaction (law - no law, A-full minus A-no3), paired per question. Likely null named: Alchemy's counts already give n and SET is trained at 2 and 4, so BIT 3 may be redundant rather than decoration.
- M3. No positive control that L is read at all (L is mostly predictable from B in training). Test on held-out cube4/scr4/grid: T2 vs T1 by episode length, and a swapped law. Train with L dropped part of the time.
- M4. Wrong-law test invalid as stated (contradicts counts; mismatched L+B never trained). Add a valid-but-irrelevant law (`SPACE MOD 7 ; ACT STEP`) and a nonsense law; predict per-rule signatures (SPLIT hits SQUARE/ELIM/lookup-unclosed, not STAYS/UNDO/PSTAY; wrong n hits CNT).
Should-fix: S1 wording on G (a table in fixed notation); S2 A-B confounded by task scheduling and by T6 (true distances = direct structure supervision); S3 A-noP also loses T7's answer targets; S4 derive.check is Alchemy-only (8 states, 6 actions); S5 slots are not causal in time (fewer targets per step), put the question in the decoder, precompute closures, per-task loss averaging, time A-full first, watch the 0.5 plateau; S6 score cube-specific groups and 53's dependence with law vs no law, rely on paired within-model contrasts; S7 name scr3 and rand3 episodes too.
Cut first: T7 + A-noP, then T6, then post-training test 5.

Pending his answer (12-29): his question that the process belongs inside the pool (internal, sequential), not as written working. Claude's proposal in the chat: the middle = the pool (fast-weight W per episode) plus R thinking rounds after the events; interpret round by round (linear read-out of facts from W against derive.closure's round numbers: chain vs settling; causal edits of W; a frozen read-out translator); supervised vs unsupervised rounds as an arm; T7 out of joint training. Not applied until he answers.

## Draft 2 changes (2026-12-29, after the blind review and his pool / normalisation points)

Order: round 2A first (POOL_PROCESS_DESIGN.md: the process inside the pool), then this design as round 2B with that pool as the middle space. Changes to this design, applied when 2B is built:
- T7 (written working) and A-noP removed: the working now lives inside the pool's rounds (2A); a frozen read-out translator may be added as a tool.
- T6 (true distances) removed from training (direct structure supervision, confounds A-B); kept as a test only.
- M1: T4/T5 only for cube, grid and ring families; G as per-axis edge lists, one token per vertex; lengths counted before building.
- M2: scr3 behaviour (`BIT 3 SPLIT`) in every arm, so `BIT 3` is read and written in every arm; the only difference between A-full and A-no3 is SET-at-3 as a description. Naming = SET vs SPLIT at 8 states. A-fake3 (`BIT 3 SET` with a wrong drawing) if affordable. Law effects reported as paired interactions (law - no law, A-full minus A-no3). The redundancy null stated in advance.
- M3: positive control on held-out cube4 / scr4 / grid episodes (law vs no law by episode length; swapped law); L dropped in 30% of training examples.
- M4: wrong laws plus a valid-but-irrelevant law and a nonsense law, with per-rule predictions written before the run (SPLIT hits SQUARE, ELIM, lookup-unclosed; wrong n hits CNT).
- S7: name scr3 and rand3 episodes as well; S4: rule sets per family, derive.check generalised before use; S5: question in the decoder, per-task loss averaging, precomputed closures; S6: cube-specific groups and 53's dependence with law vs no law.
