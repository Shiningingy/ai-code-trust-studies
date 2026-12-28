# Study 08 (plan): do concepts of the chemistry form inside a network as information arrives?

**Status: plan only. Nothing built, nothing run.** Written 2026-12-12 from a discussion between Zili Luo and Claude; the ideas and rulings are his, the method proposals are marked where they are Claude's. References marked "unchecked" were named from memory and have not been read for this plan.

## Where this comes from

The Study 07 follow-up (`../07-alchemy-reward-check/followup/`) trained K-node networks with backpropagation on the withheld-pair task. They learned it (100% on held-out chemistries at K >= 8; K = 4 also solved with more epochs), learned when a hidden reward could be inferred and when to answer "_", and spread each episode's 8 stones over about 5 nodes rather than one node per stone.

That was the classic setup: fixed inputs that already carry the cube (appearance codes place every stone on a rotated cube, Study 07), one forward pass, a supervised "_" label, and accuracy tables as the result. It showed that 8 nodes are enough, not that a state space forms. This study asks the second question.

## The question

As information about one chemistry arrives piece by piece, does a network form concepts of that chemistry's state space, does each concept appear when the information supports it (and not before), and does the network represent what is still missing, without that being the answer itself? Concepts are not built into the model; they are found afterwards, counted and named.

His example: given only one potion pair, which cannot identify a chemistry, the network should register that it is not enough; when something is hidden, it should separate what can be derived from what cannot.

## Decisions

| # | Decision | Whose |
|---|---|---|
| 1 | Concepts are not built in or limited by hand. A validation method finds how many formed and which is which | Zili Luo |
| 2 | Input as arbitrary as possible: stones and potions are random symbols, drawn again for every episode. No colour, size or roundness | Zili Luo (Claude raised the option) |
| 3 | Reward as 4 arbitrary symbols, drawn again per episode, and optional: none, some or all stones show one. "No reward" is the condition where none is shown. Also lets the reward shortcut (Study 07) be watched directly | Zili Luo |
| 4 | Train only on true outcomes of experiments (stone + potion -> stone); no "unknown" label. Where the information is not enough, the same input leads to different outcomes across chemistries, so a well-trained predictor has to spread its prediction (cross-entropy is lowest when the prediction equals the true chance of each outcome); whether that spread matches the oracle is then a test, not something taught. Outputs include "nothing happens" and "a stone not seen yet" | Claude's proposal; confirmed by Zili Luo: "we are testing learning, not correcting" |
| 5 | A continuous process: moves arrive one at a time; each is injected into the nodes, activity spreads and settles, and the settled state carries what has been derived so far into the next step (spreading activation). The history is not re-read | Zili Luo |
| 6 | Number of nodes not fixed at 8 (about 32 to start). He notes the 8-node hypothesis may be wrong; the Study 07 follow-up showed 8 is enough, not that 8 forms | Zili Luo |
| 7 | Stages: (a) connections learned across episodes, fixed within an episode, so the derivation lives in node activity; then (b) connections that also change within an episode (fast, Hebbian), reset afterwards; then (c) below | Zili Luo |
| 8 | Stage (c): a central network where reasoning happens, plus specialist nodes or modules that hold knowledge for other problems and connect to the central network only when their problem appears, with a node that notices the problem and changes the connections. Different from current mixture-of-experts (see below) | Zili Luo |
| 9 | The second problem in (c) uses the same input format (symbols and transitions) with a different structure (for example a ring of 8 states or a 4-D cube of 16), so that "noticing" has to come from structure, not from the look of the input | Claude's proposal, accepted |
| 10 | Build (a) with gates already in place (nodes and links that can be switched on or off), so (c) needs no rebuild; do not train a second problem until (a)'s probes work | Claude's proposal, accepted |
| 11 | Probe first; asking later. Asking needs its own training (for example reward for right answers minus a cost per question), and only means something once the probes show what the state holds | Zili Luo |
| 12 | The model should decide what it learns, not only the training script: once it shows some reasoning, give it corrupted data and see whether it notices and refuses it. Three levels: a contradiction test within an episode (stage a, no backprop), a gate the network controls on what gets written into fast connections (stage b), and gating of its own weight updates across episodes (parked, long term) | Zili Luo (levels split by Claude) |

## Concepts to look for

With arbitrary symbols the perceptual concepts of Study 07 (colour, size, roundness, stone map, rotation) do not exist. What remains to be formed:

| Level | Concept | Notes |
|---|---|---|
| Tokens | Which symbol is a stone, which a potion, which a reward | Symbols are new every episode, so even this is bound in context |
| Relations | Edge: stone + potion -> stone | 24 directed edges per chemistry |
| Relations | No effect: a potion that does nothing to a stone | Each stone accepts one potion per pair |
| Relations | Undo: the paired potion reverses an edge | Defines the 3 pairs |
| Structure | Pairs = axes: which potions belong together | |
| Structure | Position of each stone on the cube | Only up to the cube's symmetries unless reward is shown |
| Structure | Halves: the two groups of four stones once a pair is hidden | |
| Structure | Which edges are determined so far, which not | Changes as moves arrive |
| Reward (when shown) | Order of the 4 reward symbols | Derivable only up to reversal: which symbols are ends and which middles, and which stones share a level, but not which end is -3 and which +15 (reversing the cube end to end keeps every transition; found by the oracle check, `output/01_oracle_check.txt`). Corrected 2026-12-12; the first version of this plan said the order was derivable |
| Reward (when shown) | Reward level of each stone; distance to the top stone | Reward lies along the cube's long diagonal |
| Missing | What is still undetermined; which next experiment would settle the most | "What it needs, not the answer" |

## Oracle

For any set of observed moves (and reward symbols), list every hypothesis still consistent with them: stone symbol -> cube corner (8! ways), potion symbol -> signed axis (6! = 720 ways, since with arbitrary symbols even the pairs are unknown; the original game fixes the pairs, which gives its 48 potion maps), reward symbol -> level (4! ways, when reward is shown). The cube's 48 symmetries make many of these equivalent. Whether this is cheap in numpy is the first thing to measure. From the consistent set the oracle gives, after every move:

- for each concept above: determined or not;
- for each possible experiment: the distribution of outcomes (the posterior predictive);
- the experiment that would rule out the most hypotheses (expected information gain).

dm_alchemy ships an ideal observer (`dm_alchemy/ideal_observer/`: `BeliefState`, `BeliefStateWithRotation`; `symbolic_alchemy.py`: `get_belief_state_edge_vals`, `get_belief_state_potion_map_obs`, `get_belief_state_stone_map_obs`, `get_belief_state_rotation`). It works in the perceptual setting; whether parts carry over to arbitrary symbols is not checked. Its belief is organised by the same concepts, which makes it a useful cross-check.

## How concepts would be found and counted

1. **Uncertainty without teaching (decision 4).** After each move, compare the network's predicted outcome distribution for each experiment with the oracle's posterior predictive. Claim to test: the network is uncertain where, and only where, the oracle is.
2. **Probes on the frozen network.** For each concept, a small readout fitted on node activity (per node and whole network) after each move. Prediction: a concept becomes decodable when the oracle says it is determined, not before. The network is never trained on these labels.
3. **Concepts not on our list.** A sparse autoencoder on node activity, trained without labels; its features are matched to the concept table. Matched features count as formed concepts; stable unmatched ones are candidates for concepts nobody listed. This is the same tool as the Universal Sparse Autoencoder work (York reading; the reverse-route idea stays a separate candidate study).
4. **Causal check.** Remove or edit a found direction or node and see whether predictions change the way that concept says they should.
5. **What is missing.** Probe for the oracle's undetermined set and its best next experiment. The asking agent (later, decision 11) would act on this.
6. **Contradiction test (decision 12, stage a).** Insert one move that no cube allows together with the earlier moves; the oracle knows when the consistent set becomes empty and, with enough moves, which move is the odd one out. Does the frozen network's state register the contradiction (probe), and does it keep its earlier derivation or let the bad move overwrite it? No backprop is involved, so this tests the network's own handling of the data.

All probes and tests run on the frozen network: no training step changes it while it is being examined.

## The network deciding what it learns (decision 12, later)

- **Stage (b):** new moves are written into fast connections; add a gate the network controls (write this move or not), so refusing a corrupted move becomes an action it takes. Related (unchecked): Backpropamine (Miconi et al. 2019), networks that control their own plasticity; in the brain, neuromodulators that raise or lower learning, for example acetylcholine and noradrenaline as signals of expected and unexpected uncertainty (Yu and Dayan 2005).
- **Weight level (parked):** the network gates its own training updates across episodes. Hardest part: learning that gate without the training script deciding everything again.

## Stage (c) in more detail (later)

Zili Luo's picture: a general central network where reasoning and solving happen, and many specialist nodes (experts) for different problems that join the central network when their problem appears and contribute their knowledge; a node notices the new problem and changes the connections. He compares it to brain areas.

How it differs from mixture-of-experts in current LLMs: there, experts are flat alternatives inside each layer, a router picks some for every token, the chosen experts do the processing and their outputs are summed, and no central state is held. Here there is a hub and spokes, the central network holds the ongoing state and does the reasoning, and modules contribute knowledge and stay connected while relevant.

Testable core: reasoning separated from knowledge.
- Removing a module loses that problem's knowledge but keeps reasoning on the other problems.
- The central network's state has a similar form across problems; modules are problem-specific.
- From the Study 07 follow-up: at K = 32, 17 to 22 nodes were near-idle on Alchemy alone. With a second problem, do idle nodes become that problem's knowledge nodes, silent during Alchemy?

## Progress

**Step 1 done (2026-12-12): the oracle** (`oracle.py`, check `01_oracle_check.py`, output `output/01_oracle_check.txt`).

- 4,838,400 worlds (40,320 stone placements x 120 potion maps in canonical axis order); outcome table 221 MB; built in about 1.3 s.
- Against dm_alchemy: each of the 1,536 complete chemistries, revealed in full (stone and colour indices as symbols), leaves exactly 8 worlds after its 48 experiments (the cube's axis flips change no transition) and exactly 2 after its 8 reward symbols too, whose levels are the chemistry's levels and their reversal (1,536 of 1,536).
- 200 random episodes (100 without reward, 100 with the 8 reward symbols mixed in): the true world was never lost.
- Cost: filtering one observation takes about 0.5 ms; all concept statistics about 30 ms per step on average, up to about 4 s at step 0, when every world is still possible (the same for every episode, so it can be cached). Cheap enough for labelling a probe set of a few thousand episodes.
- Timeline (no reward, random order of the 48 experiments, mean of 100 episodes): after 6 experiments 27% of experiments are determined, after 10 about 70%, after 18 more than 99%; potion partners and stone distances follow a similar curve, partners slightly later. Without reward, "same level" is fixed for 57% of stone pairs at most (pairs an odd number of steps apart differ in level; the others stay open). With reward symbols, same-level relations fill in as symbols arrive; the level itself is never determined (reversal).

So concepts become determined at clearly different moments, which is what the probes need.

**Step 2 (2026-12-12): how many experiments** (`02_how_many_experiments.py`): random order needs 11.9 on average (7-19) to determine every experiment, a greedy most-informative order 8.2 (6-11); no order can average fewer than 6.4.

**Step 3 (2026-12-12): stage (a) network, first runs** (`data.py`, `model.py`, `03_train.py`, `04_recall_check.py`; outputs `output/stage_a/`). SpreadNet, 32 nodes, d 64, 881,888 parameters, true outcomes only, CPU.

- `N32_s0`, 90 minutes, episodes of 0-20 experiments, random queries: learned the prior and nothing more. Distance to the oracle (TV) 0.759 -> 0.373, flat after 7 minutes. Its top probability is about 0.50 in every case (the chance that a potion leaves the stone unchanged), so where the oracle is certain it is right 57% and never confident; "no overconfidence" here only means it never commits. Recall check: for queries repeating an experiment already shown, right 49.1% = always guessing "nothing happens" (49.1%). It did not store any single experiment.
- `N32_easy_s0`, 20 minutes, an easy start (training episodes of at most 4 experiments, half the queries repeating a shown experiment; still true outcomes only): recall appears. Repeat queries right 71.8% (probability on the truth 0.60) vs the 49.1% baseline, tested on full-length episodes. No inference beyond recall (queries with a seen stone and an unseen potion 49.5%, baseline 50.2%). Determined accuracy on the probe set 0.64, top probability 0.59.

- Plain accuracy on the probe set (`06_accuracy.py`): best possible 0.675 overall, "nothing happens" guess 0.500; 90-min network 0.500 (equal to the guess in every row: it always answers "the stone stays"), easy start 0.526 (recall 0.736, rule-fixed questions 0.595 vs guess 0.603, unsure 0.460 vs best 0.493).
- Sanity check, one fixed chemistry with fixed symbols (`07_fixed_world_check.py`): 100% on all 48 questions after 100 batches (about 1 minute), already before any event, so the weights hold the table; on random chemistries 14.6% (it answers with the memorised chemistry's tokens). Model and data pipeline work; the difficulty is learning within an episode, since every episode is a new chemistry with new symbols.

- Positive control with attention (`model_tf.py`, 915,840 parameters, same data, training and test set; `TF_s0`, 90 min, 18,393 batches; a first copy was killed at minute 80 when VS Code closed, kept as `TF_s0_killed80m`, identical at matching batches). Accuracy (`output/stage_a/accuracy_with_tf.txt`): recall 1.000, rule-fixed questions **0.713** vs guess 0.603 (best 1.0), unsure 0.466 vs best 0.493, all 0.591 (about half the gap from the guess 0.500 to the best 0.675). Against the oracle: TV 0.182; where the oracle is certain, accuracy 0.81 with confidence 0.80; where unsure, confidence 0.49 vs the oracle's 0.50, overconfident 0.1%. First run where decision 4 can be judged, and it holds so far: sure where the oracle is sure, unsure where it is unsure, never taught "unknown". Still rising slowly at the end.
- Reading of the control: with attention the task is learnable by backprop on this data and budget, recall at once and the rules partly. The spreading network's missing piece is a way to reach back to earlier events (consistent with Chan et al. 2022, Zoology 2023, Kirsch et al. 2022; on Alchemy, Saha, Aminmansour and Fyshe 2025 find recall before structure in a transformer).

Reading: the failure was at least partly training (no learning signal until events are kept apart), not only the architecture. Activity alone can hold some facts once given an easy start; whether it can go past recall to inference is still open.

**Step 4 (2026-12-13): longer training, the cube test over time** (`14_cube_tests.py` on hourly snapshots; outputs `output/stage_a/TF_long_s0/cube_tests_mNNNN.txt`). Zili Luo's hypothesis: with long enough training the network will put its answers, and later its memory, into the cube.

- `TF_long_s0`: attention network, 10 hours on fresh data (142,015 batches, 18.2M episodes, none repeated). Late steps (17+ events) whose 48 implied answers form the cube graph: 0.4% (1 h), 13% (3 h), 29% (5 h), 43% (8-10 h); all 48 right: 0, 6%, 15%, 27%, 31.5% (oracle 96% / 87%, copy rule 0). Steady, not a jump, still rising at the end. TV 0.182 (at 90 min) -> 0.118; accuracy where the oracle is certain 0.81 -> 0.91; open questions still at the oracle's top (0.500 vs 0.501).
- Geometry at 10 h: same-axis potions pushed apart (0.94 vs 0.76; untrained 0.86 vs 0.80); stones barely more cube-like (Spearman 0.42; untrained 0.31, raw events 0.36). The cube is first in the answers, not yet a shape in memory.
- `TF_grok_s0`: fixed set of 391 batches (50,048 episodes), AdamW weight decay 1.0, 10 hours. Training loss flat at 1.64 (fresh run: 1.34), so it never memorised its own set; cube score 0 throughout. A failed setup, not evidence against grokking: decay too strong, set too large to memorise, or both.
- **Does the answer-cube reflect a concept? Two tests (12-13 evening, Zili Luo's question: the cube in the answers is still the model's outside; can prediction be tied to the cube, can it refuse or ask?).** Test 1 (`15_knows_what_it_knows.py`, `output/stage_a/asking/`): confidence alone separates rule-fixed unseen questions from open ones with AUROC 0.70 (90 min), 0.886 (10 h), 0.888 (18 h); a lazy rule (half on "nothing happens") 0.50. Rule-fixed questions: accuracy 0.87, confidence 0.85; open: confidence 0.49; never taught "unknown". On open questions with only 2 outcomes still possible, the 18-h network puts 0.73 of its probability on those two (spread evenly 0.25, lazy rule 0.45), its top answer is one of them 0.85; with 3-4 possible, 0.81. Test 2 (`16_asking.py`): the network chooses its own next experiment (its most unsure question) until the oracle has the chemistry fixed, on 300 worlds: random order 12.0, oracle's most unsure 8.23 (floor 6.4), untrained network 15.8, 90 min 11.0, 10 h 10.1, 18 h 10.3 (range 7-13, random 6-22). About half of the gap from random to the oracle, not improved from 10 h to 18 h. Caveat: its uncertainty is over all 24 stone tokens, so part of it is "which symbol" rather than "which corner"; a version renormalised over the episode's 8 stones is the fair next check.
- Next (started 2026-12-13 afternoon): `TF_long2_s0` continues `TF_long_s0` from its 10-hour weights on new episodes (`--init-from`, `--data-seed 1`; Adam state fresh, since it was not saved then; saved from now on), 10 more hours. `TF_grok2_s0`: 79 fixed batches (10,112 episodes), weight decay 0.1, 12 hours, evaluated every 2,000 batches; first check that its training loss falls well below the fresh run's (memorising), else the setup is still wrong.
- `TF_long2_s0` done 23:50 12-13 (20 h of training in all, about 31M episodes). Cube tests 17-28 bucket: cube graph 0.492 / all right 0.395 at 18 h, 0.501 / 0.399 at 20 h; held-out TV 0.109, determined accuracy 0.922. The second 10 hours gave +8 points, most of it in the first 8; it is flattening, not still rising at 3 points an hour. Stone geometry unchanged (Spearman 0.42). So more of the same training is unlikely to reach the oracle (0.866); the next gains need a different idea (grokking, the pool, or a bottleneck), not more hours.

## Discussion notes, night of 2026-12-12/13 (after the attention control)

Recorded so the thread can be picked up later. "Zili Luo:" marks his own points; the rest is Claude's explanation or suggestion, unchecked against the papers unless stated.

**What the runs taught us**
- Zili Luo: backprop usually fits data over several epochs, while here the latent structure was shown 1.6 million times in fresh form, so either the expectation is wrong or something more interesting is needed. Answer so far: backprop does not need epochs for shared structure (language models train about one pass), and the attention control shows the task is learnable on this data and budget. The spreading network's gap is reaching back to earlier events: it squeezes every event into a fixed 32 x 64 state and never learned to keep them apart.
- Every episode is a new chemistry with new symbols, so nothing about one chemistry can be stored in the weights; what can be learned is the cube rule plus a way to hold this episode's facts. The one-chemistry sanity check (100% in a minute, on its training facts) shows the machinery works and that the hard part is learning within an episode.

**How attention works here (explained to Zili Luo)**
- One token = one event; position 0 = a learned START ("nothing shown yet"); T+1 positions = T+1 moments to ask (before any event, after each event). A question at step t sees positions 0..t only (causal mask), the same information as the oracle.
- Query = what the asking position looks for; key = what each stored event offers for matching; value = what it hands over. Answer = sum of values weighted by softmax(query . key / sqrt(d)). Key and value are split because what makes an event findable (stone, potion) differs from what is wanted from it (outcome). Hence a KV cache: past keys and values are reused by every later query; a query is used once.
- No threshold: every visible event gets a weight above zero; the exponential makes weak matches tiny when the score gap is large, but many weak matches add up (dilution) when it is small. Sparse variants (sparsemax, entmax, top-k, sliding windows) cut keys off.
- Removing an event from history is possible but invalidates everything computed after it (from layer 2 on): exact editing at a recompute cost. A fixed state (spreading network, fast weights, state-space models) costs the same per event but can only push a bad event back out approximately. Relevant to decision 12.
- History: attention came in to fix exactly the fixed-vector bottleneck (Bahdanau, Cho and Bengio 2014, machine translation); "Attention Is All You Need" (2017) removed recurrence for parallel training and short paths, with no brain motivation. The brain link came later (Whittington et al. 2022: a transformer relates to the Tolman-Eichenbaum Machine, a hippocampus model).
- Zili Luo: the START token could be the attention sink. Testable: weight on START should be high for questions about unseen stones and low for recall (the sink check below).

**Memory, weights and the draft idea**
- Zili Luo: getting everything back is an advantage of computers, but it is only good when everything is true; real life is not black and white. Storing facts in weights sounds weird for the same reason: a weight treats what is written into it as true.
- Zili Luo: what is needed is attention or something like it that keeps a **draft**: each event adds a relation, and the draft eventually becomes "a cube, with these rules for stones and potions". Current attention keeps raw evidence and re-derives an answer at each question; it does not commit to a model or revise old evidence.
- Claude's suggestions toward the draft: (1) a fast-weight memory with the delta rule (write only the difference between what the draft predicted and what happened, so wrong associations are overwritten; a per-event write strength acts as trust; DeltaNet, Gated DeltaNet), a candidate design for stage (b); (2) thinking steps between events to consolidate the draft (adaptive computation time; replay); (3) relations with confidence rather than yes/no, without training the state on the oracle's concepts (that would limit concepts by hand); (4) a **noise test**: a share of experiments report a wrong outcome; the oracle counts disagreements instead of crossing worlds out; a lookup should copy the lie on recall questions while a draft could outvote it with the cube, and spotting the liar is decision 12 with more than one bad event.
- Open question raised: does a memory bottleneck push a network toward forming concepts, if it can be trained at all? Attention can keep every event and has little pressure to compress; a fixed state must compress the episode into structure. Brains keep only a few items in working memory and extract structure slowly (complementary learning systems), so this bears on why brains might form concepts.

**Concepts, bottom up (Zili Luo, 12-13):** the most fundamental concepts should be stone, potion and, above all, the cube. Note: in the current design "stone" and "potion" cannot be formed, they are handed in (separate token pools and embedding tables, fixed stone / potion / outcome slots in every event); testing them needs one shared symbol pool with unmarked roles. Also noted: stone distance 2 and 3 is never needed for a one-step question, so a weak distance probe may only mean the network had no reason to build full geometry; "does P change S" is close to the answer itself and is excluded by his rule (represent what is needed, not the answer).

**Cube tests on the attention network (`14_cube_tests.py`, `output/stage_a/TF_s0/cube_tests.txt`):** (1) the world implied by its 48 answers is almost never a cube: after 17+ events, 6.7% of steps have every stone moved by exactly 3 potions, 0.2% form the cube graph, none has every move undone, none has all 48 right; the oracle's most likely world forms the cube graph in 96% of those steps and is fully right in 87%. (2) Geometry of its memory adds almost nothing beyond raw co-occurrence: stones 1 / 2 / 3 axes apart at cosine distance 0.67 / 0.83 / 0.86 (raw events 0.64 / 0.79 / 0.80, untrained 0.64 / 0.77 / 0.80); potions on the same axis sit further apart than others in all three (opposite potions act on disjoint stones), so no axis grouping. Reading: it answers question by question with local recall and local rules, without a coherent cube. Fits Zili Luo's point that attention does not build a draft.

**TEM in one paragraph (for later):** the Tolman-Eichenbaum Machine (Whittington et al., Cell 2020) separates structure (an abstract position g, grid-cell-like, learned slowly across environments) from content (sensory input x), and binds them in a fast Hebbian memory p (place-cell-like). Trained only to predict the next observation over many environments with random content, it grows grid and place cells and predicts what it has never seen from a new route. Our task maps onto it (episode = environment, stones = positions, potions = actions, random tokens = random content), with one difference that makes ours harder: TEM's actions mean the same thing everywhere, our potion symbols do not.

## Discussion notes, 2026-12-13 afternoon: the pool, liquid units, weights as memory

**Zili Luo's idea, the pool:** attention vs no attention showed the task needs something that keeps the events. Picture a pool: each event goes into it until nothing more is needed, then a gate opens and the network reads what the pool has already processed. Could liquid neurons (liquid time-constant networks, Hasani et al., AAAI 2021; closed-form CfC, 2022) act as that pool?

**Claude's reading:** a liquid unit is a small differential equation whose leak rate depends on its input. Strong for smooth continuous signals with tiny circuits, but still a fixed-size recurrent state that forgets on purpose, the same family as SpreadNet, whose failure was too little room for separate events, not timing. Our events are discrete steps, so continuous time adds little. The pool idea splits into three jobs: (1) **store** events separately and exactly, (2) **process** them, looping over the stored relations until they fit one cube (the transformer has a fixed 2 layers per question), (3) **gate**: release when settled. Liquid units fit (3), not (1): an input-dependent time constant is close to "integrate until settled". Correction recorded: decision 4 makes the network answer after every event, so "nothing more needed" must mean the *thinking* on what is stored has settled, not that no more events are wanted (learned stopping: Adaptive Computation Time, Graves 2016; PonderNet, 2021). Links to his START reading (START = "need more", low START = "done") and to complementary learning systems (fast store, replay, slow cortex).

**Zili Luo, follow-up:** keep attention if possible, since plain concatenation plus attention already is that pool. Could weights be the more meaningful pool (plan B)? Should attention act on weight changes too? How are such weights used and recorded: something like training, so they change significantly, or like ResNet, recording only the difference?

**Claude's answers:**
- Attention and weights are one machine in two forms. Without the softmax, Σ_i (q·k_i) v_i = (Σ_i v_i k_iᵀ) q = W q: every event adds v kᵀ to one matrix and answering reads W q (linear attention = fast-weight memory; Schlag, Irie and Schmidhuber 2021). Softmax attention keeps every event as its own entry (the concatenation pool); linear attention folds them into weights (plan B). Choosing plan B is not giving up attention.
- Plain addition doubles repeated facts and stacks contradictions. The delta rule W ← W + β (v − W k) kᵀ writes only the recall error, and is exactly one gradient step on ||W k − v||²: the memory is trained during the episode, one step per event (DeltaNet, Gated DeltaNet, Yang et al. 2024; test-time training, Sun et al. 2024; Titans, Behrouz et al. 2025).
- His ResNet idea is already in it: an event the memory predicts writes nothing (v − Wk = 0); only the residual is stored. β, learned per event, is how much the event is trusted: low β = pencil, not ink, his "draft"; a new event corrects an old entry instead of piling on, which answers his worry that weights treat what is written as truth.
- Two kinds of weights: slow weights (backprop across episodes) learn how to write (k, v, β from an event); fast weights W (reset per episode) are the pool. W is small (about 64 x 64) and can be saved after every event. With key = (stone, potion) and value = result stone, W is a transition table that can be opened, so the cube may be seen in W directly, not only inferred from 48 answers.
- Three ways to combine: (1) pure delta pool; (2) hybrid, softmax attention over raw events for exact recall plus W for compressed relations; (3) hybrid plus replay, re-writing the kept events into W a few times before answering (the processing / settling step). Plan: build (1) first at about 0.9M parameters with the same cube score, then (3) only if (1) works. Risk named in advance: a 64 x 64 W holds limited separate facts before writes interfere; 20 events should fit, but if (1) fails at recall the way SpreadNet did, capacity is the first suspect, not the idea.

**Is this already done? (Zili Luo's question; quick search 12-13, not a full review):** the mechanisms are not new: fast weights, the delta rule, hybrids of attention and fast weights, and learned stopping all exist and are used at scale. TEM (above) already showed a fast Hebbian memory plus slowly learned structure forming a latent map. What the search did not find: these memories compared on whether a latent structure (here the cube) forms from symbols that are redrawn every episode, scored against an exact oracle, with the fast weights opened to look for the structure. The question is the contribution, not the machinery; a proper literature check comes before any claim of novelty.

## Discussion notes, 2026-12-14 (after the 20-hour result): knowing the task vs knowing the cube

**Where things stand:** the network behaves as if it partly knows the cube (rule-fixed unseen answers 0.87 right, confidence separates fixed from open at AUROC 0.89, asks halfway to the oracle, all 48 answers right in 0.40 of late steps), but the answer-cube has flattened. **Zili Luo's reading:** it knows the task as good local rules plus a way of chaining them, a kind of internal reasoning, and does not know what a cube is; training only rewards one answer at a time, so the global picture is never asked for. Claude: a hypothesis, not yet a result; 0.40 all-right is a lot for pure local rules. Two cheap checks decide it:
- **Miss analysis:** do the misses on rule-fixed questions pile up where several rules must be chained (one-step answers near perfect)? Also the network's loss vs the oracle's on chained vs one-step questions, to see how little of the training signal asks for the global picture.
- **Direction count:** within an episode, how many directions do the 8 stone vectors really span? Corners of any cube (stretched or rotated) span exactly 3; 8 unrelated points up to 7. Then: do the 3 directions line up with potion moves; are the same 3 directions reused across episodes (the shape in the weights, only the labels per episode); does the count fall over the snapshots 1 h → 20 h. Plus a layer-by-layer read-out: if one-step answers are ready after layer 1 and chained ones only later, the layers do the chaining.

**Zili Luo's idea, the concept space (the "universal concept"):**
1. Set up a concept space by hand: corner 1-8, axis 1-3, "these potions are opposites", and so on.
2. Map the network's inner vectors into it. What the hand-made concepts explain is known; what is left over are candidate **unexpected concepts** the network formed without being told.
3. Change the world: chemistries of other shapes (cube, square, triangle, ...), and add the task of saying which type a chemistry is.
4. Test: does the new "cube" answer use one of the unexpected vectors from step 2? If yes, the network had an unnamed cube concept and naming it only revealed it: the "word" the behavioural tests could not find.

**Claude's notes:**
- Known tools: step 1 is probing with a concept dictionary (concept activation vectors, Kim et al. 2018); step 2 is what sparse autoencoders / dictionary learning do (split activations into a small set of recurring features, named or not); step 4 asks whether naming a concept finds it or creates it, an open question this setup tests directly.
- Correction 1: the embedding layer cannot be the translator. Symbols are redrawn every episode, so a stone's embedding carries nothing about its corner; "stone 1" has to mean "corner 1" (only defined up to the cube's 48 symmetries), and it exists only after the network has read the episode. The mapping works on later-layer vectors.
- Correction 2: training the whole network to name the type can plant the concept there, and then step 4 proves nothing. Fair version: freeze the network and train only a small read-out for the type (it can only use what is already there); retraining the whole network comes second, as a separate stage, since type labels break decision 4 (true outcomes only).
- The shapes: a chemistry is stones joined by the moves potions make. The cube is three flip-axes, a square two; a triangle needs a potion that rotates (A→B→C→A). Defined that way, every shape is the same kind of world, so one network can be trained on mixed shapes from outcomes only, and the type question asks whether it tells them apart inside. Cost: the network is small enough for a sparse autoencoder on CPU; the mixed-shape world and its oracle are a few days of building.
- Order: (1) miss analysis + direction count on the current network; (2) concept dictionary + sparse autoencoder on it (steps 1-2, useful on their own); (3) mixed shapes, frozen type read-out, step 4.

**Results of step (1), 2026-12-14 afternoon** (`17_miss_depth.py`, `18_directions.py`, `output/stage_a/inside/`):
- Miss analysis. Rule-fixed questions by the fewest shown experiments that fix them (exact over all worlds; facts and question relabelled canonically, 137 patterns): 1 fact 9,846, 2 facts 6,590, 3+ 25,428, needs rewards 3,694. Accuracy at 90 min / 10 h / 20 h: 1 fact 1.000 throughout; 2 facts 0.998-0.999; 3+ 0.571 / 0.825 / 0.850; rewards 0.424 / 0.502 / 0.531. Misses at 20 h: 69% in 3+, 31% in rewards, ~0 in 1-2. Extra loss over the oracle at 20 h: open 82%, 3+ 13%, rewards 5.5%.
- Reading: supports Zili Luo's picture of exact short rules learned first and chaining learned slowly. It does not by itself exclude a fuzzy global model (any learner finds longer chains harder); the reward result leans to "no cube": rewards only help through a stone's level, i.e. its place on the cube, and that use is barely learned. Correction to the earlier "training never asks for the global picture": most of the remaining signal (82%) is on open questions, where matching the oracle's spread over the still-possible outcomes needs the whole picture too. The signal is there; the network has not used it.
- Edge alignment (same-axis edge steps, cosine; wrong cube 0.00 everywhere, different axes ~0): encoder 0.13 untrained (co-occurrence: same-side stones share "nothing happens" potions) → 0.18 at 20 h; decoder layer 1 / 2: 0.00 untrained → 0.25 / 0.30; answer stage 0.53, while perfect answers alone give 0.56 (the network's own top answers 0.39). Axis directions not shared across episodes (true ≈ wrong). The "top-3 energy share" measure was uninformative (perfect answers score below a wrong cube) and is not used.
- So: no cube in memory beyond co-occurrence; cube-like alignment only where answers are formed. Open: are decoder layers 1-2 a cube code or the answer taking shape early? Next: a causal test there (move a stone's decoder state along another stone's edge step and see whether its answers change as if it moved one corner), then the concept dictionary + sparse autoencoder (step 2).

**Steps (2) and the causal test, 2026-12-14 evening** (`19_causal_edit.py` to `22_where_is_the_cube.py`, `output/stage_a/inside/`):
- Causal edit, decoder layer 1, 20 h: moving a stone by the axis step of the other edges makes 0.38 of its answers its neighbour's (no edit 0.28, wrong cube 0.26, own edge 0.73); x2 scale no better; layer 2 0.34 / 0.28 / 0.27 / 0.56. 90 min: no effect (0.20 throughout). Weak, causal, formed by training.
- SAE on layer-1 question states (trained on 480k vectors from 4,000 fresh episodes; L1 1: 12% variance unexplained, 10.3 active, 303 live; L1 3 and 10 too sparse). First matching by AUROC found nothing; it punished narrow features and the dictionary had no tokens. Second pass (precision >= 0.9 on activation-weighted firing, base rate <= 0.5, singles and pairs, 2,737 candidates incl. symbol identity, the network's predicted token, stone x potion token pairs): 73 symbol, 83 "fixed" (not answer-specific), 34 other task, 113 unexplained (36% of activity).
- Where the cube is: edge alignment per group, true / wrong: unexplained 0.40 / 0.00, fixed 0.31, task 0.12, symbol 0.03. Knock-out from the SAE reconstruction (inferred 0.805, shown 0.999): without unexplained 0.598 / 0.994; without fixed 0.732 / 0.779; without task 0.797 / 0.989; without symbol 0.539 / 0.826.
- Reading: the unnamed features are the inference machinery and carry the cube's axes; recall runs on the "fixed" features. This is the first candidate for his "unexpected concepts". Not yet known: what single unexplained features do (each a piece of a per-episode cube code?), whether this holds for another seed / SAE / layer 2. Step (3), mixed shapes with a frozen type read-out, would ask whether "cube" as a type uses these features.

**Feature steering, 2026-12-14 night** (his question: do the named features really do what their names say? `23_feature_steering.py`):
- Stone-symbol swap (A's features off, B's mean profile on): answers become the network's own answers for B in 0.66 of questions (control stone 0.07; open questions 0.85). Shown questions keep their own answer (0.80): recall no longer needs the symbol by layer 1. Switching A off alone: no shift to any stone (0.10 / 0.10). The 53 stone-symbol features are used, not just present.
- Layer 1 has no potion-symbol feature (0 of 16 tokens), so the potion swap edited nothing. Open: where the potion is carried (in the unexplained features? in pairs?).
- "Fixed" group off: shown confidence 1.00 to 0.84, accuracy 0.83 (random same-size group 0.99 / 1.00). Their average direction added to open questions: confidence 0.485 to 0.535 (control 0.480). Needed for recall; weak as a "knows" signal on its own.
- Single features pushed alone (x2 mean activation): no recognisable cube move; unexplained change 3.3% of answers vs 3.0% for random directions; legal share and level up/down like random. Reading: with axes relabelled every episode, a single fixed feature cannot mean "axis 2"; the cube is in the per-episode combination of unexplained features. Next test for that: steer along the episode's own axis step restricted to the unexplained features (like `19_causal_edit.py`, but only through that group), and the cross-episode check in feature space.

**Checks after steering, 2026-12-14 night** (`24_combination_checks.py`, second SAE):
- Correction to the knock-out reading: random 113 non-symbol features cost inferred 0.654 (10 draws, 0.636-0.667) and shown 0.900; unexplained 0.598 / 0.994. Most of the "-21 points" is size; the specific part is a few points more on inference and recall spared.
- Cube step through one group only (same size): unexplained 0.292, fixed 0.294, all features 0.336, no edit 0.281, wrong cube 0.26. Alignment is not causal use: the unexplained features line up with the cube but do not move answers along it on their own.
- Axis subspaces across episodes: unexplained 0.069 true vs 0.056 wrong; not shared. Rebuilt per episode.
- Second SAE (2,048, seed 1): 259 live; groups 56 / 71 / 27 / 105; alignment and knock-outs within 0.02 of the first. The grouping is not an artefact of one SAE.
- Revised reading: the network has a weak per-episode cube code, spread over many features and partly outside what a linear dictionary rebuilds; the unexplained features are where it lines up most, not a separate "cube module". For his step 4 this means: look for "cube" as a pattern over features within an episode, not as one vector.

**Attention look and the LLM comparison, 2026-12-14 night** (his reading: the network behaves as if it knows the cube, but the cube is not learned as a tool; "like asking you about the cube"):
- `25_attention_look.py`, 3 episodes by eye: decoder layer 1 has a "same potion elsewhere" head (L1H2) and a "same experiment / same stone" head (L1H3); reward events get almost no weight; L2H2 rests on START when the answer is known. Local lookups, not a whole-cube view. Not yet counted over the probe set.
- `26_llm_subject.py`: a Claude subagent, neutral names, 3 example worlds, 2 probe episodes: 24/24 closed/open calls, all closed answers, all open sets exact; it named the cube and the tag pattern itself. The network on the same questions: closed 10/12, open top possible 6/8. One model, one prompt, two worlds.
- His conclusion: attention helps (lookups) and hurts (no global picture); the network's cube is behaviour, not a tool. The contrast case is a reasoner that has the concept and applies it exactly.

**Sharpening the idea, 2026-12-14 late** (Zili Luo: something is missing, or the direction is wrong; dig and sharpen):
- Claude's proposal for "a concept formed" = what lets the network do something it was not trained for (two potions in a row, closed/open read-out, opposite stones), so a solution unlike ours still counts. Zili Luo: does not think so; noted, his own definition to come.
- Zili Luo's reading, after USAEs (Universal Sparse Autoencoders, Thasarathan et al. 2025, named from memory, unchecked: one dictionary shared across several models, so their common concepts land in one concept space): mapped onto a concept space, this model converged to directions that look up the same potion and the same stone, and predicts from them. He asked for a static script of that solution.
- `27_lookup_solver.py`: recall + "a potion never moves the stone it produced" + partner potions + default "stays" closes 0.257 of rule-fixed unseen questions and gets 0.626 of them right; the network 0.878, and 0.836 on the ones the rules cannot close (default 0.497). The solver shares only 0.375 of the network's mistakes. Reading: the network goes well beyond these lookups (it gets 0.85 of questions needing 3+ facts combined). Where the combining happens is open; the encoder (events attending to earlier events) is the first suspect, since the decoder heads read processed event states, not raw events.

**Encoder vs decoder, 2026-12-14 late** (`28_encoder_mixing.py`): with encoder events unable to see each other, recall and 1-2-fact answers survive (0.998) and 3+-fact answers fall 0.850 -> 0.459 (layer 1 alone: 0.553). Decoder = reads and combines up to two facts; encoder event-to-event attention = the chaining beyond that. Zili Luo's remark before it: in larger networks each layer likely works out small parts, and he wants to make that abstract process meaningful; he is thinking about the direction.

**Zili Luo's hypothesis on Saha, Aminmansour and Fyshe's reward ablation, 2026-12-14 late:** their model may navigate by reward and potion: the reward ladder (-3, -1, +1, +15 = number of set bits) plus each potion's fixed direction (within a chemistry a potion always raises or always lowers reward when it acts) locates the answer when it is unique (start +1 with a raising potion -> the +15 stone), with appearance breaking ties. His test: on such queries, swap the reward labels of the +15 stone and a -1 stone in the context only, and see whether the answer follows the label. Control: swap two non-candidate stones.
- What their paper and code say (read by a subagent, not run; arXiv 2511.19328 and the anonymous repo): each stone is 4 tokens (colour, size, roundness, reward); the answer is one of 108 classes (appearance x reward), so a right answer needs the right reward. Reward ablation is test-time only (training never sees it). Global ablation (all reward tokens): accuracy "<10%", below the 37.5% a perfect-appearance model would get by guessing the target's reward (-1 and +1 are each 37.5% of targets), so the collapse is partly forced by the scoring and partly inputs never seen in training. Local ablation (only the query's own reward; still readable from the support lines): ">40% but <100%", not forced by the scoring, so the model does use that token. The code holds unreported training sets such as `held_out_endpoint_reward_swap` and `held_out_randomized_reward`; no results for them were found. No checkpoints released.
- Cost of his test here: their model is about 2M parameters (4 layers, width 256), 1,000 epochs on 4 GPUs in about 35 min; on this CPU about a day per run, and only about 7% of their sweep runs reached stage 3, so possibly several runs.

**Weights and heads, 2026-12-14 late** (Zili Luo: compare the 20-hour network and grok2 by their weights; no new models for now). `29_weight_compare.py`: same start, unrelated changes (cosine 0.02-0.19 per block); the 20-hour run focused (fewer directions, a few heads changed strongly), grok2 spread out (all heads about 3-4x); they share only the recall head (decoder L1 H3). `30_head_knockout.py`: Claude's lead (encoder L2 H2, the most-changed head) was wrong, removing it changes almost nothing; the circuit is encoder L1 H1 (chaining: 3+ facts 0.85 -> 0.49), decoder L1 H2 (all inference) and decoder L1 H3 (recall). Grokking (his question): from memory, it appears only near a critical dataset size with weight decay, not reliably, and not from model size; our fresh-data run sits above any such size, the fixed-set runs below.

**What the chaining head selects, 2026-12-14 night** (his go-ahead before sleeping; `31_what_heads_select.py`): encoder L1 H1 attends from each experiment to earlier experiments with the same potion (3.2x moved, 4.0x stayed) and to nothing else, so each event carries a profile of its potion; H0 links an event to the event that produced its start stone; H2 to the same stone; H3 is diffuse. The circuit so far: events gather same-potion and same-stone history (encoder L1), questions read the matching event (decoder L1 H3, recall) and the same-potion events (decoder L1 H2). Open: what H3's diffuse attention carries; whether the potion profile can be read out of the event states (e.g. "this potion moves stones along one axis").

## Discussion notes, 2026-12-17: a childhood before Alchemy

Recorded by Claude from Zili Luo's own words (idea note `E:\ideas\study-08-next-idea-20261217.md`; prior-work map `E:\ideas\study-08-prior-work-20261217.md`).

**His idea.**
- Backprop is passive. The weights change because of an outside error between prediction and truth, not because the model itself realised anything.
- Human learning is active, "shoot the arrow first, then draw the target". A rough grounded anchor comes first, and meaning grows around it.
- New knowledge first takes a fast, clumsy bridge through existing pathways (L2 -> L1 -> concept). Later it widens into direct, broad integration (L2 <-> concept).
- An infant is "always training": no epochs and no optimizer. It goes through exposure -> speaking -> asking -> learning.
- The learning rule should change too. Genes build a first rule (and the first weights). Experience then polishes the rule, so each person ends up with a different mind (some are better at logic, others at spatial imagination).
- On Alchemy, the task itself is small; the difficulty is what surrounds it. An infant has already seen cubes and has learned space and a world model every second of its life. For an ML model, concepts are isolated knowledge.

**Claude's notes.**
- "Passive", stated precisely: the update is computed outside the model's own processing, and the forward pass has no say in what changes. SEAL lets the model choose its training data, but the change is still an outside gradient step.
- "Everything changes" needs a fixed level somewhere, or it regresses forever (a rule changes the rule that changes the rule...). Self-referential weight matrices (Irie et al. 2022) stop the regress at one matrix. Brains stop it at biochemistry. So: genes fix the architecture and the starting point, and experience changes everything above that. In neuroscience this is "metaplasticity". Individual differences from different starting weights are a fair analogy, not a claim about people.
- Study 08 already shows the isolation. The 20-hour network rebuilds the cube in every episode: axis subspaces are not shared across episodes (0.069 against a wrong cube's 0.056), and all-48-right flattens at about 0.40. The language-model subject, which arrives with a "childhood" of cubes, 3-bit codes and opposite pairs, named the cube from three examples (24/24).
- Prior work (from the map; all checked except where marked): In Constant, Pulvermüller & Tomasello 2023 (Hebbian, no optimizer), pre-learned word forms and referents link in about 10 paired exposures (55.8% by 10, 98% by 40), against 53.85% after 100 with no pre-learning (Fig. 4A; corrected 12-17 after a full read). The pre-learning uses the *same* items that are linked later, so this is item pre-training, not a reusable frame. Whether a childhood frame transfers to new symbols is still open, and that is exactly the Study 08 question. Hill et al. 2021 combine fast and slow word learning in a grounded agent. The clearest gap found is that no one learner goes listen -> speak -> ask under one lifelong rule.

**Proposed step: give the network a childhood.**
- Childhood world: objects with 3 *visible* binary properties, and actions that each flip one property. Exposure and prediction only, with no Alchemy task. Then train on symbolic Alchemy as now, where the properties are hidden behind arbitrary symbols. Mapping an arbitrary symbol onto the childhood frame is the L2 -> L1 -> concept bridge, as an experiment.
- Conditions:
  - **cold:** no childhood. TF_long_s0 can serve if its settings match.
  - **cube childhood:** as above.
  - **wrong childhood:** same size, but not cube-shaped (for example a ring of 8 states). This rules out "any warm-up helps".
- What would count as a yes: in the cube-childhood run, the axis subspaces are shared across episodes (clearly above 0.069; `24_combination_checks.py`). All-48-right also passes 0.40, or reaches it sooner (`14_cube_tests.py`). Edge alignment is in `18_directions.py`.
- Cost: 2 new runs, each a few hours of childhood plus about 10 h of Alchemy on CPU. The only new code is the childhood world and its data generator.
- The study's question would shift from "does the cube form from scratch?" to "is a cube from childhood reused?" That decision is his. He also wants a separate discussion of the architecture (stage b gate, a learning rule that changes) before anything is built. The changing rule comes after the childhood test, so that one result is not mixing two causes.
- Status: recorded only. No new training until he says go.

## Discussion notes, 2026-12-24: the hub handoff, taken step by step

Recorded by Claude from Zili Luo's own words. Source: `E:\ideas\AGENT_EXPERIMENT_HANDOFF.md`, his rough plan after the reading list. It proposes streams (geometry, Alchemy) feeding a shared hub of concept cells, non-backprop learning, wake-sleep replay, and Forward / Flip / Empty-cell tests.

**His decisions:**
- Keep it small. Run on this CPU machine. The RTX 4060 laptop is usually busy, and moving data there is a hassle.
- The direction stands. The handoff's problems are known; it is a rough idea.
- Start with the brain-area idea (stage (c) above) and move step by step, not one large build.

**Claude's review points (to settle one at a time):**
- Too many changes at once. Forward Convergence should first run with backprop only.
- Stream B in the handoff uses stone appearances. Study 08 uses arbitrary symbols. With appearances the cube is close to given (Study 07: 8 distinct appearances, consistent feature changes per potion, reward linear in features).
- Working out what each action does is the hard core. TEM transfers structure only because actions keep their meaning; Alchemy redraws its potions every episode.
- The tetrahedron (K4) can also be built from three commuting self-inverse actions, so the commutativity probe passes it too. Separating it needs "a then b = the third action". A cone is not a graph.
- "0% forgetting while frozen" cannot fail.
- The handoff's framing of the grokking runs and SAEs needs correcting (fresh-data backprop did generalise; the SAE found a cube code).
- Prior work to check before designing the reuse-or-recruit rule: latent cause inference (Gershman, Blei & Niv 2010) and graph schemas (Guntupalli et al. 2023). Both named from memory, unchecked.

**Later the same day, his further decisions:**
- The architecture should explore something other than the transformer. Attention worked before, but there are alternatives.
- Concept cells modelled on hippocampal concept cells. The Study 08 SAE gave too many features to name. Instead: group by co-appearance with the input, and say what each cell is for. Claude's suggestion is to build a small bank of sparse cells (winner-take-all) into the network, so that naming means reading each cell's firing against the input. Caution: forced cells will always hold something, so the Empty-Cell control and causal tests are still needed. Open: does a cell stand for a whole structure, a role inside it, or both? He deferred this.
- **Order (his):** first prove the proposed architecture is trainable, then add components one by one, proving each works. Start with the part that replaces attention, following how people learn: fast mapping first, then relating it to what is already known, then scaling concepts with ongoing experience. "Shallow at the beginning, deeper with exposure to more information."
- Claude's link to existing results: the 20-hour network already learned shallow before deep. 1-2-fact answers were exact by 90 min, and 3+-fact chaining grew slowly over 20 h (`17_miss_depth.py`).

**Step 1 started 2026-12-24:** `model_fw.py`, a fast-weight memory in place of attention.
- Write rules: Hebbian and delta. Reads ("hops") are a setting.
- Runs: 3 seeds x {fw-hebb, fw-delta, tf}, 30 min each, run side by side per seed (`E:\alchemy-s08\step1_runner.ps1`, logs `E:\alchemy-s08\S1_*.log`).
- Gate: recall about 1.0 and 1-2-fact answers well above guessing. 3+ facts are not expected with one read.
- Note: fw has 0.39M parameters, tf 0.92M.
- He also wants attention kept as an option: attention modified, or combined with the memory.

**Step 1 results, 2026-12-24 evening** (full table in README):
- Gate passed for seeds 0 and 2: recall 0.99-1.00, 1 fact exact, 2 facts 0.90-0.96, matching the transformer at the same budget (about 4,500 steps).
- 3+ facts near guessing for all three networks at this budget.
- Seed 1 fails to start for both memory rules, reproduced on the GPU. Next: diagnose the stuck start, then longer runs (GPU) and 2-3 reads (step 1b).
- GPU in use from now on: `E:\rocm-gpu\.venv`, `--device cuda:1`, with step budgets (`--batches`) instead of minutes.

**Seed-1 stall diagnosed and fixed, 2026-12-24 night** (details in README, "Why seed 1 stalls"):
- The stuck network uses its memory, but only as "the answer is one of this episode's stones" (0.93 of the probability there, 0.33 on the right stone). It never binds stone + potion to result.
- Starting weights, not episode order, decide it (swap test). 1 of 7 seeds never escapes, 1 escapes late.
- Easy start (`--repeat-frac 0.5 --easy-steps 500`) fixes it: seed 1 recall 0.98-0.99, determined accuracy 0.73-0.74 at 1,500 steps. A smaller learning rate does not.
- Same lesson as the spreading network in stage (a): binding needs an early signal. Easy start is the default for memory models from here on. Claude's reading, for Zili Luo to accept or refuse: this is a small version of the 12-17 childhood idea, a short period of easy repeats before the real task.

**Longer runs, 20,000 steps, seeds 0 and 1, all with easy start** (README, "Longer runs"):
- The fix holds; seed 1 trains like seed 0.
- The memory models flatten at about 0.79 determined accuracy. The transformer keeps climbing to 0.82 and leads on 3+ facts (0.58 vs 0.50-0.52) and 2 facts (0.99-1.00 vs 0.97). The early memory lead reversed after about 10,000 steps.
- One read cannot chain. Next is step 1b, 2-3 reads (`fw-delta-h2`, `fw-delta-h3`), which also narrows the parameter gap (0.39M → 0.49M+ vs 0.92M).

**JEPA-style objective, option for step 2 (his interest, 2026-12-24):**
- JEPA (LeCun 2022; I-JEPA, V-JEPA 2, LeJEPA) predicts in feature space rather than predicting tokens. A frozen encoder then carries small task models.
- V-JEPA 2's recipe matches the childhood plan: long exposure with no task, then a little action data on frozen features (Claude, from memory, to be checked by the reading list).
- The hook for Study 08: the 20-hour network's cube shows in its answers but barely in its memory geometry (stone vectors 0.42 cube-like), because the loss only scores answer tokens. A latent-prediction loss (state of A + potion p -> state of the result stone) asks the internal state itself to predict, which a cube coordinate does best.
- Limits:
  - Symbols are arbitrary, so the targets must be a stone's in-episode state, which makes the anti-collapse regularizer essential.
  - JEPA's usual advantage, ignoring unpredictable detail, hardly applies to clean symbols.
- Use: compare childhood with answer prediction against childhood with latent prediction, in step 2. Not before step 1 is read. He wants to read the original papers first (reading list, Part C).

## Discussion notes, 2026-12-25: concept first, then an explaining translator

- **His framing:** "we can't do everything on our own". Small checks of combinations of existing methods, across fields, are a better first step than proposing something entirely new at once. He accepts that step 1 uses existing parts (fast weights: Schlag et al. 2021, Ba et al. 2016; reads as hops: Sukhbaatar et al. 2015) trained by backprop.
- **His next step:** "concept filling". Form a new concept first, then translate it into language as a whole, unlike next-token prediction. Claude's recommendation, which he accepted: do it now in a small form, before the concept cells. The pathway (episode → concept → translation) is what the concept cells will later fill. In Alchemy, "concept" (the chemistry) and "language" (symbols redrawn every episode) separate cleanly. Correction recorded: our networks were already not next-token predictors; the real change is one shared, question-free concept that every answer comes from.
- **The translator, in his words:** it should not behave like an LLM that produces good language. It should roughly describe the concept in a form a person can understand and check. It could reuse a grammar, e.g. for "? p s": `p1,s1 -> s2 + p2,s2 -> s3 --> p,s -> s3`, a reasonable account of its thinking.
- **Built from this** (design: STEP2_CONCEPT_DESIGN.md): a grammar of lines `stone potion outcome RULE`, a rule engine (`derive.py`) whose proofs are checked sound on the probe set (they cover 39% of the certain answers within 12 lines), and a concept network (`model_concept.py`) with a direct answer head and the grammar translator.
- **Limit Claude flagged:** the translator imitates the rule engine's proofs, so a valid explanation shows the concept supports that derivation, not that the network thinks that way (the chain-of-thought faithfulness problem). An edit test addresses it in part.
- JEPA-style filling (2b) comes after 2a. He will read about JEPA collapse while 2a runs.

## First steps when started

1. Oracle for arbitrary symbols; measure its cost per episode.
2. Episode generator: 1,536 complete chemistries (or the structure alone, since perception is gone), random symbols, moves in random order, optional reward symbols.
3. Stage (a) network, with gates in place; training on outcomes only.
4. Uncertainty comparison and probes against the oracle timeline.

## Open questions

- How the asking would be trained (reward for right answers minus a cost per question, or reading the probed "missing" state directly), and scored against the oracle's best questions.
- Whether chemistries with missing edges (108 other graphs) come in later.
- A translator from node states to words (his "like chain of thought"): structured concept labels first; language later, since an LLM translator brings its own knowledge.
- What counts as failure: no concept decodable beyond chance, or concepts decodable before the oracle says they are determined (which would point to a leak or a shortcut).

## Related work named during the discussion (unchecked unless stated)

- Spreading activation: Collins and Loftus (1975).
- Working memory in sustained activity (prefrontal studies) vs in short-term synaptic change: Mongillo, Barak and Tsodyks, "Synaptic theory of working memory" (2008).
- Global workspace theory: Baars (1988); Dehaene's global neuronal workspace. In ML: Goyal, Bengio et al., "Coordination Among Neural Modules Through a Shared Global Workspace" (ICLR 2022); Recurrent Independent Mechanisms.
- Context-dependent gating against forgetting: Masse, Grant and Freedman (2018). Prefrontal cortex as context controller: Miller and Cohen (2001).
- Domain-general "multiple-demand" network (Duncan); language network (Fedorenko). Hub-and-spoke semantic memory: Patterson, Nestor and Rogers (2007).
- Maps formed from experience: clone-structured cognitive graphs (George et al. 2021); Tolman-Eichenbaum Machine.
- Persistent-state sequence models: state-space models such as Mamba.
- Mixture-of-experts specialisation: Mixtral's report found experts specialised more by token type and syntax than by topic (from memory).
- Abstention: Wang, Shou, Gong, Duan, Jiang, "No Answer is Better Than Wrong Answer" (Findings of EMNLP 2020; abstract read); "Honesty over Accuracy" (arXiv 2511.11500; search summary only).
- Alchemy: Wang et al. (2021, arXiv 2102.02926), designed for agents that run experiments; Saha, Aminmansour and Fyshe (arXiv 2511.19328), which turned it into in-context prediction (read, Study 07). Re-read 2026-12-13 (sections 1-3.2 verbatim, the rest from a summary only): their evidence is behavioural (accuracy curves, factorised P[A], P[B|A], P[C|A∩B]) plus test-time ablations; no probing or geometry of internal states, and their Section 8 reportedly says they do not localise the representations behind the stages (quote unverified). Stone feature tokens are a fixed vocabulary (108-way head = 3 x 3 x 3 features x 4 rewards, so the target includes reward) and potion pairs are consistent across chemistries; only the chemistry is redrawn. Their global reward ablation (accuracy < 10%) is read as "reliance on the reward features". Study 07 found reward equals cube position and the answer's reward is not determined once reward is hidden; whether that alone bounds their ablated accuracy is not yet checked.
- Slot attention: Locatello et al. (2020), used in the Study 07 follow-up.

## Discussion notes, 2026-12-27: the monitor, inside the concept, and the hypercube family

Recorded by Claude from Zili Luo's own words.

- **The translator was meant as a monitor.** "my original idea is the translator is used to monitor the anser head's reasoning process. like we need to check what's happend before the final answer. but now the translator itself becomes a answer pathway." Built as step 2c (`40_monitor.py`): it reads the answer head, cannot change it, reports the head's answer. He also brought a hypothesis that the translator and the answer head fight on z over the NOPROOF questions; measured in `45_grad_conflict.py` (weak, in seed 1 only; AUTONOMOUS_LOG entry 9).
- **The concept cells interest him most:** "it proves that the world information are actually stroed in the concept cells." He asked what the matrices on the slots are (fixed after training; the memory M and the concept are rewritten every episode) and whether parts of the concept are always dependent (mostly not; `46_concept_space.py`).
- **The world is in the slow weights; the model cannot tell what world it is in.** A world-type classifier would need retraining for every new shape: "the model is lacking of the scaling on its own?" His proposal: extend by a reduction-like rule to the n-th world. He means the hypercube family, and he does not want solving to rest on enumerating worlds: "you dont need to know all the possibilities to slove the alchemy... the most foundmental is the p + s relation". Corrected in discussion: a potion sets one bit (not flips it), so at n = 1 the partner is forced and one observation fixes everything; the uncertainty about partners starts at n = 2.
- **Something is missing that he cannot yet name:** "i still think we are lacking of something that i cant precisely express. but have some note is a good thing." Draft note with candidates: [HYPERCUBE_FAMILY_DESIGN.md](HYPERCUBE_FAMILY_DESIGN.md).
- **His answer to "what is missing": not one piece, a system.** "i think its all this kind of things, its not just a single aspect. for example, brain itself is a very complex system, dispite disabling some of it(injury) will not disable the whole brain. and a small model itself cannot expose to everything." Next direction he proposed: "i think we need to somehow firstly get rid of the output part? Like the translator pathway is actually something on the track, as the translator broken is not affect the world-concept route, the reasoning is still there, just not something can be expressed in language." Claude's correction, for the record: the separation held only when the concept was frozen (step 2c); in joint training (step 2a) the translator did lower the answer route (0.842 to 0.603 / 0.797 inferred). Whether "no output" means no answer head while the concept forms (a latent-prediction objective, JEPA-like, readouts mounted afterwards) is the reading Claude proposed; he has not confirmed it.
- **A tight concept, so the model must consolidate (chosen over compressing the trained code).** After script 47 (about 400 of 1024 directions keep most answers): "i think we can go with B first, like there exist a theory that human's working memory is very small like 7+-2 slots, and we can somehow make this tight, so the model need to figure out a way to do the consolidation, where the consolidation does not greatly affect the result? or make it fit as more cases as possible with limited memory available." Built as step 2d (AUTONOMOUS_LOG entry 10). Noted in discussion: the network already has 8 slots, inside 7 +- 2; what is not tight is each slot's width (128 numbers). A float can still carry many bits, so width alone is not a hard capacity limit; a noise limit is the follow-up if width alone does not bite.
- **Next after the limit: wide capacity that consolidates to the smallest it needs.** "we need to test the limit of the tightness, and then see how can we make this effective even if we give it 128 dim per concept. the desired behavior is if we adding more concept cells, or expand the dim, the consolidation process can make it only train on smallest dim? like i think right now if we add more dim or concept cells, we will ended up with all of them learned something. but the next process is how can we merge/cluster thos things." Proposed test (Claude): the number of dimensions and slots a wide network ends up using should match the limit found in step 2d, whatever width it starts with (8 x 128 and 16 x 128).
- **Find the theoretical smallest concept for Alchemy, then make the network work at it.** "bigger means it potentially learned more things, like the GPT-4.5 ... but we can't deny that human's brain is very effcient and we need to find that point to balance information loss and effciency. like we should have the theorically smallest value for alchemy, and see if that is possible, and how we can made it work with that value." Claude's count for a fully known episode: structure 22.2 bits (4,838,400 worlds) + which 8 of 24 stone tokens 19.5 bits + which 6 of 16 potion tokens 13.0 bits = 54.7 bits; the binding to symbols costs more than the cube structure. A bound in bits needs a capacity measured in bits (noise on the squeezed numbers, a variational information bottleneck), since a real number has no fixed number of bits.
- **Next step proposed by him: an echo state network with biology built in, all at once.** After discussing reservoirs ("seems its just something similiar like spreading activation on the ASKnet?"): "I think we can try the ESN in the next step but with some modifications at once where we take the insight from the biology as follows: 1. a cell can not fire if it fires in previous n round 2. W needs a change(SET) 3. input is sequencial 4. the fire is a wave-like thing, so we need a new activation function compare to fully linear like relu 5. there are some suppress cells, when they fire, the supress near neibors?" Claude's reply (proposed, not approved): build all five as switches and run leave-one-out, so each feature's effect can be told apart.
- **The reservoir is the concept part; other areas read it.** He agreed with the five-switch design and added: "for the neigbor, i think we can somehow check what those 'supress cells' do biologically. and on your risk 1. i think the ESN is the concept part, like we still need other parts of the 'brain' like the translator? and lets say we treat the ESN as a 3D structure, then we can represent each cell's pos in a 3D matrix. and then we can somehow select each k or each cell fire above the instensity and out put that time t's matrix. as fire -> 1 not fire ->0? but this still sounds like lacking the concept aggregate part? maybe the t's matrix needs to be borader then 0 and 1? A wave truple like (freq,intensity,duration)?" Claude's reply: a spike has no intensity of its own, so per cell use what a downstream neuron receives (a leaky synaptic trace of the spikes) or (spike count, first-spike latency) over a window; the aggregate is a separate concept-cell area learning by competition (his earlier "group them by co-appearance"); inhibition in three kinds (PV gain control, SST surround suppression, VIP disinhibition, which could carry the question).
