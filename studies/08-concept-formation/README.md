# Study 08: Does a Network Form the Hidden Cube of Alchemy from Arbitrary Symbols?

Work in progress, light CPU trials, not peer reviewed. Zili Luo, with Claude Code (Anthropic) writing and running the code under his direction. The full plan, the decisions behind it and the discussion notes are in [PLAN.md](PLAN.md); every number below is printed by a script in this folder and saved under `output/`.

## The question

Alchemy's chemistries (Wang et al. 2021, [arXiv 2102.02926](https://arxiv.org/abs/2102.02926)) share one hidden structure: 8 stones sit on the corners of a cube and each potion moves a stone one step along one axis. Here every symbol is arbitrary and redrawn in every episode (8 of 24 stone tokens, 6 of 16 potion tokens, optional reward tokens), so nothing about a single chemistry can be stored in the weights. A network sees experiments (stone, potion, resulting stone) one at a time and is asked, after every event, what any (stone, potion) would give. It is trained on true outcomes only, never told "unknown".

The aim is to show that a latent state space forms inside the network: above all the cube, found and counted inside the network rather than assumed.

An exact oracle (all 4,838,400 worlds consistent with what has been shown) says after every event which answers are certain and which are still open, so the networks can be scored against the best possible answer.

## Results so far (held-out episodes; one seed each)

| Network (about 0.9M parameters) | Recall of a shown experiment | Answers fixed by the rules | Open questions (best possible 0.493) | All (guess 0.500, best 0.675) |
|---|---|---|---|---|
| Spreading activation, 32 nodes, 90 min | 0.509 | 0.603 | 0.461 | 0.500 |
| Same, easy start, 20 min | 0.736 | 0.595 | 0.460 | 0.526 |
| Attention (transformer), 90 min | **1.000** | **0.713** | 0.466 | **0.591** |

"Guess" = always "nothing happens", which is right about half the time. Main points:

- The spreading-activation network learned only that guess; attention learned recall at once and part of the rules. Both answer open questions with about the oracle's uncertainty (attention: confidence 0.80 where the oracle is certain, 0.49 where it is open), without being taught to abstain.
- The START token (position 0, "nothing shown yet") works as an attention sink: one decoder head looks at the matching event for recall (0.96) and at START for questions about unseen stones (1.00).
- **After 90 minutes the cube is not there yet** (see the 10-hour run below). The world implied by the attention network's 48 answers forms the cube graph in 0.2% of late steps (oracle: 96%), and the geometry of its memory adds little beyond what co-occurrence in events gives for free. It answers question by question with local rules.
- Concept probes: which stones have appeared is decodable; potion opposites are not; stone distance only faintly.

### Longer training: the cube starts to form (10 hours, fresh data)

The same attention network trained for 10 hours on fresh episodes (18.2M episodes, none repeated; the 90-minute run saw 2.4M). Share of late steps (17 or more events) whose 48 implied answers form the cube graph, and whose 48 answers are all right. With at most 20 experiments shown, at least 28 of the 48 must be inferred, so "all right" means the rest of the cube was filled in.

| Snapshot | Forms the cube graph | All 48 right |
|---|---|---|
| 1 h | 0.004 | 0.000 |
| 3 h | 0.130 | 0.061 |
| 5 h | 0.289 | 0.150 |
| 8 h | 0.434 | 0.273 |
| 10 h | 0.430 | 0.315 |
| 18 h (continued, new episodes) | 0.492 | 0.395 |
| 20 h (continued, new episodes) | 0.501 | **0.399** |
| Oracle's most likely world | 0.961 | 0.866 |
| Copy-only rule | 0.000 | 0.000 |

- The rise is steady (about 3 points an hour) over the first 10 hours, not a sudden jump. The continuation (10 more hours from the 10-hour weights, new episodes, fresh optimiser state) gains most of its ground early and then flattens: 0.395 by 18 h, 0.399 at 20 h. Accuracy on certain answers 0.81 → 0.91 (10 h) → 0.92 (20 h); open questions still at the oracle's uncertainty.
- At 20 hours, stone vectors are still barely cube-like (Spearman 0.42, as at 10 h); same-axis potions 0.955 vs 0.772.
- In the memory geometry, potions on the same axis are pushed apart (cosine distance 0.94 vs 0.76 for other pairs; untrained 0.86 vs 0.80), but stone vectors are barely more cube-like than untrained (Spearman 0.42 vs 0.31). The cube shows in the answers before it shows as a shape in memory.
- The grokking attempt (fixed set of 50,048 episodes, weight decay 1.0) failed as a setup: its training loss stayed at 1.64, worse than the fresh run's 1.34, so it never memorised and the cube score stayed 0. This says nothing yet about grokking.

- Three more grokking attempts, 12 hours each, all memorised their fixed set and none generalised: 10,112 episodes with weight decay 0.1 (training loss 0.38, held-out TV 0.46), and with Grokfast (gradient filter, Lee et al. 2024) 1,024 episodes (0.10, 0.54) and 128 episodes (0.03, 0.64). The smaller the set, the faster it memorises and the worse it does on new episodes (fresh-data run at 20 h: TV 0.11).

### Where it misses, and what is inside (20-hour network)

Every rule-fixed question not shown is labelled by the fewest shown experiments that already fix its answer (checked exactly over all worlds; `17_miss_depth.py`):

| Rule-fixed question needs | n | 90 min | 10 h | 20 h |
|---|---|---|---|---|
| 1 experiment | 9,846 | 1.000 | 1.000 | 1.000 |
| 2 experiments | 6,590 | 0.998 | 0.998 | 0.999 |
| 3 or more | 25,428 | 0.571 | 0.825 | 0.850 |
| experiments plus reward events | 3,694 | 0.424 | 0.502 | 0.531 |

- What one or two experiments fix is answered perfectly already at 90 minutes. All the growth over 20 hours is in answers that need three or more experiments combined, and every remaining miss is there (69%) or in answers that need the reward events (31%). Using rewards, which only makes sense through a stone's place on the cube (its level), is barely learned.
- Where the extra loss over the oracle sits at 20 h: open questions 82%, three-or-more 13%, rewards 5.5%. Most of the remaining training signal is in how it spreads probability over the outcomes still possible, which also depends on the whole picture.
- Edge alignment (`18_directions.py`): if stones are held as cube corners, the vector steps between stones one potion apart point the same way along each axis. In memory (the encoder) the 20-hour network scores 0.18, the untrained one already 0.13 (co-occurrence with the same potions), a wrong cube 0.00. In the decoder it grows with training (0.25, 0.30), and at the answer stage reaches 0.53, but correct answers alone produce 0.56 there. The axis directions are not shared across episodes (no more than for a wrong cube).
- Reading so far: short inferences are learned exactly and first, long chains slowly, and a cube shape appears where answers are formed, not in memory.
- Causal edit (`19_causal_edit.py`): move a stone's state in decoder layer 1 by the axis step measured on the OTHER edges of that axis, run the rest of the network, and count how many of its 6 answers become its neighbour's. 20 h: 0.38, against 0.28 with no edit and 0.26 for a step from a wrong cube (the stone's own edge step, the upper bound: 0.73). 90 min: 0.20 for all three. A weak but causal cube code forms in the decoder with training; it is built per episode, not reused across episodes.

### Unexpected concepts: features with no name carry the cube (20-hour network, decoder layer 1)

Zili Luo's concept-space idea, steps 1-2 (PLAN.md): a hand-made dictionary of concepts, a sparse autoencoder (`20_concept_dictionary.py`; 1,024 features, 303 in use, about 10 active per vector, 88% of the variance), and each feature matched to a concept if the concept holds on at least 90% of its firing (`21_feature_meaning.py`; task concepts, symbol identity, the network's own predicted answer, and every AND of two):

| Group | Features | What they mean |
|---|---|---|
| symbol | 73 | 53 name the query stone's token (precision 1.00, all 24 tokens covered); 20 an answer token or a pair of tokens. None names a potion token |
| "fixed" | 83 | the answer is fixed, not tied to any answer token |
| other task concepts | 34 | e.g. shown and the stone stays; potion not yet seen |
| unexplained | 113 | nothing in the dictionary reaches 0.9 (one, feature 884, reaches 0.86 for "open and potion seen"; the rest 0.15 or less) |

Which group carries the cube (`22_where_is_the_cube.py`):

| Group | Edge alignment, true / wrong cube | Inferred accuracy without it | Shown accuracy without it |
|---|---|---|---|
| all features kept (reference) | 0.14 / 0.00 | 0.805 | 0.999 |
| symbol | 0.03 / 0.00 | 0.539 | 0.826 |
| "fixed" | 0.31 / 0.00 | 0.732 | 0.779 |
| other task concepts | 0.12 / 0.00 | 0.797 | 0.989 |
| **unexplained** | **0.40 / 0.00** | **0.598** | 0.994 |

- The features the dictionary cannot name hold the strongest cube alignment (0.40, wrong cube 0.00). Removing them costs 21 points on rule-fixed unseen answers while recall stays at 0.994. Size control (`24_combination_checks.py`): removing 113 random non-symbol features costs about as much on inference (0.654, range of 10 draws 0.636-0.667) but also hurts recall (0.900). So most of the 21 points is the number of features removed; what is specific to the unexplained group is that it takes inference down a little further (0.598, below every random draw) while leaving recall intact.
- The "fixed" features are the recall machinery: without them, shown answers drop to 0.78.
- The SAE itself loses some information (inferred 0.878 unedited, 0.805 rebuilt from all features), so knock-outs are compared with 0.805. One seed, one SAE, one layer.

A second SAE (2,048 features, another seed; `--tag _2048`) uses 259 features (first: 303) and gives the same picture: 56 symbol, 71 "fixed", 27 other task, 105 unexplained (37% of activity); edge alignment unexplained 0.41 / 0.00, fixed 0.32; knock-out inferred 0.599 without unexplained, shown 0.761 without fixed. About 260-300 features is what this layer uses, not a setting of the dictionary.

Is the cube in how the unexplained features combine? (`24_combination_checks.py`)
- Moving a stone one cube step through the features (the axis step of the other edges, as in `19_causal_edit.py`): all features 0.336, unexplained only 0.292, fixed only 0.294, against no edit 0.281 and a wrong cube 0.26 (group steps scaled to the same size). The unexplained features line up with the cube but carry little of its causal effect on their own; the causal cube step is spread across groups and partly in what the SAE does not rebuild (raw-state edit: 0.375).
- The axis directions are not shared across episodes: overlap of two episodes' 3-d axis subspaces, unexplained features 0.069 true vs 0.056 wrong cube (all features 0.067 vs 0.062). The cube is rebuilt per episode.

Do the named features do what their names say? Steering (`23_feature_steering.py`): edit the layer-1 state through the features (as a delta, so what the SAE cannot rebuild is kept) and let the rest of the network answer.

| Edit | Questions | Answers equal to the network's own answers for stone B / for a control stone C / unchanged |
|---|---|---|
| none | all | 0.06 / 0.06 / 1.00 |
| stone A's symbol features off, stone B's on | all | **0.66** / 0.07 / 0.32 |
| same | open | **0.85** / 0.03 / 0.11 |
| same | shown | 0.26 / 0.12 / **0.80** |
| stone A's symbol features off, nothing on | all | 0.10 / 0.10 / 0.71 |

- The stone-symbol features are used, not just present: swap them and the network answers about the other stone, most clearly on open questions. Questions already shown mostly keep their own answer (0.80): by layer 1 the shown outcome has already been looked up and is held elsewhere (the "fixed" features), so recall does not depend on the symbol any more.
- Layer 1 has no potion-symbol feature at all, so the potion swap edits nothing. How the potion is carried here is not yet known.
- "Fixed" features: switching the group off drops confidence on shown questions from 1.00 to 0.84 and accuracy to 0.83 (a same-size random group: 0.99 / 1.00). Adding their average direction raises confidence on open questions only a little (0.485 to 0.535; control 0.480). They are needed for recall; their average alone does not make the network believe it knows.
- One feature at a time (each of the 230 non-symbol features pushed to twice its mean activation, 60 episodes, late steps): no single feature does a recognisable cube move. The unexplained features change 3.3% of answers (median), the same as random directions of the same size (3.0%); among changed answers, the share still legal (the query stone or one cube step from it) is 0.70 for unexplained features, 0.63-0.82 for random directions; level up and down are balanced. This fits the earlier finding that the cube's axes are rebuilt per episode: a fixed feature cannot mean "move along axis 2" when the axes are relabelled every episode, so the cube lives in how the unexplained features combine within an episode, not in any one of them.

### Is the network just "same potion, same stone" lookups? A hand-written solver

`27_lookup_solver.py` writes Zili Luo's reading of the attention look as fixed rules, with no cube and no coordinates: recall; a potion never moves a stone it has just produced (x + p -> y gives y + p -> y); partner potions (p moved x -> y and q moved y -> x, so q undoes p, giving b + q -> a and a + q -> a for every move a + p -> b); otherwise "the stone stays". Rewards ignored. Probe set, all steps, against the oracle and the 20-hour network:

| | Shown | Fixed, not shown | Open (answer possible) |
|---|---|---|---|
| Rules close | 1.000 | 0.257 | 0 |
| Rules + "stays" default, accuracy | 1.000 | 0.626 | 0.948 |
| Network, accuracy | 1.000 | 0.878 | 0.977 |

- On the 33,869 rule-fixed questions the rules do not close, the network is right 0.836; the "stays" default 0.497. The solver makes the same mistake as the network on only 0.375 of the network's misses.
- So the network does much more than these lookups. With `17_miss_depth.py`: it is right on all questions one or two facts fix (1.000 / 0.999), which is where simple rules live (36% of rule-fixed questions), and on 0.85 of those that need three or more facts combined. The heads look like lookups by eye, but they read encoder states, and after 3 encoder layers each event's state has already looked at earlier events: the combining likely happens there, before the question reads. Not yet checked.

### Where facts are combined: encoder vs decoder

`28_encoder_mixing.py`: in the trained 20-hour network, encoder events are stopped from attending to each other (each sees only itself and START), in one layer or all; every probe question is rerun, split by how many shown experiments fix its answer (labels as in `17_miss_depth.py`, cached).

| Encoder | Shown | 1 fact | 2 facts | 3+ facts | + rewards | Open |
|---|---|---|---|---|---|---|
| unedited | 1.000 | 1.000 | 0.999 | 0.850 | 0.531 | 0.977 |
| no mixing in layer 1 | 0.999 | 1.000 | 0.983 | 0.553 | 0.422 | 0.958 |
| no mixing in layer 2 | 0.999 | 1.000 | 0.992 | 0.677 | 0.454 | 0.966 |
| no mixing in layer 3 | 1.000 | 1.000 | 0.998 | 0.755 | 0.483 | 0.972 |
| no mixing in any layer | 1.000 | 1.000 | 0.998 | **0.459** | 0.403 | 0.952 |

- A division of labour: with every event left as a single fact, the decoder alone still gets recall, 1-fact and 2-fact answers (0.998), so reading two events and combining them happens in the decoder. Answers that need three or more facts fall from 0.85 to 0.46 (about guessing level), so chaining beyond two facts is done by events attending to earlier events in the encoder, most of it in encoder layer 1.
- Caveat: switching mixing off feeds later layers inputs they never saw in training, so the drops show which parts are needed, not a clean split of the work.

### One head at a time: a small circuit

`30_head_knockout.py`: each of the 20 heads removed on its own (zero-ablation of its output columns), every probe question rerun, accuracy by how many facts fix the answer.

| Removed head | Shown | 1 fact | 2 facts | 3+ facts | + rewards |
|---|---|---|---|---|---|
| none | 1.000 | 1.000 | 0.999 | 0.850 | 0.531 |
| encoder L1 H1 | 0.996 | 1.000 | 0.983 | **0.486** | 0.397 |
| encoder L1 H3 | 1.000 | 1.000 | 0.998 | 0.693 | 0.496 |
| decoder L1 H2 ("same potion" in the attention look) | 0.733 | 0.963 | **0.553** | **0.385** | 0.366 |
| decoder L1 H3 ("same experiment") | **0.529** | **0.696** | 0.999 | 0.831 | 0.515 |
| decoder L2 H2 | 1.000 | 1.000 | 0.887 | 0.770 | 0.517 |
| encoder L2 H2 (moved most in training) | 1.000 | 1.000 | 0.999 | 0.844 | 0.529 |
| each of the other 13 | >= 0.996 | >= 0.999 | >= 0.992 | 0.69-0.82 | 0.44-0.52 |

- Three heads do most of the work. Decoder L1 H3 is recall (and the one-fact step that reads a related shown experiment). Decoder L1 H2 is needed for everything inferred. Encoder L1 H1 alone carries nearly all of the encoder's chaining: without it 3+-fact answers fall to 0.486, close to the 0.459 with no encoder mixing at all (`28_encoder_mixing.py`).
- How much a head's weights moved in training does not say how much it matters: encoder L2 H2 moved most (211x its start) and removing it changes almost nothing; encoder L1 H3 moved least (6x) and removing it costs 16 points on 3+-fact answers.
- Zero-ablation feeds later layers inputs they never saw, so these are upper bounds on each head's role.

What the encoder layer-1 heads select (`31_what_heads_select.py`; every experiment event in the probe set, attention summed by the relation of each earlier event to it; lift = mass over what uniform attention would give):

| Head | Moved events: selects | Stayed events ("nothing happens"): selects |
|---|---|---|
| H0 | the event whose result is this event's start stone (2.3x), same start stone (1.7x) | rests on START (0.91) |
| **H1** (the chaining head) | **same potion** (3.2x), nothing else | **same potion** (4.0x) |
| H2 | same start stone (3.2x) | same stone (4.2x) |
| H3 | spread thinly over everything (0.4x each) | the same |

- All four heads put 60-90% of their weight on START; rewards and the hidden partner potion get almost nothing.
- So the chaining head is a "same potion" head among the events: each event gathers the earlier uses of its own potion, building a summary of what that potion does to other stones. A question that later reads one event of potion p then reads the whole profile of p. The network does "same potion" twice: among events (encoder L1 H1) and from the question (decoder L1 H2).
- H3 is diffuse yet costs 16 points on 3+-fact answers when removed (`30_head_knockout.py`); a spread-out head acts like an average over all events, which may serve as a count. Not checked.

### Same architecture, two paths: the 20-hour network vs grok2, by their weights

`29_weight_compare.py`: both started from the same seed-0 weights (rebuilt; grok2 is clearly closer to it than to a seed-1 start, 110 vs 131), so each run's change can be measured block by block and head by head (`output/stage_a/inside/29_weight_compare_20h_vs_grok2.txt`).

- Size: the 20-hour run's weights grew to 4.2 times the start (norm 433 vs 102; no weight decay); grok2's stayed at the start's size (94; weight decay 0.1).
- The changes are unrelated: cosine between the two runs' changes 0.02-0.19 per block (encoder and decoder layers 0.02-0.05). The one exception is the token embeddings (0.98), but there both runs simply shrank the random start (78 -> 16 and 14): symbols mean nothing across episodes, so both learned to discount them.
- Focus: the 20-hour run's changes use fewer directions (effective rank 39-93 per block) than grok2's (86-106, close to the maximum): a focused change against a spread-out one, as memorising many separate episodes would need.
- Heads: in the 20-hour run the heads moved very unequally (query-key change 5x to 211x the start): a few barely changed (encoder L1 H3, decoder L1 H0 and H1), one changed most (encoder L2 H2, 211x). In grok2 every head moved about the same (3-4x): no head specialised. The only head both runs share to some degree is decoder L1 H3, the "same experiment" (recall) head (cosine 0.25 raw, 0.20 change); everything else is near 0.
- Stone embeddings: grok2's token-to-token geometry is still mostly the random start (correlation 0.77); the 20-hour run's is reorganised (0.24) and unlike grok2's (0.14).

### A reasoner with the concept: the same task given to a language model

`26_llm_subject.py`: the task in neutral words (made-up names for objects, operators and tags, redrawn per world; no task words), 3 fully shown example worlds, then 2 probe-set episodes at their last step with 24 questions (4 shown, 12 closed but not shown, 8 open). The model (a Claude Opus 5.5 subagent, no tools) says closed or open, gives the result or every possible result, and states the rules. Prompt, key, answers and score in `output/stage_a/llm_subject/`.

| | Closed/open call right | Closed: answer right | Open: possible set exact |
|---|---|---|---|
| Language model | 24 / 24 | 12 / 12 | 8 / 8 |
| 20-hour network (top answer) | (no such output) | 10 / 12 (mean confidence 0.78) | top answer possible in 6 / 8 |

- Its stated rule: "The 8 objects are the corners of a cube, so each object is a 3-bit coordinate. The 6 operators form 3 complementary pairs. Each operator sets one coordinate to a fixed value..." It also worked out the tags (opposite corners unique, their neighbours sharing a tag) and counted the layouts still consistent (4 in world 1, 2 in world 2). Where the oracle's outcome probabilities are unequal (0.75 / 0.25), its "likely" pick is the oracle's more probable outcome in 3 of 3; the true outcome happened to be the less probable one each time.
- Leak check (`output/stage_a/llm_subject/isolated/`): three fresh runs of the same model in an empty folder with no tools, no project files and a plain system prompt, each asked at the end whether the puzzle reminds it of any benchmark, game or paper. All three: 24/24 again, the cube named, and no recognition ("None specifically ... loosely like ARC-style rule induction"). A separate fresh run asked directly about DeepMind's Alchemy described its cube chemistry correctly. So the model knows Alchemy, but the neutral wording did not call it up, as far as its own report goes (a self-report cannot rule out an unnoticed influence).
- So a reasoner that has the concept names the cube from three examples and then uses it as a tool, exactly; the network, after 20 hours, answers most questions but never builds that tool. Caveats: one model, one prompt, two test worlds; the model may know cube-shaped puzzles from its training, which is the point of the comparison rather than a flaw, but it means this does not show learning from scratch.

## Brain-area plan, step 1: a fast-mapping memory in place of attention (2026-12-24)

Zili Luo's order after the reading list (PLAN.md, "Discussion notes, 2026-12-24"): prove each new part trainable before adding the next, starting with fast mapping. `model_fw.py` writes every event once into a fixed-size fast-weight memory (cleared each episode). A question reads the memory, not the event history. Two write rules: Hebbian (`M += beta v k^T`) and delta (`M += beta (v - M k) k^T`), one read. Same event embedding, question interface, data and probe set as the transformer. 0.39M parameters (transformer 0.92M).

Runs (`03_train.py --arch fw-hebb | fw-delta | tf`):
- Seed 0: 30 min on CPU, the three side by side.
- Seed 2: 4,500 steps each on the RX 9070 XT (`--device cuda:1 --batches 4500`), side by side.
- Seed 1: 30 min on CPU, but other load slowed the runs unequally (fw 2,355-2,581 steps, tf 3,679). Rerun on the GPU with 4,500 steps.

Steps reached: seed 0 fw-hebb 4,384 / fw-delta 3,979 / tf 4,779; seed 2 4,500 each. Outputs in `output/stage_a/step1/`.

Accuracy on the probe set (`06_accuracy.py`):

| Run | Recall (shown) | Rule-fixed, not shown | Open |
|---|---|---|---|
| fw-hebb s0 / s2 | 0.998 / 0.996 | 0.617 / 0.644 | 0.461 / 0.463 |
| fw-delta s0 / s2 | 0.991 / 0.996 | 0.635 / 0.651 | 0.461 / 0.463 |
| tf s0 / s2 | 0.997 / 0.998 | 0.626 / 0.612 | 0.460 / 0.459 |
| fw-hebb, fw-delta s1 (CPU and GPU rerun) | 0.509 | 0.60 | 0.461 |
| "nothing happens" guess | 0.509 | 0.603 | 0.461 |

By how many shown facts fix the answer (`17_miss_depth.py`, seeds 0 / 2):

| Run | 1 fact | 2 facts | 3+ facts | + rewards |
|---|---|---|---|---|
| fw-hebb | 1.000 / 1.000 | 0.900 / 0.940 | 0.426 / 0.463 | 0.404 / 0.412 |
| fw-delta | 0.999 / 1.000 | 0.946 / 0.962 | 0.446 / 0.473 | 0.413 / 0.385 |
| tf | 1.000 / 1.000 | 0.951 / 0.923 | 0.431 / 0.414 | 0.389 / 0.381 |

- **Gate passed for seeds 0 and 2.** Recall 0.99-1.00, as attention does. The spreading-activation network got 0.51 here. One-fact answers are exact, and two-fact answers are 0.90-0.96, about where the transformer is at this budget.
- Three or more facts: all three networks sit near guessing (0.41-0.47) after about 4,500 steps. The 20-hour transformer reached 0.85 on 3+ facts, so these runs are early. The memory models are 1-6 points ahead of the transformer on 3+ facts in both seeds, but that is small and needs longer runs before it means anything.
- Hebbian vs delta: no consistent difference yet.
- **Seed 1 fails to start for both memory models.** They stay exactly at the "nothing happens" guess. The GPU rerun with 4,500 steps follows the same curve as the CPU run (0.568 throughout), so it is the starting weights, not the slowdown. The transformer with seed 1 learns normally. Diagnosed and fixed below.
- CPU vs GPU: seed 2's three runs together took 6-8 min for 4,500 steps on the RX 9070 XT, against about 30 min for a similar count on the CPU (about 4-5x per run).

### Why seed 1 stalls, and the fix (2026-12-24)

**Inside the stuck network** (`32_fw_stall_check.py`, one batch of 256 fresh episodes): the memory is not dead. Write strength (about 0.5), key separation (mean |cosine| between two events' keys 0.18-0.29) and read size match the good runs. Wiping the memory raises the stuck network's loss by 0.37, against 0.66-0.70 in seeds 0 and 2, so it does use the memory. But on recall questions (this exact stone + potion already shown) it puts 0.93 of its probability on stones that appeared in the episode and only 0.33 on the right one (seeds 0 and 2: 0.96-0.97; transformer 0.98). It learned "the answer is one of this episode's stones" and never bound a stone + potion to its result. Both write rules fall into the same shortcut. At initialisation the three seeds look alike on every measure.

**Starting weights or episode order?** (`step1_stall_swap.ps1`, fw-delta, 1,500 steps, GPU; determined accuracy at step 1,500):

| Run | Determined acc | Recall (`06_accuracy.py`) |
|---|---|---|
| seed-1 weights, seed-0 episodes | 0.569 (stuck) | 0.509 |
| seed-0 weights, seed-1 episodes | 0.718 | 0.956 |
| seeds 3 / 4 / 5 | 0.730 / 0.720 / 0.723 | not scored |
| seed 6 (stuck at step 500, escapes by 1,000) | 0.705 | 0.955 |

The starting weights decide it. In 7 seeds, one never escapes in 4,500 steps and one escapes late.

**Fixes** (`step1_stall_fix.ps1`, 1,500 steps, same probe set):

| Run | Determined acc | Recall | Rule-fixed, not shown |
|---|---|---|---|
| easy start, fw-delta seed 1 | 0.733 | 0.979 | 0.605 |
| easy start, fw-hebb seed 1 | 0.738 | 0.988 | 0.608 |
| easy start, fw-delta seed 6 | 0.734 | 0.977 | 0.605 |
| learning rate 3e-4, fw-delta seed 1 | 0.653 | 0.851 | 0.561 |
| learning rate 3e-4, fw-delta seed 6 | 0.667 | not scored | not scored |

Easy start = `--repeat-frac 0.5 --easy-steps 500`: for the first 500 steps half the questions repeat an experiment already shown (true outcomes only), then plain questions. It removes the stall and lands at or above the best plain seeds at the same step count. A smaller learning rate only slows the stuck phase down. Same lesson as the spreading network (PLAN.md, stage a): the binding route gets no clear signal until something makes recall pay early. Recommended default for the memory models from here on.

### Longer runs: 20,000 steps (2026-12-24)

`step1_long.ps1`: fw-hebb, fw-delta and tf, seeds 0 and 1, 20,000 steps each on the RX 9070 XT, all six with the easy start. Six side by side took 27 min (tf) to 39 min (fw).

Determined accuracy on the probe set during training (seed 0 / seed 1):

| Step | fw-hebb | fw-delta | tf |
|---|---|---|---|
| 4,000 | 0.763 / 0.759 | 0.761 / 0.755 | 0.753 / 0.750 |
| 10,000 | 0.779 / 0.779 | 0.776 / 0.778 | 0.781 / 0.791 |
| 20,000 | 0.786 / 0.788 | 0.789 / 0.788 | 0.816 / 0.818 |

By how many shown facts fix the answer at 20,000 steps (`17_miss_depth.py`, seed 0 / seed 1):

| Run | Recall | 1 fact | 2 facts | 3+ facts | + rewards |
|---|---|---|---|---|---|
| fw-hebb | 0.999 / 0.998 | 1.000 / 1.000 | 0.967 / 0.977 | 0.504 / 0.511 | 0.418 / 0.401 |
| fw-delta | 0.998 / 0.996 | 0.999 / 1.000 | 0.974 / 0.966 | 0.516 / 0.516 | 0.400 / 0.409 |
| tf | 1.000 / 1.000 | 1.000 / 1.000 | 0.994 / 0.999 | 0.579 / 0.582 | 0.424 / 0.445 |

Rule-fixed, not shown (`06_accuracy.py`): fw-hebb 0.671 / 0.675, fw-delta 0.677 / 0.677, tf 0.718 / 0.721.

- The easy start holds over a long run: seed 1 trains like seed 0 for all three networks.
- **The transformer pulls ahead after about 10,000 steps.** The memory models led slightly up to about 6,000 steps, then flatten (0.786-0.789, gaining about 0.002 per 2,000 steps at the end), while the transformer still climbs (0.816-0.818). The small memory lead on 3+ facts at 4,500 steps has reversed: 3+ facts now tf 0.58 vs memory 0.50-0.52, and 2 facts 0.99-1.00 vs 0.97.
- Reading: one read gives recall and one-step answers but cannot chain. The transformer has several layers to compose facts in. The flattening memory curves point to a depth limit rather than too little training. That is what step 1b (2-3 reads) tests. A confound: the one-read memory has 0.39M parameters against the transformer's 0.92M.
- Hebbian vs delta: still no consistent difference.

### Step 1b: more reads (2026-12-24 night)

`step1b_hops.ps1`: the delta memory with 2 and 3 reads, seeds 0 and 1, 20,000 steps, easy start. Full table, the square test in cube-breaking worlds (`33_world_violation.py`) and the reading are in [AUTONOMOUS_LOG.md](AUTONOMOUS_LOG.md), entries 4-5. In short (seed 0 / seed 1):

| | 1 read | 2 reads | 3 reads | transformer |
|---|---|---|---|---|
| parameters | 0.39M | 0.49M | 0.58M | 0.92M |
| determined accuracy | 0.789 / 0.788 | 0.834 / 0.838 | 0.858 / 0.850 | 0.816 / 0.818 |
| 3+ facts | 0.516 / 0.516 | 0.627 / 0.638 | 0.689 / 0.667 | 0.579 / 0.582 |
| cube graph, late steps (`14_cube_tests.py`) | 0.004 / 0.004 | 0.067 / 0.069 | 0.139 / 0.095 | 0.024 / 0.030 |

Depth = number of reads gives chaining. With 3 reads the memory beats the transformer at the same step count with 64% of its parameters, and its answers start to form the cube in about half the steps the transformer needed. The size control is step 1c.

### Step 1c: reads or size? (2026-12-25)

`step1c_size.ps1`: one read followed by 4 feed-forward blocks (the size of 3 reads: 584,452 vs 584,580 parameters), and 4 reads. Seeds 0 and 1, 20,000 steps. Details in [AUTONOMOUS_LOG.md](AUTONOMOUS_LOG.md), entry 6.

| | 1 read | 1 read + 4 FF blocks | 3 reads | 4 reads |
|---|---|---|---|---|
| parameters | 0.39M | 0.58M | 0.58M | 0.68M |
| determined accuracy | 0.789 / 0.788 | 0.795 / 0.795 | 0.858 / 0.850 | 0.855 / 0.856 |
| 3+ facts | 0.516 / 0.516 | 0.528 / 0.533 | 0.689 / 0.667 | 0.681 / 0.685 |
| cube graph, late steps | 0.004 / 0.004 | 0.002 / 0.002 | 0.139 / 0.095 | 0.102 / 0.115 |

The gain comes from reading the memory again, not from size: at equal size, one read stays at the 1-read level, with no cube and no square rule. A 4th read adds nothing at 20,000 steps.

### Step 1d: the 3-read memory trained to 100,000 steps (2026-12-25)

`step1d_long_h3.ps1`: both 3-read networks continued from 20,000 to 100,000 steps on fresh episodes. They are compared with the transformer's 7-hour snapshot (about 98,000 steps). Details in [AUTONOMOUS_LOG.md](AUTONOMOUS_LOG.md), entry 7, with a summary at the top of that file.

| | 3-read memory (seed 0 / 1) | transformer, ~98k steps |
|---|---|---|
| determined accuracy | 0.897 / 0.889 | 0.898 |
| 3+ facts | 0.786 / 0.766 | 0.793 |
| cube graph, late steps | 0.356 / 0.249 | 0.334 |
| all 48 right, late steps | 0.180 / 0.148 | 0.219 |
| recall in cube-breaking worlds | 0.94 | 0.99 |

The memory's lead was a head start: ahead up to about 40,000 steps, level from about 65,000, level at 100,000, with 64% of the parameters. It applies the square rule more in cube-breaking worlds and lets it leak into recall; the transformer keeps the two apart.

### Step 2a: concept first, then an explaining translator (2026-12-25)

His idea: form a concept first, then put it into words as a whole; the words need only be a rough grammar a person can check, e.g. `? p,s -> p1,s1 -> s2 ; p2,s2 -> s3 => s3`. Design: [STEP2_CONCEPT_DESIGN.md](STEP2_CONCEPT_DESIGN.md). Eight concept slots read the fast-weight memory without seeing the question; a direct answer head and a grammar translator both see only the concept and the question. The translator is trained on proofs from a rule engine (`derive.py`), which can explain 39% of the oracle's certain, not-shown answers in 12 lines or fewer. Seeds 0 and 1, 20,000 steps. Details in [AUTONOMOUS_LOG.md](AUTONOMOUS_LOG.md), entry 8.

| | 3-read memory, 20k | concept only, 20k | concept + translator, 20k | 3-read memory, 100k |
|---|---|---|---|---|
| parameters | 0.58M | 1.05M | 1.47M | 0.58M |
| 3+ facts | 0.689 / 0.667 | 0.792 / 0.831 | 0.376 (stuck) / 0.719 | 0.786 / 0.766 |
| cube graph, late steps | 0.139 / 0.095 | 0.434 / 0.521 | 0.000 / 0.200 | 0.356 / 0.249 |
| all 48 right, late steps | 0.046 / 0.026 | 0.302 / 0.406 | 0.000 / 0.087 | 0.180 / 0.148 |
| recall in cube-breaking worlds | 0.95 | 0.87 | 0.50 / 0.91 | 0.94 |

The question-free concept reaches at 20,000 steps more than the memory or the transformer reached at 100,000, at the cost of some exact recall where a shown fact breaks the cube. More parameters is a confound still to control. The translator hurts: in seed 0 the answer head stuck at step 2,000; in seed 1 it trained but stayed behind. Its explanations (seed 1) are valid for 94% of lookups and 64% of rule-reachable answers, nearly always the rule engine's exact proof, and it says "no short account" for 98% of open questions. Faithfulness is partial: removing a cited experiment changes the answer 9% of the time, an uncited one 0.2%. In all four networks the concept still mostly encodes the episode's symbols, not a symbol-free cube.

## Related work

This study grew out of Saha, Aminmansour and Fyshe, "Understanding the Staged Dynamics of Transformers in Learning Latent Structure" ([arXiv 2511.19328](https://arxiv.org/abs/2511.19328)): a small transformer trained on Alchemy learns recall before structure, in stages. Study 07 in this repository checked that paper's released data and the data question behind its reward ablation (no model run). That paper's evidence is behavioural (accuracy and test-time ablations); it does not look for the structure inside the model, which is what this study does. Other differences: symbols carry no meaning across episodes, a recurrent (spreading-activation) network is compared with attention, and answers are scored against an exact oracle split into certain and open cases. Further related work is listed in [PLAN.md](PLAN.md).

## Files

| File | What it does |
|---|---|
| `oracle.py`, `01_oracle_check.py` | Exact oracle and its check against dm_alchemy's 1,536 chemistries |
| `02_how_many_experiments.py` | Experiments needed before the structure is known (random order 11.9, greedy 8.2) |
| `data.py` | Episodes with arbitrary symbols |
| `model.py`, `model_tf.py` | Spreading-activation network; attention network |
| `model_fw.py` | Fast-weight memory (Hebbian or delta write, 1+ reads), brain-area plan step 1 |
| `32_fw_stall_check.py` | Why some memory-model seeds stall: inside the trained and untrained networks |
| `33_world_violation.py` | Square (commutativity) test in worlds that keep Alchemy's surface statistics but break the cube |
| `model_concept.py` | Step 2a: concept slots over the fast-weight memory, direct answer head, grammar translator |
| `derive.py`, `34_derivation_coverage.py` | Rule engine that writes proofs in the explanation grammar; its coverage and soundness on the probe set |
| `explain_data.py`, `36_explain_eval.py`, `37_symbol_free.py` | Translator training targets; explanation validity, edit test, symbol-free check |
| `STEP2_CONCEPT_DESIGN.md` | Step 2a design |
| `AUTONOMOUS_LOG.md` | Steps Claude ran on its own: step, why, what ran, result, what it means |
| `03_train.py` | Training on true outcomes and comparison with the oracle |
| `04_recall_check.py`, `06_accuracy.py` | Recall and accuracy split by what the oracle can know |
| `07_fixed_world_check.py` | Sanity check: one fixed chemistry is learned in about a minute |
| `08_sink_check.py`, `12_sink_detail.py`, `13_plot_start_weight.py` | Attention on START |
| `09_concept_probe.py`, `11_concept_probe_v2.py`, `10_build_probe_set.py` | Concept probes and their labelled episodes |
| `14_cube_tests.py` | Is the cube in the network's answers or in its memory? (results per snapshot in `output/stage_a/TF_long_s0/`) |
| `15_knows_what_it_knows.py`, `16_asking.py` | Does it know when it knows; does it choose informative experiments (`output/stage_a/asking/`) |
| `17_miss_depth.py`, `18_directions.py`, `19_causal_edit.py` | Where it misses by inference length; edge alignment inside the network; causal edit (`output/stage_a/inside/`) |
| `20_concept_dictionary.py`, `21_feature_meaning.py`, `22_where_is_the_cube.py`, `23_feature_steering.py`, `24_combination_checks.py` | Sparse autoencoder, concept dictionary, which features carry the cube, steering through the features, size control and per-episode checks (`*_2048` files: second SAE) |
| `25_attention_look.py` | Which events each question reads, three episodes (`25_attention_look.html`) |
| `31_what_heads_select.py` | What each encoder layer-1 head attends to, by relation |
| `30_head_knockout.py` | Each attention head removed on its own |
| `29_weight_compare.py` | Two trained networks compared by their weights, block and head |
| `28_encoder_mixing.py` | Encoder event-to-event attention switched off, by layer |
| `27_lookup_solver.py` | Hand-written lookup rules vs the network |
| `26_llm_subject.py` | The same task given to a language model in neutral words (`output/stage_a/llm_subject/`) |
| `05_plot_stage_a.py` | Figure of the first runs |

## How to run

Python 3.13, PyTorch 2.15 (CPU), NumPy, SciPy, Matplotlib; dm_alchemy (commit 68a26254) only for `01_oracle_check.py`. Checkpoints and the cached probe set are written to `--cache-dir` (default `E:\alchemy-s08`).

```
python 01_oracle_check.py
python 03_train.py --arch tf --minutes 90 --tag TF_s0
python 06_accuracy.py --ckpt <cache>/TF_s0.pt --arch tf
python 14_cube_tests.py --ckpt <cache>/TF_s0.pt
```
