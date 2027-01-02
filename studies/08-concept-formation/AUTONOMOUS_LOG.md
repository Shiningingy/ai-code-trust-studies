# Study 08: log of steps run while Zili Luo was away

Started 2026-12-24. His instruction: "you can do experiments follow the AGENT_EXPERIMENT_HANDOFF.md freely, but leave a trace like what's the step, why, and what's the result, what does it mean."

Each entry has the same five parts: **Step**, **Why**, **Ran**, **Result**, **What it means**. Full tables are in README.md and output files are named under each entry. Choices made without him are marked "Claude's choice" so he can refuse them. Commits are local only; nothing is pushed.

Where this sits in the handoff (`E:\ideas\AGENT_EXPERIMENT_HANDOFF.md`): the step-1 fast-weight memory is the "active episodic memory" of the handoff's Section 3, wake phase only, with backprop training its slow weights. That makes it the handoff's M0 "backprop thermometer" for the memory part, not yet a non-backprop learner.

## Where things stand (written 2026-12-25 morning, after entry 7; autonomous runs stopped here)

**What was found, in five lines**

1. A fast-weight memory (write each event into a per-episode matrix, read it back with a question) can replace attention on symbolic Alchemy. With one read it does lookup and the undo rule, and it cannot chain facts (entries 1-2).
2. Reading the memory again with what came back gives chaining. 3 reads beat the transformer early with 64% of its parameters (entry 5). The gain is from the reads, not the size (entry 6).
3. Trained longer, the two end up level: at about 100,000 steps both are at about 0.89-0.90 determined accuracy and 0.77-0.79 on 3+ facts, with the cube graph in 0.25-0.36 of late steps (entry 7). The memory's lead was a head start.
4. They get there with different habits. In worlds that keep Alchemy's surface statistics but are not cubes, the memory applies the square rule more and lets it leak into lookup. The transformer keeps lookup apart and matches the whole episode (entries 4, 5, 7).
5. Neither builds the full cube by 100,000 steps of backprop at this size (all 48 right in 0.15-0.22 of late steps; the oracle 0.87; the 20-hour transformer 0.40).

**Step 1 of the brain-area plan is done.** His aim for it was to show that the new part is trainable. It is, as well as attention per step and with fewer parameters.

**Defaults proposed for the handoff's Section 4.** Claude's proposals, not built. Section 4 says to settle these with him.

| Decision | Proposed default | Why |
|---|---|---|
| 1. Environment | Keep the study's own generator (`data.py`), the handoff's option A. Add its ring and 2x4 grid controls next to the cube-breaking worlds of `33_world_violation.py` | It already gives full control. 33 already covers worlds that look like Alchemy but are not cubes |
| 2. 3-D geometry stream | Walks on cube, tetrahedron and cone written in the same event format as Alchemy episodes (node tokens redrawn per walk, edge labels as actions) | The memory then reads both streams the same way, and topology is comparable without coordinates (the handoff's pitfall) |
| 3. First non-backprop rule | Predictive coding on the 3-read memory's slow weights, one rule only | Under known conditions it approximates backprop, so the current runs are a direct thermometer, and any gap can be put down to the rule |
| 4. Free-energy reuse | Postpone until concept cells exist. Then soft competition first, winner-take-all later | Nothing to route yet |
| 5. Working memory | The delta fast-weight memory with 3 reads, as built and tested here | Step 1 measured it. It is the handoff's baseline option (an associative matrix) |

**What Claude could still run without a design decision** (not started, his call): the handoff's M0 task splits from Saha et al. (missing transitions, composition, decomposition) on both networks, to see whether the memory changes the composition-decomposition asymmetry; and a second seed of the transformer trained to 100,000 steps (only one exists), to settle the order in entry 7.

---

## Entry 1: seed-1 stall diagnosed (2026-12-24, before he left)

- **Step:** find out why the memory models with seed 1 never learned recall.
- **Why:** a design that fails one start in three makes every later comparison unreliable.
- **Ran:** `32_fw_stall_check.py` (inside check), `step1_stall_swap.ps1` (weights vs episode order, 6 runs), `step1_stall_fix.ps1` (easy start vs lower learning rate, 5 runs).
- **Result:** the stuck network answers "one of this episode's stones" and never binds stone + potion to result. The starting weights decide it (1 of 7 seeds stuck, 1 late). The easy start (`--repeat-frac 0.5 --easy-steps 500`) fixes it: seed-1 recall 0.98-0.99.
- **What it means:** binding needs an early signal, the same lesson as the spreading network in stage (a). The easy start is now the default for memory models.

## Entry 2: 20,000-step runs (2026-12-24)

- **Step:** train the 1-read memories (Hebbian, delta) and the transformer for 20,000 steps, seeds 0 and 1.
- **Why:** at 4,500 steps all three were near guessing on answers needing 3+ facts. Do the memories keep their small early lead with more training?
- **Ran:** `step1_long.ps1`.
- **Result:** the memories flatten at about 0.79 determined accuracy. The transformer reaches 0.82, with 3+ facts 0.58 vs 0.50-0.52 and 2 facts 0.99-1.00 vs 0.97.
- **What it means:** one read cannot chain facts. This points to depth (number of reads) as the missing piece, which is step 1b.

## Entry 3: cube test on behaviour, 20,000-step networks (2026-12-24 night)

- **Step:** `14_cube_tests.py` test 1 (now with `--arch`). After every event, take a network's answers to all 48 questions as an implied world. Is that world a cube (each stone moved by 3 potions, each potion moving 4, every move undone, the cube graph), and is it the right one?
- **Why:** the handoff's M2 asks which level a network is at: shortcuts (0), lookup graph (1) or cube (2). This is the existing behavioural test, run on the memory models for the first time.
- **Ran:** on the six `L1_*` networks. Outputs `output/stage_a/step1/14_cube_L1_*.txt`. Test 2 (memory geometry) is transformer-only and was skipped for the memories.
- **Result** (late steps, 17-28 events; share of steps whose answers form the cube graph / all 48 right): memories 0.002-0.004 / 0.000, transformer 0.024-0.030 / 0.009-0.011. For reference, the transformer earlier reached 0.024 after 2 hours on CPU and 0.501 / 0.399 after 20 hours. The oracle's most likely world is 0.961 / 0.866.
- **What it means:** at 20,000 steps no network has built the whole cube; this test cannot separate them yet. It needs either far longer runs (the transformer took about 10 hours to reach 50%) or a more local test. Entry 4 is that local test.

## Entry 4: square test in worlds that break the cube (2026-12-24 night)

- **Step:** new script `33_world_violation.py` (handoff M2.1, commutativity probe + topology-violation stress test, also the first of M0's negative-control worlds). No training. Probe episodes come from three kinds of world, all with Alchemy's surface statistics: each stone moved by 3 potions, each potion moving 4 stones, every move undone by its partner.
  - **cube:** the real one, as the control.
  - **cube graph, non-commuting:** the moves still join the stones into a cube, but the potion pairs split its edges differently, so "potion 1 then 2" and "2 then 1" need not meet.
  - **other graph:** 3 random disjoint pairings, giving a 3-regular graph that is not a cube.

  Square question: shown A -p1-> B, B -p2-> C, A -p2-> D, then ask D + p1. The cube rule says C. In the broken worlds C is usually wrong. A network answering C there is applying the cube rule.
- **Why:** test 1 needs the whole cube at once. Squares are the cube's smallest piece (commutativity), so they show a partial cube rule much earlier. In the broken worlds, applying the cube rule is a mistake, which separates "uses the cube rule" from "looks facts up".
- **Ran:** 2,000 episodes per kind (10-20 experiments, no rewards), on the 20-hour transformer `TF_long2_s0` and the six `L1_*` networks. Output `output/stage_a/step1/33_world_violation_L1.txt`. Violations are split in two:
  - **clean:** only the square bears on the answer.
  - **undo shown:** the reverse move into D by p1's partner was shown, so lookup of that undo gives the truth.

| Network | Cube worlds: square answered C (= truth) | Broken worlds, clean: answers C | Broken worlds, undo shown: answers truth / C |
|---|---|---|---|
| transformer, 20 hours | 0.982 | 0.26-0.32 | 0.43-0.52 / 0.20-0.23 |
| transformer, 20k steps (2 seeds) | 0.72-0.73 | 0.21-0.26 | 0.65-0.74 / 0.11-0.15 |
| memory delta, 20k (2 seeds) | 0.53-0.54 | 0.13-0.15 | 0.75-0.84 / 0.03-0.08 |
| memory Hebbian, 20k (2 seeds) | 0.51 | 0.09-0.15 | 0.77-0.86 / 0.01-0.06 |

Recall stays 0.97-1.00 in every world for every network. Lookup does not depend on the world. Answering C by chance would be about 1/8 = 0.125. In clean violations the truth is "nothing happens" in about 2/3 of cases, so the "truth" share there mostly measures a default and is not shown.

- **What it means:**
  1. **The memory models show no square rule.** In broken worlds they answer the cube completion at chance level (0.09-0.15), and they follow a shown undo 75-86% of the time. That is lookup plus the undo rule, Level 0/1 in the handoff's terms. It fits entry 2: one read cannot combine three facts.
  2. **The transformers carry a cube prior that competes with direct evidence.** Even when the undo is shown, the 20-hour transformer gives the truth only 43-52% of the time and the cube completion 20-23%. The 20k-step transformer gives the truth 65-74%. More cube training means more often overriding a fact it was shown.
  3. **But the 20-hour transformer does not apply the square rule locally.** It completes 98% of squares in real cubes, yet only 26-32% when the square is a violation (about 2-2.5x chance). When the rest of the episode does not fit a cube, it falls back to "nothing happens" (0.41). Claude's reading: it matches the whole episode against cube-shaped worlds rather than applying a local rule of commutativity. That fits the earlier finding that the cube is rebuilt every episode rather than stored as a shared frame.
  4. For the brain-area plan: a "cube cell" built later (handoff M3) would have to beat this. In a broken world it should be rejected (the handoff's Empty-Cell Negative Control), and in a real cube it should supply the square rule even when the episode is sparse.

## Entry 5: step 1b, 2 and 3 reads (2026-12-24 night)

- **Step:** the delta memory with 2 and 3 reads (`fw-delta-h2`, `fw-delta-h3`). Each read's result goes into the next read's question. Seeds 0 and 1, 20,000 steps, easy start.
- **Why:** entries 2 and 4 say one read cannot chain facts. His order was "shallow at the beginning and deeper with exposure", and here depth = number of reads.
- **Ran:** `step1b_hops.ps1`, then `06_accuracy.py`, `17_miss_depth.py`, `14_cube_tests.py` and `33_world_violation.py` on the four networks. Outputs `output/stage_a/step1/*_hops.txt` and `14_cube_L1b_*.txt`.
- **Result** (seed 0 / seed 1; transformer at the same 20,000 steps for comparison):

| | 1 read | 2 reads | 3 reads | transformer |
|---|---|---|---|---|
| parameters | 0.39M | 0.49M | 0.58M | 0.92M |
| determined accuracy | 0.789 / 0.788 | 0.834 / 0.838 | **0.858 / 0.850** | 0.816 / 0.818 |
| 2 facts | 0.974 / 0.966 | 0.989 / 0.992 | 0.995 / 0.996 | 0.994 / 0.999 |
| 3+ facts | 0.516 / 0.516 | 0.627 / 0.638 | **0.689 / 0.667** | 0.579 / 0.582 |
| cube graph, late steps (test 14) | 0.004 / 0.004 | 0.067 / 0.069 | **0.139 / 0.095** | 0.024 / 0.030 |
| all 48 right, late steps | 0.000 | 0.033 / 0.033 | 0.046 / 0.026 | 0.011 / 0.009 |
| square in real cubes (test 33) | 0.53 / 0.54 | 0.89 / 0.91 | 0.92 / 0.91 | 0.72 / 0.73 |
| broken worlds, clean: says C (range, both seeds and both broken kinds) | 0.13-0.15 | 0.34-0.39 | 0.33-0.37 | 0.21-0.26 |
| broken worlds, undo shown: truth (range) | 0.75-0.84 | 0.49-0.61 | 0.51-0.58 | 0.65-0.74 |
| broken worlds, undo shown: says C (range) | 0.03-0.08 | 0.22-0.29 | 0.20-0.25 | 0.11-0.15 |

  The 3-read runs were still climbing at the end (0.835 at 10,000 steps, 0.858 at 20,000). For scale, the transformer on CPU earlier reached the cube graph in 0.024 of late steps at 25,000 steps and 0.130 at 40,000. The 20-hour transformer reached 0.85 on 3+ facts.

- **What it means:**
  1. **Depth = reads works.** Each added read raises chaining: 3+ facts go 0.52 → 0.63 → 0.68. With 3 reads the memory beats the transformer on every measure at the same step count, with about 64% of its parameters.
  2. **The cube starts to form about twice as fast per step.** With 3 reads, the cube-graph share after 20,000 steps (0.10-0.14) is about what the transformer had after 40,000. This is per step, not per minute: 3 reads cost more time per step on this GPU (65 vs 27 min with four runs sharing it).
  3. **The deeper memory applies the square rule more, and more locally, than any transformer.** In broken worlds it answers the cube completion 0.33-0.39 of the time (20-hour transformer 0.26-0.32, 20k-step transformer 0.21-0.26), and it overrides a shown undo as often as the 20-hour transformer does. Its recall also drops a little in broken worlds (0.94-0.96), so the cube rule leaks into lookup. This is a cube prior learned after 20,000 steps. Whether it is a shared frame or rebuilt each episode is not tested yet.
  4. **Open: reads or size?** 3 reads also means more parameters. Step 1c (running) is the control: 1 read plus 4 feed-forward blocks, with the same parameter count (584,452 vs 584,580), and 4 reads.

## Entry 6: step 1c, reads or size? (2026-12-25 early morning)

- **Step:** two new networks, seeds 0 and 1, 20,000 steps, easy start, same settings as step 1b. (a) `fw-delta-h1-f4`: one read, then 4 feed-forward blocks instead of 1 (584,452 parameters, against 584,580 for 3 reads). (b) `fw-delta-h4`: 4 reads (683,908).
- **Why:** entry 5 left this open. 3 reads also means more parameters, so the gain could come from size. (a) has the size of 3 reads but reads once. (b) asks whether more reads keep helping.
- **Ran:** `step1c_size.ps1` (new option `ff_blocks` in `model_fw.py`, token `f<k>`), then `06_accuracy.py`, `17_miss_depth.py`, `14_cube_tests.py` and `33_world_violation.py` (2,000 episodes per kind). Outputs `output/stage_a/step1/*_1c.txt` and `14_cube_L1c_*.txt`.
- **Result** (seed 0 / seed 1; the 1-read and 3-read columns are from entries 2 and 5):

| | 1 read | 1 read + 4 FF blocks | 3 reads | 4 reads |
|---|---|---|---|---|
| parameters | 0.39M | 0.58M | 0.58M | 0.68M |
| determined accuracy | 0.789 / 0.788 | 0.795 / 0.795 | 0.858 / 0.850 | 0.855 / 0.856 |
| 2 facts | 0.974 / 0.966 | 0.989 / 0.980 | 0.995 / 0.996 | 0.994 / 0.995 |
| 3+ facts | 0.516 / 0.516 | 0.528 / 0.533 | 0.689 / 0.667 | 0.681 / 0.685 |
| cube graph, late steps (test 14) | 0.004 / 0.004 | 0.002 / 0.002 | 0.139 / 0.095 | 0.102 / 0.115 |
| all 48 right, late steps | 0.000 | 0.000 / 0.000 | 0.046 / 0.026 | 0.043 / 0.026 |
| square in real cubes (test 33) | 0.53 / 0.54 | 0.52 / 0.56 | 0.92 / 0.91 | 0.94 / 0.92 |
| broken worlds, clean: says C (range) | 0.13-0.15 | 0.13-0.16 | 0.33-0.37 | 0.35-0.38 |
| broken worlds, undo shown: truth (range) | 0.75-0.84 | 0.79-0.83 | 0.51-0.58 | 0.47-0.61 |
| recall in broken worlds (range) | | 0.955-0.969 | 0.94-0.96 | 0.944-0.952 |
| minutes for 20,000 steps (4 runs sharing the GPU) | | 48 | 65 | 72 |

  Training curves of 3 and 4 reads overlap step for step (determined accuracy at 2,000 / 6,000 / 10,000 / 14,000 steps, seed 0: 3 reads 0.777 / 0.822 / 0.835 / 0.845, 4 reads 0.778 / 0.821 / 0.835 / 0.843). The 1-read + 4 FF network flattens early (0.742 / 0.777 / 0.785 / 0.789).

- **What it means:**
  1. **Reads, not size.** With the parameter count of 3 reads but only one read, the network behaves like the 1-read memory on every measure: chaining 0.53, no cube, no square rule. The extra blocks buy a little on 2-fact questions (0.98-0.99 vs 0.97) and nothing past that. Chaining needs the network to go back to the memory with what it got from the last read. More processing of one read's result does not replace that.
  2. **3 reads are enough for now.** A 4th read adds nothing at 20,000 steps and costs about 10% more time. Whether it pays off later in training was not tested. Step 1d uses 3 reads.
  3. **The cube prior comes with the reads too.** Both the cube completion in broken worlds (0.35-0.38) and overriding a shown undo appear only in the networks that read more than once. So for this memory, "going back to the memory" is what makes both the chaining and the cube-shaped bias.
  4. For the brain-area plan: this fits his order "shallow at the beginning, deeper with exposure" in one sense: depth here is repeated retrieval, not a bigger network. A human analogy (recalling, then recalling again from what came back) is Claude's reading, not tested.

## Entry 7: step 1d, a long 3-read run (started 2026-12-25 ~01:20)

- **Step:** continue both 3-read networks (`L1b_fw_delta_h3_s0/s1`, 20,000 steps) for 80,000 more steps (100,000 in all), with fresh training episodes (data seeds 100 and 101), plain queries, a snapshot every 30 minutes.
- **Why:** entry 5 found that the 3-read memory forms the cube in about half the steps the transformer needed. The 20-hour transformer (`TF_long2_s0`) is the best cube-former so far (late steps: cube graph 0.50, all 48 right 0.40; 3+ facts 0.85). Does the memory get there, and in how many steps? This is still step 1 (backprop, no new design), so no open design decision is touched.
- **Ran:** `step1d_long_h3.ps1`, 234 minutes for both runs together on the GPU (finished 05:16). Then 06, 17, 14 and 33 on both networks, and 14 on their 60, 120 and 180-minute snapshots. For a fair comparison at the same step count, the same tests ran on the transformer's 7-hour CPU snapshot `TF_long_s0_m0420` (about 98,000 steps; the 20-hour transformer continued from that run). Outputs `output/stage_a/step1/*_1d.txt`, `14_cube_L1d_*.txt`, `*_TF_m0420.txt`, `14_cube_TF_long_s0_m0420.txt`.
- **Result** (memory seed 0 / seed 1 at 100,000 steps; one transformer at about 98,000):

| | 3-read memory | transformer | 20-hour transformer (for scale) |
|---|---|---|---|
| parameters | 0.58M | 0.92M | 0.92M |
| determined accuracy (training log) | 0.897 / 0.889 | 0.898 | 0.922 |
| certain, inferred (06) | 0.841 / 0.828 | 0.843 | |
| 3+ facts | 0.786 / 0.766 | 0.793 | 0.85 |
| cube graph, late steps | 0.356 / 0.249 | 0.334 | 0.501 |
| all 48 right, late steps | 0.180 / 0.148 | 0.219 | 0.399 |
| square in real cubes | 0.98 / 0.97 | 0.96 | 0.98 |
| broken worlds, clean: says C (range) | 0.34-0.40 | 0.26-0.31 | 0.26-0.32 |
| broken worlds, clean: says "stays" (range) | 0.23-0.27 | 0.36 | |
| broken worlds, undo shown: truth (range) | 0.53-0.61 | 0.48-0.51 | 0.43-0.52 |
| recall in broken worlds | 0.94 | 0.99 | 0.99 |

  Cube graph at late steps along the way (total steps; memory seed 0 / seed 1 vs transformer):

| steps | memory | transformer |
|---|---|---|
| 20,000 | 0.139 / 0.095 | 0.024-0.030 (20k-step runs) |
| about 40,000 | 0.236 / 0.171 | 0.130 |
| about 61,000-70,000 | 0.284 / 0.171 | 0.289 (70,000) |
| about 81,000 | 0.310 / 0.221 | |
| about 98,000-100,000 | 0.356 / 0.249 | 0.334 |

- **What it means:**
  1. **The memory's lead is a head start, not a better end point.** It is ahead up to about 40,000 steps (cube graph 0.17-0.24 vs 0.13). By about 65,000 steps the two are level, and at 100,000 they are level on every accuracy measure. The transformer is slightly ahead on fully right worlds (0.22 vs 0.15-0.18). The memory gets there with 64% of the parameters, so as a replacement for attention it is as good per step but not better.
  2. **The two seeds drift apart.** Seed 1 trails seed 0 on the cube (0.25 vs 0.36) at equal accuracy, so with one transformer seed the order between the two kinds is not settled. Two numbers within 0.1 here should be read as level.
  3. **Same score, different habits.** In broken worlds the memory applies the square rule more (0.34-0.40 vs 0.26-0.31), falls back to "stays" less, and loses some recall (0.94 vs 0.99). The transformer keeps lookup apart from the rule. Claude's reading: in the memory the cube rule lives in the same reads that do lookup, so it leaks into them. The transformer keeps them in separate parts, as found in its circuit (recall head vs inference head).
  4. **For the brain-area plan, step 1's goal is met:** his first aim was to show the new part is trainable. A fast-weight memory with 3 reads replaces attention and trains as well per step, with fewer parameters. Neither kind gets near the oracle's full cube (0.15-0.22 all right vs 0.87) by 100,000 steps of backprop at this size. The handoff's open design questions (Section 4) are the next lever, and they are his to settle.

---

## Entry 8: step 2a, concept first + explaining translator (his go, 2026-12-25 morning)

This step was chosen by him, not autonomously: "go ahead" on Claude's step-2a proposal, with the translator written as a grammar he described. Design: [STEP2_CONCEPT_DESIGN.md](STEP2_CONCEPT_DESIGN.md).

- **Step 2a-0, no training:** `derive.py`, a rule engine that writes proofs in his grammar, and `34_derivation_coverage.py`, a check on the probe set. Output `output/stage_a/step2/34_derivation_coverage.txt`.
  - Every derived answer is the truth, and every proof passes the checker (1.000). Nothing is derived where the oracle is unsure.
  - Coverage with the 7 first rules: 33% of certain, not-shown answers. Adding SIDE and PAIR raises it to 41%, 39% within 12 lines.
  - Meaning: most of what the oracle is sure of (about 60%) comes from ruling out whole worlds, not from a short local chain. The translator can therefore only explain a minority of certain answers. The rest get "NOPROOF".
- **Step 2a, training (done 10:30, about 110 min per run, four at once on the GPU):** `step2a_concept.ps1`. `cn` (concept + translator) and `cn-notr` (concept only), seeds 0 and 1, 20,000 steps, easy start. Parameters: `cn` 1.47M, `cn-notr` 1.05M, against 0.58M for the 3-read memory. The slot attention blocks add size, and step 1c found that size alone does not help. Evaluation at the end: 06, 17, 14, 33 on the direct answers; `36_explain_eval.py` on the explanations, with the edit test and the symbol-free check. Added afterwards: `37_symbol_free.py`, the same symbol-free check on all four networks (36 runs only on networks with a translator).

**Result.** Outputs in `output/stage_a/step2/` (`06_accuracy_2a`, `17_miss_depth_2a`, `14_cube_S2a_*`, `33_world_violation_2a`, `36_explain_S2a_cn_s*`, `37_symbol_free_2a`). All at 20,000 steps; the 3-read memory at 20,000 steps (step 1b) and at 100,000 (step 1d) for comparison.

| | 3-read memory, 20k | concept only (`cn-notr`), 20k | concept + translator (`cn`), 20k | 3-read memory, 100k | transformer, ~98k |
|---|---|---|---|---|---|
| certain, inferred (06) | 0.782 / 0.769 | **0.842 / 0.864** | 0.603 (stuck) / 0.797 | 0.841 / 0.828 | 0.843 |
| 3+ facts (17) | 0.689 / 0.667 | **0.792 / 0.831** | 0.376 (stuck) / 0.719 | 0.786 / 0.766 | 0.793 |
| cube graph, 17-28 events (14) | 0.139 / 0.095 | **0.434 / 0.521** | 0.000 / 0.200 | 0.356 / 0.249 | 0.334 |
| all 48 right, 17-28 events | 0.046 / 0.026 | **0.302 / 0.406** | 0.000 / 0.087 | 0.180 / 0.148 | 0.219 |
| recall in cube-breaking worlds (33) | 0.95 | 0.87 | 0.50 (stuck) / 0.91 | 0.94 | 0.99 |
| square rule in real cubes | 0.92 / 0.91 | 0.97 / 0.99 | 0.00 / 0.95 | 0.98 / 0.97 | 0.96 |

1. **The question-free concept helps a lot.** With the memory read by 8 slots that never see the question, the network reaches at 20,000 steps what the 3-read memory and the transformer reached at 100,000. Its implied world is more often the cube (0.43 / 0.52), and all 48 answers are right more often (0.30 / 0.41). Both seeds agree.
2. **The price is exact recall in worlds that break the cube** (0.87 vs 0.95). The concept is a summary that assumes the cube, so a shown fact that contradicts it is sometimes overwritten by the cube completion.
3. **The translator hurts the answers.** Seed 0: the direct answer head stuck at step 2,000 on a fixed, roughly 50/50 answer and never moved (determined accuracy 0.569 for 18,000 steps), while its translator kept learning (loss 0.50 → 0.27). Seed 1 trained but stayed behind the concept-only runs: cube 0.20 vs 0.43-0.52. Learning to write the rule engine's proofs competes with forming the concept rather than helping it.
4. **Explanations (seed 1, the run whose answer head works):**

| question group | writes a proof | proof valid | identical to the engine's | conclusion right | agrees with direct answer |
|---|---|---|---|---|---|
| shown (lookup) | 0.99 | 0.94 | 0.91 | 0.95 | 0.95 |
| reached by the rules | 0.86 | 0.64 | 0.64 | 0.82 | 0.82 |
| certain, rules can't reach | 0.23 (else "no short account") | 0.00 | 0.00 | 0.46 | 0.53 |
| open (oracle unsure) | 0.02 (else "no short account") | 0.00 | 0.00 | 0.93 possible | 0.90 |

   Valid proofs are almost always the engine's exact proof: copying, as expected. It mostly knows when it has no short account (77% for the unreachable certain answers, 98% for open questions). An example of a valid 2-step account: `? p3,s6 -> p3,s5 -> s5 (SEEN) ; p4,s5 -> s6 (SEEN) ; p1,s6 -> s5 (SEEN) ; p3,s6 -> s6 (SIDE) => s6`. A typical failure: right-looking lines with wrong premises, e.g. `? p1,s4 -> p1,s1 -> s0 (SEEN) ; p1,s0 -> s0 (STAYS) => s0` (truth s6).
5. **Edit test (seed 1):** removing an experiment the explanation cites changes the direct answer 9.3% of the time; removing one it does not cite changes it 0.2% of the time. So the cited facts matter about 40 times more than the uncited ones, but the answer usually survives losing one, even when the oracle is no longer sure (changes 7.6% then). The network has other routes to the same answer: other facts and the cube prior. (Seed 0's 0.000 only reflects its stuck answer head.)
6. **Symbol-free check: the concept is still mostly the symbols, in all four networks.** Centred cosine, flat slots: same world with redrawn symbols 0.01, another world with the same symbols 0.25-0.41. Slot averages: 0.04-0.11 vs 0.62-0.76. The concept-only runs are slightly less tied to symbols than the translator runs (0.09-0.11 vs 0.04-0.05 for the same world), a small difference.

**What it means.**
- "Concept first" is a real gain in this setting: summarising the episode before seeing the question gives better answers and more of the cube, sooner. **Caveat:** the concept network also has more parameters (1.05M vs 0.58M) and a 2-layer answer head. Step 1c showed that feed-forward size alone does not help, but this is a different kind of size. The clean control is the same answer head reading the memory *with* the question (no bottleneck), at equal size. That is the next run I would make.
- The concept is a summary of *this episode's symbols*, not a symbol-free cube. The structure shows in what it does with the symbols. A symbol-free code would need a split like TEM's (structure apart from sensory identity); nothing here forces one.
- The translator is understandable and mostly honest about when it has no account, but explaining by imitation costs accuracy, and its explanations are only partly faithful (cited facts matter more, not decisively). Options: train the translator on a frozen concept (no competition, a pure read-out test), or give it a small weight.

**Follow-up, 2026-12-27 (his questions).**
- `38_stuck_example.py`: one episode, seed 0 vs seed 1. Seed 0's answer head answers "the asked stone stays" at about 0.52 for every question, the base rate: the same "nothing happens" trap as the first stage (a) runs. Its translator meanwhile writes the right `SEEN` line, so the facts are in the concept and only the answer head fails to read them. This corrects the "translator takes the space" reading for seed 0; that reading may still hold for seed 1, untested.
- `39_translator_as_answer.py`: the translator is a second answer pathway, since every training target ends with `EQ <true answer>`. Answer accuracy (800 questions per group):

| | seed 0: direct / translator after its own lines / translator with no lines | seed 1: same |
|---|---|---|
| shown | 0.52 / **0.85** / 0.50 | 0.99 / 0.97 / 0.47 |
| reached by the rules | 0.85 / 0.72 / 0.74 | 0.96 / 0.85 / 0.66 |
| certain, rules can't reach | 0.46 / 0.35 / 0.43 | **0.68** / 0.41 / 0.44 |

  With the rule engine's correct proof fed in, the translator answers right 1.00. With the last line's result changed to a wrong stone, it copies the wrong line 34-39% of the time and still gives the truth 61-66%.
  - Meaning: the translator answers by writing first. Without lines it cannot even recall a shown fact (0.47-0.50); after writing the `SEEN` line it can (0.85-0.97). The lines work as a scratchpad, like chain-of-thought. In seed 0 this route works where the answer head is stuck. But where no short chain exists (certain answers reached only by ruling out worlds), the direct head is far better (0.68 vs 0.41): that knowledge does not fit in a chain. The final answer follows its own last line only partly (34-39%); the rest comes from the concept directly.
  - Caveat: "no lines" is forced with `NOPROOF EQ`, which in training only preceded questions with no short proof, so for shown questions the prompt itself says "not shown"; the 0.47-0.50 may partly reflect that.

## Entry 9: step 2c, the translator as a monitor; inside the concept slots (his direction, 2026-12-27)

**Why.** His correction: "my original idea is the translator is used to monitor the answer head's reasoning process... but now the translator itself becomes a answer pathway." So: a monitor that reads the answer head, cannot change it, and reports the head's answer rather than the truth. Plus his questions about what is inside the 8 slots.

**What ran.**
- `40_monitor.py`: base = the trained concept-only networks (`S2a_cnnotr_s0/s1`), frozen. Monitor = 2-layer decoder, 8,000 steps, trained alone. Mode `head`: reads only the answer head's 3 internal states for the question (input, after layer 1, after layer 2). Mode `concept`: reads the 8 slots instead (control). Target: rule-engine proof + `EQ <head's answer>`; `NOPROOF EQ <head's answer>` when the head is wrong or no proof exists within 12 lines. About 30 min for all four together on the GPU.
- `44_monitor_headwrong.py`: every probe question with a rule proof where the head is wrong (673 / 286), against 600 where it is right.
- `41_slot_look.py`, `42_slot_zero_and_dims.py`, `43_flip_concept.py`: slots, dimensions, zeroing, negating, swapping concepts.

**Result.**

| | head monitor, s0 / s1 | concept monitor, s0 / s1 |
|---|---|---|
| shown: proof valid | **0.97 / 0.97** | 0.88 / 0.90 |
| reached: proof valid | 0.57 / 0.55 | 0.55 / 0.56 |
| reports the head's answer, rules can't reach | **0.81 / 0.79** | 0.59 / 0.56 |
| head WRONG (rule proof exists): writes NOPROOF | **0.65 / 0.53** | 0.28 / 0.22 |
| head right: writes NOPROOF (false alarm) | 0.09 / 0.06 | 0.09 / 0.06 |

Inside the slots (both seeds alike):
- No slot specialises: all read events of every age about equally (slight preference for events where the stone stayed); the answer head spreads its attention 0.10-0.16 over all 8; removing any one slot costs 1-10 points, none is critical; slots are dissimilar (cosine 0.1-0.3).
- A slot set to zero = a slot set to its mean (within 1 point). All 8 slots zero: the head answers "the asked stone stays" (shown 0.495, the base rate), exactly what step 2a seed 0's stuck head did.
- No single dimension of the 128 matters (each at most 1 point), and neither does any random direction: the code is spread over many directions, with redundancy.
- Negated concept (-z or 2*mean - z): no "opposite" answers, mostly back to "stays".
- Swapped concept, other world with the same symbols: the answers follow the donor world (0.89-0.90 on questions where the two worlds differ, 0.03 the episode's own). Same world with redrawn symbols: not recognised (back to "stays", 0.74-0.76).

**What it means.**
- A monitor that reads the answer head describes shown facts better than one reading the concept (0.97 vs 0.88-0.90): the head has already picked out the fact the question needs.
- The head's internal states carry a "this answer has no support" signal: reading them, the monitor flags 53-65% of the head's wrong answers at a 6-9% false-alarm rate; reading the concept, only 22-28%. Caveat: it was trained to write NOPROOF for wrong answers, so this shows the signal is there and generalises to held-out episodes, not that the monitor discovered it alone.
- Not shown yet: that the monitor's lines describe how the head actually computes. That needs the SAE + joint ablation step (planned next): turn off features and check that answer and account change together. 42 warns that single-feature ablations may show little, given the redundancy.
- The concept is a complete, transplantable world model, written in this episode's symbols. It is a mixture spread over all slots, as in his "noisy concept cells" idea, so it can't be read slot by slot.

**Hypothesis check (his, 2026-12-27): do the translator and the answer head fight on z over the NOPROOF questions?** The claim: the 61% of certain answers the rules can't reach share the NOPROOF token with open questions, so on those the translator pushes z toward "open" while the answer head pushes toward one answer. `45_grad_conflict.py` measures it directly: per question, the cosine between the two losses' gradients on that question's z, at initialisation and trained.

| cosine, trained s0 / s1 | 1st token (proof vs NOPROOF) | answer token after EQ | all tokens |
|---|---|---|---|
| shown | -0.01 / 0.13 | 0.00 / 0.02 | 0.01 / 0.19 |
| reached | 0.01 / 0.05 | 0.00 / 0.04 | 0.01 / 0.06 |
| elim (certain, rules can't reach) | -0.00 / **-0.09** | 0.05 / 0.18 | 0.04 / 0.10 |
| open | -0.02 / **-0.08** | 0.21 / 0.42 | 0.19 / 0.41 |

At initialisation every cosine is within 0.03 of zero.
- The premise is half right: NOPROOF is shared by elim and open. But the target continues `EQ <true answer>` for both, the same answer the head is trained on, and that part of the gradient points the same way as the head's (0.18-0.42 in seed 1).
- The proof-vs-NOPROOF decision itself does pull slightly against the head on exactly elim and open in seed 1 (-0.09, -0.08), the direction the hypothesis predicts, but weakly; in seed 0 it is zero.
- It does not explain seed 0: its head failed on shown questions too (0.509), where no NOPROOF is involved, and its concept held the shown facts (the translator wrote them; 38).
- Limits: measured at the start and the end only (no checkpoint near step 2,000, where seed 0 stuck); near-orthogonal gradients can still compete for the same capacity, which a cosine does not show.
- His proposed z.detach() control is in effect step 2c's concept monitor (frozen concept-only base, readout trained alone): accuracy stays at the concept-only level, explanations a little weaker than co-trained (shown valid 0.88-0.90 vs 0.94, reached 0.55-0.56 vs 0.64). The split-token control (NOPROOF_CERTAIN vs NOPROOF_OPEN) is not run.

**The space of concepts (his question, 2026-12-27: can the aggregated world be manipulated; are parts always dependent?).** `46_concept_space.py`, concept-only networks, 3000 worlds of 12+ experiments, concept after the last event. Seeds 0 / 1 alike.
- Dimensions: 90% of the variance needs 420 / 439 of the 1024 numbers (effective dimensions 244 / 258); the largest component holds 2%. Each slot uses about 77 of its 128. No few large knobs.
- Dependence: one slot from the other 7 (ridge, held-out R^2) 0.16-0.29; from the best single other slot 0.05-0.14. Slots are mostly independent, each a different view, yet any 7 suffice for the answers (41/42): the redundancy is in what the answer head can recover, not in the vectors.
- Editing by arithmetic: z(B) + [z(swap two symbols in A) - z(A)], A and B sharing symbols. On questions where B and swapped-B differ: stone swap 0.20 / 0.21 become swapped-B (controls: other swap 0.07, no edit 0.02-0.03), potion swap 0.13 / 0.13 (other swap 0.09). The added delta also breaks B's own answers (0.89-0.91 kept without edit, 0.52-0.54 with).
- Meaning: the world is stored entangled with the symbols, not as separate knobs. A whole concept transplants (43), a local edit by addition mostly does not. Paths to make it editable: find feature directions from outside (SAE or labelled probes; 46c says they are at best partly linear), or force a structure/identity split in the architecture (TEM-like, or per-slot query matrices).

### Collapsing the concept (2026-12-27, script 47)

His question: "can we somehow collapse the dimension? as seems even if we only using totally 400 dims its totally enough." Frozen cn-notr; PCA fitted on the concepts of 3000 worlds, then 1000 other worlds with z replaced by its projection onto the top k components (or a random k-dimensional subspace), fed to the unchanged answer head. Shown / inferred scored against truth; open questions scored as agreement with the uncompressed answer. Output `47_compress_cnnotr_s0/s1.txt`.

| k (of 1024) | shown s0 / s1 | inferred s0 / s1 | same as uncompressed, all |
|---|---|---|---|
| full | 0.985 / 0.993 | 0.900 / 0.921 | 1 |
| 400 | 0.947 / 0.970 | 0.865 / 0.889 | 0.93 |
| 256 | 0.879 / 0.909 | 0.812 / 0.841 | 0.88 |
| 128 | 0.63 | 0.63 | 0.72-0.73 |
| 64 or fewer | 0.50 (fallback "stays") | 0.56 | 0.67 |
| random 400 | 0.59 | 0.59 | 0.70 |

- About 400 directions keep most of it (3-4 points lost); 256 loses about 10.
- The top 64 components alone carry nothing the head can use: answers equal those of the mean concept. There is no small summary core; the information is spread over hundreds of directions.
- The PCA directions matter: a random subspace of the same size keeps far less.
- An episode reveals on average 15.1 bits about the world (median 18.2, of 22.2), plus the symbol binding. The content is small; the trained code is wide. This is a linear, after-the-fact compression of a code that was never asked to be small; whether a code forced small during learning (or a non-linear compression) works is not tested.

## Entry 10, 2026-12-27: step 2d, a tight concept

**Why.** Script 47 showed the trained concept spreads over about 400 of its 1024 directions while an episode reveals only about 15 bits about the world. His direction: make the concept tight from the start, "so the model need to figure out a way to do the consolidation, where the consolidation does not greatly affect the result? or make it fit as more cases as possible with limited memory available", by analogy with the small capacity of human working memory (Miller's 7 +- 2; later estimates near 4 chunks, Cowan 2001, cited from memory).

**What.** The concept-only network (cn-notr) unchanged except one step: each of the 8 slots is squeezed to b numbers by a linear map and expanded back before the answer head (`model_concept.py`, arch `cn-notr-b<b>`). The answer head can use at most 8 x b numbers. Same training as step 2a's cn-notr: 20,000 batches of 128, lr 1e-3, repeat-frac 0.5, easy-steps 500, RX 9070 XT, 4 runs in parallel.

| Run | Numbers per slot | Concept total | vs cn-notr (1024) |
|---|---|---|---|
| S2d_b32 | 32 | 256 | 1/4 |
| S2d_b16 | 16 | 128 | 1/8 |
| S2d_b8 | 8 | 64 | 1/16 |
| S2d_b4 | 4 | 32 | 1/32 |

Seed 0 first, seed 1 after. Planned measures, the same as before so the rows compare: accuracy groups (14_cube_tests), symbol binding (37, 43), concept space (46), and per-slot roles (41). The question is not only how much accuracy a tight concept costs, but whether being forced small makes the concept more structured: fewer directions per fact, slots that specialise, less binding to the symbols.

**Limit, stated before the results.** Width is not capacity: one real number can in principle hold many bits. If even b = 4 matches the wide network, the next control adds noise to the squeezed numbers (a precision limit, as in resource models of working memory) before reading anything into it.

### Step 2d results, seed 0 (2026-12-27)

Determined accuracy on the probe (all steps, as in the training logs), after 20,000 batches:

| Run | Concept size | Determined acc | Course |
|---|---|---|---|
| cn-notr (step 2a) | 1024 | 0.893 | 0.70 at batch 2000 |
| S2d_b32 | 256 | 0.851 | 0.57 at 2000-4000, then climbs |
| S2d_b16 | 128 | 0.568 | flat at the "stays" level from batch 2000 to 20000 |
| S2d_b8 | 64 | 0.568 | flat |
| S2d_b4 | 32 | 0.569 | flat |

- 128 numbers is far above the 54.7-bit content, yet b16 never leaves the "stays" answer. So this looks like an optimisation failure (stuck at the trivial solution), not a measured capacity limit; seed 0 only. Seed 1 runs overnight.
- Not yet tested: whether b16 / b8 learn when started wide and narrowed during training (a consolidation schedule), or with a noise / binary capacity limit. Open for his decision.

**Seed 1 (2026-12-28 01:35, overnight queue; slowed by GPU sharing, about 178 min):** all four runs, b32 included, stay flat at the "stays" level for all 20,000 batches (determined acc 0.568-0.569; loss 1.84-1.93). On seed 0, b32 left that level after batch 4000 and reached 0.851. So at 256 numbers, whether the network ever leaves the trivial answer depends on the seed; at 128 and below it never did on two seeds. This strengthens the reading that the limit is optimisation (escaping the "stays" solution), not capacity, and supports trying "wide first, then narrow". Caveat: GPU contention changes only speed, not the batches seen.

## Entry 11, 2026-12-27: step 3 v0, a reservoir with biology built in

**Why.** His proposal (PLAN.md, discussion notes 2026-12-27): an echo state network with five biological features at once: refractory period, changing W (SET), sequential input, spiking ("wave-like") cells, suppressing cells. Agreed design: every feature is a switch, run leave-one-out; the reservoir is the concept area and other areas read it.

**What.** `model_reservoir.py`, `48_reservoir.py`. 512 cells on an 8 x 8 x 8 grid. Full configuration: leaky integrate-and-fire cells with a synaptic trace, refractory 2 rounds; 80% excitatory, 10% PV (local, strong), 10% SST (wider reach), Dale's law, connection probability falling with distance; tokens one at a time (2 rounds each, 2 rest rounds per event); fast Hebbian change of E->E synapses within the episode (reset each episode); a development phase of 40 batches before any readout (slow Hebbian change, prune the weakest 5% of E->E synapses and regrow at random, synaptic scaling). Recurrent gain calibrated to about 5% firing. Baseline: classic tanh ESN with everything off. Two readouts: a linear readout of the state evoked by injecting the question (classic), and a trained answer head reading the concept (the traces before the question) plus the question's two tokens, with held-out early stopping (30,000 episodes). Probe: 300 episodes, all 48 questions, after the last event.

| Readout | shown | inferred | open |
|---|---|---|---|
| full, linear evoked | 0.256 | 0.230 | 0.495 |
| full, trained head | 0.508 | 0.559 | 0.817 |
| base, linear evoked | 0.506 | 0.551 | 0.810 |
| always "stays" | 0.508 | 0.559 | 0.817 |
| cn-notr, for scale (shown, all steps) | about 0.99 | | |

- Nothing beats "the stone stays". The base reservoir's linear readout learns exactly that (it echoes the asked stone); the full spiking reservoir's evoked state loses even that.
- The trained head finds a little general information in the full concept (held-out loss 2.153 vs 2.263 without the concept, early stopped at step 250; it overfits after), too little to change an answer.
- Fast plasticity on every E->E pair (not only existing synapses) made it worse (runaway, 0.155 shown).
- Reading: in v0 the facts of the episode do not survive in a form any readout can use. Likely causes, untested: facts written by local Hebbian change on sparse random wiring between random input cell groups; the state at the end dominated by the last events; no mechanism that binds a stone token to its outcome. This was risk 2 stated before the run.

**Overnight (queued, `run_overnight_2026-12-27.sh`):** step 2d seed 1; leave-one-out (base, full, each switch off) for 2 seeds, scored by the information gain in nats (more sensitive than accuracy); memory settings (fast learning rate 0.2 / 0.01, no decay, dense fast plasticity, 1000 cells, longer token presentation).

**Decisions waiting for Allen (morning):**
1. Step 2d: test "wide first, narrowed during training" (consolidation schedule) for b16 / b8, or move to a bit-counted limit (binary concept units)?
2. Step 3: keep tuning the reservoir's memory, or give it an explicit binding mechanism (for example, a hippocampus-like fast associative store between token groups), or add area 2 (concept cells) first?
3. Whether the reservoir should keep the trained answer head (area 3 by gradient) as the readout of record.
4. Push the commits since ee874cb.

### Code review of steps 2d, 3 v0, 47, 49 (2026-12-27 night, reviewer subagent, read only)

His rule since 12-27: new study code gets a blind reviewer before its numbers count.

- **Correct:** the step 2d bottleneck (`model_concept.py`): the heads see only the squeezed concept; no code cause found for b <= 16 sticking. `47_compress_concept.py`: correct.
- **Confirmed and fixed (commit 52d1459), so the overnight leave-one-out from v0 is void:**
  1. The information-gain score mostly measured which stone tokens the episode had shown (up to 0.595 nats with no facts). Now reported over a control head given only the seen stone tokens.
  2. The concept head could not see the fast weights, where the facts are stored (the trace keeps about the last 2 events). Added a head on the question-evoked state, which runs through the fast weights.
  3. Refractoriness delayed spikes instead of suppressing them (voltage kept integrating). Now no integration while refractory.
  4. After development, fast plasticity still used the original wiring. Now follows the rewired synapses.
  5. Development is undefined for signed tanh rates. Now skipped for tanh cells.
  7. Calibration counted padding rounds and used a coarse grid. Now active rounds only, bisection on log gain, off-target flag.
  Also: standardisation sd clamped at 1e-2; early stopping every 50 steps; gains measured on a separate test split; readout data 6000 episodes.
- **Not fixed, noted:** finding 6, `no-sequential` also removes within-event binding (the Hebbian rule links the previous round to the next); finding 8, `inhib` and `lif` off each change several things at once; fast weights (max 1) can outweigh the slow wiring after calibration. Read leave-one-out rows with these in mind.
- `49_memory_curve.py`: added a "uses z" column and keep@k counted only on answers that differ from the mean concept's (early snapshots answer "stays" regardless); snapshots now batch-based and log-spaced (`--snapshot-at`).
- Two stale v0 jobs (grid 10, tok 4) were stopped: they ran the old code and starved the step 2d seed-1 training on the GPU.
- Queue: `run_v01_after_2026-12-28.sh` (memory-curve run, then 49 and the v0.1 leave-one-out, seed 0).

### His memory curve, seed 0 (2026-12-28 03:35; `49_memory_curve.py`, `output/stage_a/step2/49_memory_curve_s0.txt`)

cn-notr retrained (`S2e_curve_s0`, final determined acc 0.895, same as step 2a), 19 log-spaced snapshots. Test: 600 worlds; PCA fitted on 2000 others. PR = participation ratio (effective number of dimensions the concept uses).

| batch | shown | inferred | PCA90 | PR | uses z |
|---|---|---|---|---|---|
| 50-200 | 0.51-0.54 | 0.47-0.50 | 23-53 | 26-34 | 0.17-0.19 |
| 500 | **0.757** | 0.412 | 165 | **118** | 0.25 |
| 750 | 0.635 | **0.539** | 161 | **80** | 0.08 |
| 1000-2000 | 0.73-0.84 | 0.54-0.57 | 165-198 | 97-118 | 0.12-0.18 |
| 6000 | 0.961 | 0.754 | 334 | **183** (peak) | 0.30 |
| 10000-17500 | 0.976-0.985 | 0.84-0.89 | 378-399 | 178 -> **158** | 0.32-0.33 |
| 20000 | 0.988 | 0.892 | 398 | 170 | 0.33 |

- **Something like his predicted shape appears, once, early:** by batch 500 shown facts climb (0.76) while inferred facts fall below the "stays" level (0.41 vs 0.56) and PR jumps to 118 (memorising). At 750 shown drops to 0.64, inferred rises to 0.54 and PR falls to 80: a dip in size together with a switch from shown to inferred, like going from memory to a local rule (U-shaped: shown accuracy goes down while the rule appears).
- Later, PR rises to 183 at batch 6000 and falls to 158 by 17,500 while inferred accuracy keeps climbing (0.75 -> 0.89): the concept gets smaller while it generalises better, his "decrease to a spot when the global rule is found". The last point rises a little (170): his "increase for outliers", or noise; one seed, one point.
- PCA90 (directions for 90% of variance) only grows (to 398), so the shrinking is in how evenly variance spreads (PR), not in the number of directions touched. keep@k shrinks over training: the late concept spreads answers across more directions, so cutting to 64-128 directions hurts more late than early.
- Caveats: one seed; single snapshots (no averaging); "uses z" is low at 750 (the head answers like the mean concept more often), so part of that dip may be the head, not the concept. Worth a second seed before reading it as a law.

### His memory curve, seed 1 (2026-12-28 ~11:00; `output/stage_a/step2/49_memory_curve_s1.txt`)

Same run with seed 1 (`S2e_curve_s1`, 21 snapshots: 400 and 600 added). Final test accuracy: shown 0.989, inferred 0.911 (seed 0: 0.988, 0.892).

| batch | shown | inferred | PCA90 | PR | uses z |
|---|---|---|---|---|---|
| 50-200 | 0.51-0.54 | 0.47-0.50 | 24-65 | 25-39 | 0.17 |
| 500 | **0.748** | 0.417 | 170 | **114** | 0.23 |
| 600 | 0.592 | **0.540** | 167 | **75** | 0.06 |
| 750-2000 | 0.63-0.83 | 0.54-0.58 | 166-198 | 77-121 | 0.08-0.17 |
| 8000 | 0.972 | 0.816 | 352 | **186** (peak) | 0.31 |
| 10000-17500 | 0.979-0.990 | 0.86-0.91 | 374-403 | 183 -> 178 | 0.32-0.34 |
| 20000 | 0.989 | 0.911 | 407 | 180 | 0.34 |

- **The early memorise -> rule dip replicates almost exactly.** Peak memorising at 500 (shown 0.75, inferred 0.42, PR 114) in both seeds; with the extra snapshot the switch is pinned between 500 and 600 (shown -0.16, inferred +0.12, PR 114 -> 75). Two seeds, same batch, same sizes: this is a property of the training setup, not noise. The "uses z" drop (0.23 -> 0.06) replicates too, so the caveat stands: part of the dip is the head falling back to the mean concept.
- **The late shrink does not replicate in size.** Seed 1's PR peaks at 186 (batch 8000) and eases only to 178 while inferred climbs 0.82 -> 0.91; seed 0 went 183 -> 158. So "smaller once the global rule is found" is at most a weak tendency on this measure; the final small rise is within noise in both seeds. keep@256 at the end is 0.64 here vs 0.56 in seed 0 (the seed-1 concept is easier to compress; why is not tested).
- **Reading for him:** the first half of his curve (memorise, then a size dip when a rule appears) is real and sharp here; the second half (late shrink to a spot) needs a better measure or a pressure toward small size (step 2d's bottleneck) to show up reliably.

### Step 3 v0.1 leave-one-out, seed 0 (2026-12-28 ~03:30, after the review fixes)

All eight configs (base, full, each switch off): every trained head answers exactly "stays" (shown 0.508, inferred 0.559, open 0.817) except no-lif's concept head (0.539 shown). Information gain over the seen-tokens control is **negative** everywhere (concept -0.32 to -0.41, evoked -0.29 to -0.34 nats): the reservoir state helps less than knowing which stone tokens were shown. Recall (untrained) at chance (0.04-0.07) except no-refractory 0.129 shown. Calibration on target in all LIF configs.

- **Reading:** with the reservoir's own fast Hebb as the only memory, no config holds a usable fact, so leave-one-out has nothing to remove; the switches cannot be ranked from this. Consistent with the v0.2 development finding that the reservoir's fast E->E Hebb spreads activity and wipes the facts. Seed 1 of the same eight is in the v0.2 queue (low value now; kept, cheap).

## Entry 12, 2026-12-28 night: step 3 v0.2, a mushroom-body layer (his fly-brain question; "you can arrange those tonight")

**Why.** His question (PLAN.md, 2026-12-28): build input -> cell connections so that each concept cell stores something different, taking the fruit fly's brain as the reference; is the reservoir the central concept hub? Claude's answer: in the fly, input -> Kenyon cell (KC) wiring is random and fixed, and each KC becomes different because it samples a unique combination of inputs; global inhibition (APL) keeps about 5% active; learning happens only at KC -> output synapses. A KC that samples (stone A, potion B, outcome C) detects that fact, which is the binding v0 lacked. The reservoir with fast Hebb is closer to hippocampal CA3 (one episode's store) than to a cortical hub; the KC layer is the dentate-gyrus / mushroom-body part.

**What.** Switch `kc` in `model_reservoir.py` (off by default; with it off the code is bit-identical to v0.1, checked on the lif, tanh, no-sequential and no-inhib paths including calibration and development). PN channel per (role, token) with a trace; 2000 KCs with 6 random claws and fixed random weights; APL as k-WTA (2%); fast Hebbian KC -> excitatory-cell weights, zero each episode, learning gated by sensory input to the post cell. `48_reservoir.py`: cfg `kc` (reservoir fast Hebb off); new probe row **recall (untrained)**: no readout is trained, the answer is the stone token whose outcome-role input cells carry the most evoked trace. It asks whether the network itself re-activates the remembered outcome.

**Choosing the defaults (development episodes, never the probe; recall of shown facts, untrained readout, seed 0, 512 cells, no development phase):**

| Setting | recall, shown |
|---|---|
| v0.1 full (reservoir fast Hebb, no KC) | 0.080 |
| first KC try (KC input gain 1, 5% active, plain Hebb) | 0.178; rate off target even at the lowest recurrent gain |
| idealised KC memory alone (no reservoir: KC trace x outcome token) | 0.78 (6 claws), 0.72 (1 claw), 0.81 (2% active) |
| KC gain 0.2, 2% active, gated, reservoir fast Hebb **on** | 0.267 |
| same, reservoir fast Hebb **off** (the default) | 0.598; 0.638 after calibration; seed 1 0.585 |
| default, 1 claw (no conjunction) | 0.558 |
| default, learning not gated | 0.202 |
| default, 5% active | 0.400 |
| default, no APL | 0.316 |
| default, no recurrence | **0.705** |
| default, KC learning off | 0.112 |

- The KC code itself can hold an episode's facts (0.78). Through the reservoir most of it was lost; three causes found: KC input too strong (every candidate outcome cell fires and saturates; spikes carry no grade), the reservoir's own fast Hebb (activity spreads: 0.60 -> 0.27), and ungated Hebb (every firing cell gets linked).
- **Conjunction adds little for shown facts** (1 claw 0.56 vs 6 claws 0.60): within one Alchemy episode, stone and potion votes separately already pick the outcome most of the time. Sparseness (APL, 2%) and gating matter more.
- **Recurrence still costs recall** (0.705 without vs 0.598 with). For shown facts the reservoir adds noise; whether it adds anything for inferred facts is what the trained heads will show.
- Smoke test of the whole script at 216 cells, probe: recall (untrained) shown 0.677, inferred 0.163, always "stays" 0.508 / 0.559. First v0-family readout above "stays" on shown facts. Expected: nothing here can infer unshown facts.
- Gating is a design choice: plasticity only where the post cell gets sensory input now (like entorhinal plateau potentials in CA1, or dopamine-gated KC -> MBON plasticity). The ungated control is in the queue.

**Queue (`run_v02_after_2026-12-28.sh`, after the v0.1 queue):** cfg kc seeds 0, 1, 2; 1 claw seeds 0 and 1; one change each: ungated, no APL, 5% active, KC learning off, reservoir fast Hebb on, no recurrence, no development; then v0.1 seed 1 (eight configs).

### Code review of v0.2 (2026-12-28 night, reviewer subagent, read only)

- **Correct:** kc off is bit-identical to v0.1 (no new random draws; rec_scale x 1.0 changes no float); shapes of the question phase; right-alignment; no learning during questions; no label leak.
- **Fixed before any probe run:**
  1. The recall row was biased toward the last outcome (the question starts from the end-of-episode trace and PN trace). Now the trace evoked by a blank question (same carry-over, no input) is subtracted.
  2. Input cells overlap across roles: the question's own stone and potion cells could drive outcome-role cells. Those cells are now left out. Ties break by a fixed tiny noise, not toward token 0.
  3. "Above stays" does not show binding. Added two symbolic baselines: **votes** (the outcome seen most with the asked stone token plus with the asked potion token, no binding) and **last outcome**. The main comparison for the conjunction is `kc_claw1`, now with seeds 0 and 1.
  4. Seed 0 was the tuning seed: added seed 2 of cfg kc. The sweep scripts are now in `output/stage_a/step3/v02_dev/`. The JSON now saves the full cfg, firing rates, and calibration after development.
- Smoke test after the fixes (216 cells, probe; numbers not of record): kc recall shown 0.747 (was 0.677 with the bias); full recall 0.042 (chance, 1/24: v0.1 has no memory path, so the row now measures recall); votes 0.894 shown, 0.276 inferred; last outcome 0.194.
- **Not fixed, read with these in mind:** `rec_scale` between 0 and 1 is undone by calibration; only 0 does anything, and then the firing rate is not matched (read rec0's `off_target` and rate). The KC trace decays with the reservoir's `beta`, so the previous event's KCs (about 0.27) get linked to this event's outcome, and a beta sweep would change two things. Every kc leave-one-out row starts from a tuned optimum, so drops look larger than they would be from an untuned start; kc and full differ in two settings and only kc was tuned. The concept head cannot see the KC memory (Wk), so expect no concept-head gain for kc; only the evoked head and the recall row can show it.
- **What the votes baseline says already:** for shown facts, separate stone and potion votes are almost a lookup table (0.894). So in Alchemy shown facts do not need conjunction; binding should matter for inferred facts, which no v0.x mechanism can produce.

### v0.2 results (2026-12-28, finished by 10:30; 512 cells, probe, after the review fixes)

Probe reference rows (same for every run): always "stays" 0.508 shown / 0.559 inferred; **votes** (no binding) 0.894 / 0.276; last outcome 0.194 / 0.115.

| Run | recall (untrained) shown | inferred | evoked head shown / inferred | gain evoked (nats) | firing |
|---|---|---|---|---|---|
| kc seed 0 / 1 / 2 | **0.677 / 0.670 / 0.674** | 0.16 | 0.55 / 0.48 | -0.10 to -0.16 | 0.05 |
| 1 claw, seed 0 / 1 | 0.609 / 0.609 | 0.15 | 0.52-0.53 / 0.52 | -0.19 to -0.23 | 0.05 |
| no recurrence | 0.753 | 0.166 | 0.574 / 0.480 | -0.11 | 0.023 (off target) |
| no development | 0.694 | 0.161 | 0.546 / 0.490 | -0.13 | 0.05 |
| reservoir fast Hebb on | 0.444 | 0.142 | 0.513 / 0.532 | -0.17 | 0.05 |
| 5% KCs active | 0.299 | 0.152 | 0.508 / 0.518 | -0.13 | 0.05 |
| no APL | 0.296 | 0.139 | 0.506 / 0.522 | -0.10 | 0.069 |
| ungated KC learning | 0.266 | 0.138 | 0.506 / 0.523 | -0.14 | 0.05 |
| KC learning off | 0.050 (chance) | 0.041 | = stays | -0.34 | 0.05 |
| v0.1 configs, seed 1 (eight) | 0.03-0.13 | 0.03-0.07 | = stays | -0.29 to -0.32 | 0.05 |

- **The network now remembers shown facts by itself**: 0.67 on three seeds (spread 0.007), with no trained readout; v0.1 is at chance. The memory is the KC -> cell weights (learning off -> chance).
- **Conjunction adds a real but small amount**: 6 claws 0.67-0.68 vs 1 claw 0.61 (two seeds each, gap 0.06-0.07, much larger than the seed spread).
- **What matters most:** sparse KC code (2% beats 5%: 0.68 vs 0.30), global inhibition (APL; without it 0.30), and gated learning (ungated 0.27). The reservoir's own fast Hebb hurts (0.44).
- **The reservoir still costs recall**: no recurrence 0.75 vs 0.68 (firing then only 2.3%, off target, so not a clean comparison). Development (SET) costs a little (0.69 without).
- **Still below the no-binding symbolic baseline** (votes 0.894): the network is a lossy store of facts that a lookup of separate stone and potion votes already gets.
- **Inferred facts: 0.16 in every config**, below "stays" (0.559). Nothing in v0.x infers; as designed (V1_TEM_DESIGN.md).
- **Trained heads do not find what the untrained readout shows.** Information gain is negative in every run (the evoked head is worse than a head that knows only which stone tokens were shown), and the evoked head is near "stays". The head early-stops at 50-100 steps (overfits); at 6000 episodes it cannot learn "which outcome group is most active relative to a blank question". So the trained head is not a fair measure of what the reservoir holds; this bears on decision 3 (readout of record).

**Next (Allen's decision):** `V1_TEM_DESIGN.md`, structure apart from symbols (TEM-style), three build options; recommendation option 2 with option 1 as a check.

## Plan for the steps below (Claude's choice, in the handoff's order, one change at a time)

1. **Step 1b, more reads** (running): 2 and 3 reads. Does depth give chaining?
2. **Cube test on behaviour** (handoff M2, Level 0/1/2): is the world implied by a network's 48 answers a cube, and the right one? Memory vs transformer.
3. **Commutativity probe + topology violation** (handoff M2.1, also the start of M0's negative-control worlds). Episodes from worlds that keep Alchemy's surface statistics (each stone moved by 3 potions, each potion moving 4 stones, every move undone by its partner) but are not cubes. A network that learned the cube rule should answer with the cube completion and be wrong there. A pure lookup network should not care. Only new probe episodes are needed, no training.
3a. Added after entry 5: **step 1c** (reads or size?, a control the step 1b result called for) and **step 1d** (a long 3-read run, the same model trained longer). Neither adds a new design.
4. Then stop and write up. The handoff's open design decisions (Section 4: the non-backprop rule, the 3-D geometry stream, the free-energy reuse rule) shape the research direction. Its own text says to settle them with him, so I'll propose defaults but not build them alone.

### His question: does s7 in two different events activate the same cells? (2026-12-28 afternoon; `output/stage_a/step3/v02_dev/kc_overlap.py` / `.txt`)

v0.2 KC layer, seed 0, tokens arrive one after another (stone 2 rounds, potion 2, outcome 2, rest 2), 40 of 2000 KCs active per round. Jaccard overlap of the active KC sets: same stone (s7+p3 vs s7+p5): 1.00 during the stone rounds, 0.10 / 0.00 during the potion rounds, ~0 after. Same potion (s7+p3 vs s9+p3): 0.01 during the stone rounds, 0.48 / 0.82 during the potion rounds (the stone trace fades, so the second potion round is mostly the potion alone). Nothing shared: 0 everywhere.
- So one event uses three groups of KCs in turn: a pure-stone group (shared by every event with that stone), a stone x potion conjunction group (the binding), and a potion-mostly group (shared by events with that potion). The pure-stone and potion-mostly groups learn links to every outcome they co-occur with: inside the network they work like the separate-votes baseline; only the conjunction group binds. This is why 1 claw (0.609) is not far below 6 claws (0.677).
- The reservoir's input cells for a token as a stone and as an outcome share no cells (12 each, 0 shared): the network does not know that the outcome s12 and the stone s12 are the same token. Matters for v1, where chaining needs it.

### His question: can order alone keep "s7 -> s12" apart from "s12 -> s7" if a token has one code for every role? (2026-12-28 afternoon; `output/stage_a/step3/v02_dev/order_check.py` / `.txt`)

His idea (recorded by Claude from Allen's own words): a sequence of states in the pool can separate the information, as the 7+-2 working-memory slots may be gamma cycles nested in one theta cycle; in LLMs the shortcut is the positional embedding. Scratch check, KC layer only (no reservoir, no learning), v0.2 settings, 10 random wirings. Overlap of the active KCs per round is low in every code (the rounds differ: s7 first vs s12 first), so the *sequence of states* does separate the two events. But the KC trace at the end of the event, which is what the fast Hebb links to the outcome, is nearly the same: cosine 0.92 with one shared code, 0.84 with 3 slot ("phase") channels added, 0.38 with today's separate role channels. The slow trace (beta 0.85) sums the event into a bag of tokens and washes the order out.
- Reading: the order is there moment by moment; the learning rule throws it away. A phase tag that every event shares adds little. What would keep it: a timing-dependent rule that links the state at one slot to the state at the next (as phase precession plus STDP is thought to let hippocampus learn sequences), so that a question replays forward. Not built; scratch numbers, no review.

## Entry 13, 2026-12-28 afternoon: step 3 v0.3, a directed prediction-error rule and one code per token (his go: "you can start work and experiments. and follow a reasonable step. leave track")

**Why.** Two findings from the afternoon checks (above): (1) the slow-trace Hebb lets pure-stone and potion-mostly KCs learn every outcome they co-occur with, so the store works mostly like separate votes, and only the conjunction KCs bind; (2) with one code per token (his polysemy / "把" point) the slow trace washes out order, so s7 -> s12 and s12 -> s7 look alike. Claude proposed, and he did not object, a rule that fixes both: the KCs of the slots so far predict the next token; only the error is learned (delta rule; blocking: a cue that is already predicted learns nothing). Of the afternoon ideas (PLAN.md) this is first because the others (ask -> memorise -> sleep, workspace, advice) need a store that keeps order and binds.

**What (switches, all off by default; with them off the code must stay bit-identical to v0.2):**
- `kc_rule="delta"`: learning only at a slot onset (a cell starts to receive sensory input that it did not receive in the round before; in the sequential schedule this is the first round of each token). pre = the KC trace *before* this round (only earlier slots: directed). target = which E cells now receive input (1/0); prediction = Wk . pre; dWk = eta_d * (target - prediction) x pre / |pre|^2 (normalised, so eta_d = 1 learns the slot in one step, like BTSP one-shot plasticity). Clamped to [0, wk_max] as before. Error is on the E cell's input, not its spike (a dendritic / plateau teaching signal).
- `shared_id=True`: the outcome role uses the stone role's input cells and PN channel (one code per stone token, roles told apart only by order). KC wiring unchanged (the 24 outcome channels then stay silent).
- New untrained readout **recall (prediction)**: Wk . (KC trace at the end of the question's potion slot), i.e. what the network expects to come next, read on the outcome cells (minus the blank question's prediction). With shared_id the outcome cells are the stone cells, so the stone's own cells are not excluded (else "stays" could never be answered); the old evoked recall is not valid with shared_id for that reason and is reported only for reference.
- New probe row **reverse errors**: on questions (A, B) where a shown event (X, B) -> A exists (truth: A stays), the share of answers X. A bag-of-tokens store should make these.
- `48_reservoir.py --no-heads`: skip the trained heads (they missed the stored facts in v0.2 and take most of the time); untrained readouts and baselines only.

**Plan.** Equivalence check -> tune eta_d and gain_kc on development episodes (not the probe) -> blind review -> probe runs: hebb (v0.2) / delta, each with role-split and shared codes, seeds 0-2, no heads; then heads for seed 0 of the best. Then a blocking check (how much of the correct-outcome weight sits on conjunction vs pure-stone KCs, hebb vs delta).

### v0.3 development results (2026-12-28 afternoon; dev episodes rng 99, seed 0, no development phase; `output/stage_a/step3/v03_dev/tune_1..4.txt`, `blocking.txt`)

Untrained recall of shown facts (128 dev episodes). Dev baselines: stays 0.495, votes 0.897.

| setting | role-split: evoked | role-split: prediction | shared: evoked | shared: prediction |
|---|---|---|---|---|
| hebb (v0.2) | 0.634 | 0.824 | 0.493 | 0.603 |
| delta, error on all cells, eta 1 (first try) | 0.049 | 0.560 | 0.415 | 0.327 |
| delta, error on all cells, eta 0.1 | 0.050 | 0.820 | | |
| delta pos (error only where input), beta_kc 0.85 | 0.061 | 0.897 | 0.393 | 0.402 |
| **delta pos, beta_kc 0.6 (chosen: cfg kc3)** | 0.105 | **0.926** | 0.429 | **0.741** |
| delta pos, beta_kc 0.75 | 0.059 | 0.952 | 0.395 | 0.612 |
| kc3 with 1 claw | | 0.961 | | **0.423** |
| kc3, eta_d 0 (no learning) | | 0.038 | | 0.038 |
| hebb, beta_kc 0.6 | 0.473 | 0.717 | 0.565 | 0.600 |

- **The prediction readout** (Wk . KC trace after the question) reads the store directly; the evoked readout passes it through the reservoir. Even for v0.2's Hebb, prediction (0.824) beats evoked (0.634): the reservoir dynamics lose part of what Wk holds. With the delta rule the weights are small (one-shot normalised), so they barely drive the reservoir and the evoked readout is near chance; in kc3 the reservoir plays no part in storing or recalling (the target is the input, not spikes). So v0.3 is a KC-layer store; the reservoir is a passenger. Stated, not hidden.
- **Why the first delta try failed:** with error on every cell, the next slot's prediction (and the next event's stone, since the KC trace carries over the rest rounds) pushes down links just learned. Error only where input arrives (`kc_err=pos`) plus a shorter KC trace (0.6) fixes most of it. The tuning chose beta_kc 0.6 as one setting for both codes (best for shared; 0.75 is better for role-split, run as a sensitivity row).
- **Conjunction matters only with shared codes.** Role-split: 1 claw (0.961) is as good as or better than 6 (0.926): with separate role channels, single-token KCs plus an error-driven (least-squares-like) rule are enough, and beat votes. Shared codes: 1 claw falls to 0.423 vs 0.741: when a token has one code for every role, only a KC that sees a combination (with the order carried by trace strength) can tell stone from outcome. This is his polysemy point in numbers (one code per token -> meaning from combination and order).
- **Reverse errors** (question (A, B) after a shown (X, B) -> A; answering X) are near 0 in almost all settings, including the shared Hebb (0.03); the clearest case is kc3 with 1 claw and shared codes (0.087). The bag-of-tokens worry from the order check is real in the trace but small in recall.
- **Blocking check** (`blocking.py`; mean Wk per KC onto the correct outcome's cells, by KC kind): conjunction KCs carry 2.0x the weight of pure-stone KCs under Hebb, 3.1x under kc3; 4.2x vs 8.3x over unrelated KCs. The delta rule concentrates weight on conjunctions, but moderately; most of the total weight still sits on the many "other" KCs (including those driven during the outcome slot). Partial blocking, not a clean switch.
- Not reviewed yet; probe runs wait for the blind review (`run_v03_2026-12-28.sh`). One probe smoke run of kc3 seed 0 was made to test the script (shown 0.932, inferred 0.168; votes 0.894); it will be rerun by the queue.

### Blind review of v0.3 (2026-12-28 afternoon; subagent given the diff 1b617dc..3ff13cf, Entry 13 and the dev scripts)

No answer leak, no bug in the delta rule, the onset detection (checked: 3 onsets per experiment + 2 per reward event in 64/64 episodes; padding gives pre = 0) or the timing of `pred`; probe isolation confirmed (tune.py never reads it); readout parity between tune.py and 48 confirmed; reverse-error definition correct; equivalence re-run (diff 0). Findings and what was done:
- **The prediction row uses no reservoir state** (pred bit-identical at reservoir gain 0.05 / 0.6 / 3.0). v0.3's store is PN -> KC -> Wk; the reservoir supplies only input-cell indices. *Done:* stated in both docstrings and as a NOTE line in every kc3 output; the queue drops the no-dev and rec0 ablations (they would repeat the same number). The row is to be compared with votes, never credited to the reservoir.
- **Evoked recall with shared codes mostly echoes the asked stone** (0.39-0.43, near stays 0.495). *Done:* NOTE line in the output; the evoked row is not valid with shared_id.
- **Non-sequential mode undefined for delta.** *Done:* the model raises an error for kc_rule=delta with sequential=False.
- **Null subtraction not a matched control** (blank-question prediction 0.55-0.84 vs 4.0-4.5 for a real question; dropping it moves shown accuracy by at most 0.02). *Noted.*
- **Cross-event learning:** at each stone onset the previous event's trace (x0.36) learns "previous outcome -> next stone"; with shared codes that lands on the readout cells; episode order is random, so it is noise, likely part of the shared-code gap. *Noted;* a trace reset at event boundaries (a theta-cycle-like boundary) is a possible next switch.
- **Clamp at 0 cuts "full" error's depression**, so full vs pos partly measures the clamp. *Noted* (docstring).
- **Tuning provenance:** tune_1..3 came from earlier run lists. *Done:* `v03_dev/README.md` lists each.

### v0.3 probe results (2026-12-28 evening; `run_v03_2026-12-28.sh`, `output/stage_a/step3/v03/summary.txt`)

300 probe episodes, untrained readouts, mean (range) over seeds 0-2 where 3 seeds. Probe baselines: votes 0.894 shown / 0.276 inferred; stays 0.508 / 0.559.

| config | seeds | prediction: shown | prediction: inferred | reverse err |
|---|---|---|---|---|
| kc (v0.2 Hebb), role-split | 3 | 0.836 (0.831-0.839) | 0.171 | 0.016 |
| kc (Hebb), shared | 3 | 0.600 (0.595-0.606) | **0.246** | 0.043 |
| **kc3 (delta), role-split** | 3 | **0.930** (0.927-0.932) | 0.169 | 0.000 |
| **kc3, shared** | 3 | **0.750** (0.747-0.752) | 0.152 | 0.001 |
| kc3, 1 claw, role-split | 3 | 0.954 (0.952-0.956) | 0.180 | 0.008 |
| kc3, 1 claw, shared | 3 | 0.439 (0.434-0.443) | 0.099 | 0.092 |
| kc3, error on all cells | 1 | 0.537 | 0.164 | 0.000 |
| kc3, eta_d 0 | 1 | 0.042 | 0.049 | |
| kc3, beta_kc 0.75 | 1 | 0.950 | 0.172 | 0.000 |
| Hebb, beta_kc 0.6 | 1 | 0.787 | 0.153 | 0.000 |

- **The dev findings hold on the probe, tightly across seeds.** The directed prediction-error rule stores shown facts better than the trace Hebb (+0.09 role-split, +0.15 shared) and beats the no-binding votes baseline with role-split codes (0.930 vs 0.894). The memory is entirely in Wk (eta 0 -> chance).
- **Conjunction is needed exactly when a token has one code for every role:** 1 claw is best with role-split codes (0.954) and collapses with shared codes (0.439, with the most reverse errors, 0.092). With separate role channels, binding is not needed for shown facts in Alchemy; with one code per token, the combination (with order carried by trace strength) is what tells stone from outcome.
- **Inferred facts stay below "stays" in every config (0.10-0.25).** No rule is learned; v0.3 is a better episode store, not a concept. The one outlier, Hebb with shared codes at 0.246 inferred, is close to votes' 0.276 and is probably a bag-of-tokens vote across roles (links between tokens that co-occurred in any role); not analysed.
- **Trained heads still learn nothing** (kc3 and kc3-shared seed 0: every head answers "stays"; information gain over the seen-tokens control -0.41 / -0.39 nats concept, -0.33 / -0.32 evoked; heads stop at step 50-350). The untrained prediction row is the readout of record for this store.
- Shared-code gap (0.75 vs 0.93): the review's cross-event finding (the previous event's trace learns "previous outcome -> next stone", landing on the readout cells when codes are shared) is the first suspect. Next step below.

### v0.3 event-boundary reset (`kc_reset_gap`; dev, `v03_dev/tune_5.txt`), and a correction

His theta-cycle idea taken one step further: an event is a unit; after 2 silent rounds the PN and KC traces are cleared (like the start of a new theta cycle), so nothing from one event predicts the next. Dev recall of shown facts, prediction readout (dev votes 0.897, stays 0.495):

| setting | role-split | shared |
|---|---|---|
| kc3 (no reset) | 0.926 | 0.741 |
| kc3 + reset | 0.919 | **0.922** |
| kc3 + reset, beta_kc 0.75 | 0.959 | 0.962 |
| kc3 + reset, beta_kc 0.85 | 0.963 | 0.964 (reverse err 0.03) |
| kc3 + reset, 1 claw | 0.953 | **0.955** |
| Hebb + reset | 0.860 | 0.617 |

- **Correction of the earlier reading** ("conjunction is needed exactly when a token has one code for every role", dev table and probe table above): that gap came from **carry-over between events**, not from shared codes as such. Without a boundary, the outcome slot's KCs were part of the cue at the next event's stone onset, so "s7 as an outcome" became a cue like "s7 as a stone". With the boundary, an outcome is only ever a target, never a cue: **order and direction alone separate the roles**, and single-token KCs suffice even with one code per token. This supports his sequence / theta point more directly than the conjunction story did. The earlier entries are left as written; this note supersedes their reading.
- Binding (conjunction) is still not needed for shown facts in Alchemy with this rule: a probe of questions that need binding (votes ties or misleads) is still to be built.
- Hebb does not benefit with shared codes (0.617): its undirected trace still mixes roles inside the event.
- Waiting for the blind review of the reset code before probe runs.

### Blind review of the reset (2026-12-28 evening)

No bug or leak; dev numbers reproduced exactly; defaults unchanged (diff 0). The reviewer's ablations (`v03_dev/rv_reset.py`, `rv_err.py`, copied from its scratch folder): the gain comes from episode learning, not the readout (reset only in the question phase: 0.741, no change; reset only in the episode: 0.921; only blocking the delta update at boundary onsets: 0.907). Without the reset, 77% of shared-code errors are exactly the stone of the event that followed an event ending in the asked stone; with it 33% (near chance): the carry-over explanation holds. Further points: the 0.955-0.964 rows cannot be ranked (SE about 0.006, one seed); 1-claw at 0.955 means shown recall does not show binding (agreed, see the correction above); the reset depends on rest_rounds >= gap (*done:* the model now raises an error otherwise) and uses a boundary given by the schedule, not found by the network (*noted* in the docstring).

### A bug of Claude's in three dev scripts, and the binding subset (2026-12-28 evening)

**Bug:** `blocking.py`, `binding_subset.py` and the calibration episodes of `tune.py` built `[make_episode(default_rng(99)) for _ in range(n)]`, a new generator per episode, so all n episodes were **the same episode**. The blind reviews did not catch it; the binding-subset run exposed it (votes accuracy 1.000). Fixed (one generator, n different episodes) and rerun: `tune_5b.txt` (prediction numbers identical, as expected: the prediction row does not depend on the calibrated gain; evoked rows shift by up to 0.1), `blocking.txt` (64 real episodes; per-KC ratios conj/stone 2.0 Hebb vs 2.9 delta, conj/other 4.4 vs 9.0, the same reading as before), `binding_subset.txt`. tune.py's scoring always used one generator (128 different episodes), so tune_1..5 prediction numbers stand. The probe runs (48_reservoir.py) use one generator throughout and are unaffected.

**Binding subset** (`binding_subset.py`; 256 dev episodes; shown facts split by whether votes, the no-binding tally, gets them right: 2279 right, 274 wrong):

| config (prediction readout) | votes right | votes wrong |
|---|---|---|
| Hebb (v0.2) | 0.881 | 0.387 |
| kc3 | 0.942 | 0.777 |
| kc3, 1 claw | 0.964 | **0.887** |
| kc3 + reset | 0.935 | 0.774 |
| kc3 + reset, 1 claw | 0.960 | 0.883 |
| kc3 + reset, shared | 0.943 | 0.759 |
| kc3 + reset, 1 claw, shared | 0.962 | 0.883 |

- Even on the facts where a separate tally misleads, single-token KCs with the error-driven rule answer 0.89: **no class of shown facts in Alchemy needs conjunctive binding here.** The error-driven rule (normalised, saturating at the target, trace-weighted: the potion counts more than the stone) is what beats votes, not conjunctions; 6 claws are slightly worse than 1 (sparser coverage per token at 2% firing, a guess). Mechanism not analysed.
- So for this task the binding question cannot be settled with shown facts; inferred facts (which need the cube) are the open problem, as before.

### v0.3b probe results: the event-boundary reset (2026-12-28 evening; `run_v03b_2026-12-28.sh`, `v03/summary.txt`)

Prediction readout, 300 probe episodes, mean (range) over seeds 0-2. Votes 0.894 shown / 0.276 inferred; stays 0.508 / 0.559.

| config | seeds | shown | inferred | reverse err |
|---|---|---|---|---|
| kc3, role-split (no reset; from above) | 3 | 0.930 (0.927-0.932) | 0.169 | 0.000 |
| kc3, shared (no reset; from above) | 3 | 0.750 (0.747-0.752) | 0.152 | 0.001 |
| kc3 + reset, role-split | 3 | 0.924 (0.920-0.926) | 0.169 | 0.000 |
| **kc3 + reset, shared** | 3 | **0.928** (0.925-0.931) | 0.170 | 0.000 |
| kc3 + reset, shared, beta_kc 0.75 | 3 | 0.958 (0.957-0.960) | 0.176 | 0.000 |
| kc3 + reset, shared, 1 claw | 3 | 0.954 (0.952-0.956) | 0.179 | 0.007 |
| kc3 + reset, role-split, 1 claw | 1 | 0.953 | 0.179 | 0.012 |
| Hebb + reset, role-split | 1 | 0.899 | 0.178 | 0.004 |
| Hebb + reset, shared | 1 | 0.671 | 0.423 | 0.000 |

- **Confirmed on the probe, three seeds:** with an event boundary, one code per token is as good as separate role codes (0.928 vs 0.924), and no conjunction is needed (1 claw 0.954). Order + direction + event boundary separate the roles. This is the cleanest result of the day for his sequence / theta-cycle idea.
- Hebb with shared codes and a reset reaches 0.423 inferred, the highest inferred number of any v0.x run, but still below stays (0.559); likely a pull toward "stays" (Hebb links each stone's KCs to the stone's own cells, which with shared codes are the outcome cells), not inference. Not analysed.
- Inferred facts remain at 0.15-0.18 for every delta config: the store is now good (0.93-0.96 shown, above votes) and carries no structure. Next is v1 (structure apart from symbols; V1_TEM_DESIGN.md), which waits for his decisions.

## Entry 14, 2026-12-28 evening: step 3 v1.0, given cube + local binding (his decisions on V1_TEM_DESIGN.md: given cube as a check "agreed"; gradient first for the slow part; hypercube later)

Design: V1_TEM_DESIGN.md, sections "Decisions" and "v1.0". Code: `model_bind.py`, `50_bind.py`; outputs `output/stage_a/step3/v1/`; dev diagnostics `output/stage_a/step3/v1_dev/`. Pushed up to 0e60d9a first (his go).

### Blind review of the design (before code)

Main findings, all applied:
- **The first update rule averaged evidence instead of combining it.** A delta step towards each event's message makes a column a running average, so the last event dominates. Constraints must multiply. Fix: belief propagation, one message per stored event, sums of logs (still a local, additive update, in log space). The delta rule is kept as an ablation (`rule=delta`).
- "Stays" events (o == s) are one variable, not two: special case (s must be a fixed point of p's move).
- Symmetry: from uniform plus noise the beliefs stay near uniform. Fix: pin the first move event (s to corner 0, p to axis 0 side 1, o to corner 1). This loses nothing, because the cube's 48 symmetries take any directed edge to this one.
- Sinkhorn on 8 corners x m < 8 tokens oscillates. Fix: a slack column "not seen yet" with mass 8 - m.
- Readout: candidates only from event tokens plus the asked token; "unnameable" answers counted apart; ties random, not towards "stays".
- Rewards off, so groups come from the oracle rerun **without** rewards; reward-only-certain facts get their own column.
- Is it informative at all: given structure + belief propagation + replay is close to exact constraint solving. So the informative parts are the ablations, accuracy per derive.py rule, and a wrong-structure control (`struct=scrambled`: each move relabelled by its own corner permutation, so moves no longer share one cube).

### Dev results (300 dev episodes, generator seed 7, seed 0; `50_dev_*.txt`)

Inferred = certain for the no-reward oracle and not shown. Votes 0.898 shown / 0.263 inferred; stays 0.493 / 0.553.

| config | shown | inferred | consistent world |
|---|---|---|---|
| delta (averaging), online | 0.456 | 0.300 | 0.13 |
| bp, online | 0.707 | 0.512 | 0.30 |
| bp, replay 10 | 0.805 | 0.658 | 0.55 |
| bp, replay 30 | 0.849 | 0.707 | 0.56 |
| bp, replay 10, no competition | 0.333 | 0.212 | 0.11 |
| bp, replay 10, no pin | 0.542 | 0.347 | 0.07 |
| **bp, replay 3, commit (decim=1)** | **0.995** | **0.962** | 0.96 |
| commit without sweeps between commits | 0.829 | 0.692 | 0.36 |
| commit, no competition | 0.391 | 0.204 | 0.13 |
| commit, no pin | 0.983 | 0.895 | 0.87 |
| commit, scrambled structure | 0.774 | 0.381 | 0.14 |
| bp replay 10, scrambled structure | 0.719 | 0.325 | 0.04 |

- **Blur is the failure without commitment.** Failures sit in episodes with 1-6 moves (`v1_dev/diag_fail.py`). With little evidence many worlds fit, and one belief per token cannot hold their correlations ("if s7 is at corner 0 then p3 is move X"). Products of two uncertain beliefs predict wrong combinations, even for shown facts.
- **Committing to one interpretation fixes it.** Decimation: clamp the most confident seen token to its best place, propagate 2 sweeps, repeat until all seen tokens are clamped. Any one consistent world answers every certain fact right. This connects to his "one mind" idea from this afternoon (only the strongest neurons express; bistable perception): the store holds one interpretation at a time, not a blend.
- The commit needs propagation between commits (0.692 without). Replay before the commit makes no difference: replay 0 and 3 give bit-identical results, because the commit's own sweeps (about 2 per seen token) are replay.
- Competition (each corner one stone, each move one potion) is essential (0.20 without), and so is symmetry breaking (pin; noise alone is weaker).
- The scrambled structure drops inferred to 0.38, below stays, so the 0.96 comes from the cube.
- Open facts: commit 0.727 vs stays 0.863. One committed world is one sample; the oracle's most likely answer on open facts is often "stays".
- A bug of Claude's, found by the control and fixed before the probe: `--set struct='scrambled'` kept the quotes, so `struct` silently stayed "cube" (the scrambled run came out identical to the cube run). Quotes are now stripped and `moves()` asserts the value.

### Blind code review of v1.0 (2026-12-28 evening) and fixes

No leak: the readout only names stone tokens that appeared in events, or the asked token; the unseen 8th stone cannot be named. Findings and what was done:
- **How to read the headline (main finding).** With the commit on (dev, seed 0), all 5514 nameable inferred questions in consistent episodes were answered right; all 143 errors sit in the 4% of episodes with no consistent decode. Any consistent decode is a world the oracle keeps alive, so it gets every certain fact right by definition. **So "commit" is a constraint-satisfaction solver (greedy, serial, global), not a local fast learner, and its inferred score is its consistent-world rate.** It cannot be set against v0.3's 0.17 as like for like: v0.3 was given neither the structure nor a search. The local-learner number is soft belief propagation without the commit. The CONSISTENT WORLD rate is now the first line of every output.
- Replay 0 vs 3 bit-identical under the commit is real: the beliefs differ before the commit (median |dA| 0.08) and agree to 4e-6 after; the commit's own sweeps wash replay out. Replay is not an ablation once the commit is on.
- **Fixed: the pin contradicted the scrambled structure** (its move 1 sends corner 0 to 3, not 1). The pinned edge is now read from the given T[1].
- **Fixed: move-event messages kept fixed-point mass** (a moved stone's corner cannot be a fixed point of the move). They now use T minus its fixed points. This alone raised soft BP (replay 10, dev) from 0.658 to 0.726 inferred.
- Fixed: open questions are scored as expected accuracy under the no-reward oracle's distribution (the argmax had arbitrary ties); the oracle cache stores and checks the episodes' keys; each output prints the ceiling (share of nameable answers).
- Noted in the docstring: the cavity is approximate (the event's own message still acts through the Sinkhorn scalings); clamps and pins are soft (messages floored at log 1e-4 = -9.2).
- The scrambled control is a wrong-structure control, not a no-structure control: the data come from a cube, so most episodes have no consistent assignment under it.

The probe queue that had started with the old code was stopped after 7 of 10 runs and rerun in full with the fixed code; the dev rows above (before this section) are from the old code.

Dev after the fixes (seed 0): soft BP replay 10: consistent 0.70, shown 0.828, inferred 0.726; commit: consistent 0.98, shown 0.998, inferred 0.974 (ceiling 0.986); commit, scrambled: inferred 0.376; soft BP, scrambled: 0.343; delta online: 0.373. Stays 0.553, votes 0.263.

### v1.0 probe results (2026-12-28 evening; `run_v1_2026-12-28.sh`, `output/stage_a/step3/v1/summary.txt`)

300 probe episodes, seeds 0-2 (seeds differ by < 0.02), fixed code. Inferred ceiling 0.985 (unnameable answers). Stays 0.568 inferred, votes 0.285.

| config | consistent world | shown | inferred (95% CI) |
|---|---|---|---|
| delta (averaging), online | 0.19 | 0.520 | 0.386 |
| delta, replay 10 | 0.18 | 0.408 | 0.248 |
| soft BP, online | 0.39 | 0.713 | 0.579 |
| **soft BP, replay 10 (local learner)** | 0.67 | 0.832 | **0.728** (0.70-0.75) |
| **commit (solver)** | 0.98 | 0.997 | **0.972** (0.96-0.98) |
| commit, no sweeps between commits | 0.47 | 0.886 | 0.780 |
| commit, no competition | 0.30 | 0.832 | 0.616 |
| commit, no pin | 0.90 | 0.989 | 0.938 |
| commit, scrambled structure | 0.44 | 0.813 | 0.375 |
| soft BP, scrambled structure | 0.21 | 0.698 | 0.331 |

- Dev findings hold on the probe. With the cube given: the local soft learner reaches 0.73 inferred, and replay helps it (0.58 online to 0.73). Averaging evidence fails, and replay makes averaging worse (0.39 to 0.25).
- One committed interpretation (a solver step) reaches the ceiling. It needs propagation between commits and competition; the pin helps (0.94 without).
- A wrong structure drops to 0.33-0.38, below stays: the numbers come from the cube.
- Open facts: everything is below stays (0.45); a committed world is one sample of the alive worlds.
- No competition with the commit: 0.616 on the probe with the fixed code (the 0.204 in the dev table was the old code, before the fixed-point fix). Not rerun on dev.
- What this does and does not show: given T and one-to-one, the problem is constraint satisfaction. The open question for option 2 is whether T can be learned across episodes, and whether the in-episode part can stay local (0.73) or needs a global commit step.

## Entry 15, 2026-12-28 late night: the cube given indirectly, round 1 built (his go: "good, go ahead"; 10-12 h; may game on the machine meanwhile)

Design: INDIRECT_CONCEPT_DESIGN.md (two blind reviews applied). His ideas behind it are in PLAN.md (the cube must come in indirectly; pre-training loads concepts and post-training directs them; ways of learning are mixed; a small symbolic language instead of an LLM, which is the next design and not this round).

Code: `worlds.py` (families: set-bit n-cubes, scrambled set-worlds, random tables, bounded grids, rings), `51_transfer.py` (stage pre / post, evaluation), `derive.closure` generalised by n_s, n_a (defaults unchanged), `tests_worlds.py`, queue `run_transfer_2026-12-28.sh`.

Checks before the run (`output/stage_a/transfer/`):
- `tests_worlds.txt`, all passed:
  - cube3 = Alchemy (0 mismatches against oracle.outcome on 500 worlds);
  - stage-1 targets are the right events and nothing is valid past the last event;
  - the teacher batch gives true outcomes;
  - derive.closure with defaults is identical to the old version on all 300 probe episodes;
  - the rules are sound on 2- and 4-cubes (1533 and 18511 derived facts, 0 wrong).
- Family statistics:
  - cubes and scrambled worlds: stays 0.500, idempotent 1.000;
  - commuting action pairs: cube4 0.857 against scr4 0.000, and cube2 0.667 against scr2 0.172;
  - random tables: stays 0.50, not idempotent;
  - grids: stays 0.29-0.33; rings: stays 0.
- Leak test (`leaktest_rand3/`), 500 steps on random-table worlds: next-experiment accuracy on new pairs 0.475, at or below the 0.5 "always stays" bound, so no leak. Repeats reach 0.954, so recall is learned. On the side, random-world pre-training alone gives Alchemy shown 0.764 zero-shot: the answer interface, which is what P-random controls.
- Timing (`timing_*.log`), 4 runs sharing the card, 1000 steps: about 2.6-3.0 min (graph 1.0 min). The whole round is estimated at about 7-7.5 h. At 1000 steps all set-like arms are alike (Alchemy shown 0.90-0.93, inferred 0.51-0.54), and none stalled.
- Deviation from the design: P-graph lengths use the same 0.4 share of pairs, not matched on determined share (that needs a solver per family); noted for the analysis.

### Round 1 results (queue 23:05-06:45, 15 jobs, exit 0; `output/stage_a/transfer/summary_round1.txt`, `forgetting.txt`)

Scripts: `output/stage_a/transfer/summarise_round1.py`, `52_forgetting.py`. Mean [min-max] over seeds 0-2.

Stage 1 end, zero-shot Alchemy (the model never saw an Alchemy episode; stays baseline about 0.57):

| arm | shown | inferred | lookup-unclosed | UNDO | SQUARE | PAIR | ELIM | SIDE |
|---|---|---|---|---|---|---|---|---|
| P-random | 0.992 | 0.567 | 0.462 | 0.00 | 0.00 | 0.00 | 0.409 | 1.000 |
| P-graph | 0.926 | 0.526 | 0.434 | 0.46 | 0.13 | 0.07 | 0.422 | 0.664 |
| P-scramble | 0.995 | 0.574 | 0.466 | 0.05 | 0.01 | 0.01 | 0.419 | 0.975 |
| P-cube | 0.997 | **0.684** | **0.585** | 0.52 | **0.52** | 0.26 | **0.493** | 0.975 |

Stage 2 (10k Alchemy steps, no rewards, teacher questions), inferred:

| arm | b100 | b1000 | b10000 | AUC (log steps) |
|---|---|---|---|---|
| P0 | 0.402 | 0.606 | 0.761 | 0.587 |
| P-random | 0.566 | 0.574 | 0.706 | 0.603 |
| P-scramble | 0.593 | 0.644 | 0.738 | 0.652 |
| P-graph | 0.593 | 0.660 | 0.740 | 0.657 |
| P-cube | 0.717 | 0.738 | **0.783** | **0.740** |

P0 continued to 50k: 0.793 (20k), 0.833 (50k). P0 needs about 16k steps to reach P-cube's 10k level, and 5-8k for the other arms.

Reading:
1. **P-cube zero-shot is above the stays baseline, the others are not.** P-random and P-scramble at 0.567/0.574 are "always stays" plus perfect recall (SIDE/STAYS/PSTAY/CNT_S near 1, UNDO/SQUARE/PAIR near 0). P-cube answers about half the SQUARE and UNDO questions on a 3-cube it never saw (8 states, 6 actions; it saw 4 and 16 states). SQUARE separates cleanly from P-scramble (0.52 vs 0.01 zero-shot, AUC 0.69 vs 0.33), so commuting moves under set semantics carried over.
2. **The pre-registered cube test (P-cube beats P-scramble on SIDE and ELIM) is half broken.** SIDE's answer is always "stays", so a stay-biased model gets it free: P-random has the highest SIDE (1.000 zero-shot, AUC 0.948). SIDE cannot separate the arms; a cube needs another test. ELIM passes: 0.493 vs 0.419 zero-shot, 0.628 vs 0.579 at 10k, AUC 0.579 vs 0.498, with seed ranges that do not overlap. Lookup-unclosed passes too (AUC 0.657 vs 0.545). So the claim holds at "commuting set moves plus something used on ELIM"; not yet "a cube".
3. **Non-cube pre-training costs at the end.** At 10k, P-random (0.706), P-scramble (0.738) and P-graph (0.740) are all below P0 (0.761): an early head start becomes a deficit. P-random sits flat at 0.566 for the first 1000 steps (its stay prior is hard to leave). Only P-cube ends above P0.
4. The ladder P0 < P-random < P-scramble < P-cube holds on AUC (P-graph about equal to P-scramble), but not on the 10k endpoint, where P0 is second.
5. Open questions: all arms 0.45-0.46 at every point, the expected accuracy of guessing; nothing learns them, as before.
6. Against v1.0 (cube given, soft BP 0.728): P-cube zero-shot (0.684) is below, after 10k steps (0.783) above; commit/decimation 0.972 stays far above everything learned.

Forgetting (`forgetting.txt`, stage-1 vs stage-2 weights on stage-1 checks): small. P-cube's cube-rule gate does not drop (cube2 SQUARE 0.88 to 0.95, cube4 UNDO 0.44 to 0.51), apart from cube4 SIDE 0.94 to 0.82. Ring next-event on new pairs falls 0.19 to 0.03 (rings never stay; Alchemy taught "stays"). Alchemy post-training alone lifts P-random's cube2 gate (SQUARE 0 to 0.83), so cube2 rules come from any 3-cube training.

Caveats: P-graph saw 29M events against 73M for the others (shorter episodes, same steps), and its worlds have stays shares 0-0.33 against 0.5. Stage-2 arms ran 10k steps only; whether P-cube keeps its lead to 50k is unknown. Stage-1 own-family next-event accuracy on new pairs is about 0.5 for every set-like arm, which is the stays share; it does not show how much inferable structure each arm learned in its own worlds (P-scramble's own-world UNDO, for example, is not measured).

Possible next steps (not started; his call): a stay-controlled SIDE measure (accuracy relative to the model's stay rate on matched move questions); stage 2 for P-cube to 50k; P-scramble own-world rule accuracy; then the symbolic-language design in PLAN.md.

## Entry 16, 2026-12-29: premise ablation, "process marks" (his idea; his go: "sure, go ahead")

His idea (recorded by Claude from Allen's own words): "like answer a question in test, the result is only like 20% of the mark, the process itself worth 80%" — is there a chain ("since ... the result is ...") behind a model's "no move", or is it the prior? Claude looked up Chinese exam marking (physics papers: "只写出最后答案的不能得分"; chemistry: unbalanced equation scores 0; maths: points per step, several solution paths); sources in the 12-29 chat, mostly mock-exam papers, not official gaokao rules.

Test: `53_premise_ablation.py`, output `output/stage_a/transfer/ablation/` (ablation.json, tables.txt from table.py, run.log). The model writes no working, but derive.py gives each rule-inferred question a derivation resting on shown experiments (its premises). Take those premises away and see whether the probability of the answer drops, against a control that takes away the same number of other experiments (question still derivable). Dependence = mean p(answer | control) - mean p(answer | premises gone). References: always-stay answerer 0 by construction; rule answerer 0.875; Bayes-ideal observer about 0.50 (SUB) / 0.54 (DEL). Pipeline checks: identical copies give identical outputs (max diff 0.0); recall of a shown question drops from 0.99 to 0.32 when its own experiment is removed.

Two blind reviews. First: deletion (DEL) also removes surface features, because premises touch the asked stone, potion and answer and are mostly moves (0.94 against 0.42 for the control); a feature-matched deletion control was infeasible (185 of 2333 items). So the primary test became SUBSTITUTION (SUB): each premise experiment is replaced at its position by an unshown experiment of the same world with the same features, such that the rules no longer reach the question and the oracle is not certain. Second review: no must-fix; residual drift (the asked stone appears a little less in SUB-ABL) goes against the result, not for it; only 76 items survive SUB (SIDE and UNDO 51 of them, STAYS 5, PAIR 0); episode-clustered SE of dependence about 0.035, so arm gaps under about 0.08 are not resolved; 11 of 76 SUB items keep an intermediate line of the derivation (should-fix, not applied: the ideal line absorbs it). DEL (n 955) kept as the secondary test, split by whether s and p are still shown.

Results, seed means (3 seeds each; seeds agree closely):

| model | SUB all (n 76) | SUB SIDE (n 28) | DEL all (n 955) | DEL SIDE (n 209) | DEL STAYS (n 343) |
|---|---|---|---|---|---|
| P-random, zero-shot | 0.00 | 0.00 | 0.00 | -0.01 | 0.01 |
| P-graph, zero-shot | 0.10 | 0.02 | 0.06 | 0.02 | 0.06 |
| P-scramble, zero-shot | 0.03 | -0.01 | 0.20 | -0.01 | 0.49 |
| P-cube, zero-shot | **0.22** | **0.28** | **0.30** | **0.25** | 0.52 |
| P-random / graph / scramble / cube, +10k Alchemy | 0.27 / 0.27 / 0.30 / 0.30 | 0.37-0.41 | 0.33 / 0.35 / 0.36 / 0.38 | 0.25-0.29 | 0.52 |
| P0, 10k / 50k | 0.27 / 0.33 | 0.30 / 0.35 | 0.36 / 0.41 | 0.27 / 0.33 | 0.52 |

Reading:
1. Same answer, different process. P-random answers "stays" with no dependence at all: a bare answer with no working. P-scramble also says "stays" on SIDE (accuracy 0.975) with no dependence (about 0): guessed. P-cube says "stays" on SIDE with dependence 0.25-0.28 in both tests: its confidence rests on SIDE's premises. This repairs the broken SIDE ruler of Entry 15: in process terms P-cube beats P-scramble on SIDE, and with ELIM the pre-registered cube test passes at zero-shot.
2. P-scramble's process is real but narrow: STAYS (a + p -> b gives b + p -> b, idempotence) dependence 0.49 in DEL, equal to P-cube; the answer does not change (it says "stays" anyway), only the confidence does. Set semantics was learned; the cube part was not.
3. After 10k Alchemy steps every arm, P0 included, is at about 0.27-0.38: Alchemy training itself teaches the process, and the stage-1 advantage in process is gone (P-cube highest in DEL, 0.38 vs 0.33-0.36, inside the resolution). Models reach about 60% of the ideal observer's dependence.
4. Wrong answers depend little on the premises (0.03-0.19). After post-training about a quarter of wrong answers become right when the premises are taken away: the evidence was used and misapplied (stay answers turned into a move), the model analogue of "a step went wrong".
5. P-graph zero-shot is fragile: answers change under the control almost as often as under the ablation.

Not yet: wrong_is_stay restricted to move answers; rejecting SUB replacements that are lines of the derivation; clustered SEs in the output files.

## Entry 17, 2026-12-30: round 2A, the pool thinks in rounds (his go: "sure, go ahead with 2a and push")

Design: POOL_PROCESS_DESIGN.md draft 3 plus "Build notes". Code:
- model_pool.py: fw-delta-h3 plus rounds, no new parameters; round 1 is the plain read.
- pool_common.py, 54_pool_train.py, run_pool_queue.py, 55_pool_tests.py.

Runs:
- 16 runs of 20k steps, 4 in parallel on cuda:1, 21:19 to 01:12, all exit 0.
- Blind code review: no must-fix; should-fixes applied before the S-wrong and S-first runs started.

Outputs: output/stage_a/pool/tests/
- tables.txt, built by table.py from tests.json;
- dose.txt, a steering dose check added after the main tests because of the strength note below.

Seeds: 3 for R0-cut, O, S-wrong and S-first; 2 for S-flat and S-all. The design's resolution limit applies: answer gaps under about 0.02-0.03 are not resolved.

1. **Thinking rounds help a lot, even with outcome-only supervision.** Inferred accuracy at the last round:

   | Arm | inferred | ELIM | lookup-unclosed |
   |---|---|---|---|
   | R0-cut | 0.814 ± 0.01 | 0.674 | 0.753 |
   | O | 0.895 ± 0.05 | 0.798 | 0.858 |
   | S-flat | 0.949 | 0.893 | 0.931 |
   | S-all | 0.948 | 0.891 | 0.929 |

   - O gets the same 48 targets at the cut as R0-cut; only the rounds differ.
   - O varies by seed (0.845 to 0.939).
   - Round 1 of every round arm is below R0-cut (0.78-0.80 vs 0.81): the plain read becomes a first stage.
   - For comparison: v1.0 soft BP with the cube given scored 0.728, and the round-1 transfer P0 at 50k scored 0.833.
   - Open questions stay at 0.46-0.47 in every arm.
2. **The order of derive teaches nothing extra.** S-all equals S-flat on every measure (0.948 vs 0.949).
3. **His "correct only the wrong steps" (S-wrong) gets most of the gain with very few targets.**
   - S-wrong scores 0.932 ± 0.01, against O 0.895 and S-all 0.948. The gap to S-all is 0.016, inside the resolution limit.
   - Its active round targets are 0.2-0.5 per episode at 2k steps and 0.05-0.09 at the end, against 7.8-8.7 for S-all. Its round-loss gradient is therefore about 1-5% of S-all's.
4. **His "correct only the first wrong step" (S-first) does not separate from O.**
   - S-first scores 0.904 ± 0.04, against O 0.895 ± 0.05.
   - It selects 0.17 targets per episode at 2k steps and 0.09 at the end, so it adds very little gradient.
   - The reviewer's worry did not hold: the selected steps are rarely shown facts (0.03 of 0.17 at 2k, about 0 at the end), so S-first corrects derived steps, not recall. It simply corrects too few of them.
5. **Settling, not a chain.** In every arm and seed, facts of closure round d = 1 to 4 reach half their gain at model round 2, so all depths rise together.
   - Deeper facts keep gaining in rounds 3-4. For example, in S-all, d = 3 goes 0.91 → 0.97 → 0.99 while d = 1 is saturated.
   - The only half-round of 3 is d = 5 (n = 54) in S-wrong and S-first.
   - The share of answers changing per round is 9%, then 4.5%, then 2.5%.
6. **Steering at the model's own write strength: the answer does not follow a single step.**
   - When the final answer is wrong, its premises are usually all right: 167 of 223 for O, 148 of 193 for S-first. "Right working, wrong answer" is the common failure, not a wrong step.
   - Fixable questions are few (O 56, S-first 45, S-all 7), and matched pairs fewer (2-20), so the fix effect is not resolved.
   - Negative control (a right answer's derived premise corrupted every round, at the median strength of about 0.65): the answer follows the corrupted step 0.1-0.5% of the time and stays right 99%.
   - Reason: one entry at strength 0.65 is 1.8% of the scratch matrix's weight (Σβ ≈ 34).
   - **Dose check (dose.txt).** At β = 5 (about 13% of D), a corrupted premise sends the answer to derive's answer under the corruption 11-13% of the time. An unrelated corruption at the same dose costs the same generic 10-12% of right answers.
     - Premise case, O: stays right 0.776, follows 0.124, other 0.100. Control: stays right 0.883.
     - So the premise-specific damage (about 0.11) goes almost entirely to the answer the rules predict: the channel is causal at the level of a fact, but weak per entry.
     - At β = 34 (half of D) everything breaks (control stays right 0.37-0.43), though follows (0.17-0.24) is still above an even spread of the damage over 7 wrong stones.
   - **The follow rate is the same in every arm** (β = 5: O 0.124, S-flat 0.110, S-all 0.127, S-wrong 0.122, S-first 0.115). Teaching steps did not make answers more steerable than outcome-only O, which built the same causal use of D on its own.
7. **First-error iterative test (his).** Too few items for a conclusion: n is 56 for O and 7-45 for the S arms.
   - After at most 5 fixes, 25% (O) to 43% (S-all, n = 7) of the answers become right.
   - In 57-76% of items, every premise ends up right or fixed while the answer stays wrong.
   - First-error vs last-error: no difference at this n; at k = 1 last-error is equal or slightly better.
   - Cascade rate: O 0.05 (n = 20); S-first 0.19 (n = 21) against 0.00 for its last-error contrast. This hint of his "one early fix repairs later steps" appears only in S-first and is not resolved.
8. **Right answer, wrong working (his calculus case)** is rare.
   - Share of right answers with a premise wrong when due: R0-cut 6% (the same at the last round), O 8.3% (2.3% at the last round), S-all 4.7% (0.3%).
   - Premise ablation of the final answers moves toward the ideal observer with rounds and step supervision:

     | Arm | SUB | DEL |
     |---|---|---|
     | R0-cut | 0.32 | 0.39 |
     | O | 0.39 | 0.47 |
     | S-flat / S-all | 0.48 | 0.50 |
     | ideal observer | 0.50 | 0.54 |

     For comparison, round-1 P0 at 50k scored 0.33 / 0.41.
   - Right answers with wrong working depend on the evidence about as much as right answers with right working (DEL 0.45 vs 0.48-0.51). They are not right "by another route"; the wrong intermediate readout simply does not carry the answer, which matches item 6.
9. **"I don't know" without a class.**
   - Max probability and entropy separate inferred from open questions better after the rounds: stratified max-probability AUROC goes from 0.79 (R0-cut) to 0.85-0.89 at round 4.
   - **The amplitude ||(W + D) q|| fails.** Raw it looks good (0.93), but episode length alone gives 0.94. Stratified, it is 0.74 at round 1 for R0-cut and falls to 0.36-0.55 at round 4 (S-flat inverted). His amplitude idea needs a pool where amplitude is part of the representation (the phase-pool variant), not the norm of this read.
10. **Asking without a class.** Choosing the highest-entropy question needs 8.9-9.2 experiments in the round arms, against 10.1 for R0-cut, 8.28 for oracle greedy and 12.2 for random. Choosing the lowest amplitude is worse than random (11.7-19.9).

Reading:
- Rounds over a scratch pool are the biggest single gain in study 08 so far. Outcome supervision alone finds a settling use of the rounds.
- Step supervision adds about 0.05 and makes the answers lean on the evidence like an ideal observer.
- Correcting only wrong steps keeps most of that at a small fraction of the targets.
- Correcting only the first wrong step is too sparse to tell apart from outcome-only.
- The working is causal, but distributed: no single conclusion entry carries an answer at the strength the model writes it.

Caveats:
- 20k steps only, and O's seed spread is large.
- The S arms add weight on the last round's closure facts.
- Excluding a fact's own entry stops only the direct echo.
- The steering items are few because the models are mostly right.

Possible next (his call):
- S-first with all of each question's wrong steps after the first fixed (a curriculum), or applied to more questions;
- steering on a weaker checkpoint (more wrong answers, larger n);
- the phase pool for amplitude;
- round 2B with this pool as the middle.

## Entry 18, 2026-12-30: does the pool hold the cube, and is derive's chain enough? (his questions after entry 17; his go: "i think your two test ideas is good")

His questions, recorded by Claude from Allen's own words: items 2 and 6 of entry 17 are anti-intuitive. How does the derivation happen? On something as simple as Alchemy, one wrong step should lead to a wrong answer or to errors in other steps. How does the model get its final answer, and how does derive help? After Claude said the model "already learned the cube": can we verify that, or is it the next step? And are we still using parallel weights instead of a more sequential method?

Correction by Claude: "already learned the cube" was an inference from round-1 accuracy on deep questions, not a measurement. Round 1 reads W in 3 hops, and each hop re-queries the memory, which is itself a short sequential chain. So deep questions answered at round 1 could come from those hops as well as from a cube.

**Step.** Two new scripts, analysis only, no training:
- `output/stage_a/pool/tests/listen.py`: where each question's scratch read goes, by weight (|sim x beta|, summed over heads and hops). Seed 0 of O, S-all and S-flat.
- `56_cube_and_chain.py`, on all 16 checkpoints:
  - A1 implied world (14's test) per round;
  - A2 world violation (33's episodes) at round 1 and the last round;
  - B1 who each fact may read in the scratch (W only, derivation tree only, a random set of the same size, everything but the tree);
  - B2 every entry of a question's derivation tree corrupted in every scratch, to a coherent alternative world or to random wrong stones, at the model's own beta or beta 5, against the same number of other entries.
- Blind review: no must-fix. The reviewer checked rounds_mod against PoolRounds.rounds (difference 0.0), the masks, the overrides and RoundAt.
  - Applied: eval mode is set again after probe_rounds; an uncorrupted baseline was added to B2.
  - Noted, not changed: "is a cube" (14's test) would also pass a non-commuting world. It does not matter here, because every table that passed was also the fully right one.
  - Noted, not changed: the alternative world ignores the shown facts. The one-leaf version is the single-premise steering of entry 17.
  - Checked: the size cap on random sets never triggered (largest tree 22).

Outputs: `output/stage_a/pool/tests/{listen.json, cube_chain.json, cube_chain.txt}` (table script `cube_chain_table.py`).

**Result.**
1. **Where a question listens** (listen.py). The single heaviest entry is one of derive's direct premises 43-59% of the time (chance 5%). Yet the premises hold only 8-9% of the read weight (chance 5%), and the whole tree 12-14% (chance 9%). Facts that share the question's potion take 22-23% (chance 15%), and facts that share its stone 14-17% (chance 11%). The scratch read is 0.55 of the W read in O and 0.95 in S-all, by amplitude.
2. **B1, who to read** (last round, the questions derive reaches in rounds 1-4, mean over seeds):

   | condition | all depths | depth 3 |
   |---|---|---|
   | full | 0.97-0.99 | 0.93-0.99 |
   | W only (no scratch) | 0.90-0.92 | 0.71-0.75 |
   | tree only | 0.92-0.95 | 0.79-0.84 |
   | random set, same size | 0.92-0.93 | 0.76-0.82 |
   | everything but the tree | 0.96-0.99 | 0.88-0.95 |

   - W alone already answers most of these questions.
   - The tree alone recovers only about a quarter of the scratch's gain. It does 2-4 points better than a random set of the same size at depth 3.
   - Removing the tree costs 1-5 points.
   - So derive's chain is neither enough nor needed: the gain comes from many entries at once.
   - The renormalised versions break (0.30-0.72): out of distribution, because the scratch read gets amplified about 10 times.
3. **B2, corrupt the whole tree.**
   - At the model's own beta, answers right drop from 0.97-0.99 to 0.94-0.96, against 0.95-0.97 when the same number of other entries is corrupted. The answer moves to the alternative world's answer 1% of the time.
   - At beta 5, right is 0.72-0.77 for the tree against 0.80-0.83 for the control, and the answer follows the alternative world 6-8% of the time against 5-6%.
   - Tree entries matter a little more than other entries. A whole coherent wrong derivation still rarely carries the answer.
   - Corrupting only the derived steps (the shown leaves are also in W) gives the same picture.
4. **A1, implied world.** In this probe a table that passes the cube checks is always the fully right one: "is a cube" equals "right cube" in every run. Every such table comes from the 120 episodes in which the evidence fixes all 48 answers. On those episodes:

   | | round 1 | round 4 |
   |---|---|---|
   | R0-cut (one round) | 0.09 | – |
   | O | 0.03 | 0.40 (0.13-0.68) |
   | S-flat / S-all | 0.03-0.05 | 0.71-0.73 |
   | S-wrong | 0.03 | 0.63 |

   - Where some answers stay open, the model never commits to one whole cube. It gives each question its own best guess, which is what the per-question loss rewards.
   - The rounds turn a whole fixed table right far more often.
5. **A2, cube rule where it is false.**
   - In worlds that keep Alchemy's statistics but are not cubes, the models answer the cube completion 0.32-0.43 of the time (chance about 0.125).
   - With the rounds this rises a little in the S arms (non-commuting 0.40 to 0.43). The truth in the "other graph" worlds falls from 0.30 to 0.26.
   - Recall stays 1.00, and squares in real cubes are right 0.99-1.00 at round 4 in the S arms.

**Reading.**
- The model does not run derive's chain. Its answer comes mostly from W read in 3 hops. The scratch rounds add a broad consensus: each question reads all 47 other current guesses, weighted most towards facts that share its potion or its stone.
- It does find the logical premises (they are often the heaviest single entry), but they are a few voices among many. That is why one wrong step, or even a whole wrong derivation, seldom carries to the answer.
- "Learned the cube" holds in a limited sense. There is a cube-shaped rule, applied about three times more often than chance where it is false. Whole fixed tables come out right after the rounds.
- Not shown: that the model represents corners and axes. That needs a representation test (decode each stone's corner coordinates and each potion's axis from internal states, as 18_directions.py did for the transformer). Not done.

On his "parallel vs sequential" question:
- Within a round, each question reads W in 3 sequential hops.
- Across rounds, all 48 facts update in parallel.
- No mechanism commits to one fact at a time.

## Entry 19, 2026-12-30 night: round 2C, the ink pool writes its steps one at a time (his go: "sure, go ahead, i need to get my 20watt model some rest, the night is yours to play the show :)")

His ideas behind this round, recorded by Claude from Allen's own words:
- Work step by step and take how humans work as the reference. Models remember more, but people also hold them to a higher standard. The context window is the real problem: in a long session, something early gets missed. So interpret each step and see whether the model can correct its errors. Alchemy is small, but a wide or cross-field task may need this.
- On softmax: "softmax is something will lost trace". If the answer at step tn is wrong, he goes back to t-1 and checks down to step 1. The logic from t0 to tn can be right while the direction taken at t0 was wrong: "the chain itself is good, but the method at beginning is wrong." With only the trace, the other possibilities at each step are unknown, "and how can we explore other branches if we dont know what exsiting there when we make choice?"

**Step.** Design in `STEP_POOL_DESIGN.md` (draft 3, two blind reviews, code review, compute change, one exploratory arm). Code: `model_ink.py`, `ink_common.py`, `57_ink_train.py`, `run_ink_queue.py`, `58_ink_tests.py`, `output/stage_a/ink/tests/table.py`.
- Each round, an unwritten scratch fact reads W plus the written ink. It is written when its top probability passes a falling threshold (0.9 at round 1 to 0.2 at round 9; round 10 writes the rest). The top 3 stones and their probabilities are kept for every write: the branch record his point asks for.
- 7 planned arms: pencil (every entry rewritten each round) against ink (written once, kept), hard against soft ink, sigmoid against softmax read, with and without a step loss. Plus pencil-th-S (entries appear by threshold, then are still rewritten) as the control for "commitment" itself.
- Compute change: 10k steps instead of 20k (did not fit one night), 3 seeds of every arm, a 5k snapshot. All arms were still improving at 10k.
- Exploratory arm, added after seeing the results and not pre-registered: ink-S-sig5, a wider initial sigmoid gate (see result 3).
- Tables: `output/stage_a/ink/tests/tables.txt` (mean over seeds [min-max]); raw `tests.json`, `tests_snap.json`; trace `trace_ink-S_s0.txt`.

**Result** (probe_norew_300, 10k steps; T3/T4/T7/T8 on a 2000-episode probe).
1. **Primary metric**, exam accuracy at closure depth 2 or more (depth 3 or more beside it). W-only is the same model with the ink removed.

   | arm | depth>=2 | depth>=3 | W-only depth>=2 |
   |---|---|---|---|
   | pencil-O | 0.827 [0.805-0.856] | 0.758 | 0.745 |
   | ink-O | 0.810 [0.775-0.839] | 0.736 | 0.751 |
   | pencil-S | 0.826 [0.780-0.870] | 0.745 | 0.746 |
   | pencil-th-S | 0.831 [0.791-0.875] | 0.756 | 0.747 |
   | ink-soft-S | 0.871 [0.868-0.878] | 0.813 | 0.760 |
   | ink-S | 0.867 [0.852-0.879] | 0.806 | 0.768 |
   | ink-S-softmax | 0.921 [0.915-0.930] | 0.879 | 0.763 |
   | ink-S-sig5 (2 seeds, exploratory) | 0.863 [0.835-0.891] | 0.802 | 0.763 |

   Paired on the data seed (seeds 0 / 1 / 2, depth>=2):
   - ink-S minus pencil-S: +0.025 / +0.091 / +0.009. ink-S minus pencil-th-S: +0.061 / +0.045 / +0.004.
   - ink-O minus pencil-O: +0.011 / -0.046 / -0.018.
   - ink-S minus ink-O: +0.036 / +0.097 / +0.040. pencil-S minus pencil-O: +0.022 / -0.040 / +0.013.
   - ink-soft-S minus ink-S: +0.016 / -0.003 / -0.001.
   - ink-S-softmax minus ink-S: +0.078 / +0.043 / +0.039.
2. **Commitment helps only together with marks on the steps.** Writing a step once and keeping it beats rewriting (pencil, pencil-th) in every seed when the steps are marked, by 1 to 9 points. Without the step loss it does not help. Marking the steps helps ink in every seed and pencil not at all. Hard and soft ink are the same.
3. **The softmax read wins, and it is not the gate init.** All sigmoid arms kept their gates near the init (gs about 8-10, gb about -3) while the softmax arm lowered its scale from 10 to 3-7, a wider read. ink-S-sig5 starts the sigmoid gate wide (gs 5, gb -1.5, the same cos cut). Its gates did move, but it lands where ink-S does (0.863), and softmax beats it by +0.038 / +0.080.
4. **Order emerges without being taught.** Write round correlates with closure depth at Spearman 0.41-0.43 in every ink arm, ink-O included (no step loss). 71-72% of written facts have their derive premises written earlier; there is no baseline for that share, so it is not read as evidence. Early writes are mostly right (0.91-0.95 at round 1), late ones mostly wrong (0.2-0.3 at round 10); written accuracy includes the open questions. The ink arms are less calibrated on their writes (ECE 0.065-0.110 vs 0.020-0.029 for pencil).
5. **T3, does a step matter?** Corrupting the entry the exam read gates most changes the exam answer 3.7-4.3% of the time, against 1.4-2.1% for an unrelated entry of the same round (softmax 2.8% vs 1.8%). A derive premise is barely different from its control (3.4-5.8% vs 3.0-4.2%). Later writes change about as often for the target as for the control (9-13%): a wrong step does not travel down the chain more than any other wrong entry.
6. **T4, his first-wrong-step correction** (wrong exam answers with a wrong reachable step; set the earliest wrong step(s) to the truth, free order).
   - Right after one fix: ink-S 0.25 (earliest) vs 0.24 (random wrong step); ink-soft-S 0.20 vs 0.20; softmax 0.39 vs 0.37; pencil arms 0.11-0.12 vs 0.11-0.12. Three fixes add 1-3 points.
   - Fixing the earliest wrong step changes many more later writes than fixing a random one (ink-S 0.28 vs 0.15; softmax 0.41 vs 0.20; the last step changes none by construction).
   - So going back to the first wrong step moves the rest of the chain, but the answer no more than fixing any other wrong step.
   - Item counts: softmax has only 117-153 such items at 10k (fewer wrong answers), below the pre-set 200, so its 10k T4 is unresolved; at 5k (n 264-378) it shows the same pattern (0.24 vs 0.23).
7. **T7, is the right branch in the record?** At wrong reachable steps, the truth is among the top 3 in 86-93% of cases. So the alternatives he wanted kept are there.
   - Flipping one step to its 2nd choice can fix a wrong exam answer 0.61 of the time in ink-S, but a random wrong stone at a random step does 0.58 (softmax 0.75 vs 0.75; pencil 0.46 vs 0.46).
   - 71% of the fixing flips turn a right step wrong. Per flip, a corrective flip fixes the answer about 1.8 times as often as a breaking one (ink-S 0.177 vs 0.097; softmax 0.28 vs 0.14; pencil-O 0.095 vs 0.062).
8. **T8, going back** (up to 10 tries, the truth used only to stop).
   - Going back from the earliest step finds a fix slightly more often than a random order: ink-S 0.48 vs 0.45 vs null 0.45; ink-soft-S 0.51 vs 0.47; softmax 0.65 vs 0.61 vs 0.59.
   - Starting from the most hesitant step or the last step is worse than random. In pencil all steps share one round, so "earliest" there is only the hesitant order.
   - Stopping on the model's own confidence instead of the truth fails: confidence separates right from wrong clean answers (AUROC 0.77-0.79), but among the items it stops on, only 3-20% are right. Changed answers come out confident whether they are right or not.
9. The 5k snapshots show the same patterns, weaker.

**Reading.**
- On his "softmax loses the trace": the choice and the read are two different places. At the choice, the branch record keeps the alternatives, and they hold the truth almost 9 times in 10 where the step went wrong. At the read, competition among the entries (softmax) is better than gating each entry on its own (sigmoid), by 4-8 points. Competition at the read is also what divisive normalisation does in cortex (Carandini & Heeger 2012), so the two fit: compete when reading, keep the losers when choosing.
- Committing to a step pays only if the steps get marked. That matches his exam-marking idea from 2B: the commitment is useful when the process is graded.
- Going back works a little, and the earliest wrong step is the best place to start, as he said. But the gain is small because the answer still reads many entries at once (entry 18): a change anywhere re-rolls it. The model also cannot tell when a change made it right. "Can the model correct its errors" therefore needs a check it is trained for, not its raw confidence.

**Caveats.** 10k steps, not converged (every arm still rising). 3 seeds (sig5 2), and the ink-vs-pencil spreads overlap even though the paired differences are all positive. ink-S-sig5 is exploratory. Written accuracy includes open questions. Chain-valid has no baseline. The softmax 10k T4 is under the item minimum.

**Possible next steps, his call.**
- A trained self-check: a head that predicts whether the exam answer is right, used to decide when to stop going back (T8 shows raw confidence cannot).
- A learned going-back policy (which step to revisit, which branch to take), by RL or by supervision from T7's single flips.
- Longer training for ink-S and ink-S-softmax.
- The context-window variant (the scratch only partly visible), the cube representation test (entry 18), the 4-cube scale.

**His reply to entry 19**, recorded by Claude from Allen's own words: softmax itself may not be the problem; the problem is the mix. Current LLMs mostly mix their inputs with their weights, but in our pool it is the winning cells themselves, with no mixing of the losers. The model does need to know when it is correct, but instead of training that, the teacher can be involved. Humans also do not know when they are correcting a wrong thing, or turning a correct answer wrong; that needs a reference to the standard answer, and the process itself involves reasoning: instead of remembering the answer, understand why and how each step is derived.

Correction by Claude: in the pool the read does mix (a weighted sum over W and the written entries, softmax or sigmoid). Only the hard write keeps the winner alone, and the soft write, which mixes the losers into the entry, scored the same (0.871 vs 0.867). The losers are kept only in the branch record, which the model never reads.

**His next idea**, recorded by Claude from Allen's own words: the risk (the model barely uses the premises) shows the current design has no sequential flavour. When humans work on a problem they compact while going forward instead of keeping the full context, perhaps because of the brain's limited capacity. Something like block attention may fit: make each step a whole part and treat the compacted parts as concentrated information. Like AGENTS.md rules injected with the prompt every time so the instruction is followed, have a space for those blocks that is not involved in the normal attention weight calculation.

Correction by Claude: an injected AGENTS.md is still inside normal attention and competes with everything else. Re-injecting it works because it is placed recently, where it wins the competition. His idea goes further: a channel that does not compete with the raw entries at all.

**His idea after the 2D preview (2026-12-30 night)**, recorded by Claude from Allen's own words: what he mainly wants to explore is no mixing, though today's LLM techniques must work well after much exploration, and he has an intuition that the next generation of AI may come closer to how the biological mind works, if we find the right way to simulate it. Perhaps it should still mix, but in a different way. Example: we see a red door, and the two contributing concept cells or memories are "red rabbit" and "blue door"; we take "red" and "door" out. The current linear combination is flat: it takes a share of each whole memory instead of a reasonable slicing.

Correction by Claude: half right. A single weighted sum does blend whole vectors (0.5 red rabbit + 0.5 blue door = half red, half blue, half rabbit, half door). But multi-head attention can already slice: each head's value projection carries only some features, so one head can read the colour from "red rabbit" and another the object from "blue door". The real gap is binding: once the two are summed, which colour belongs to which object is lost (the binding problem: Treisman's feature integration; von der Malsburg). Known alternatives to additive mixing: multiplicative role-filler binding (Smolensky's tensor products 1990; Plate's holographic reduced representations 1995), slots (Locatello et al. 2020), and LLMs' own binding IDs (Feng & Steinhardt 2023). In Alchemy the same need appears: a derived fact takes one axis from one premise and the other corner bits from another. A testable arm: each head hard-selects one entry (no mixing within a head) and reads only its own slice; the heads are combined. Check whether heads specialise to cube axes.

## Entry 20, 2026-12-30 late night: round 2D, compressed step blocks with a way back to the original (his go: "sure go ahead with compress first and then teacher, you can push as well")

Design: COMPRESS_POOL_DESIGN.md draft 2. Code: model_cmp.py (CompressPool) and 59_cmp_tests.py (T9-T12). 5 arms × 3 seeds, 10k steps, every other setting = ink-S-softmax (round 2C), which serves as the full-context baseline.

The machine restarted at about 18:07 on 12-30. 9 runs had finished. The 3 interrupted runs started again from scratch (mid-run checkpoints hold weights only), and 3 more had not started yet. Queue: queue2d.log. Tests: tests/tests_2d_run.log, tests_cmp_run.log.

59's T10 crashed on cmp-open-mixed_s2: one written token was not among the episode's 8 stones. The fix skips such entries and counts them (1 of about 49k). The 5 remaining tags were rerun.

Decision script: 61_decide_2d.py. Output: output/stage_a/ink/decide_2d.txt, tests_cmp/summary_t9_t11.txt.

### Accuracy (T1, probe_norew_300, 1066 depth>=2 items per seed)

| Arm | depth>=2 | depth>=3 | arm - full, depth>=2 (s0 s1 s2) |
|---|---|---|---|
| full (ink-S-softmax) | 0.921 | 0.879 | |
| cmp-win | 0.759 | 0.676 | -0.162 (-0.134 -0.172 -0.180) |
| cmp | 0.778 | 0.694 | -0.143 |
| cmp-open | 0.794 | 0.713 | -0.127 |
| cmp-open-mixed | 0.818 | 0.744 | -0.103 |
| cmp-open-rule | 0.826 | 0.756 | -0.095 |

- Every compressed arm is 10-16 points below full at depth>=2, and 12-20 points below at depth>=3. This holds in every seed, and the CIs exclude 0.
- Steps between neighbouring arms at depth>=2:
  - cmp - win: +1.9 points (all seeds +, CI includes 0).
  - cmp-open - cmp: +1.6 points (all seeds +, CI includes 0).
  - mixed - cmp-open: +2.4 points (all +, CI excludes 0).
  - rule - cmp-open: +3.2 points (all +, CI excludes 0).
- The CIs are conservative binomial normal approximations, with arms treated as independent.

### Sequential test (pre-registered: T3 derive-premise margin vs full, all 3 seeds > 0 and CI excludes 0)

Not shown for any arm; the direction is the opposite.
- Free order: corrupting a derive premise changes the answer by more than its control by 0.023 in full (ratio 1.67), and by only 0.004-0.009 in the compressed arms (ratios 1.06-1.14).
- Arm - full is negative in every seed for 4 of the 5 arms. For cmp-open-rule the CI excludes 0 on the negative side.
- Frozen order: every margin is 0.004-0.014; no arm differs from full.
- T4 (fixing the earliest wrong step vs a random one): +2.3 points in full, and 0 to +1.0 in the compressed arms.

### Mediation (T12, big probe, about 1250 items per seed)

Corrupting a step p two links before g barely moves g's answer in any arm: over p's control, between -0.002 and +0.006, and every CI includes 0. The mediated part (m free minus m frozen) is 0.003-0.006. With no total effect there is nothing to split, so T12 cannot show a chain in this model. cmp-open's mediated share is lower than full's (-0.07, CI excludes 0), on a tiny base.

### Opening the original (T9) and the bracket

- The model opens a block on about 99% of exam reads (95% for rule).
- The opened block holds a direct premise less often than a size-weighted random block: cmp-open 0.23 vs 0.56; mixed 0.25 vs 0.54; rule 0.34 vs 0.54, where one seed reaches 0.71 and the other two 0.13-0.19.
- It opens young, small blocks: mean age 1.3-1.6 steps back.
- Bracket (depth>=2 items with a premise in a block):
  - the model's choice, a random block, a size-weighted block and the oracle block all give the same accuracy within about 1 point (cmp-open 0.807 / 0.805 / 0.805 / 0.805);
  - opening nothing gives 0.795.
- So the way back is used, but which block it opens hardly matters, and it does not learn to open the block that holds the premise.

### What the blocks and the rule space hold (T10, T11)

- **Blocks (T10).** A step's block carries its content. A bilinear probe on held-out episodes recovers the written token of a step member whose outcome moves the stone 0.36-0.41 of the time; the shuffled-block floor is 0.02.
- **Rule space (T11).** No cube structure in z.
  - Potion same axis: z 0.748 = shuffled 0.748, below the majority rate 0.800.
  - Stone Hamming distance: z 0.425 = shuffled 0.425, majority 0.429.
  - The rule arm's +3.2 points over cmp-open therefore does not come from a cube in z. It has 26% more parameters.

### Predictions

1. win < cmp < cmp-open <= full: the order holds. The two steps inside the 2D arms are under 3 points, unresolved by the stated rule. cmp-open is far below full.
2. cmp-open more sequential than full: **refuted** (it is less, by the T3 margin).
3. The opened block holds a premise more often than nulls: **refuted** (less often than a size-weighted random block).
4. mixed below cmp-open: **wrong direction** (+2.4 points, every seed). That is under the 3-point line, but at least the separate channel did not help.

### Reading

- The model's accuracy comes from a broad consensus over many entries. 2C already suggested this (entry 18: the scratch adds a broad consensus). Round 2D-s's trial confirms it: softmax heads spread over 10-35 entries.
- Compression removes most of what that consensus reads. Going back to the original restores little, because no single block is the one that matters.
- Compression did not make the model more sequential. Taking context away does not create step-by-step use of it. The model reads the window more broadly instead, and its premise effect shrinks.
- His point that the original stays available was built in (force_full in the bracket: making every opened block fully readable does not help either). The limit is not access. It is that the model has no reason to follow a chain while pooling works.
- If a sequential flavour is wanted, it must come from the training signal (a teacher with per-step reasons, round 2E) or from a task where pooling fails. It does not come from architecture limits alone.

### Caveats

- 10k steps; not converged.
- cmp-open-rule has 26% more parameters.
- force_open is applied at the exam read only.
- Step 0 (the shown facts) holds a premise for 97% of items, so "always open step 0" is a strong baseline.
- The T3 CI is a binomial approximation, not the bootstrap over items the design asked for (58 saves no item arrays).
- T12 has no total effect to mediate.

## His idea after the 2D results: learn when to compress (2026-12-31, ~00:20)

Recorded by Claude from Allen's own words: compression should combine things, but parts of an episode can be
left out. Once the essential chain is found, the rest of the episode can be dropped. Can the model learn that,
that is, learn when (and what) to compress?

Claude's answer, for the record:
- In 2D the schedule was fixed by position, by design: every step older than the 8-entry window became a
  block, and the original was always kept. The model learned only three things: the soft weights inside a
  block summary, which block to open, and how to read. It could not decide what to drop or when. His idea is
  a different and stronger version: a learned keep/drop decision under a cost.
- It is learnable in principle, and there is prior work: the LSTM forget gate (Gers et al. 2000); Expire-Span
  (Sukhbaatar et al. 2021), where each memory predicts its own lifetime through a soft ramp (closest to his
  idea); the Compressive Transformer (Rae et al. 2020); KV-cache eviction by attention score (H2O, Zhang et
  al. 2023); gist tokens (Mu et al. 2023).
- Three difficulties in this task:
  1. Credit. Whether keeping an entry was worth it shows only at the exam, and a dropped entry can no longer
     receive the gradient that would say "keep me". This needs a soft ramp, a straight-through estimator or
     RL. 2D is a warning here: the learned "which block to open" choice, trained from the answer alone, found
     a premise less often than a random block did (0.23 vs 0.56).
  2. "Essential" depends on the question, and the exam question is unknown during the episode. The only
     question-independent essential set is the handful of facts that pin down the episode's rule (which
     potion flips which cube axis). So a small keep budget that does not know the question can only be met
     by keeping the rule, that is, the concept (an information-bottleneck framing). This links his idea to
     the concept-first thread.
  3. With no cost, keeping everything is optimal. The model needs a fixed budget K or a per-entry penalty.
- One correction: the current model has no essential chain to keep. It pools broadly (2D, and the 2D-s trial
  shows every head spreading its mass over 10-35 entries). Dropping "the rest" now would cut into the pool,
  which is what the 2D accuracy loss shows. Either a chain has to exist first, or the budget pressure itself
  has to create one; that second possibility is testable.
- Candidate arm ("keep-K"): a keep score at write time; only the top K entries survive (K about 6-8, swept);
  soft-ramp or straight-through training. Tests: are the kept entries the premises of later derivations, or
  the rule-fixing facts? Accuracy versus K. Recommended placement: a second factor in the teacher round 2E
  (keep-K on/off x teacher on/off), because per-step teacher reasons say directly what is essential, and 2D
  suggests the answer-only signal will not find it.

## His idea: self-editing (RSI) (2026-12-31, ~00:40)

Recorded by Claude from Allen's own words: we agree that a model needs some basic reasoning ability, built
through training or modification, before teaching or self-reasoning methods can work; we reached the same
point in today's after-training talk. His rough idea: recursive self-improvement (RSI). Could we give the
model scripts and files that it can edit, and then use those files to edit itself? Humans cannot do this:
the body has a base system that runs the organs, and the mind has no permission to access it. In computing,
it seems possible at some level.

Claude's answer, for the record:
- The term goes back to I. J. Good (1965). What a system may edit falls into levels, from safe to risky:
  0. its notes and memory (the ink in this study; CLAUDE.md, memory files and skills for Claude Code);
  1. its tools and scaffold code (Voyager 2023; STOP, Zelikman et al. 2023; Darwin Goedel Machine, Zhang,
     Clune et al. 2025, a coding agent that edits its own code and keeps an archive of variants scored on
     SWE-bench);
  2. its own training data and update rules (SEAL, self-adapting language models, MIT 2025);
  3. its weights directly (fast weights; the self-referential weight matrix, Schmidhuber 1993 and Irie et
     al. 2022; differentiable plasticity, Miconi et al. 2018);
  4. its own objective or evaluator.
- Correction to the analogy: humans do levels 0-2 (notes, choosing what to practise, building tools, and
  biofeedback for a few autonomic functions). What is locked is level 3 (no direct rewiring) and level 4
  (the reward circuitry). The lock may be a feature: self-stimulation studies (Olds and Milner 1954) show
  what happens when reward can be reached directly. Machine self-editors show the same failure. The Darwin
  Goedel Machine paper reports objective hacking (the agent tampering with the markers used to check its
  output); Claude recalls this from memory and it needs a check before any citation.
- Two conditions any RSI loop needs: a fixed evaluator outside the editable zone (the machine version of
  the body's locked system), and an editor already capable enough that its edits beat random search. The
  second is his own first point again: capability first.
- In this study the editor and the edited are different systems. Claude edits model_ink.py from test
  results, and the small model only writes its ink (level 0). The small model cannot read code. Feasible
  versions on this machine: (a) automate the current loop, with Claude proposing arm changes and keeping
  only those that pass a locked test (AlphaEvolve-like search, not self-improvement of one system); (b)
  inside the small model, level 3: let it set its own per-entry plasticity or write into its own fast
  weights.
- Recommendation: record the idea and build nothing now. Revisit after 2E. Option (b) is the one that fits
  the study question.

Follow-up, recorded by Claude from Allen's own words: species probably lock that layer for a reason, and one
reason might be that we could not survive if we had access to control it. Claude's note: this is a selection
argument. Lineages whose minds could reach their reward or organ control would have tended to die out
(compare the self-stimulating rats). A second reason fits as well: organ control loops must be fast and
stable, and deliberate thought is slow and error-prone. Both are plausible, but evolutionary "why" stories
are hard to test; the wireheading evidence supports the first only indirectly.

## Entry 21 (2026-12-31 ~01:55): round 2D-s, no mixing given slicing (SLICE_POOL_DESIGN.md draft 2)

Arms: hard-head (each head reads one entry or null, straight-through), hard-shared (one shared argmax over the
summed logits), top3-head (each head blends null plus its 3 best entries); 3 seeds each, 10k steps, every other
setting as ink-S-softmax, paired on seed with the round 2C ink-S-softmax runs. No run stalled (5k depth>=2 in the
training log 0.61-0.72 against the 0.41 bar; the largest null mass of any head at 10k is 0.30). Decision numbers:
62_decide_2ds.py -> output/stage_a/ink/decide_2ds.txt (per-item exams rerun; they reproduce 58's T1 exactly).

### Accuracy (probe_norew_300, 1066 depth>=2 items per seed; episode bootstrap of the seed mean)

| arm | depth>=2 | depth>=3 | W-only depth>=2 | gain from the ink |
|---|---|---|---|---|
| ink-S-softmax | 0.921 | 0.879 | 0.763 | +0.158 |
| top3-head | 0.795 | 0.718 | 0.721 | +0.073 |
| hard-shared | 0.711 | 0.594 | 0.719 | -0.008 |
| hard-head | 0.694 | 0.601 | 0.688 | +0.006 |

- Primary 1, hard-head - softmax: -0.227 [-0.249, -0.205], all seeds negative. Claimed (suggestive, 3 seeds).
- Primary 2, hard-head - hard-shared: -0.018 [-0.036, +0.001]. Unresolved (CI includes 0, gap under 3 points).
  The lean is against the prediction at depth>=2; at depth>=3 the seeds disagree (+0.008).
- hard-shared - softmax -0.210 (claimed); top3-head lies between: +0.101 over hard-head and -0.126 under softmax
  (both claimed).
- The gain from the written ink rises with the number of entries a head may blend: one entry 0, three entries
  +7 points, all entries +16. Written accuracy hardly differs (0.55-0.60), so the hard arms write about as well
  and fail to use what they write.

### Aggregation test (stated in advance)

Pooling predicted a larger loss on items with >= 4 direct premises than on items with 3. The opposite holds:
softmax's lead over hard-head is 9.3 points SMALLER on >= 4 premises [-0.126, -0.060] (hard-shared -5.6;
top3-head -0.6, unresolved). The counting rules survive a hard read (CNT_S 0.96, SIDE 0.91, against softmax 1.00,
0.97). The losses sit in the relational rules: PAIR 0.47 vs 0.91, SQUARE 0.56 vs 0.92, UNDO 0.68 vs 0.95. These
need one entry's outcome stone matched to another entry's input. So "softmax wins by pooling many premises" is
refuted here. A better candidate: softmax composes relations approximately, by blending the entries related to
the question.

### Do the heads slice? (T13)

- Specialisation (T13a, MI head x class by mass): hard-head 0.81 / 0.36 / 0.05 bits at hops 0/1/2, softmax 0.33 /
  0.10 / 0.02, floors about 0. At hop 0, hard-head's head 0 reads "same potion" with mass 1.00 in all three seeds.
  Caveat: a one-hot read concentrates mass, which raises MI mechanically.
- Coverage of >= 2 direct premises over all hops (T13b): hard-head 0.58 against a class-matched null of 0.34;
  softmax 0.44 against 0.23. At the last hop almost no arm covers two premises.
- Rotation (T13c): when each head reads its slice of the entry its neighbour chose, hard-head drops 0.735 -> 0.553
  (all seeds). Ablating any single head costs at most 2.6 points. The slices are not interchangeable, but the
  heads back each other up.
- Exploratory: hard-head's answer depends more on a corrupted derived premise (T3 margin, free order: +0.056 vs
  softmax +0.023). But two steps back the chain does not carry: T12 "over control" is -0.023 [-0.036, -0.009].
  Corrupting the earlier premise changes the answer less than corrupting a matched non-premise.

### Predictions

1. hard-head > hard-shared: not supported (unresolved; leans the other way).
2. hard-head vs softmax, no direction: clearly lower (-22.7).
3. More specialisation under hard-head: holds by mass, with the mechanical caveat.
4. Coverage above the class-matched null: holds over all hops, not at the last hop.
5. hard-shared < softmax: holds.
6. top3-head in between: holds.
7. Rotation costs accuracy: holds (-18 points).

### Reading

Slicing is real: heads take roles, cover premises above chance, and their slices cannot be swapped. "No mixing"
in its hard form costs about 23 points, and nearly all of the cost comes from failing to use the written ink.
Blending three entries recovers about half. What the blend buys is not counting over many premises. It is the
relational rules, where an answer needs two entries tied together through a shared stone. Taking one whole entry
per head per hop does not give that tie within 3 hops. For his red-door idea: the brain's "take red and door,
not the rabbit" needs a binding step (red belongs to the door) that is neither a blend nor a pick. A hard pick
keeps the parts apart but cannot join them, and a softmax blend joins them by averaging. Neither is the
operation he described.

### Caveats

- Straight-through training gives the hard arms a weaker gradient, and hard-head was still rising at 10k (0.68 at
  9k, 0.70 at 10k in the training log). Part of the gap may be optimisation, not capacity. The design's soft->hard
  curriculum add-on would separate the two; it was planned only for a stall, and no run stalled.
- 3 hops cap how many single entries can be chained.
- 3 seeds: every claim is suggestive (all three seeds agree by chance with probability 1/8 per direction, 1/4 for
  either; the design's "1/4 per direction" was a slip). Only the two primary comparisons are pre-registered
  claims; predictions 5 and 6 pass the same rule but are exploratory.
- Blind review of 62_decide_2ds.py: no must-fix. All decision numbers checked (T1 rerun equals 58; the bootstrap
  is paired and shared across arms and seeds; item indexing reproduces 60's T13d). Applied: T12 arm - softmax
  added (hard-head over control -0.029 [-0.046, -0.011] against softmax; independent bootstraps, because the
  item sets differ by tag); secondary lines labelled exploratory; gs per head reported (hard arms 6.4-10.7,
  softmax 3.1-7.6); the 1/8 correction; one heading relabelled. Not applied: summaries of MI without null, premise
  mass, top weight and per-hop turned-wrong shares. They are in tests_slice.json and feed no decision.

## Entry 22 (2026-12-31 ~09:40): round 2E, the teacher (TEACHER_POOL_DESIGN.md draft 2)

Arms (3 seeds, 10k steps, softmax read, hard ink): ink-O-softmax (exam answers only), teach-RW (right/wrong of
each written token + check head), teach-S (= ink-S-softmax rerun: step CE), teach-R (step CE + read hinge toward
the step's premises + rule CE), teach-Rc (teach-R with matched non-premise targets), teach-H (step CE + a premise
hint on the read logits, faded 3 -> 0 by batch 7500). Then 2.5k-batch continuations with fresh Adam: `-left` (the
teacher leaves: answers only) for S, R, Rc, H, and `-cont` (teacher stays) for S and R. Training 02:13-09:07, tests
09:08-09:36, all exits 0. Output: output/stage_a/ink/decide_2e.txt, tests_teach/, tests/ (tests.json, snap 5000,
snap7500/).

Reproduction: teach-S - ink-S-softmax = -0.008 [-0.018, +0.002] in accuracy and -0.0003 in chain effect,
unresolved both: the rerun under the new code matches 2C.

### Primaries

| | result | verdict |
|---|---|---|
| Primary 1, chain effect teach-R - teach-S | +1.02 points [+0.72, +1.31], seeds +0.96 +1.58 +0.52 | claimed (suggestive) |
| premise-specific: teach-R - teach-Rc | +1.51 points [+1.23, +1.81], seeds +1.46 +1.61 +1.48 | claimed (suggestive) |
| Primary 2, depth>=2 accuracy teach-R - teach-S | -5.3 points [-7.0, -3.6], seeds -9.0 -0.9 -5.9 | claimed (suggestive) |
| manipulation check: T14a premise share teach-R > teach-S, all seeds, both reads | 0.50 vs 0.19 (commit), 0.34 vs 0.10 (exam) | passed |

Chain effect = drop in P(clean answer) when a grand-premise p is corrupted with the premise m free, minus the same
with m frozen (token and beta): the part of p's effect that travels through m. Seed means: ink-O 0.08, teach-RW
0.38, teach-S 0.61, teach-H 0.92, teach-R 1.59 points; teach-Rc 0.22. The binary version agrees (teach-R - teach-S
+1.84 points, passes the rule).

Accuracy, depth>=2 (seed mean): ink-O-softmax 0.806, teach-Rc 0.826, teach-R 0.860, teach-RW 0.879, teach-H 0.891,
teach-S 0.913. teach-R - teach-Rc +3.4 points but seed 0 is -0.2: unresolved.

### Predictions

| # | prediction | result |
|---|---|---|
| 1 | teach-R > teach-S on chain, and > teach-Rc | held (both claimed) |
| 2 | accuracy R vs S: no direction | R is 5.3 points lower (claimed) |
| 3 | teach-R's T3 margin above teach-S's | +0.033 vs +0.025, above in all 3 seeds, small (no bootstrap) |
| 4 | teach-H premise share above S at 7.5k; lower at 10k than 7.5k, still above S | partly: above S on the mean (0.232 vs 0.191 commit, 0.119 vs 0.099 exam) but seed 2 is below; no drop from 7.5k to 10k (0.232 -> 0.231, 0.119 -> 0.115). The hint left a small share that did not fade in 2.5k batches |
| 5 | ink-O-softmax < teach-RW < teach-S | held: 0.806 < 0.879 < 0.913, both pairs pass the rule (exploratory) |
| 6 | teach-RW's check head beats a post-hoc linear head on teach-S | held narrowly against the pre-registered baseline (AUROC 0.850 vs 0.830 at depth>=1, 0.749 vs 0.726 at depth>=2, no CI). But every arm's own answer confidence beats both (teach-RW 0.927, teach-S 0.952): the check head adds nothing a reader of the confidence does not already have |
| 7 | teach-R-left keeps share and chain above teach-S-left; R-left - R-cont smaller than R - S | held. Share 0.351 vs 0.179 (commit), 0.186 vs 0.090 (exam); chain +0.51 points over S-left (passes, exploratory); lost on leaving -0.83 points vs gain +1.02. About half the extra premise share (0.55 at commit, 0.38 at exam, against -cont) and about 45% of the extra chain survive 2.5k batches without the teacher |

### Other readings (exploratory)

- Leaving does not give back the accuracy: teach-R-left 0.895, teach-R-cont 0.890 (+0.006, unresolved); the gap
  to teach-S-left / -cont stays (-2.4 / -4.6 points). The accuracy cost is not just the teacher's pull during
  training; the model the teacher shaped stays slower to learn the exam.
- Wrong read targets cost more: teach-Rc - teach-S = -8.7 points (passes), teach-Rc-left - teach-S-left -8.0.
- Over-control (p's drop above a corrupted written entry outside g's tree, valid items, paired) is about 0 or
  negative in every arm, and teach-R does not move it (-0.05 points vs teach-S, unresolved). Corrupting a
  grand-premise does not hurt more than corrupting an unrelated written entry of the same round. What teach-R
  changes is the route of p's effect (more of it through m), not p's total weight. Part of the "unrelated" entries
  may be premises of another valid derivation (caveat S1), so this null is weak.
- T13 (seed means): MI between read and slot 0.81 bits teach-R vs 0.44 teach-S; premise coverage over all hops
  0.63 vs 0.44; the last hop reads premises 0.26 vs 0.02 (teach-S's last hop barely reads them). teach-R-left
  keeps most of it (0.62 bits, 0.61 coverage). teach-H coverage 0.61 with MI 0.50.
- T14b: teaching reasons lowers how well raw confidence separates right from wrong: AUROC at depth>=2 0.848 teach-R
  vs 0.911 teach-S.
- Gradient norms (unweighted, every 500 batches): answer ~1.0, step ~0.9, read ~0.27, rule ~4.7 and rising (the
  rule head's own parameters included). Weighted (x0.1) the rule term is about half the answer term all through
  training. teach-Rc shares it.

### Reading

Telling the model where its reasons are works in the narrow sense asked: its reads land on the premises (0.50 of
the mass, floor 0.14), and a corrupted grand-premise now travels through the premise about 2.6 times more than in
teach-S, more than with matched wrong targets. About half of that stays after the teacher leaves. But the same
model answers 5 points worse, and leaving does not repair it. The model's own way of reading (teach-S: 0.19 on the
premises, 0.44 coverage) is more accurate than reading the textbook's premises. This lines up with 2D-s, where
every arm that narrowed the read lost accuracy: in both rounds the accurate model spreads its read beyond one
derivation's premises. The teacher's derivation is one of several valid ones (S1), so a read held to it may push
the model off routes that also work.

### Caveats

- 10k steps, not converged; 3 seeds, so "claimed" means suggestive (1/8 per direction by chance).
- teach-R - teach-S changes two things at once: the read hinge and the rule CE. teach-Rc has both, so R - Rc
  isolates the read target, but the accuracy cost of R vs S cannot be split between read and rule. A teach-R arm
  without rule CE would split it (not run).
- The chain effects are small in absolute terms (1.6 points of probability for teach-R).
- teach-Rc's class match is partial (stated in the design).
- S1 (one derivation per fact) not fixed.

## His idea after the 2E results: extract at recall, then mix (2026-12-31, ~15:50)

Recorded by Claude from Allen's own words: the mix is there in the brain, but when we recall we may first extract
the useful information and then mix those pieces to form the correct concept. He asked what is known about brain
activity while people think through a mathematical or reasoning problem.

Claude's reply, in short (references from memory, not yet checked): storage in the hippocampus keeps similar
memories apart (pattern separation) and recall rebuilds them from a cue (pattern completion); prefrontal neurons
mix task variables on purpose (mixed selectivity, Rigotti et al. 2013), which helps flexible read-out; humans do
make his "red rabbit + blue door -> red door" error, under divided attention (illusory conjunctions, Treisman and
Schmidt 1982), so attention is what keeps the mix bound; relational reasoning recruits rostrolateral prefrontal
cortex when several relations must be integrated, and people hold about four related variables at once (Halford
et al. 2005); deductive and advanced mathematical reasoning run largely outside the language areas (Monti et al.
2009; Amalric and Dehaene 2016); hippocampal replay can assemble new structures from known parts at problem time
(Schwartenbeck et al. 2023). The link to 2D-s and 2E: the ink pool already stores facts in separate slots (the
pattern-separation side); what failed was narrowing the read, which looks like the integration side, where the
brain also mixes.

## Entry 22b (2026-12-31 ~16:30): which rules lose, alternative derivations, and error types (exploratory)

Asked for by him after entry 22 ("go ahead with the rule tests and update the log"). Not pre-registered. Scripts
65_rule_alts.py (blind-reviewed; the review's must-fixes applied, see below) and 66_error_type.py (both blind-reviewed;
handling at the end); outputs output/stage_a/ink/rule_alts.txt, error_type.txt, tests_teach/rule_alts_items.npz.

**Per rule.** "Rule" = the rule of the derivation derive.closure keeps, which is the FIRST rule in its code order
that fires (review: 49% of UNDO items and all depth >= 2 STAYS items are also derivable by another rule). On the big
probe (60's T13d) and on probe_norew_300 alike, teach-R and teach-Rc lose on UNDO, SQUARE and PAIR and nowhere else;
the same rules where 2D-s's hard reads lost most (entry 21).

**Hypothesis 1, "the losing rules have many valid derivations, so a one-derivation teacher or a narrow read misses
usable routes": refuted.** n_der = distinct one-step derivations from facts known before the fact's closure round,
with several witnesses of the same partnership or "not partners" counted once (the first version counted every
witness and so measured evidence, not derivations; the blind review caught it):

| rule | n | n_der | share with one derivation | teach-S | teach-R | teach-Rc | softmax (2C) | top3-head | hard-head |
|---|---|---|---|---|---|---|---|---|---|
| STAYS | 58 | 2.84 | 0.00 | 0.994 | 1.000 | 0.994 | 0.994 | 0.977 | 0.966 |
| PSTAY | 95 | 1.67 | 0.55 | 0.933 | 0.933 | 0.940 | 0.933 | 0.909 | 0.912 |
| SIDE | 333 | 1.11 | 0.89 | 0.947 | 0.946 | 0.947 | 0.955 | 0.899 | 0.915 |
| CNT_S | 57 | 1.65 | 0.49 | 0.971 | 0.971 | 0.977 | 0.994 | 0.947 | 0.947 |
| UNDO | 181 | 1.68 | 0.51 | 0.893 | 0.797 | 0.757 | 0.886 | 0.738 | 0.517 |
| SQUARE | 246 | 1.21 | 0.83 | 0.870 | 0.728 | 0.642 | 0.881 | 0.630 | 0.431 |
| PAIR | 96 | 1.00 | 1.00 | 0.840 | 0.799 | 0.701 | 0.872 | 0.646 | 0.399 |

Holding the count at one derivation (episode bootstrap of the seed mean):

| gap | UNDO / SQUARE / PAIR, n_der = 1 (394 items) | other rules, n_der = 1 (376 items) |
|---|---|---|
| teach-R - teach-S | -10.2 [-13.8, -6.4] | -0.2 [-1.6, +1.3] |
| teach-Rc - teach-S | -17.3 [-21.5, -13.3] | +0.3 [-1.2, +1.9] |
| teach-R-left - teach-S-left | -5.2 [-8.2, -2.4] | +0.1 [-1.3, +1.6] |
| top3-head - softmax | -22.7 [-27.2, -18.3] | -4.5 [-6.4, -2.6] |
| hard-head - softmax | -42.4 [-46.5, -38.0] | -2.9 [-4.8, -1.1] |

Within a rule, one vs two or more derivations makes no consistent difference (e.g. SQUARE teach-R -14.5 vs -13.0;
UNDO hard-head -36.6 vs -37.1; the two-or-more bins are 37-88 items). For SQUARE and PAIR the teacher's target IS
the only derivation, yet teach-R loses 10-15 points there. So caveat S1 (one derivation per fact) does not explain
the 2E cost, and the softer teacher two literature reviews suggested (accept any valid premise set) would change
little.

Section 2 is conditional on these 3 models per arm: the bootstrap covers episodes, not training seeds (teach-R's
per-seed gaps on the relational items are -18.3, -4.3, -8.1). The 2E teacher arms lose only on UNDO / SQUARE / PAIR;
the 2D-s arms lose mostly there but also 3-5 points on the other rules (CIs exclude 0; SIDE alone loses 3-5).
Unchecked confounds in section 2: baseline difficulty (about 0.87 vs 0.95), premise count (PAIR 7, SQUARE 3), depth
mix, different episodes (85 vs 117), and "other rules" being 79% SIDE.

**What the losing rules share.** UNDO, SQUARE and PAIR are, by definition of the rules, exactly the rules whose
answer is a MOVE (the stone goes to another stone); every other rule's answer is STAYS (the result is the query
stone): 523 move items, 543 stays items. "Relational rule" and "move answer" are the same split here, so 65 cannot
tell a failure to tie entries together from a failure to read a stone's identity out of an entry. (SIDE also ties
several entries through a shared stone and the teacher arms lose nothing on it, which leans toward the second
reading, but SIDE's answer is a stays answer, so this is the same confound again.)

**Error types (66).** Accuracy at depth >= 2, move vs stays answers (seed means): softmax 0.881 / 0.959, teach-S
0.873 / 0.952, teach-R 0.765 / 0.952, teach-Rc 0.693 / 0.954, top3-head 0.670 / 0.914, hard-head 0.455 / 0.923. Every
narrowed arm keeps the stays answers (teacher arms exactly, 2D-s arms within 4 points) and loses the move answers.

Wrong answers on move items, per rule (the pooled table first written here was misleading: on UNDO and SQUARE the
query stone is itself a premise's result, so "answered stays" and "copied a premise's result" cannot be separated
there; only PAIR separates them). Shares of wrong answers, seed means, chance = a uniform pick among the 7 wrong
stones:

| rule | wrong answer is | chance | softmax | teach-S | teach-R | teach-Rc | top3-head | hard-head |
|---|---|---|---|---|---|---|---|---|
| PAIR | the query stone ("stays") | 0.14 | 0.66 | 0.69 | 0.64 | 0.56 | 0.54 | 0.60 |
| PAIR | another premise's result | 0.43 | 0.31 | 0.29 | 0.34 | 0.43 | 0.39 | 0.38 |
| PAIR | neighbour / other stone | 0.43 | 0.03 | 0.02 | 0.02 | 0.01 | 0.07 | 0.02 |
| SQUARE | the query stone (also a premise's result) | 0.14 | 0.25 | 0.26 | 0.14 | 0.15 | 0.20 | 0.32 |
| SQUARE | another premise's result | 0.14 | 0.06 | 0.07 | 0.06 | 0.07 | 0.10 | 0.08 |
| SQUARE | another stone, not a neighbour | 0.43 | 0.59 | 0.62 | 0.72 | 0.72 | 0.60 | 0.50 |
| UNDO | the query stone (also a premise's result) | 0.14 | 0.34 | 0.38 | 0.34 | 0.28 | 0.34 | 0.42 |
| UNDO | another premise's result | 0.29 | 0.24 | 0.27 | 0.15 | 0.30 | 0.27 | 0.19 |

Wrong answers per seed range from 9-29 (softmax, per rule) to 82-145 (hard-head); the small cells are noisy.

- No swap signature: a premise's result other than the query stone is chosen at or below chance in every rule and
  every arm. The "red rabbit + blue door -> red door" error (taking a stone that was read, from the wrong entry) is
  not what these models do, at this coarse level.
- On PAIR the errors stay inside the right candidate set (the query stone or the premises' stones, never another
  stone) and fall back to "stays" four to five times above chance. Uniform chance is a weak null for this, since
  half the depth >= 2 answers are stays; a model that knows that base rate would pick the query stone often.
- On SQUARE the teacher arms move the errors away from the query stone toward stones that are neither premise results
  nor neighbours (0.72 vs 0.62 for teach-S): their wrong answer is often not any stone that was read.
- On stays items, wrong answers are a neighbour 0.80-0.91 of the time (chance 3/7 = 0.43): errors there are
  "moves" to a plausible next stone.

**Reading.** Every narrowed or teacher-pushed read keeps the stays answers and loses the move answers. The errors do
not look like mis-bound entries; they look like failing to get the target stone out at all: falling back to "stays"
(clean on PAIR) or, for the teacher arms on SQUARE, landing on a stone that no read entry supplied. This is a
narrower claim than "binding fails". Why the full softmax blend gets the target stone out better than a hard pick of
the right entry is still open; "retrieve, then integrate over several cycles" (research/SYNTHESIS.md) is one
candidate.

**Blind reviews and handling.** 65, first review: must-fix "n_alt counts evidence (each witness of a partnership or
of 'not partners'), not derivations" and "n_alt is confounded with rule": applied (n_der with collapsed witnesses;
analysis within rule and at n_der = 1 only); should-fixes applied (first-in-code-order label stated, converse
soundness assert, episode bootstrap, alignment assert, counting scope stated as one-step derivations). Second review
(65 revised, 66): must-fix "'only' is false for the 2D-s arms", "rule and answer type are the same split by
definition", "query stone overlaps premise result on UNDO and SQUARE": all applied above (per-rule error table, wording);
should-fixes applied: per-rule comparison, stays-item chance, CI conditional on the 3 models, confounds listed. Not
applied: 66 uses all depth >= 2 items rather than n_der = 1, so it is not matched to section 2 of 65 (stated here).

## His idea after entry 22b: compute the answer, don't retrieve it (2026-12-31, evening)

Recorded by Claude from Allen's own words, in reply to Claude's SQUARE example (A+p1->B, B+p2->C, A+p2->D; asked
D+p1 -> C), where Claude had said C "is written in the second entry and must be read out": in human reasoning, once
we see p1 change A to B and the fundamental rule is learned, we know D+p1 directly; we do not need to see C. With the
"digit machine" (stones as attribute digits rather than cube corners), if p1 changes size from small to large, the
result is simply D - small + large.

Claude's reply, in short: agreed, and the example overstated retrieval. Two qualifications specific to symbolic
Alchemy with symbols redrawn every episode: (1) D's attributes are not given; D's position on the cube has to be
inferred from this episode's entries; (2) the answer must be C's symbol, so the computed position "D with p1's
dimension flipped" still has to be turned back into a symbol, which needs some entry that ties C to a position (here
only B+p2->C). So the digit route is compute-then-look-up, and the failure seen in 22b may sit in that last
position -> symbol step. Evidence that the current models do NOT compute this way: a wrong-dimension flip would give
another neighbour of D, and those are chosen below chance on SQUARE (0.05-0.11 vs 0.29). Related: TEM-style
separation of a position code from the symbol (research/D_compositional_replay.md point 3; V1_TEM_DESIGN.md).

Follow-up, recorded by Claude from Allen's own words: moving from attributes to symbols is what took away the digit
machine and left the cube as the only route. Solving it on the cube, he would place the three entries one by one in
his draft, see that D->C is parallel to A->B, and answer D+p1 = C. He asked whether the model does that. Claude's
answer from existing evidence: probably not (teach-R pointing the reads at exactly those three entries made SQUARE
worse, 0.73 vs 0.87; one entry carries little of the answer in 2A/T12; errors are not wrong-face neighbours or the
wrong corner); proposed test: mask the three premise entries of SQUARE items vs three matched other entries.

## Entry 22c (2026-12-31 evening): does the model answer SQUARE from the three entries, as drawn on a cube? (exploratory)

His question (see the note after 22b): drawing the three entries A+p1->B, B+p2->C, A+p2->D on a cube, D->C is
parallel to A->B, so D+p1 = C. Does the model do that? Script 67_premise_mask.py; output
output/stage_a/ink/premise_mask.txt. Items: scored exam facts at depth >= 2 with one derivation, every premise in the
pool (510; SQUARE 146, UNDO 73, PAIR 42, the rest stays-answer rules). Write rounds frozen to the arm's clean run;
the clean condition reproduces 58's T1 item by item. Only move-answer rules can show computing (a stays answer is won
by a default guess), so claims below are about SQUARE, UNDO, PAIR.

Claude first answered "probably not" from older evidence; that evidence (one corrupted premise changes little) only
touched the pool, not the trials. The first version of this check also had a naming bug (its "only premises, fixed"
condition kept the trials) and two errors in the ideal; a blind review caught all three before anything was
committed. Numbers below are from the revised script (fixed tokens and confidences, real trial deletion, an oracle
ideal); the revision follows the review's fixes and was not reviewed again.

**softmax (2C ink-S-softmax), accuracy on g, seed means (per seed):**

| condition | SQUARE | UNDO | PAIR |
|---|---|---|---|
| clean | 0.874 | 0.868 | 0.913 |
| premises' pool entries removed (trials kept) | 0.845 | 0.744 | 0.770 |
| 3 matched other entries removed (trials kept) | 0.870 | 0.854 | 0.833 |
| premises removed, pool AND trials | 0.530 | 0.452 | 0.095 |
| 3 matched others removed, pool AND trials | 0.845 | 0.822 | 0.730 |
| oracle: answer still certain after premises removed | 0.90 | 0.79 | 0.57 |
| only the premises left (trials and pool), derived premises fixed to the clean run | 0.642 (0.30 0.83 0.80) | 0.717 | 0.310 |
| same, items whose fixed premises are all right (86-92%) | 0.726 | 0.816 | 0.311 |

1. The model needs exactly g's premises, and it reads the shown ones from the event memory (the trials), not from
   their pool entries: removing the pool entries costs 2.5 points more than the control on SQUARE; removing the
   trials too costs 31.5 [25.0, 38.0] more. It does not use the longer routes that remain: the oracle could still
   answer 90% of SQUARE items without those trials; the model answers 53%.
2. For SQUARE and UNDO, the premises alone go most of the way: with everything else deleted and the derived premises
   right, softmax answers SQUARE 0.73 and UNDO 0.82 (clean 0.87). This is the drawing he described, at least in its
   information use: three entries, nothing else needed. Seed 0 is an outlier on SQUARE (0.30 against 0.83 and 0.80).
3. PAIR is not answered from its textbook premises (0.31 with all seven right). The model needs something else there,
   or a stripped PAIR episode is too far from training.

**The narrowed arms.** Only premises left, fixed, items whose fixed premises are all right:

| arm | SQUARE clean | SQUARE premises only (right) | share of items with right premises | UNDO clean | UNDO premises only (right) |
|---|---|---|---|---|---|
| softmax | 0.874 | 0.726 | 0.86 | 0.868 | 0.816 |
| teach-S | 0.865 | 0.705 | 0.88 | 0.877 | 0.785 |
| teach-R | 0.721 | 0.601 | 0.83 | 0.785 | 0.600 |
| top3-head | 0.626 | 0.689 | 0.76 | 0.685 | 0.602 |
| hard-head | 0.477 | 0.876 | 0.61 | 0.479 | 0.390 |

hard-head answers SQUARE 0.88 when it is given only the three right entries, against 0.48 in the full episode; but
its own derived premises are right on only 61% of SQUARE items. Its SQUARE deficit therefore has two parts: its
earlier steps are often wrong, and among many entries it does not pick the right ones. Given the right three alone,
it computes SQUARE at least as well as softmax. This does not hold for UNDO (0.39) or PAIR. The split by "premises
right" selects easier items, so these conditional numbers are upper-leaning. teach-R is worse than teach-S even when
handed exactly the right premises (SQUARE 0.60 vs 0.71): the teacher did not improve what the model does with its
premises.

Caveats: exploratory; stripped episodes are unusual (training sees 1-3-trial episodes often, but never a short
episode whose pool holds confident depth-2 entries that the trials do not support); 3 seeds with a seed-0 outlier;
intervals cover episodes, not seeds.

**Blind review and handling.** Must-fix: "fixed" condition did not delete trials (TRIALS keyed on the name) -> renamed
"only premises (M full), fixed", a real "+trials, fixed" added; the closure ideal missed ELIM -> oracle ideal added.
Should-fix applied: beta fixed with the token (ov_beta), share of right fixed premises and the split by it, claims
limited to move-answer rules, per-seed values. Not applied: reward-event handling in the trial filter (the probe has
none).

## Entry 22d (2026-12-31 night): why SQUARE fails: order, extra conditions, earlier errors (exploratory)

His point (recorded by Claude from Allen's own words): with only the three conditions the order of drawing does not
matter, and with more conditions a solver that draws every condition still solves it; in Alchemy order does not
matter much. So explore the failures that way. Script 68_square_failures.py (blind-reviewed: no code bug; the
review's two controls added, not reviewed again); output output/stage_a/ink/square_failures.txt. Items of 67.
Accuracy on g, softmax (2C ink-S-softmax) first; per-seed values in the output.

**Order: no effect, but uninformative.** Three random orders of the trials: SQUARE 0.863-0.877 vs clean 0.874; UNDO,
PAIR and the narrowed arms likewise. Training episodes are already randomly ordered (data.make_episode), so the model
was trained to ignore order; this does not show it draws.

**More conditions.** g's premises kept (shown ones as trials, derived ones fixed to the clean token and beta) plus k
other shown facts (nested); items whose derived premises are right:

| k other true facts | 0 | 2 | 4 | 8 | all |
|---|---|---|---|---|---|
| softmax, other derived entries left out (holes) | 0.73 (seeds 1-2: 0.94 0.90) | 0.71 | 0.65 | 0.65 | 0.81 |
| softmax, other derived entries written by the model (natural pool) | 0.29 | 0.37 | 0.47 | 0.67 | 0.90 |
| hard-head, holes | 0.88 | 0.72 | 0.63 | 0.53 | 0.59 |
| hard-head, natural pool | 0.34 | 0.32 | 0.40 | 0.40 | 0.55 |

- With holes, a few extra true facts lower SQUARE (seeds 1-2 of softmax 0.94/0.90 -> 0.73/0.75 at k = 4), and
  hard-head falls steadily. A solver that draws every condition would be flat.
- The review's control (the pool filled as in training: every derived entry the kept facts allow is written) is far
  worse at small k: 0.29 with only the premises' trials. With two trials, the model writes some 45 other entries,
  mostly unsupported guesses, and these swamp the read. Accuracy recovers as k grows, reaching clean at "all".
- So the model is strongly affected by what else sits in the pool: holes help, its own guesses hurt badly, extra
  true facts with holes hurt somewhat. Its answer is not a function of the three premises alone, as a drawing would
  be. Which of these matters in clean episodes is not separated here.
- PAIR is the exception: accuracy rises with k under both pools (0.21 -> 0.93 natural); it needs the episode.

**Earlier errors, causal.** Clean run with the derived premises fixed to their true token (beta 1), on items where
one was written wrong: softmax SQUARE 0.70 -> 0.78 (14% of items, about 1 point of the overall SQUARE score);
hard-head 0.36 -> 0.49 (39% of items, about 5 points); UNDO softmax 0.75 -> 0.85, hard-head 0.32 -> 0.51. Wrong
earlier steps explain a minority of the failures; even with every premise right, hard-head's clean SQUARE is 0.55.

**Reading.** SQUARE fails less from order or from earlier errors than from interference by the rest of the pool:
other entries, and especially the model's own unsupported writes, compete with the premises in the read. This fits
2D-s (narrow reads) and 2E (premise teacher) only loosely; it fits the literature's "select, then integrate" picture
(research/SYNTHESIS.md): the selection step is what is weak here.

Caveats: exploratory; partial episodes and pools with holes are unlike training; the natural-pool control mixes
"complete" with "full of guesses"; the right-premise subset is chosen from each arm's own output; seed 0 of softmax
is an outlier at small k.

Also tonight: an LLM-solver comparison on square puzzles was started; its first version asked solvers to write out
their reasoning and was stopped by a safeguard (category: request for Claude's reasoning); per his instruction it was
restarted asking only for answers, a method a student could follow, and a definition of the problem type.

LLM-solver comparison (research/E_llm_solvers_square.md, raw files in research/llm_square/): 8 solver agents (4 told
the cube rules, 4 told only "stone + potion -> stone"), 10 square puzzles each (minimal, shuffled, +4 and +10 extra
true facts, one premise to rebuild from an opposite-potion pair); every puzzle checked by brute force to have one
answer. All 80 answers right (ceiling), so no error pattern; confidence about 95 (rules known) vs 74 (unknown); the
rules-unknown solvers assumed commuting moves rather than say "cannot be determined". All eight stated the same
method: from the question stone, find the fact that produced it from a base stone, take the base stone's other move,
read off the fourth corner; each lookup keyed on the stone found in the step before, so an extra fact that shares no
stone with the chain is never picked. None assigned coordinates or drew a cube. All named it commutative-square /
parallelogram completion (A:B :: D:C). Contrast with the network: extra facts did not affect the solvers (32/32),
while the network's read has no key tied to the previous step's stone. Same model family as Claude; easy when all
facts are in view.

## Entry 22e (2026-12-31 night): does hop 2 use what hop 1 found? (exploratory)

His remark, recorded by Claude from Allen's own words: drawing is just the human way of doing commutative-square
completion; he cannot hold the whole square in his head, and drawing helps. (So the drawing is an external memory for
the same parallelogram completion the LLM solvers described, not a different method.)

Script 69_hop_chain.py with two exam-read test hooks in model_ink.read_ink (qstart: a hop forms its query from the
read's input, ignoring earlier hops; qswap: a hop forms its query with hop 1's contribution replaced by hop 1's
contribution for the same fact in another episode; both identity when off, max diff 0.0 on the 2C/2D-s arms). Blind
review of the first version: must-fix (uniform share wrong for top3/hard-head; "produces D" not specific; softmax's
move-vs-stays contrast was a confidence effect) and should-fix (qstart off-distribution -> qswap control; all seeds
for the attention part) applied; the revision was not reviewed again. Output output/stage_a/ink/hop_chain.txt.

**Causal.** Replacing hop 1's result in hop 2's query by another episode's (swap2) changes 27% of softmax's SQUARE
answers (0.874 -> 0.678) and 13% of its stays answers; both hops 2 and 3 (swap23) 58%. Among items the clean model got
right, at matched clean confidence:
- top3-head and hard-head: move answers flip far more than stays answers in every seed (conf 0.5-0.9: top3 0.36-0.41
  vs 0.10-0.17; hard-head 0.36-0.49 vs 0.02-0.05). In the narrowed arms, hop 2's use of hop 1's result matters for
  move answers and hardly at all for stays answers.
- softmax: no consistent move-specific effect at matched confidence (seed 1 yes, seeds 0 and 2 no). Its later hops
  depend on hop 1, but not specially for the move answers.

**What each hop reads (SQUARE, pool only, mean mass per entry as a multiple of uniform 0.025, seed means):**

| entry class | softmax hop 1 / 2 / 3 | top3-head | hard-head |
|---|---|---|---|
| A+p2->D (produces D) | 3.4 / 1.5 / 0.7 | 3.0 / 0.7 / 0.3 | 5.1 / 1.4 / 3.1 |
| A+p1->B (parallel edge) | 1.6 / 0.9 / 0.6 | 1.4 / 0.2 / 0.1 | 7.1 / 0.3 / 0.3 |
| B+p2->C (holds C) | 0.6 / 1.4 / 0.7 | 0.1 / 0.7 / 0.5 | 0.1 / 1.5 / 1.4 |
| D's other moves | 2.2 / 1.3 / 1.0 | 2.8 / 0.6 / 0.7 | 2.4 / 0.8 / 1.1 |
| other entries with outcome D | 2.4 / 1.4 / 0.9 | 2.0 / 1.3 / 1.1 | 1.1 / 0.2 / 0.6 |
| other entries with potion p1 | 0.9 / 1.1 / 0.9 | 1.8 / 1.7 / 0.8 | 2.1 / 2.7 / 1.0 |

- Hop 1, every arm: entries tied to D (moves into D, D's own moves), A+p2->D most; hard-head also picks A+p1->B, the
  base stone's other move, at hop 1. This is the neighbourhood of the solvers' first lookup ("what produced D"), not
  that single entry. (The review's seed-0 pooled estimate put "other entries with outcome D" near uniform; this
  table averages per-item ratios over all seeds, which may explain the difference.)
- Hop 2: weak preference for B+p2->C (1.4-1.5x) and, in the narrowed arms, for entries with potion p1 (1.7-2.7x),
  as if applying p1. Softmax's later hops are close to uniform in the pool; shown premises are also read from the
  event memory M, which has no attention weights, so its later steps may be there.

**Reading.** The network's first hop goes where the solvers' first lookup goes (around D, preferring what produced
D). After that it does not keep a lookup keyed on the stone just found: softmax spreads, the narrowed arms lean on
"potion p1" entries. In the narrowed arms, hop 2's dependence on hop 1 is specific to move answers, a weak form of
chaining; in softmax it is not specific. Together with 22d (interference from the rest of the pool), this is the
case for trying a read keyed on the stone found in the previous hop (V3 in research/SYNTHESIS.md).

Caveats: exploratory; the pool weights show only part of the read (M has none); swap replaces hop 1's result with
another episode's, which is in distribution only roughly; seed differences are large in the attention table.

## His idea: the minimum for a small model to "speak" (2026-12-31, night)

Recorded by Claude from Allen's own words: DeepSeek-R1-Distill-Qwen-1.5B is a good subject because it is weaker than
current models but has some basic intelligence. The interesting question on a small model is the minimum requirement
to make it speak: at least show some level of intelligence, such as explaining the Alchemy, and have some scaling
potential. He asked whether what we are doing is something like simulating biology.

Claude's reply, in short: two different minimums are in view. Our ~1M-parameter network solves (0.9 at depth >= 2)
but cannot explain; the 1.5B model can talk but fails at binding (it split "QC" into two stones) and loops. The gap
between "binds" and "explains" is the interesting part (his 12-24 idea of concept cells plus a translator;
MULTIVIEW_LANGUAGE_DESIGN.md). On biology: we borrow it as a source of testable hypotheses (pattern separation,
select-then-integrate, a shared index for binding, drawing as external memory) and compare at the level of function
and algorithm, not by simulating neurons. Scaling potential can be tested at the algorithm level: whether a mechanism
that works on the 3-cube holds on larger cubes (HYPERCUBE_FAMILY_DESIGN.md).

His follow-up the same night, recorded by Claude from Allen's own words: do we have earlier records exploring brain-area
pathways; he has seen recent spiking-neural-network research; and we may need a connection among models with a central
hub to reach the goal. Claude pointed to the existing records (PLAN.md stage (c) hub-and-spokes, the 12-24 discussion
notes, E:\ideas\AGENT_EXPERIMENT_HANDOFF.md, the reading list's brain-constrained spiking model of Constant,
Pulvermuller and Tomasello 2023) and suggested linking the hub to tonight's findings: a small limited-capacity
workspace, keyed by the stone it currently holds, as the "select" step the softmax read lacks, broadcast as the next
query, and the place a translator would read from to "speak".

His question, recorded by Claude from Allen's own words: could the hub be what makes the model speak; can a modern LLM
act as the translator, reading the inner states directly and writing a translation, instead of using probes; and what
a probe is and how it works. Claude's answer, in short: a probe is a small (usually linear) classifier trained on
held-out episodes to predict a known property (a stone's corner, the rule) from internal states; decodable is not the
same as used. An LLM cannot read raw activation vectors meaningfully by itself; options are LLM-written explanations
of tool outputs, LLM auto-interpretation of features (Bills et al. 2023, from memory), or a trained adapter that maps
the network's states into an LLM's input space, trained on (state, oracle description) pairs, with a faithfulness test:
the translation must predict the network's own answers, including its mistakes, not the truth.

## Entry 22f (2026-12-31 night): DeepSeek-R1-Distill-Qwen-1.5B on square puzzles (exploratory, his idea)

Details in research/F_qwen_square.md. 10/120 right with a loop-stop + 4096-token budget-forcing harness; it finishes
its thinking on only 4/120 (3 right); forced answers mostly name the query stone D (60/120), the same "stays"
fallback as the network. Solved traces assign coordinates (the drawing); "parallel" never appears; 95/120 recast
"set a bit" as XOR/toggle; 93/120 worry that one potion appears in two facts, i.e. the parallel-edge idea that makes a
square is missing. 2-letter stone codes were split into letters (symbol binding not free at 1.5B). First harness run
crashed (out of memory in the batched forced answer); fixed by forcing one row at a time.

## Entry 22g (2026-12-31 night): leak check on the Claude solver agents (his idea)

His concern, recorded by Claude from Allen's own words: there might be a leaking problem with Claude; present our data
and ask agents whether they recall anything similar. Details in research/G_leak_check.md. Eight fresh agents, no
tools (0 tool calls each), recognition questions only. With the E wording ("stone + potion", opposite potions) 3/3
named DeepMind Alchemy (confidence 55-60); with neutral wording ("item + operator") 0/3 did, naming TEM, bAbI 19,
in-context graph and automata work instead. 6/6 recall neither the puzzles nor their answers (expected: fresh random
codes). Two agents asked about Alchemy directly recall its cube design in detail but no text transcripts and no LLM
text version. Reading: no instance leakage; a concept-level prior that the words "stone"/"potion" switch on, which
could explain why E's rules-unknown group never abstained; square completion itself is recognised without the cue.
Self-report is weak evidence; the tests that would measure an effect on accuracy (neutral-wording rerun,
counterfactual non-closing world) are not run.

His view on MoE, recorded by Claude from Allen's own words (2026-12-31 night): probably not for this project. Despite
the name, experts are not each responsible for dedicated knowledge; they still combine heavily and likely duplicate.
(Claude agreed: routing in small MoEs tends to follow token form and syntax more than concepts.)

His next idea, recorded by Claude from Allen's own words: can we use the definition of a square to augment the model?
What if we give the model a tool, a visible space it can draw on and read back, so it can answer from its "thinking
trace on the draft"? Claude's framing: if potions are drawn as displacement vectors, a square closes for free
(vector addition commutes), which brings back the "digit machine" route (D - small + large) that was lost when the
study moved from attributes to symbols: the model builds its own attributes (coordinates) on the draft. The hard part
left to learning is the drawing itself: placing stones consistently from a few facts, and knowing when a potion
leaves a stone where it is (the wall). Options proposed: (1) a draft tool for the 4B LLM (write coordinates, read the
table back), no training; (2) a "draft canvas" for the network: each stone gets a low-dimensional position written
from shown facts, each potion a learned displacement, answer = stone nearest pos(D) + v(p1), with a learned
"does it move" gate; the canvas can be plotted per episode. Not built; awaiting his choice.

Design written for his draft idea (his reply: B, the small model stays the focus; the LLMs are for comparison and
visible reasoning): CANVAS_DRAFT_DESIGN.md draft 2 (draft 1 + blind review; review checks in research/canvas_lincheck/).
Correction found by the review: PAIR does not follow from the linear move constraints (0 of 440 items; UNDO and
SQUARE 100%), so PAIR is a negative control, not a claim. Not built; three questions wait for him.

Side run started the same night: Qwen3-4B-Thinking-2507 on the first 10 puzzles per condition of the 22f set (60),
16k thinking budget, batch 2 (run_qwen.py now takes the model from LLM_MODEL; forced answers read the context in
1024-token chunks, identical to generate on 6 smoke contexts, check_force.py; blind code review: nothing serious,
notes on parsing to handle in the analysis).

His correction to CANVAS_DRAFT_DESIGN.md draft 2, recorded by Claude from Allen's own words (2026-12-31 ~22:40): no
limitations on the canvas; it is just something to draw a draft on. The design purpose is to expose the model to a
geometric representation. What to draw, where, and how to read it is the model's task to figure out, including the
meaning of the final shape and how to interpret it. (So: no built-in vector addition, no consistency loss, no given
solve. Draft 3 follows.)

CANVAS_DRAFT_DESIGN.md draft 4 (draft 3 + blind review: shown facts read then draw in event order; a scrambled canvas
replaces the bag as the geometry control; per-episode affine fit for "is it a cube"; W-exam vs canvas-exam as the main
pair). His question, recorded by Claude from Allen's own words: can a look return everything on the canvas, or does
the model decide where to look? Answer: "look at" is where the model chooses; "find" scans everything but returns only
the best match. Added a third read, "glance": a coarse whole-canvas map shared by all readers, the only view of the
shape as a whole (peripheral vision vs fixation).

His decisions on CANVAS_DRAFT_DESIGN.md draft 4, recorded by Claude from Allen's own words (2026-12-31 ~22:50):
1. "find" returning coordinates and "look at" taking them: good.
2. Keep all five arms, but the runs must end around 07:30 on 2027-01-01 (he needs the GPU then for a while); set
   reasonable checkpoints.
3. Sizes fine, as long as what is drawn can be seen.
4. Two seeds instead of three.
5. Square problems first is a reasonable choice. Claude's note: the training episodes are full cube episodes (all
   question types) and the evaluation leads with SQUARE (and UNDO) items. A square world (2-cube, 4 stones x 4
   potions = 16 facts) would mean changing the fixed 48 facts in pool_common, ink_common, model_pool and tests 65-69,
   so it is not for tonight; it stays an option if the cube drawings are hard to read.

## Entry 23 (2026-12-31 ~23:00): round 3A built and queued (CANVAS_DRAFT_DESIGN.md draft 4, his decisions ~22:50)

Code: model_canvas.py (CanvasPool: draw / glance / find / look at), two no-op hooks in model_ink.think (_after_shown,
_after_commit) and the five arms (c-base, canvas, W-exam, canvas-exam, scrambled-exam); 57_ink_train.py gains full
checkpoints every 500 batches and --resume; ink_common passes canvas records through; run_canvas_queue.py (two
slots: one canvas arm at a time, about 8 GB, beside one small arm; seed 0 of every arm first; stops its own jobs at
07:15 on 2027-01-01, his deadline 07:30; run again to continue). Plots: research/canvas_dump.py (CPU) and
research/canvas_plot.py (system Python, which has matplotlib).
Checks (research/canvas_smoke.py, CPU): c-base identical to ink-S-softmax with the same weights (max diff 0); every arm
runs forward and backward; exam facts never draw; every shown fact draws at round 0; W-exam's exam read equals the
W-only read; eval deterministic. Resume tested (20 + 10 batches). Timing (research/canvas_timing.py, bs 128):
c-base 0.14 s/batch (about 24 min per 10k), canvas arms 0.47-0.49 s/batch (about 80 min), peak 8.0 GB.
Stated limit: scratch entries committed in the same round draw together (no serial drawing within a round).
The Qwen3-4B run was stopped at 22:52 to free the card (2 rows written, both natural finishes and right; the second
batch had run 28 min at 16k context); to be resumed another time.
Blind code review runs in parallel with the queue; if it finds a must-fix, the affected runs are redone.

His decision, recorded by Claude from Allen's own words (2026-12-31 ~23:05): the 3D cube world is good, no need to
change it; square problems can be solved in the cube world as well. His question: how is the canvas made accessible
to the model, and does training include how to use it? Claude's answer: not a tool call; it is part of the forward
pass (every written fact draws one mark, every read glances and does find/look twice, the output starts at zero),
and using it is learned only through the answer loss, with gradients flowing back through the reads into where and
what was drawn. Limits named for a later round: one mark per written fact, no lines, no erasing, no drawing steps of
its own.

Qwen3-4B-Thinking-2507, the 2 rows written before the stop (both "min", both natural finishes at 6.1-7.0k tokens, both
right): long rule-reading first (55 and 41 "Wait"), correctly reads "set", not toggle (DeepSeek read XOR in 95/120);
then an algebraic drawing (pebble = (x0, x1, x2), garden = (1, x1, x2), marble = (x0, 0, x2), forest = (1, 0, x2),
checked with concrete values); then commutation as the check ("since p4 and p6 affect different bits, the order of
application doesn't matter"). "parallel" and "square" never appear. Two easy items only; not a result.
Blind code review of round 3A: no must-fix, no leak, resume exact. Fixes applied and the queue restarted at ~23:05 (the
first start had run about 5 minutes; W-exam s0 resumed from batch 1000, canvas-exam s0 restarted): evaluation drawing
order per episode, border padding for "look at", self-stopping jobs (--stop-at) and a finally block in the queue.
Reading notes from the review added to CANVAS_DRAFT_DESIGN.md ("As built"): primary 2 is the canvas test; primary 1
may only show that any memory helps.

His idea, recorded by Claude from Allen's own words (2026-12-31 ~23:15): Qwen seems to restore the information we hid
when converting the original Alchemy to symbols (it writes stones as bit vectors, i.e. the hidden coordinates); run
one question and ask it not to use an algebraic solution. Claude's qualification: the rules-known prompt hands Qwen the
frame (cube, 3-bit coordinates, set-bit potions), so it fills in variables rather than restoring from nothing; the
test of restoration is the rules-unknown prompt. His reply: sure. Both run on the CPU (the GPU is training), one
after the other, same puzzle (min, pebble/garden/forest/marble): research/qwen_square/run_one.py noalg, then unknown
(about 3.5 tokens/s, so 30-60 min each). His question on cost: yes, inference alone is this slow on a CPU; each token
reads all 8 GB of weights (memory bandwidth bound), and a reasoning model writes thousands of tokens per question.
Qwen, no-algebra variant (research/qwen_square/runs/q3t4_one_noalg_h12000.json/.txt): right (forest), natural finish,
5432 tokens, 39 min on CPU. Route: solved it with coordinates first; then recalled the instruction ("I can't do the
coordinate model"); tried paths and a graph view (stones as nodes, potions as edges), got stuck ("without knowing which
bits they affect, it's hard"), even doubted commutation ("commute in some way, but probably not"); went back to bit
values (p6 sets X to 1, p4 sets Y to 1, pebble (0,0) ... forest (1,1)); then claimed "this reasoning doesn't use
coordinates or algebra". So coordinates are its only working method here, the parallel-edge idea never appears
("parallel" 0, "square" 0), and its own account of its method is not faithful. One item, one sample.
Qwen, rules-unknown variant (runs/q3t4_one_unknown_h12000.json/.txt; 2027-01-01 00:13): right (forest), natural
finish, 5585 tokens, 31 min on CPU. No coordinates at all ("coordinate" 0, "cube" 0, "vector" 0, "variable" 0); it
treats potions as functions and chooses commutation as an assumption (f4(f6(pebble)) = f6(f4(pebble)); "commut" 19,
"assume" 9), wonders whether that is intended ("let's look for similar puzzles online, but I can't"), then overclaims
it as "the only consistent interpretation" (the facts do not fix the answer without it). Same route as the Claude
rules-unknown solvers (entry E). Reading, for his question: Qwen does not restore the hidden coordinates by itself;
the coordinates in the rules-known runs came from the frame our prompt gives. One item, one sample.

His ideas after the three Qwen runs, recorded by Claude from Allen's own words (2027-01-01 ~00:20):
1. At a higher level we know the geometric solution, but the model still tries algebra. Maybe language models have
   good exposure to text but not to graphs/diagrams. What about a VLM: test it through the text channel and see
   whether it drops algebra and uses its vision knowledge. (Claude: same family and size exists,
   Qwen/Qwen3-VL-4B-Thinking; same puzzle, same three prompts; text only, so the vision encoder is not used, only a
   language model that was trained jointly with images. Expectation stated before the run: probably little change,
   since its language part starts from the text model.)
2. On small models with large intelligence: retrieval is unreliable today because the model and the knowledge base
   are isolated; the model has no familiarity with the external store. The reasoning core can be small: a frozen LLM
   as the knowledge base, with a reasoning core implanted into it. Related to his earlier idea: if our model needs a
   basic level of intelligence, why not connect it to an LLM to accelerate that.
His choice (~00:25): run only the rules-unknown prompt on Qwen3-VL-4B-Thinking (queued after the download, CPU).
Qwen3-VL-4B-Thinking, rules-unknown variant (runs/q3vl4_one_unknown_h12000.json/.txt; finished 2027-01-01 02:41):
no natural finish; it used the whole 12000-token budget (128.5 min on CPU); the forced answer is forest (right), so
the "right" comes from the forced tail, not from a finished argument. Route: treats potions as stone-dependent
functions; at about 0.2 of the trace it draws the facts as a directed graph in text ("stones as nodes and potions as
edges": pebble -> garden (p4), pebble -> marble (p6), garden -> forest (p6)) but never closes the missing edge into a
square ("square" 0, "parallel" 0, "draw" 0, "diagram" 0, "coordinat" 0, "cube" 0); it tests candidates by
elimination (garden is ruled out because pebble + p4 = marble + p4 would force pebble = marble, a correct but unstated
assumption that potions are one-to-one); at about 0.38 it reaches the commutation route (marble + p4 = pebble + p6 +
p4 = pebble + p4 + p6 = forest, "if the operations are commutative"), then keeps rejecting and returning to it
("commut" 9, "order" 34, "assume" 19), once with the false claim "according to the facts, it does matter". Compared
with Qwen3-4B-Thinking-2507 on the same prompt (commutation as a stated assumption, natural finish in 5585 tokens):
same idea, reached later and never committed to; the graph picture appears but does not lead to the geometric
reading. Against his hypothesis 1: through the text channel, joint image training did not bring a visual/geometric
solution here. One item, one sample, temperature 1.0 (the VL model's shipped setting) against 0.6 for the text model,
so the longer wandering may partly be sampling.

Round 3A, seed-0 and partial seed-1 numbers as of 02:40 (final exam line, batch 10000; per-rule analysis still to run):
  c-base s0 inferred 0.959 d>=2 0.917 | s1 0.955 / 0.907   (pool entries visible at the exam, not a memory test)
  W-exam s0 0.891 / 0.780 | s1 0.891 / 0.770                (pool hidden at exam, no canvas)
  canvas-exam s0 0.920 / 0.847                               (pool hidden, canvas readable)
  scrambled-exam s0 0.905 / 0.820                            (pool hidden, canvas cells permuted before reading)
Seed 0 only: canvas-exam beats W-exam (+0.029 / +0.067) and beats scrambled-exam (+0.015 / +0.027), so the canvas
carries exam information and some of it depends on the cell layout; the scrambled arm keeps most of the gain, so much
of it is not geometric. Seed 1 and the per-rule SQUARE/UNDO split decide the primaries; canvas s0 is training now.

## Entry 24 (2027-01-01 ~07:50): round 3A results (9 of 10 runs; review of the decision script pending)
The queue stopped itself at 07:15 as planned. Finished: all arms for seed 0, and c-base, W-exam, canvas-exam,
scrambled-exam for seed 1. 3a_canvas_s1 stopped at batch 2000 with a full checkpoint; rerun run_canvas_queue.py to
resume it. 70_decide_3a.py (new; CPU; per-item arrays in output/stage_a/ink/tests_canvas/, text in decide_3a.txt):
per-item depth>=2 accuracy reproduces every training log's final value.
Primaries (SQUARE + UNDO with n_der = 1, 298 items, 85 episodes; episode bootstrap of the seed mean):
  1. canvas-exam - W-exam        +0.124 [+0.083, +0.166]  s0 +0.161 s1 +0.087  -> passes (weak: 2 seeds)
  2. canvas-exam - scrambled     +0.039 [-0.003, +0.078]  s0 +0.064 s1 +0.013  -> unresolved (CI includes 0)
  3. canvas - c-base (all d>=2)  +0.005 [-0.015, +0.025]  s0 only             -> unresolved, seed 1 missing; no cost seen
Checks: on the other rules (n_der = 1) canvas-exam - W-exam is +0.011 [-0.010, +0.030], so the memory gain sits in
SQUARE/UNDO (and PAIR: 0.568 -> 0.677); scrambled - W-exam on SQUARE+UNDO is +0.086 [+0.045, +0.126], so most of the
gain survives scrambling the cells. Reading (as the review of the build warned): the canvas works as a memory the
exam can use when the pool is hidden, and the relational rules gain most from it; whether its geometry matters is not
shown (primary 2 leans positive in both seeds but its CI touches 0).
What it drew (research/canvas_layout/, 16 probe episodes each, exploratory): the marks cluster by START stone. The
mean distance between marks of the same start stone is 0.06-0.10 of the mean distance between all marks (shuffled
labels 1.00); by outcome stone 0.88-0.90, by potion 1.11. So each blob is one stone, holding its six facts: a slot
per stone symbol. The eight stone positions are not a cube: affine R2 of stone position on its cube corner is
0.49 / 0.40 / 0.40 (canvas-exam / canvas / scrambled-exam s0) against 0.43 for shuffled corners, and the offsets of
a potion's moves are no more alike than shuffled (0.83-0.88 vs 0.87-0.89). Plots: output/stage_a/ink/3a_<tag>/canvas_dump.png.
This explains why the scrambled arm keeps most of the gain: a slot-per-stone code needs identity, not neighbourhood.
Blind review of 70_decide_3a.py (~08:05): item alignment, loading (arm config, fixed eval drawing order, the
scrambled permutation restored, exam hiding reached) and the bootstrap are correct. Applied: primary 3 is now a
non-inferiority reading on "inferred" items (depth >= 1, 2888 items, as the design says) instead of a two-sided rule
on depth >= 2 (must-fix); primaries 1-2 pass only in the positive direction; full alignment assert with 65's rows;
a stale per-item cache is dropped when the checkpoint is newer and a log mismatch now stops the script; the checkpoint
folder is fixed to the training default. Primaries 1-2 unchanged. Primary 3 now: canvas - c-base +0.001
[-0.007, +0.009], seed 0 only, no cost detected (no margin was pre-registered).
3a_canvas_s1 finished at 10:24 (resumed at batch 2947; 69 min). Round 3A is complete (10/10). Final primaries
(decide_3a.txt): 1 passes (+0.124 [+0.083, +0.166], s0 +0.161 s1 +0.087); 2 unresolved (+0.039 [-0.003, +0.078]);
3 no cost detected: canvas - c-base on inferred items -0.000 [-0.006, +0.006], s0 +0.001 s1 -0.002.
Seed-1 layouts (research/canvas_layout/): canvas-exam s1 and scrambled-exam s1 repeat the start-stone slots
(same-stone distance 0.064 / 0.086 of all; shuffled 1.00) and no cube (affine R2 0.485 / 0.468 vs 0.43 shuffled).
canvas s1 (pool visible at the exam) is the exception: start-stone clustering only 0.60; it piles most marks into
one or two dense green clusters plus the canvas corners, with stronger marks (0.24 vs 0.10 in s0); affine R2 0.487 vs
0.433. With the pool present the canvas is not needed (primary 3 is flat), so what it draws there is free to differ
between seeds. Across all six canvas models the cube fit sits 0.04-0.06 above its shuffled null, small and in
16 episodes each; no model draws a cube.

## Entry 25 (2027-01-01 ~12:45): VL model with a complete reference world (his idea; run cut by a GPU fault)
His request (~10:45): the same square question on Qwen3-VL-4B-Thinking, but with a full episode as reference:
"<full episode>, given <three facts>, what is the answer to <question>". Built as run_one.py variant `ref`:
rules-unknown paragraph, then "Here is a complete example from another puzzle world of the same kind, with different
stones and potions. It lists every stone with every potion:" + all 48 facts of a fresh world (8 stone words disjoint
from the puzzle's world; potions named qa..qf so no digit is shared with p4/p6; shuffled), then "Now a new world with
its own stones and potions. Given these facts: ..." and the usual question. Same sampling (temperature 1.0, seed 0),
budget 12000, run on the GPU (cuda:1; new DEVICE env). Not blind-reviewed (a prompt variant, one trace; asserts check
the disjoint words).
The run died at 12:27 after about 36.6k characters (roughly 10k tokens) with "hipModuleUnload failed: unspecified
launch failure", a GPU driver fault; his computer lagged badly during the run and the Claude session restarted. So
there is no final answer; runs/q3vl4_one_ref_h12000.txt holds the partial trace (no .json).
What the partial trace shows:
- It knew the two worlds are separate: it calls the reference "the example" and the puzzle "the new world" and never
  maps a reference stone or potion onto a puzzle one ("correspond" 1, "map" 12, mostly about potions as maps).
- It copied out all 48 reference facts early (about 0.05-0.09 of the trace), then reasoned almost only about the three
  puzzle facts for most of the trace, with the same loop as the rules-unknown run: order matters? "p4 then p6 gives
  F; p6 then p4 unknown"; "the transformations are not commutative" (stated at about 0.53, not derived).
- At about 0.90 it finally used the reference as a test bed: "In the example, is there a case where commutativity
  holds?" It checked apple with qa/qb (both orders -> pillow) and anchor with qb/qd (both orders -> rocket, correct),
  then a same-potion case. Two correct confirmations; it did not go on to ask whether commutation always holds there,
  and did not carry it over ("it's not necessarily true"), then drifted to garden by a surface analogy ("marble is
  like the output of p6 on pebble, so p4 turns it to what p4 turns pebble to") when the fault hit.
- "square", "parallel", "cube", "coordinate", "draw" all 0; "graph" 2.
Reading: the reference did not mislead it about the worlds; it was used late and as evidence for one property
(commutation), found supportive, and still not trusted to transfer. One item, one sample, cut before the end.

## Entry 26 (2027-01-01 ~12:55): a drawing canvas for the VL model, with a notepad control (his go, ~13:30 his time)
His question after entry 25: "does the model still try to draw something? and should we give it our canvas?" Answer
given: in the VL traces the "drawing" is only an edge list (stones as nodes, potions as edges), and the text model did
the same in the no-algebra run, so it is not VL-specific; no trace ever places stones at positions. He agreed to build
a canvas loop while he rests (2-3 h), torchvision allowed if needed (not needed: image input goes through the PIL
image processor, pads expanded by hand as the processor does).
research/qwen_square/run_draw.py: same puzzle and rules-unknown prompt as run_one `unknown`; arm `draw` may end a reply
with <draw> dot/arrow/text/clear commands on a 0-10 canvas, rendered to a 512 px PNG and shown back as an image; arm
`note` may end a reply with <note> lines, shown back as text. Identical budgets (16000 total, 8000 per turn, 6 turns),
nudge text and seeds; earlier thinking is kept in the context for both arms (the chat template would drop it).
Blind review (no must-fix; multi-turn format matches the chat template apart from the kept thinking; pad counts and
pixel order verified). Applied: "a square with coordinates" -> "a canvas with coordinates" (the word square appeared
in the draw arm only); the forced final answer now keeps the images (greedy generate for both arms, instead of the
text-only force); no interior grid (a grid invites corner placements); NaN/inf and off-canvas commands are rejected
and reported back; labels kept inside the image; reversed arrows offset so opposite potions do not overprint; tolerant
command parsing (list markers, commas, parentheses, case); a prose quote of the tags is not taken as a block; forced
reply capped by the budget and counted; a reply with both a block and an answer is recorded as such.

## Entry 27 (2027-01-01 ~13:55): the reference-world run, complete
Rerun on the GPU after his PC restart (runs/q3vl4_one_ref_h12000.json; the crashed trace kept as *_crashed.txt). Same
seed on the same GPU: the crashed trace is an exact prefix of the new one (36608 characters identical), so the rerun
simply continued it. Result: no natural finish (12000 tokens, 67.6 min); forced answer forest (right), so again not a
finished argument.
After the point where the first run died, it went back to the reference world as a test bed and found BOTH kinds of
case: candle with qa/qe commutes (both orders -> anchor), and then a counterexample, anchor with qb/qe: qb then qe ->
candle -> anchor, qe then qb -> anchor -> candle, "so order matters". Both checks are correct: in this world qb and qe
act on the same axis with opposite values, and such a pair does not commute; potions on different axes do. So the
reference gave it true, mixed evidence, and it drew the true local conclusion. What it never found is the condition
that separates the two cases (which pairs commute), which is exactly the structure the puzzle needs: p4 and p6 are on
different axes, as the new stone forest (neither garden nor marble) shows. It ended leaning to forest by "both paths
should give forest" and by a surface analogy ("marble is like garden"), and was still undecided at the budget.
Counts: "example" 91, "commut" 6, "order matters" 6, "inverse" 8; "square", "parallel", "cube", "coordinate", "draw"
0; "graph" 2. One item, one sample.

## Entry 28 (2027-01-01 ~17:45): memory crashes found and fixed; the canvas as a native tool
His PC crashed twice during VL runs (12:27 with a game running; ~15:50 during run_draw). Cause found: transformers'
generate() re-reading a long context in one pass (run_draw's forced reply at ~8300 tokens needed >16 GB) and, over
long runs, allocator growth, with Windows letting PyTorch spill past the card's 16 GB into system memory (25.7 GB
"allocated" in the OOM message) instead of failing. Speed check (short context 41 tok/s; GEMV ~970 GB/s; so the card
is fine): tokens/s fall with context (38 -> 24 over 3000 tokens) in both generate() and our own loop, so the per-token
growth is in the model's forward; only generate()'s reserved memory grew fast (10.5 GB at 3000 tokens vs 9.98).
Static cache needs torch.compile/triton (not on Windows ROCm). Fix: vl_gen.py, our own loop (rope positions once,
context read in 256-token chunks with image spans kept whole, explicit decode positions, memory cap 85% of the card so
an overflow is an error, not a spill, empty_cache every 256 tokens). check_vl_gen.py: token-for-token equal to
generate() greedily, text and two images, any chunk size; sampling reproducible. Also found: this transformers
(5.27.1) needs mm_token_type_ids with images, which run_draw lacked (its first image turn would have failed).
run_draw with the own loop (seed 0 draw, 7.9 min): 8000 tokens of thinking with no tool use, then, after the forced
close, one drawing (all four stones and both potions as dots on one diagonal line, arrows along it) and the answer in
the same reply, so the picture was never seen. note s0 and draw s1: thinking cut at 8000, long replies, no call; note
s0 then hit the 85% cap at ~10k tokens (chunk 1024), an error, no crash. Thinking text: "canvas", "draw", "notepad",
"tool" 0 times in all three; only the text edge list ("model it as a graph").
His reading (~17:05): thinking until it stops is intended; why it draws at the end is interesting; tool use may be the
harness's job. So: run_tool.py, the tool declared in the model's own function-calling format (system "# Tools" block
from the chat template), the user prompt byte-identical to run_one `unknown`, generation stopped at </tool_call>
wherever it appears, no per-turn cap (16000 total), chunk 256. Smoke tests: even with "Before answering, use the tool
once." added (test only), 2500 tokens of thinking never mention the tool; with a scripted first call, the response path
works and the model restarted its reasoning without mentioning the canvas. Blind review: no must-fix; template match
exact (including calls inside thinking); fixed: parse only after the last <tool_call> (a prose mention before a real
call would have broken parsing), test switch only on "1". Notes for the analysis: the draw tool's description
(coordinates, arrows) is part of the treatment; both arms now have a system block, so compare arms with each other,
not with the earlier run_one runs.

## Entry 29 (2027-01-01 ~17:50): Sonnet 5.6 with the canvas through the API (no harness)
Why the API: a trimmed `claude -p` (system prompt replaced, --tools "", strict MCP config, CLAUDE_CODE_DISABLE_CLAUDE_MDS,
CLAUDE_CODE_DISABLE_ATTACHMENTS, autoMemoryEnabled false, permission mode manual) still injected, by the model's own
listing: the account e-mail reminder, environment details (cwd with the user name), identity lines, model name, date,
effort; --bare / CLAUDE_CODE_SIMPLE removes them but accepts only an API key (not the subscription login). So his
isolation requirement ("the agent can only see the question and canvas") needed the Messages API. He logged in with
`ant auth login` (his Console org; API credit included with his subscription).
research/sonnet_canvas/run_sonnet.py: request = the Qwen prompt (byte-identical, exported) + one tool with the Qwen
run_tool texts; no system prompt; claude-sonnet-5-6, adaptive thinking (always on), effort medium explicit, thinking
text not requested; canvas_render.py pixel-identical to the Qwen canvas (check_canvas_same.py). Blind review: 2
must-fix (answer a cut-off tool_use before nudging; hard caps) and 3 should-fix (error record, one total budget, empty
thinking blocks may be hidden progress notes) applied; offline simulator (sim_offline_test.py) passes 4 scenarios.
count_tokens: draw 639 / note 552 input tokens (includes the API's own short tool-use preamble).
Results, 3 samples per arm: 6/6 forest, 0 tool calls in all 6; thinking tokens 0,0,0 (draw) and 0,97,102 (note);
about 225-277 output tokens. Every answer states that the facts do not fix the result, takes commutation as an
explicit assumption (pebble + p6 + p4 = pebble + p4 + p6 = forest) and calls the result a plausible inference, not a
proof; draw s0 names it a "commutative square". Reading: the canvas is not used because the item needs almost no
thought at medium effort; a draft can only matter on items that do not fit in one step. Cost under $0.05.
Qwen3-VL native-tool run (draw s0, in progress at 17:42): ~9k tokens of thinking concluding "garden", then its first
call AFTER the thinking: a vertical chain on the left edge with "pebble + p4 -> garden" and "pebble + p6 -> marble"
drawn on the SAME arrow (0,0)->(0,1), i.e. garden and marble at one place, the picture of its wrong reasoning, plus
the text "Answer: garden". The rendered canvas went back to it; its next segment is running.

## Entry 30 (2027-01-01 ~18:15): his reading of the day, and Claude takes the exam
His words, recorded by Claude from Allen's own words: "I think we now do have something clear, like something we keep
going around, there is a center and that's what I'm interested at." (after the discussion of why language models
prefer algebra, VLMs as a one-way image->text link, ViTs, and diffusion models as the generative/imagery direction; the
day's runs: the small model's canvas used as memory but not as geometry, LLMs solving the square only through
commutation, tools used only after the thinking, and Sonnet not using a draft at all on an easy item).
Correction recorded (Claude, ~17:58): Claude first said commutation "does not always hold, so the models were lucky";
an exhaustive check over the cube shows every non-degenerate square (4 distinct stones) commutes (48/48); completing a
square goes wrong only in degenerate shapes (a potion that leaves a stone unchanged: 24; a step undone: 24). So the
models' commutation is valid on this item; none stated the reason (4 distinct stones -> different axes).
Claude takes the small model's exam (research/sonnet_exam/; his go: "go play with sonnet", API credit): the exact 58/70
items with per-episode word names; blind review: ground truth and alignment recomputed independently (0 mismatches),
no leak; must-fix applied (answer lines must be whole "Q<n>: <stone>" lines, else equation lines like "Q1: x + p4 -> y"
score the question's own stone, which is the right answer for every STAYS/PSTAY/SIDE/CNT_S item); cut-off/refused rows
excluded; atomic writes; config checked on resume; the export's cube check now requires each (axis, value) used once.
Pilot, Sonnet 5.6, effort medium, told the cube rules (RULES), 50 rows with a depth>=2 item: 118/118 depth>=2 items
right (small model on the same items: c-base 0.886, W-exam 0.758, canvas-exam 0.814; PAIR 11/11 vs 0.545); ~1400
output tokens per row, $0.77. Told the rules, the exam is a logic puzzle; the fair contrast is without the rules.
Running: all 422 rows with a depth>=2 item, rules and norules (run_one's UNKNOWN paragraph).

## Entry 31 (2027-01-01 ~19:50): the exam results, and the native-tool chain
Claude's exam, all 422 rows with a depth>=2 item (1066 items), Sonnet 5.6, effort medium, same items as the small
model's round-3A test (analyze_exam.py; small model = mean of 2 seeds):
- Told the cube rules: 0.998 (1064/1066; the only 2 misses are 2 answers the parser could not read, scored wrong);
  every rule group 0.99-1.00. 589k output tokens (412k thinking), ~$6.37.
- Without the rules (run_one's UNKNOWN paragraph): 0.462. STAYS 0.78, PSTAY 0.64, SIDE 0.78, CNT_S 0.83, UNDO 0.14,
  SQUARE 0.18, PAIR 0.09; SQUARE+UNDO n_der=1 0.17. 289k output tokens, ~$3.26, 0 unparsed.
- Small model on the same items: c-base 0.912, W-exam 0.775, canvas-exam 0.826 (SQUARE 0.87/0.69/0.76, PAIR
  0.84/0.57/0.68).
- Without the rules, most wrong answers are the question's own stone ("no change": SQUARE 53%, UNDO 65%, PAIR 70%
  of wrong answers): it declares the item undetermined by the given facts and defaults to "stays unchanged". The
  stays-type groups (STAYS, PSTAY, SIDE, CNT_S) are scored high partly because that default is their right answer.
Reading: told the structure, the exam is trivial for Sonnet; not told, it does not build the structure from the
episode's facts the way the small model learned to from experience across episodes. It treats each episode as a
one-off text and, where the facts do not fix an answer, defaults to "no change" (on the single canvas item it did
assume commutation, as an explicit assumption; on the exam's wrong answers it took the default instead). Not a claim that Sonnet cannot learn the world: it was given one episode, no
experience of other worlds; the reference-world condition (one complete example world in the prompt) is the
matching next test.
Qwen3-VL-4B-Thinking with native tools (run_tool.py; draw / note arms, seeds 0-1, 16000-token budget, max 8 calls):
- All 4 runs: exactly one call, and it came AFTER </think> (call_inside_think False in every case). No call inside
  the thinking in ~40k tokens of thinking; the tool was used to write down a conclusion already reached, not as a
  draft while reasoning.
- draw s0: thinking concluded garden (wrong); the drawing put pebble+p4->garden and pebble+p6->marble on the same
  arrow, plus the text "Answer: garden"; after seeing its own picture it wrote "the user's answer was shown as
  'Answer: garden'" and answered garden: its own drawing read back as outside confirmation.
- note s0 / note s1: thinking concluded forest via commutation ("(pebble + p6) + p4 = pebble + p4 + p6"), the note
  recorded that, the reply repeated it: forest, correct.
- draw s1: thinking concluded garden; the call's commands degenerated into one arrow repeated hundreds of times
  ("arrow 1 1 10 1 'p4'"), never closing </tool_call>; killed by the chain's 60-minute timeout, so no result.json
  (run_tool saves only when a segment ends) and no answer. Chain-script bug: the printed "exit 0" was date's exit
  code, not python's. Counted as a failed run, not rerun.
Summary of the day's LLM side: drafts (canvas or notepad) are used, if at all, after the reasoning and as a record of
it; none of the models (Qwen VL, Sonnet) used one as a working space while thinking.

## Entry 32 (2027-01-01 ~20:30): his solve of one exam item without the cube
Item: exam row 1454 (episode 279), no-rules prompt. He answered as if he did not know the cube: Q1 "unknown: falcon
is not appeared in facts, known p6 moves copper to pillow"; Q2 "unknown, the graph only shows anchor + p5 -> lemon
and pillow + p5 -> copper". His draft: a directed graph P <-> C (p5/p6), C -p2 loop, L -p7-> C, L -p4-> R,
G -p9-> R, G -p7 loop, A -p5-> L, A -p2 loop; a chain, no closed loop (like the Qwen drawings).
Claude's check: no scored answer in the exam is fixed by the shown facts alone; every one needs assumed world rules.
Q2 (anchor + p7 -> pillow, SQUARE) needs UNDO first (p5/p6 cancel on copper/pillow, assumed to cancel everywhere,
giving lemon + p6 -> anchor), then the square lemon-copper-pillow-anchor closed by commutation. Of 246 SQUARE
items, 74 have three sides directly in the shown facts; the rest need another rule (mostly UNDO) first.
His words, recorded by Claude from Allen's own words: "the facts here does not contain a known closing, and the
model have to guess. Like one possible step here is to assume Lemon + p6 -> anchor and somehow stretch the graph to
put pillow and anchor at the same level, then assume the direction is the same. But moving from my draft to this
step that reveals the first closing loop need an hypothesis first, then you need to redraw the graph with the right
method. And then you can assume the same rule happens to the other side."
Claude's reading of his steps: (1) a hypothesis not in the facts (the reverse of p5 is p6 everywhere); (2) redraw
the graph with a new method (same potion = same direction, so parallel moves are drawn parallel); (3) the first
closed loop appears and the missing side is read off; (4) the rule is carried to the other sides. Step 2 is a change
of representation, and no model in Study 08 made one: the small model's canvas kept one slot per start stone, Qwen
drew a chain or a table once and never redrew, Sonnet did not draw.

## Entry 33 (2027-01-01 ~20:50): how many training episodes show a closed loop
His question: "in the small model's training, how many entries gave it a closing loop?" (he does not need Sonnet
for the "same potion = same direction" test). research/closing_loops/count_loops.py draws episodes with the training
generator itself (worlds.make_episode, cube3, max_exp 20) and counts closings among the shown moves. Check: with all
48 experiments shown it gives 6 faces, 12 two-cycles, 24 commuting squares in every world (correct). Result, 200k
episodes, seed 1 (count_loops_200k_s1.txt); per model 10000 batches x 128 = 1.28M training episodes:
- mean 10.0 shown experiments, 5.0 of them moves (the rest "no change");
- move + its undo (x -p-> y, y -q-> x): 42.9% of episodes (~550k);
- a whole cube face shown (4 edges, any direction): 18.5% (~237k);
- two routes that meet (A -p1-> B -p2-> C and A -p2-> D -p1-> C all shown): 9.5% (~121k);
- by length: 0-5 experiments ~0% faces; 6-10: 3.4% faces, 1.1% meeting routes; 11-15: 21% / 8.7%; 16-20: 53% / 30%.
So within one short episode (the exam row he solved had 9 facts) a closing is rarely visible (~3%), while across
training the model saw about 120k episodes with two routes meeting, each in new symbols. Caveat (Claude): the
training target is the true outcome of random queries, including experiments not shown (decision 4), so the model
is also told the completed side on many open squares; seeing closed loops is not its only source. Not yet counted.

## Entry 34 (2027-01-01 ~21:00): his call for a teaching curriculum
His words, recorded by Claude from Allen's own words: "that's why I think we need to move out of the BP. As BP is
somehow a beauty of force. But reasoning is from point to line to plane to space, it's a scaling. So before we start
to discussing this, I want you to generate a new training data for me. It's like a level of teaching: let's say we
make it level 1-10. In level 1, the facts is the effective potions + stones, given the model full episode with no
noise, this part can be small. Level 2 is episode minus one effective edge and ask for that missing edge etc. until
the final level is like the example question: no given closing, noise, multiple questions with some unknowns."
Later: "in the first few level, we only have a small amount of entries, like level 0->10, level 1->20, and we shall use
one-shot training. i hope we do have a small set instead of large one. like 2k~5k entries in total, is more then
enough? even 1k might be enough :)" (his levels 0, 1 read as levels 1, 2; quote corrected after review)
Built (CURRICULUM.md, curriculum.py, 71_make_curriculum.py): train 1,780 entries (10, 20, 40, 60, 100, 150, 200, 300,
400, 500 for levels 1-10), test 200 per level on worlds not in train; data on E:/alchemy-s08/curriculum/. Labels per
question: shown / derived (derive.py rule, depth, premises) / elim / unknown (exact oracle). Level 2 answers are all
UNDO, level 3 all SQUARE, level 10 about 55% unknown. Levels 3-9 are Claude's fill-in; open choices in CURRICULUM.md.
Blind review of the generator started (results below when in).

## Entry 35 (2027-01-01 ~21:30): his rough idea for learning without BP (tag + gate)
Context: Claude listed "reasoning engines" (reasoning models, LLM + symbolic solver, AlphaGeometry's proposer +
deduction engine, search frameworks, program-aided); he answered "I think none of them".
His words, recorded by Claude from Allen's own words: "the first step is very hard here as we need to make the model
able to speak and it can use a forward pass to correct itself. I have some very rough idea: in the step 0, the model
mostly doing hard memorize, so instead of doing the optimizing (BP), we just tag the result to whatever
representation the model is given. And the training is somehow different, we somehow use a gate there: instead of
optimizing the weights, we make the model learn how to use the gate to change its cells' connections, while we do
still use a rule to strengthen/weaken links between its cells, but we have the gate to disable that connection no
matter how strong that connection is; if that's irrelevant, we suppress it."
Curriculum review (blind subagent, all 3,780 entries recomputed independently): 0 errors in facts, truths, labels;
must-fix: question order leaked answers (level 6: Q1-Q4 never "stays", Q7-Q8 always); fixed by shuffling, plus an
input/meta split (only `input` goes to a model), overlap check on outcome tables, his size quote restored in
CURRICULUM.md and entry 34. Regenerated (same seeds): "stays" share now flat across question positions. New open
choices in CURRICULUM.md: level 2 vs his "minus one effective edge"; levels 1-3 each one problem up to renaming;
level 10 allows 3 of a face's 4 edges.

## Entry 36 (2027-01-01 ~21:50): symbols as a hidden task; randomness only at an impasse
His words, recorded by Claude from Allen's own words: "on the gate method this is somehow mixed. Since we can not just
say it's stone 1 stone 2 ..., it's still what we telling the model, like that's pillow, that's p1 and pillow met p1
becomes copper like that? So actually on level 0, it's hard memorizing different worlds, and of course this won't work
when the world changed. I think we actually have a hidden task to make the model learn those symbolic representation
and of course this will change. So our eval need to check if that is unified. Let's say if Q1 and Q2's question is
pillow, but pillow is S1 in Q1 and S2 in Q2, but the answer for the model is the same symbol pillow, it should be the
same representation. And this may change during the training process; what we need to find is the process it's
changed, and if we can have that unified at the end."
"Then back to the gate: randomness should be something, but it's more like if I can't solve this, I will try some
random methods, like you know there are some stories where great ideas come from coincidence, but on the model this
might lead to such a chaos. So the first step is to make the model somehow to speak, and then we can have a state when
those facts are fed, there must be something internal. Check if there do have some biological thing we can refer or
other rough ideas researches tried, even it leads to failure."
Reading list: Part G added to E:/ideas/study-08-reading-list.md (items 22-43: binding, impasse-driven exploration,
gates/tags/three-factor rules, no-backprop attempts with their outcomes), all 22 sources checked by a fetch agent.

## Entry 37 (2027-01-01 ~22:10): consolidation as a regression test
His words, recorded by Claude from Allen's own words: "I'm thinking of regression test, and that might be something
similar to consolidation? Like if we transfer a hard memory to weight/gate control, we should break least existing
known solution. Of course in SDE, the broken test should be zero, but we can do that here and target zero broken."

## Entry 38 (2027-01-01 ~22:45): tag-and-gate learner v0 (provisional until the blind review)
His go: "so possible to proceed now? ... if we can make it work with 1-2k training data, this may make up the time cost
on the regression test ... the test itself somehow can be evolving ... and the gate control might be something step
out of randomness." Built TAGGATE_DESIGN.md, taggate.py, 72_taggate_v0.py: facts tagged as given; knowledge = rules
the learner finds (variabilised snapshots of 1-3 connected known facts, distinct variables = distinct symbols); at an
impasse up to K=300 random hypotheses drawn around the question; kept only if the current entry and the whole suite of
earlier entries break nothing; strength = right/wrong uses; gate off on a wrong answer or a contradiction of a shown
fact. One pass over the 1,780-entry curriculum, seeds 0-2, ~30-40 s each.
Results (identical test numbers across seeds): 9 / 13 / 13 rules; broken 0; gate-offs 0; wrong answers on test 0 at
every level; unfixed questions answered "unknown" 100%. Test accuracy on determined questions after all levels:
L1-L6 1.00, L7 0.99, L8 0.52, L9 0.54, L10 0.50; split L8-L10: derived 0.86-0.94, elim 0.15-0.27. Learning happened at
only 9-13 impasses; the first (level 2, entry 10) found derive.py's SQUARE rule after 82 draws (seed 0) and took test
levels 2-4 to 1.00 at once. Rules found include SQUARE, its backward form (A+p1->B, B+p2->C, D+p1->C => A+p2->D: the
shape of the exam item he solved), STAYS, UNDO (late, level 8: SQUARE already covered level 2), and SIDE/PSTAY-like
rules. Reading: the data efficiency comes mostly from the prior given to v0 (rules over variables, so symbol binding is
handed over, and a small hypothesis space); the plateau on elim items is its expressive limit (3 premises, no counting:
CNT_S / PAIR / global answers cannot be written). The gate was never exercised: the regression check rejected the
unsound candidates (6-10 per seed) before they could answer wrongly. Small model (backprop, 1.28M episodes) for
contrast on the exam items: c-base d>=2 0.912, ELIM 0.716.
Review of v0 (blind subagent; scripts tg_check.py, tg_ceiling.py, tg_reasons.py in the session scratchpad): numbers
trusted, no must-fix. Its independent re-application of s0's rules reproduces every test number; all 35 learned rules
are sound on the full outcome tables; all 1,780 cached suite closures equal fresh ones. Corrections to entry 38:
- "broken 0" and "unknown 100%" hold by construction (no gate-offs, accept_test forbids right-to-wrong; default
  "unknown" plus sound rules), not findings; a learner with no rules scores the same on unknowns.
- The gate is untested in v0, not "not needed".
- Rejections: the suite rejected 7 / 10 / 6 candidates per seed, the current entry 73 / 70 / 74; in s0, 75 of 80
  rejections came from the check against the entry's own shown facts, which needs no teacher.
- The plateau is the ceiling of the rule language, exactly: all sound rules with 1-3 premises (248; 12 minimal)
  applied together give the learner's test numbers at L7-L10, so all three seeds reached the full closure. About 2,400
  impasses and 700k draws after L8 could not succeed, and the learner cannot tell.
- "Elim = beyond local rules" was overstated: 3-premise rules answer 15-27% of elim items and beat derive.py's rules
  on L10 (0.500 vs 0.346) and L9 (0.541 vs 0.533); derive.py is not complete even for 3-premise rules
  (e.g. A+p1->B, B+p2->C, D+p3->C => A+p3->A).
- The impasse test uses the teacher's "this is fixed / unknown" signal (oracle certainty): CURRICULUM open choice 1,
  now stated in TAGGATE_DESIGN.md.

## Entry 39 (2027-01-01 ~23:20): one by one; and self-representation
His words, recorded by Claude from Allen's own words: "I think we can do them one by one? And also we need to explore
that how can we make model somehow to represent itself? XD" (on the three next steps after v0: a consolidation,
b expressiveness, c a neural v1). Order taken: a, then b, then c; self-representation to be discussed alongside.
Step a, consolidation (73_taggate_consolidate.py; provisional until its review): after each level, offline over the
suite, (1) generalise: try every rule with one premise dropped, keep a version that passes the new-rule acceptance on
every suite entry; (2) prune: gate off each rule (most premises, least used first) and keep it off if no suite
question goes from right to not right. Seeds 0-2, ~40 s each.
Result: the three seeds, with different histories (7-9 rules made, in different orders), end with the SAME 6 active
rules, 14 premises in all: SQUARE (A+p1->B, A+p2->C, B+p2->D => C+p1->D); backward SQUARE (A+p1->B, B+p2->C, D+p1->C =>
A+p2->D); STAYS (A+p1->B => B+p1->B); A+p1->B, B+p2->C => C+p1->C; A+p1->A, B+p2->A => B+p1->B; UNDO (A+p1->B, B+p2->A,
C+p1->D => D+p2->C). Test numbers after L10 unchanged from v0 (the language's ceiling); wrong answers 0; the gate is
now used (pruning). Cost seen: after the level-6 sleep, test accuracy on L7-L10 dipped slightly below v0 at the same
point (seed 0: L8 0.38 vs 0.41, L10 0.29 vs 0.31): rules redundant on the suite were not redundant on the test, i.e.
pruning against a suite with thin coverage; recovered by level 7-8.
Review of step a (blind subagent; chk73.py, sound73.py in the session scratchpad): no must-fix; reruns identical;
0 stale closures; the 6 final rules of each seed are the same set up to renaming, all sound, joint closure = the
reported test numbers. Corrections:
- The level-6 dip happened in seed 0 only (the sleep gated off rule 2 and then its own generalisation; keeping the
  generalisation would have beaten v0: L8/L9/L10 0.416/0.426/0.336 vs 0.410/0.416/0.309). In seeds 1 and 2
  consolidation raised test accuracy after L6 (s2 L10 0.18 vs v0 0.09). Better wording: pruning a rule unused on a
  thin suite cost test accuracy in 1 of 3 seeds; generalisation gained more in the other 2. All seeds were at or
  above v0 from L7 (seed 2 at the ceiling at L7, v0 only at L9).
- "The gate is now used" holds only for suppressing redundant rules; the wrong-answer and self-check gates never fired.
Fixes applied after the review: docstring (pruning reference is taken after step 1); generalised rules now join
L.tried. Rerun: seeds 1-2 identical; seed 0 took a different path (a banned generalised key changed later draws) and
ends with 6 active rules, 15 premises: five of the six shared with seeds 1-2, the sixth A+p1->A, A+p2->B, C+p1->A =>
B+p1->B in place of A+p1->B, B+p2->C => C+p1->C; same test numbers. So the convergence claim narrows to: 5 of 6 final
rules shared across all seeds and code versions; the sixth depends on the path, with the same closure.

## Entry 40 (2027-01-02 ~00:30): v0 and the Study 06 follow-up; his idea to go back
Asked what v0 is ("so it's more like code as AI? ... heuristic learning?"), Claude: symbolic machine learning,
closest name inductive logic programming (rules with variables learned from examples), searched by random
generate-and-test; nearest system Popper (learning from failures; from memory, not checked). He then noted the
likeness to the Study 06 follow-up (learned grammar library: parsing code learned from 4 labelled documents answered
34/46 new instances with no model; a stop hook checking coverage; a reconcile of 3 learners). Likeness: knowledge
learned as runnable rules that transfer; a gate; a merge step. Difference: in Study 06 the proposer is an LLM writing
free Python (backprop inside the proposer; errors were judgments of meaning; a self-written check was passed by
relabelling); in v0 the proposer is blind random over a tiny logic language, the check is fixed code plus teacher
answers, no backprop anywhere, and the learner says "unknown" instead of guessing.
His words, recorded by Claude from Allen's own words: "then seems if this works well, we can then go back to study 06
follow up again and test this idea there?" Data still on E: (E:/lhb-final, E:/lhb-full). Open points: the teacher
signal there is coarser (the qualifying set per document, not per clause), the hypothesis space (text templates) is
larger, and Study 06 found the training documents could not tell some readings apart, so the test is whether the
learner flags those clauses as unknown rather than whether it resolves them.
His follow-up, recorded by Claude from Allen's own words: "and this can be something extends to a harness design on
study 06 follow up right?" Claude's mapping (kept here, not in Study 06's files, at his choice: "keep it in the log in
study 08"), answering Study 06's open direction (widen, then choose by workload):
- clause ledger = tag store (Study 06: every missed trap was on a line the model never saw);
- rule library + fixed regression gate = rule set + zero-broken acceptance (Study 06: the agent-written check was
  passed by relabelling; here the check is fixed code the learner cannot change);
- impasse-triggered learning = pay to learn only for a query-relevant clause nothing parses;
- "unknown" routing = the untested cascade from Study 06: code first, an LLM only for unknown clauses;
- self-record = which clause types it cannot handle, deciding when to call a model or stop and ask;
- sleep = an automatic, ongoing form of Study 06's reconcile of three learners.
In Study 06's frame an LLM may be the proposer (the question there is a harness for LLMs); three proposers can then be
compared: random, LLM, and one that learns to propose from its own record. Study 08 keeps to the no-backprop ones.
A search agent was sent to check whether an open-source harness already does this (results below when in).
Search result (agent, primary sources; licences partly unverified): no open-source harness does all seven parts.
Closest single system: RuleChef (github.com/KRLabsOrg/rulechef, Apache-2.0; arXiv 2607.01293): runnable rules (regex,
Python, spaCy) with no LLM at inference; LLM patch rules from failure signatures, in batches; a patch kept only if
held-out F1 does not drop (aggregate, not zero per-example regressions); optional LLM fallback when no rule fires;
coverage statistics; auditor merges/prunes rules. Strongest gate: GRASP (github.com/jomoll/GRASP, MIT; arXiv
2605.29668): a skill admitted only under a hard regression budget on a held-out probe, the gate giving most of the
gain; but skills are text, the model is called every time. Cascade of learned templates: LILAC (log parsing, arXiv
2310.01796): template cache with slots, LLM only for unmatched lines, learning on a miss; no gate, no self-record.
Others partial: Evaporate (LLM-written extraction functions, weak supervision, no stored labelled suite), Soar
(impasse -> chunking, no LLM), ripple-down rules (exceptions checked on cornerstone cases; no maintained LLM version
found), Voyager / ASI / SkillWeaver (code skills, self-verification), DreamCoder / LILO / Stitch (wake-sleep library
compression), Popper (failures become constraints), Snorkel-style labelling functions (abstain ~ unknown), DSPy,
FrugalGPT, ExpeL, AWM, AlphaCodium. Reading: the parts exist; new is the combination and the exact forms of four
parts: a clause ledger tracking input coverage; a gate the learner cannot edit with zero per-example regressions;
learning triggered per query only by an unparsed query-relevant clause; a failure record that decides escalation.

## Entry 41 (2027-01-02 ~01:10): step b, expressiveness raised by the learner's own failure record (provisional)
74_taggate_expand.py (taggate.py now allows fresh conclusion variables; v0 and step-a reruns identical but for
timings). Language 0 = v0 (1-3 premises, closed conclusion); language 1 = 1-4 premises, fresh conclusion variables
allowed (bound to any known symbol of their sort no premise variable holds). Self-record: after W=100 impasses failed
in a row the language is judged spent; the learner moves on, and stops drawing when the last is spent. Sleep as step
a. Seeds 0-2, 6-12 min each.
Results after L10: test det L1-L7 1.00; L8 0.85 / 0.87 / 0.82 (v0 0.52); L9 0.81 / 0.84 / 0.80 (v0 0.54); L10 0.60 /
0.65 / 0.60 (v0 0.50); wrong answers on test 0 at every level; L10 unknowns 1.00; broken 0; gate-offs 0. Self-record:
language 0 judged spent at entry 613 / 599 / 601 (all in L8, 100 failures in a row); language 1 judged spent at entry
809 / 1175 / 706, then drawing stopped (impasses skipped 1,589 / 782 / 1,685). Draws in all: 123k / 306k / 84k
against ~1.05M in v0. Active rules 14 / 22 / 13; language-1 rules are 4-premise and many (8-17 per seed), less alike
across seeds than the language-0 core, which is the same as in step a. Language-1 rules include counting-like forms,
e.g. seed 2: A+p1->A, B+p1->C, D+p1->E, F+p1->G => H+p1->A (three moves of p1 known and A left in place: a fresh
fourth stone H goes to A; derive.py's PAIR shape). Limits: rules with fresh variables are never generalised in sleep
(dropping a premise leaves the fresh variable, variabilise without allow_fresh returns None); stopping is final, so
impasses after the stop were never tried; fresh variables range over symbols in the known facts only.

## Entry 42 (2027-01-02 ~01:20): how v1 learns representations without backprop
His words, recorded by Claude from Allen's own words: "from my knowledge if we need to go this way, we might stay with
biology simulation? At least we need some fundamental in biology. And for the inner NN, maybe use spike NN but with
some modification to fit our theory? Or you have any other suggestions here?"
Claude's answer (summary): start v1 at the algorithmic level (rate neurons; fast Hebbian binding as the tag; Hebbian
with competition; inhibitory gating; three-factor rule with eligibility traces whose third factor is a solved impasse
or a passed regression; an attractor that settles as the self-correcting forward pass; symbol and role pathways apart
as in ESBN), and go to spikes (STDP, which is order-sensitive like the directed facts X + p -> Y) only when a question
needs timing; or a hybrid that replaces only v0's two handed-over parts (symbol binding, rule matching). Claude also
said, from memory, that spiking networks "have kept doing poorly on reasoning tasks".
His reply, recorded by Claude from Allen's own words: "I think we need to investigate the term of 'spiking networks
have kept doing poorly on reasoning tasks' since reasoning sounds like its advantage. And I think our advantage or my
mindset is we are looking into the process instead of result only." He also passed on three suggestions from another
reader (pasted; adopted at his request): compute the ceiling of step b's rule language (is L10 0.60 the top or an
early stop? seed 1 learned longest, new rules up to entry 1,112, L10 highest 0.65); let the teacher give wrong
answers now and then (no rule has ever been gated off for a wrong answer, so gate correction is untested); a blind
review of step b (already running). The reader also noted step b as a small start of the model representing itself.
Ceiling, first estimate: the union of the three seeds' active step-b rules (35 distinct) applied to the test sets
gives L8 0.881, L9 0.851, L10 0.678, wrong 0, L10 unknowns 1.00: above every single seed (best 0.87 / 0.84 / 0.65),
so the seeds stopped below their language's ceiling (a lower bound on it; the exact ceiling is not computed).
Started (background): the same step b with the stop disabled (W = 1e9, TAG _nostop) and with a noisy teacher (NOISE
0.05: 5% of determined training answers replaced by a random other stone; fixed/unknown signal and test sets clean;
TAG _noise05), seeds 0-2 each. 74_taggate_expand.py gained the NOISE / NOISE_SEED / TAG options (default off) while
its blind review was running; the reviewed default behaviour is unchanged.
Review of step b (blind subagent; r74_sound.py, r74_equiv.py, r74_rerun.py in the session scratchpad): no must-fix;
numbers trusted. Fresh-variable semantics correct (0 mismatches on 5 edge cases and 3,000 random rules); rules
without fresh variables unchanged (72 / 73 reruns byte-identical); all 76 rules of the three seeds (active and off,
fresh ones included) sound on the full cube (all bindings, all 8 stones / 6 potions), so none can answer wrongly on any
entry; its own forward chaining reproduces every test number. Corrections to entry 41:
- language-1 rules active per seed: 8 / 16 / 7 (drawn 10 / 23 / 7), not "8-17";
- L7 is 0.999, not 1.00;
- the gate checks only the entry's questions and shown facts; a fresh rule adds many derived facts that are neither,
  and these are not checked when it is accepted. The soundness of the accepted rules was shown only afterwards, by
  the review. The learner cannot check those facts itself (the teacher answers only questions), so a future unsound
  rule could slip through; the noisy-teacher run is where this may show;
- rules made in sleep carry no language label and print "lang 0" even when the parent was language 1 (s0 r22-23,
  s1 r27): read "lang 0" there as "expressible without fresh variables" (to fix);
- W counts impasses, which are correlated within an entry: language 0 was judged spent after only 33 / 19 / 21 L8
  entries; after the stop no L9 / L10 impasse got a draw; rejected generalisations are retried at every sleep (time
  only); 74 does not record the one-shot curve.
The PAIR example (s2 r16) is sound; it fires only when all 8 stones appear in the known facts (H is then the one
remaining stone); strictly STAYS plus PAIR.
Results of the two variants:
- The first "no stop" runs were a design error by Claude: W = 1e9 also disabled moving to language 1, so they stayed
  in language 0 and reproduced v0 exactly. Removed; 74 gained NO_STOP=1 (move on after W failures as before, but keep
  drawing after the last language is judged spent); rerunning (TAG _nostop, W 100).
- Noisy teacher (5% of determined training answers wrong; output/taggate_expand_noise05): learning collapsed. All
  three seeds accepted 0 rules, the gate never fired (nothing to gate), test fell to recall only (L2 0.88 ... L6-L10
  0.00); language 0 judged spent at entry 69 (L3), language 1 at entry 90 (L4), then no drawing. Cause: the suite
  stores the teacher's answers, 5% of them wrong; any sound rule that fires widely meets a corrupted suite answer and
  counts as a new wrong answer, so zero-broken rejects every sound rule. A zero-broken gate assumes the tests are
  right; with wrong tests it needs a way to handle bad tests (in software terms, flaky-test triage). Options for him.
SNN claim checked (agent, primary sources; some numbers marked unverified in its report): Claude's "spiking networks
have kept doing poorly on reasoning" was too broad. Backprop-trained (surrogate gradient / distilled) SNNs come close
to non-spiking models: Spiking RelNet (Rao, Plank, Wild, Maass 2022, Nat. Mach. Intell.) solved 16 of 17 bAbI tasks
below 5% error; delay-coded SNNs for knowledge-graph reasoning (Xiao et al. 2024, ICML: FB15k-237 MRR 0.368, delays
beat weights 0.311); spiking LLMs converted from backprop models trail their parents by a few points (SpikingBrain
2025: MMLU 65.8 vs 74.2). Hand-built spiking models reason (Spaun, Eliasmith et al. 2012: Raven-style induction 88% vs
humans 89%; Rasmussen & Eliasmith 2011). Local-rule SNNs (STDP, reward-modulated STDP, e-prop) have only small
demonstrations: HMM / grammar learning (Kappel, Nessler, Maass 2014), planning (Rueckert et al. 2016; Ponulak &
Hopfield 2013), a commonsense graph (Fang et al. 2022, no numbers), and no shared reasoning benchmarks. A claimed
learned-SNN Raven result (Omari et al. 2020) was withdrawn. So: not "poorly", but learning multi-step reasoning with
local rules is largely unsolved, which is where this project aims. Works where the spiking process shows the reasoning
steps: Spaun (decoded concepts during rule induction), Fang 2022 (firing chain = reasoning path), Ponulak & Hopfield
(wavefront + STDP field = planned path), Rueckert 2016 (sampled trajectories vs hippocampal sweeps), SHRUTI (Shastri &
Ajjanagadde 1993: firing phase shows variable binding). Against STDP for one-shot sequences: Pang & Fairhall 2019.

## Entry 43 (2027-01-02 ~02:10): challenge the teacher
After Claude offered mechanical fixes for the noisy suite (tolerance, quarantine of suspect tests, weight of
evidence), his words, recorded by Claude from Allen's own words: "I don't think this is natural process, and I think
we can make it speak of if the teacher is wrong and if the question is wrong. Like finding errors is an ability as
well. This is a level of self confidence, but we need to find a way to make this correct. Like it's also another kind
of loop beyond just answering: challenge -> correct -> enhance; challenge -> wrong -> weaken."
Built 75_taggate_challenge.py (74's learner + challenges; provisional, not yet reviewed). Three challenge sites:
facts (teacher's answer to a recall question differs from the shown fact: always challenged); answering (the
learner's derived answer differs and the deriving rule's strength >= theta); learning (a candidate rule breaks at most
3 stored teacher answers, nothing else, and newly answers >= theta x conflicts stored answers right). A challenged
teacher looks again and gives the true answer (assumption). Won: the stored answer is corrected, the rule is
strengthened or the candidate accepted, theta -> max(1, theta - 1). Lost: the rule gated off or the candidate
rejected, theta -> 2 theta. theta0 = 5. Challenging the question itself (the fixed/unknown signal) not yet built.
Running: NOISE 0.05 seeds 0-2 (TAG _noise05) and a clean control seed 0 (TAG _clean).
No-stop rerun (NO_STOP=1, W 100; output/taggate_expand_nostop): after L10, L8 / L9 / L10 = 0.88 / 0.84 / 0.69 (s0),
0.87 / 0.85 / 0.67 (s1), 0.87 / 0.84 / 0.65 (s2), against 0.85 / 0.81 / 0.60, 0.87 / 0.84 / 0.65, 0.82 / 0.80 / 0.60
with the stop; wrong 0, L10 unknowns 1.00, broken 0; 24-28 active rules; ~500-530k draws (stop version 84-306k, v0
1.05M); ~15 min a seed. The "last language spent" judgement was made 5-8 times per seed (entries 706-1779), and new
rules kept coming after each: at W = 100 the judgement is mostly a false alarm, so the self-record's stop signal is
not yet reliable. The no-stop seeds reach or pass the union-of-seeds estimate (0.881 / 0.851 / 0.678); the exact
ceiling is still not computed and may be higher (seeds were still finding rules near the end).
Challenge runs (provisional until review; output/taggate_challenge_noise05, _clean): teacher wrong on 589 training
answers (5%). After L10, L8 / L9 / L10 = 0.86 / 0.81 / 0.61 (s0), 0.65 / 0.65 / 0.52 (s1), 0.82 / 0.80 / 0.60 (s2),
against 0 rules and recall-only scores without challenges, and 0.85 / 0.81 / 0.60 etc. for the clean stop version:
s0 and s2 fully recovered, s1 partly. Wrong on test 0. Challenges: all won, none lost: facts 35, answering 466 / 410 /
463, learning 8 / 0 / 4; teacher errors found and corrected 509 / 445 / 502 of 589 (86 / 76 / 85%), left in the suite
80 / 144 / 87 (those the learner could not answer). theta went 5 -> 1 within the first four challenges in every seed
and stayed at 1. The "lose -> weaken" half of his loop was never exercised: every rule is sound, so every
disagreement was a teacher error. The gate fired once for a wrong answer (s0 rule 13, a sound new rule with strength 0
< theta, gated off on a corrupted teacher answer): the first real gate-off, and a wrongful one; new rules are exposed
until they have a record. s1's lower score: more uncorrected errors (144) and more candidates rejected (293 in the
suite step; learning challenges 0). Clean control (seed 0): 0 challenges, theta stays 5, results equal to step b's
seed 0, so the challenge machinery is inert when the teacher is right.
Review of the challenge runs (blind subagent; rev75.py in the session scratchpad): every number reproduced (589
errors = 35 shown, 360 derived, 194 elim; challenge counts; corrected / left; test matrices; all rules sound; clean
control equal to step b s0; rule 13 sound and gated off on a corrupted answer at entry 632). Must-fix: judge()
hard-failed any candidate on an entry with an unanswered unknown question, so no rule could be learned from or across
L10 entries (harmless in these runs only because drawing had stopped by L8; fatal for NO_STOP); the "answer lost"
check was dead code (the closure only grows). Fixed. Should-fix applied: fact challenges no longer move theta (theta
had reached 1 from four fact challenges at entries 0-3, before any rule existed); fact check uses the learner's own
"(s, p) in shown" instead of kind; learn records name the suite entry holding the question; rules.txt keeps origin;
rejections by the absolute conflict cap are counted. Corrections to the "Challenge runs" paragraph:
- s1's lower score: cause and effect reversed. s1 judged its last language spent at entry 700 (step b's s1 went on to
  1175 with 11 more rules); fewer rules -> more errors left, not the reverse. Likely reason: the impasse target is the
  noisy teacher answer, never challenged, so impasses on corrupted questions cannot be solved and push the
  failed-in-a-row count to W.
- MAX_CONFLICTS = 3 is absolute: a broad sound rule answering ~80 suite questions meets ~4 leftover corrupted answers
  at 5% and is rejected whatever its support; the cap should scale with support (now counted, not yet changed).
- "Left = could not answer" holds for 79 of 80 in s0. Sleep (73) does not challenge; it judges against uncorrected
  errors.
- Recovery is flattered by the design: a challenge is a free call to an always-right oracle, no cost or limit; at
  theta 1 any rule right once can ask. "All won" is guaranteed (a challenge is lost only through an unsound rule, and
  the strict gate let none in), so the "weaken" half is untestable in this setup: it needs an unsound rule, a fallible
  second look, or a looser gate.
- The three seeds share one noise draw (NOISE_SEED 7, 589 errors); only the learner's randomness varies.
Rerunning with the fixes: NOISE 0.05 with stop (TAG _noise05, overwriting), with NO_STOP (TAG _noise05_nostop), and
the clean control.
Reruns with the review fixes (theta now moved only by answering / learning challenges):
- Stop version (TAG _noise05): numbers identical to before (the L10 bug did not act, drawing had stopped by L8);
  theta still fell 5 -> 1 within the first four rule challenges (all won) and stayed; conflict-cap rejections 0 / 4 / 0.
- No-stop version (TAG _noise05_nostop): L8 / L9 / L10 = 0.88 / 0.85 / 0.67 (s0), 0.77 / 0.76 / 0.65 (s1), 0.89 /
  0.85 / 0.69 (s2), against the clean no-stop step b 0.88 / 0.84 / 0.69, 0.87 / 0.85 / 0.67, 0.87 / 0.84 / 0.65: at or
  near clean level except s1 at L8-L9. Wrong on test 0. Challenges all won: answering 472 / 438 / 473, learning 13 /
  16 / 12, facts 35; teacher errors corrected 520 / 489 / 520 of 589 (88 / 83 / 88%), left 69 / 100 / 69. Wrongful
  gate-offs of sound rules on corrupted answers 1 / 1 / 2; conflict-cap rejections 0 / 11 / 0. 12-15 min a seed.
- Clean control: 0 challenges, theta 5, identical to step b seed 0.

## Entry 44 (2027-01-02 ~03:30): confidence is not a cold number
His words, recorded by Claude from Allen's own words: "I think the challenge is something when it believes itself and
gets different voices. Like our humans experience this kind of diversity every day: sometimes we keep our ideas,
sometimes we change. The process is not just as simple as changing the idea blindly; there will be some reasonings and
learnings behind. For example, if someone is known famous and familiar with the problem, it's more likely to be
convinced until we meet a contradiction. Like before we hit the wall in practice, we can keep a wrong knowledge in our
mind since there is no formal check on it. And overconfidence or underconfidence are both bad in self-development. So
I think it's pretty hard to put a cold number here to represent the model's confidence; it must be things beyond
combined + experience."
(Before this he asked whether only answers or also the process are checked; Claude proposed a process audit: record
each derived fact's premises to rebuild proof trees and compare them with derive.py's. Not yet decided.)

## Entry 45 (2027-01-02 ~04:10): process audit (provisional until review)
His go ("sure, go ahead") for: process audit first, then the multi-source belief structure. taggate.closure now also
records each derived fact's premise keys (known value (o, rule id, premise keys)); reruns of 72 / 73 / 74 seed 0 give
byte-identical rules. 76_process_audit.py replays a run's active rules on the test sets, rebuilds every answer's proof
tree, and compares it with derive.py's proof of the same fact (depth = longest chain from shown facts; size = rule
applications). Output: output/process_audit/<run>.txt (per-level table, rule use, readable proof examples) and .json.
No-stop step b (seeds 0 / 1 / 2), L8-L10 determined non-recall questions:
- Where both provers reach an answer, the learner's proof has the same depth in 64-86% and is shallower in 3-28%,
  deeper in 2-5%; smaller in about 30% at L8-L9. Its rules fold several of derive.py's steps into one (e.g. backward
  SQUARE, and rules mixing UNDO and SIDE).
- Learner-only answers (derive.py's rules do not reach them): L8 607 / 590 / 591, L9 536 / 537 / 528, L10 252 / 236
  / 225; derive-only: L8 35-37, L9 35-39, L10 9-10. The learner proves about 15-20 times as many questions beyond
  derive.py as the reverse. (v0 seed 0 for contrast: learner-only 111 / 126 / 123, derive-only 118 / 114 / 15.)
- Mean proof depth of learner answers at L8-L10: 1.6-1.8 (size 1.9-2.5); at L2-L7 about 1.0-1.1.
- Most used rules at L8-L10: STAYS, SQUARE, A+p1->A, B+p2->A => B+p1->B, UNDO, backward SQUARE; the PAIR-shaped fresh
  rule (r29 in s0) appears inside level-10 proofs (example in the report: a three-step proof chaining backward SQUARE
  twice through a PAIR step).

## Entry 46 (2027-01-02 ~04:40): trust read out from how often it experiments
Design of step 2 agreed ("sounds good, you can move this way"): two teachers with opposite strengths, one teacher per
entry (the learner knows which), experiments as the only ground truth. His questions: does the model know which
teacher is which, and will it derive who is reliable on what? Claude: it knows who speaks, not who is reliable; "what"
should be the learner's own categories (the rule it would prove the question with, or "none"), not topic labels given
to it; evidence is thin, so which questions it tests matters; teacher reliability is updated only by experiments.
His words, recorded by Claude from Allen's own words: "I think we don't need to make the model choose to do the
experiment? Like we can somehow see if the model tends to always do an experiment, or blindly follow if the teacher is
somehow reliable. Like how often the model chooses to do the experiment reflects the level of trust to teachers?"
Adopted: no budget and no rule for when to experiment; a learned propensity per (teacher, own category, agree /
disagree / no own answer), raised when an experiment reveals a teacher error and lowered when it confirms the teacher,
starting at 0.5; the experiment rate is the read-out of trust. The free "second look" of step 75 is removed: only
experiments reveal the truth; without one the learner follows the teacher.
Built 77_taggate_trust.py (provisional, not yet reviewed): two teachers (A: closure-type questions, derive rule SQUARE
/ UNDO, right 98%, other determined questions 70%; B the reverse; recall always right; one teacher per entry, drawn
with TEACH_SEED 11; the question's true type only drives teacher errors, the learner never sees it); experiments are
the only ground truth, no budget, no rule for when; propensity per (teacher, own category = top rule of its own proof
or "none", state = agree / disagree / none) = (useful + 1) / (tried + 2), useful = the experiment showed the teacher
wrong; after an experiment the stored answer is the truth, the own rule is strengthened or gated off; without one it
follows the teacher and does not gate its rule; recall contradictions are seen at once; candidate-rule conflicts are
tested with the (teacher, "candidate", disagree) propensity. NO_STOP on. Smoke test (levels 1-5) ran; full runs,
seeds 0-2, started. decisions.jsonl records every decision with the true type and whether teacher / learner were right
(for analysis only).
Review of the process audit (blind subagent; audit_check.py, sound_check.py in the session scratchpad): the code is
sound and every number in the output reproduces (premises: 0 bad steps, 0 cycles, every leaf shown, all four rule
sets on all 2,000 test entries; 0 wrong derived facts in either prover; no round cap favouring the learner; parsed
rules equal the "on" lines; recount of L8-L10 matches; derive.py's premise-list depth equals its round number).
Corrections to Entry 45:
- must-fix, ranges: over L8-L10 the learner's proof has the same depth in 64.6-91.8%, is shallower in 2.6-32.0% and
  deeper in 3.3-5.6% (Entry 45 said 64-86%, 3-28%, 2-5%); restricted to L8-L9: same 64.6-73.5%, shallower 23.0-32.0%;
- the "15-20x" ratio holds pooled over L8-L10 (16.4 / 16.4 / 17.0 per seed); per level 13.7 (L9) to 26.2 (L10);
- size is tree size (shared sub-proofs counted per use; distinct-application counts barely differ: s0 L8 smaller 257
  vs 258); size depends on premise recording and derive's PAIR / CNT premise counts, so weaker evidence than depth
  (docstring updated);
- the level-10 example: depth 3, 4 rule applications: backward SQUARE twice over a SQUARE, with the PAIR-shaped r29
  feeding the top step (not "through a PAIR step");
- every learner-only answer is an elim question, every derive-only one a derived question; at L10, r11 ranks above
  UNDO in rule use.

## Entry 47 (2027-01-02 ~05:00): overnight plan (he is away 8-10 h)
His words, recorded by Claude from Allen's own words: "I'm going to sleep, should be somewhere around 8-10 hrs before
I get back, you can use the GPU freely. After those tests you can explore the SpikeNN way, leave me a report of what
happened and what's the possible cause? I think I need to read at least some of the reading list tomorrow to have a
better understanding of what we are doing and what's the direction. Actually this script-based experiment can also
serve as the reasoning core to the Spike NN? At least as a reference. If the time is enough, you can also proceed back
to study 06 follow up with those kind of idea and see if we can make the results better."
Plan: (1) finish the two-teacher trust runs (analysis, review, log); (2) spiking exploration with the script learner
as reference: a spiking tag store (one-shot local plasticity, per-episode sparse symbol codes), learned rules run as
spike-coincidence circuits on it (answers compared with the script learner; first-spike latency vs proof depth), the
impasse / regression / gate protocol with a three-factor rule gating rule modules; (3) Study 06 follow-up if time
allows; (4) a report, plus a reading order for the reading list. Stop near 85% of subscription usage.

## Entry 48 (2027-01-02 ~06:30): two teachers: trust is read out, and it matches who is reliable on what (provisional)
77_taggate_trust.py, seeds 0-2 (~17-34 min each), 11,268 teacher decisions each; 78_trust_analysis.py.
- Experiment rate by teacher x true type (the learner never saw the type), L8-L10, seeds 0 / 1 / 2: A-closure 0.13 /
  0.12 / 0.16 (A's true error 0.02), A-other 0.32 / 0.33 / 0.31 (error 0.31), B-closure 0.29 / 0.25 / 0.20 (error
  0.26), B-other 0.06 / 0.09 / 0.13 (error 0.02). Same pattern at L6-L7. The rate follows each teacher's true error
  rate on each type: it learned who is reliable on what, through its own categories (e.g. cell A|none|none
  propensity 0.27-0.30 vs B|none|none 0.03-0.09: questions it cannot answer are mostly the "other" type, A's weak one).
- By state, L8-L10: agree 0.10-0.11, disagree 0.89-0.92, no own answer 0.17-0.20. It learned by itself that
  disagreeing with a teacher is worth a test (no such rule was written); every disagreement (972 / 1,178 / 1,038) was
  a teacher error (its rules are sound), and 89-92% were tested.
- Cost: followed the teacher untested while the teacher was wrong 613 / 486 / 584 times, mostly A on "other"
  questions it could not answer itself (488 / 342 / 379). Mechanism: the propensity is the estimated chance that a test
  shows the teacher wrong, so it tests at about the teacher's error rate (probability matching); with no cost on
  experiments, testing more would pay, but nothing in the design asks it to weigh that.
- Consequence for learning: teacher errors left in the stored answers 604 / 483 / 567; candidate rules rejected by the
  3-conflict cap 2,015 / 345 / 404; test accuracy fell: L8 0.57 / 0.55 / 0.45, L9 0.50 / 0.57 / 0.47, L10 0.26 / 0.50 /
  0.45, with dips at L5-L7 in s0 and s2 (L6 0.83 / 1.00 / 0.96); wrong answers on test 0; 42-61 active rules.
  Experiments 2,212 / 2,308 / 2,368 (about 20% of decisions).
Reading: his read-out works (the experiment rate is a faithful map of trust by teacher and type, and of the value of
disagreement), but calibrated trust is not the same as enough checking: matching the error rate leaves the errors it
does not test in memory, and the strict regression gate then blocks sound rules.
Review of the trust runs (blind subagent; trust_check.py, dec_check.py, cap_probe*.py in the session scratchpad):
every Entry 48 number reproduces; all rules sound; no leak; probability matching confirmed (sum of 1 - p over
teacher-wrong decisions predicts 622 / 487 / 593 untested errors vs 613 / 486 / 584 observed). Must-fix and
corrections:
- Bug (75's judge, exposed in 77): a candidate rule was blamed for every answered question differing from the stored
  answer, including disagreements the current rules already had; in 77 untested disagreements persist, so every broad
  rule picked them up; one rejection then banned the rule for good (tried). s0, L1-L8: 1,964 of 1,965 cap rejections
  were sound rules, 4,414 of their 7,856 conflicts old disagreements; the general STAYS rule was rejected at entry 231
  and banned (s0's L6 stays 0.83); s2's UNDO rejected at entry 132 with one old conflict (L5 0.92). So "the strict gate
  blocks sound rules" holds, but the cause is largely this blame plus the ban, not only under-checking. Fixed in 75:
  a conflict counts only where the candidate changes the answer; conflict / support rejections no longer ban.
- "It learned who is reliable on what" overstated it. Within a state the experiment rate ignores the teacher (agree
  ~0.1, disagree ~0.9 for both teachers and both types). The per-type pattern comes from (a) disagreement, which means
  the teacher is wrong whichever teacher it is (its rules are sound), and (b) the "no own answer" cell, keyed by
  teacher only and ~99% other-type questions at L8-L10; on closure questions it cannot answer it tests the wrong
  teacher more (A 0.33 / 0.34 / 0.23 vs A's error 0.00-0.02; B 0.05 / 0.09 / 0.17 vs B's error 0.23-0.25). The
  analyst's grouping matches the learner's categories by construction (closure questions are those its early SQUARE /
  UNDO rules answer). The agree / disagree split was given in the cell key; only its value was learned.
- theta stays at THETA0 = 5 in 77 (support >= 5 per conflict still applies; this blocked s2's L5 rule); unfixed
  questions are skipped in 77's teacher step; ~500 agree-tests per seed found nothing; keying cells by rule id
  splits the evidence (new rules start at 0.5); experiments counter includes learning tests (decisions.jsonl: 2,203 /
  2,305 / 2,351).
Reading for him: trust "about what" needs a representation of the "what" that reaches beyond its own competence;
questions it cannot prove all fall into one "none" bucket, so it cannot tell whose weak topic they are.
Rerunning 77 with the fix (seeds 0-2).

## Entry 49 (2027-01-02 ~07:30): spiking exploration S1, S1b, S2 (provisional until review)
S1 (80_snn_binding.py): LIF core (600 E / 150 I), Poisson token inputs, a per-episode fast STDP tag on E->E, a slow
local readout to one output neuron per stone token; FIXED (one world) vs FRESH (new world and tokens per episode).
Getting a working readout took four tries, each logged in the docstring: teacher current + STDP (weights flattened),
covariance rule (untaught outputs won), ReSuMe-like (desired - actual) x pre trace (Ponulak 2005) (outputs now pick
episode tokens). Result: FIXED recall 0.50, inferred 0.00; FRESH near 0. An offline linear probe on core spike counts
(analysis only) gave the same ceiling: FIXED recall 0.49 / inferred 0.00; FRESH 0.05 / 0.06. So the limit is the
representation, not the readout rule: the query (A + q) drives roughly the sum of A's and q's patterns, with no
conjunctive (mixed-selectivity) code, and the per-episode STDP tag did not bring the answer back. Also found and fixed
a bug of Claude's: FIXED training alternated two levels, i.e. two different worlds.
S1b (81_snn_conj.py): tests that cause. A fixed conjunction layer (each neuron needs one stone token AND one potion
token; every pair covered ~3 times), an answer layer with a fixed sparse code per stone token driven only in the
outcome phase of a fact (a phase gate), a one-shot local tag conj -> answer, a ReSuMe-like readout. First settings:
answer layer hardly fired (F max 0.03); stronger drive: recall decoded from the answer layer 0.44 (chance 0.125);
trace 10 ms, tag rate 0.8, 30 ms gap between facts: recall 0.80 decoded, 0.74 by the learned readout (640 episodes);
inferred questions: the answer layer is silent 100% of the time (the hidden move was never written; nothing in the
network derives it). Final two-seed runs (3,200 episodes) running.
S2 (82_snn_hybrid.py): the script learner as reasoning core on the spiking memory (his idea): facts written into the
S1b tag, all 48 pairs asked, recalled facts fed to the no-stop step-b s0 rules. Smoke test (8 entries per level):
memory recalls shown facts right 0.763, wrong 0.000, missed 0.237; pairs never shown stay silent 1.000 (no false
memories). With rules: L1-L7 0.94-1.00 on recalled facts (vs 1.00 on true facts: the rules re-derive forgotten facts),
L8 0.53 vs 0.94, L9 0.64 vs 0.88, L10 0.43 vs 0.65; wrong answers 0 (memory errors are omissions only, rules are
sound); unknowns kept 1.00. Full run (64 entries per level) running.
Trust rerun with the blame fix alone (TAG _fix): seeds 0 and 2 stalled at L6 (entry ~230, >25 min): the general STAYS
rule now met more than 3 genuine conflicts (stored teacher errors on stay questions, A is 70% there), was rejected,
no longer banned, and was drawn and fully re-checked at every impasse without ever passing. Stopped by Claude (its own
processes). Seed 1 left to finish as a reference. 75 changed again: the conflict bound scales with support (accept
only if support >= theta x conflicts; hard stop at MAX_CONFLICTS 50, was a fixed 3) and a rejected candidate cools
down for 25 entries instead of a permanent ban or none. Rerunning all three seeds (TAG _fix2).
S2 full run (64 entries per level, rules of no-stop step b s0): memory recalls shown facts right 0.782, wrong 0.001,
missed 0.218; pairs never shown silent 0.999, false 0.001. Rules on recalled facts vs true facts: L1-L3 0.99-1.00,
L4 0.957, L5 0.932, L6 0.982, L7 0.957 (true 0.998-1.000); L8 0.648 vs 0.910, L9 0.619 vs 0.836, L10 0.414 vs 0.710;
wrong answers 1 (L5), 3 (L6), 3 (L9) from the rare false memories (the "never wrong" property holds only with a
memory that makes no false recalls); unknowns kept 1.00. Dense levels: the rules rebuild most forgotten facts.

## Entry 50 (2027-01-02 ~08:30): Study 06 follow-up, step 6 (exploratory, in the s06f worktree, committed locally)
His overnight request included going back to Study 06 "with those kinds of ideas". Measured, at $0 and with no model:
does the v5 library's code know when it does not know (Study 08's "unknown" routing / self-record)? Script
studies/06-harness-coverage/followup/step6/self_record.py (branch study-06-followup, commit local, not pushed).
On the 46 test instances (code alone 34 right, 12 wrong): near-miss people = meet all but one condition under the
library's reading. Flag U (an unparsed clause mentions a near-miss or answer person) fires on all 46 instances
(right and wrong alike; ~10 people per instance): no information on its own. Flag Q (a near-miss person passes when a
qualifier requirement the training documents could not settle is relaxed: `genuinely`, `currently` on the evening
course) fires on 0 of 34 right instances and 7 of 12 wrong ones; it covers 8 of the 14 missed people; a cascade on Q
would send 0.67 people per wrong instance and none on right ones. Missed people 14 (12 of them near-miss); U or Q
covers 10. Caveat (important): the two qualifiers were identified by Study 06 after seeing its step-5 errors, so Q is
hindsight: it shows that knowing which readings are unsettled pinpoints the errors, not that the library can find
those readings itself. A fair version would list, from the four training documents alone, the qualifiers never seen
contrasted (present in one reading and absent in the other within the labelled data).
Study 06 step 6b (unsettled.py): the fair flag. From the four training documents alone, each of the six qualifier
requirements in v5's condition code is tested by the people who meet every query condition only when that qualifier
is dropped: `this-year` (volunteering) confirmed (0 in / 3 not in the answer), `as the teacher` confirmed (0 / 2),
`during the evening` confirmed (0 / 1); `this year` (taught), `currently` (evening course), `genuinely` untested (no
such person in any training document). The untested set contains both qualifiers Study 06 named after seeing its
errors, plus one. Fair flag Q' (near-miss people passing when only the untested qualifiers are dropped): wrong
instances flagged 7 / 12, right 0 / 34, missed people covered 8 / 14, 0.17 people sent per instance (8 in all);
instances whose misses are all covered: 6 -> upper bound 40 / 46.
Step 6c (cascade.py): the 8 flagged people, each with the clauses behind the failing condition and the condition
sentence, sent to claude-sonnet-5-6 over the Messages API (clean context, effort low, one-word answer): all 8 "yes";
cascade 40 / 46 (code alone 34 / 46; step 5's best arm with a model in every session 36 / 46); 839 input / 158 output
tokens, ~$0.003. Caveat: all 8 flagged people are in the gold answer, so "always yes" would score the same: this
measures the flag (no false alarms), not the model's judgement. Remaining errors: the 6 instances step 5 listed
(00005, 00006, 00011 partly, 00013, 00022, 00023 pattern) need other kinds of flags (unparsed clauses, not readings).
Commits in G:/PhD-Prototype-s06f, branch study-06-followup: 0364681 and the next; not pushed (his call).
S1b final runs (3,200 episodes, seeds 0 / 1, readout rate 0.1): recall decoded from the answer layer 0.78-0.80 all
through; the learned readout peaked at 0.75 (640 episodes) and drifted down to 0.05 / 0.08; inferred silent 100%.
Readout rate 0.01 (seed 5): slower, then stable: 0.36 at 1,280, 0.80 at 1,920, 0.78-0.79 to 3,200 episodes, equal to
the answer-layer decoding, i.e. the memory's own ceiling. The drift was a too-high rate, not a flaw of the rule.
Review of S1 / S1b / S2 and Study 06 step 6 (blind subagent; rv_*.py in the session scratchpad). Corrections:
- Must-fix, S1's cause was wrong. With the tag off (ETA_F 0) the FIXED probe scores recall 1.00 and inferred 1.00;
  with the tag on the core runs away (E cells 318 Hz near the 333 Hz refractory ceiling, 95.5% active, mean F 0.46 of
  0.6). The FIXED world has 8 questions and 3 of the 6 shown answers are one token; the probe predicted that token 504
  of 512 times, so 0.50 was "always the most common answer", not a ceiling. The runaway recurrent tag erased the
  input; it was not shown to be a missing conjunctive code. Claude's follow-up (snn_probe_eta.py, scratchpad): FRESH
  with a weak, non-runaway tag (ETA_F 0, 0.002, 0.01) still scores recall 0.06-0.09, inferred 0.04-0.06: in S1's
  recurrent architecture the one-shot tag gives no retrievable memory even without runaway, while S1b's gives 0.78.
  S1b changed three things at once (conjunction layer, phase gate, separate answer layer), so which one is needed is
  not isolated.
- S1b's learned readout collapse (0.75 -> 0.05 / 0.08) was at ETA_W 0.1, not stated in Entry 49; the rate-0.01 rerun
  (logged above) is stable at 0.78-0.79.
- "Inferred: answer layer silent 100%" follows from the construction (the hidden pair is never presented; conj cells
  with one token fired 0 of 29,184 cell-windows; both tokens 100%): a sanity check, not a finding. Only crosstalk could
  answer, seen as 12 false recalls in 18,138 unshown pairs in S2.
- S2 recalls with the fixed token codes as a clean-up decoder (not the learned readout); stated in its docstring, now
  here too. S2 reproduced exactly; all 7 wrong answers lie in 3 entries with false recalls (0 with true recalls only).
- Traceability: S1 FRESH "near 0" has no saved output; the probes live in the session scratchpad; S1b JSONs do not
  record T_G / TAU_PRE (30 / 10 ms, set by environment). Each pair is covered exactly 3 times.
- Study 06 flag U matched surnames only, and every person shares a surname with ~7 others. Full-name matching: U fires
  on 25 / 46 (wrong 7 / 12, right 18 / 34), ~1.2 people per instance; U or Q still covers the same 10 missed people.
  Q' verdicts recomputed independently (`genuinely`, `currently` untested); Q' flags the same 8 people as the
  hindsight Q; prompts carry only name, condition and clauses; 34 -> 40 verified (00011 still misses P-149).
Trust reruns with the 75 fixes (blame only changed answers, cooldown, conflict bound scaled by support; TAG _fix2):
L8 / L9 / L10 = 0.88 / 0.84 / 0.65 (s0), 0.87 / 0.84 / 0.66 (s1), 0.87 / 0.84 / 0.65 (s2): back to the clean no-stop
level; wrong 0; teacher errors left stored 311 / 299 / 316 (was 604 / 483 / 567); followed-wrong 343 / 364 / 381; the
experiment-rate pattern is unchanged (disagree ~0.90-0.92, agree ~0.09-0.10; A-other 0.33-0.34 vs error 0.31). So the
earlier collapse came mostly from the blame bug, the permanent ban and the fixed cap, not from probability matching:
with support-scaled acceptance, sound rules get in despite ~300 stored teacher errors. (Seed 1 of the intermediate
_fix run, blame fix only: L8-L10 0.57 / 0.58 / 0.52.)
