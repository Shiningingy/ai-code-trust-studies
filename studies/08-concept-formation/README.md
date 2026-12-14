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
| symbol | 73 | which stone or potion token the question is about (precision 1.00) |
| "fixed" | 83 | the answer is fixed, not tied to any answer token |
| other task concepts | 34 | e.g. shown and the stone stays; potion not yet seen |
| unexplained | 113 | nothing in the dictionary (best precision 0.15 or less) |

Which group carries the cube (`22_where_is_the_cube.py`):

| Group | Edge alignment, true / wrong cube | Inferred accuracy without it | Shown accuracy without it |
|---|---|---|---|
| all features kept (reference) | 0.14 / 0.00 | 0.805 | 0.999 |
| symbol | 0.03 / 0.00 | 0.539 | 0.826 |
| "fixed" | 0.31 / 0.00 | 0.732 | 0.779 |
| other task concepts | 0.12 / 0.00 | 0.797 | 0.989 |
| **unexplained** | **0.40 / 0.00** | **0.598** | 0.994 |

- The features the dictionary cannot name hold the strongest cube alignment, and removing them costs 21 points on rule-fixed unseen answers while recall stays at 0.994. They are the network's machinery for inference, and they line up with the cube's axes.
- The "fixed" features are the recall machinery: without them, shown answers drop to 0.78.
- The SAE itself loses some information (inferred 0.878 unedited, 0.805 rebuilt from all features), so knock-outs are compared with 0.805. One seed, one SAE, one layer.

## Related work

This study grew out of Saha, Aminmansour and Fyshe, "Understanding the Staged Dynamics of Transformers in Learning Latent Structure" ([arXiv 2511.19328](https://arxiv.org/abs/2511.19328)): a small transformer trained on Alchemy learns recall before structure, in stages. Study 07 in this repository checked that paper's released data and the data question behind its reward ablation (no model run). That paper's evidence is behavioural (accuracy and test-time ablations); it does not look for the structure inside the model, which is what this study does. Other differences: symbols carry no meaning across episodes, a recurrent (spreading-activation) network is compared with attention, and answers are scored against an exact oracle split into certain and open cases. Further related work is listed in [PLAN.md](PLAN.md).

## Files

| File | What it does |
|---|---|
| `oracle.py`, `01_oracle_check.py` | Exact oracle and its check against dm_alchemy's 1,536 chemistries |
| `02_how_many_experiments.py` | Experiments needed before the structure is known (random order 11.9, greedy 8.2) |
| `data.py` | Episodes with arbitrary symbols |
| `model.py`, `model_tf.py` | Spreading-activation network; attention network |
| `03_train.py` | Training on true outcomes and comparison with the oracle |
| `04_recall_check.py`, `06_accuracy.py` | Recall and accuracy split by what the oracle can know |
| `07_fixed_world_check.py` | Sanity check: one fixed chemistry is learned in about a minute |
| `08_sink_check.py`, `12_sink_detail.py`, `13_plot_start_weight.py` | Attention on START |
| `09_concept_probe.py`, `11_concept_probe_v2.py`, `10_build_probe_set.py` | Concept probes and their labelled episodes |
| `14_cube_tests.py` | Is the cube in the network's answers or in its memory? (results per snapshot in `output/stage_a/TF_long_s0/`) |
| `15_knows_what_it_knows.py`, `16_asking.py` | Does it know when it knows; does it choose informative experiments (`output/stage_a/asking/`) |
| `17_miss_depth.py`, `18_directions.py`, `19_causal_edit.py` | Where it misses by inference length; edge alignment inside the network; causal edit (`output/stage_a/inside/`) |
| `20_concept_dictionary.py`, `21_feature_meaning.py`, `22_where_is_the_cube.py` | Sparse autoencoder, concept dictionary, which features carry the cube |
| `05_plot_stage_a.py` | Figure of the first runs |

## How to run

Python 3.13, PyTorch 2.15 (CPU), NumPy, SciPy, Matplotlib; dm_alchemy (commit 68a26254) only for `01_oracle_check.py`. Checkpoints and the cached probe set are written to `--cache-dir` (default `E:\alchemy-s08`).

```
python 01_oracle_check.py
python 03_train.py --arch tf --minutes 90 --tag TF_s0
python 06_accuracy.py --ckpt <cache>/TF_s0.pt --arch tf
python 14_cube_tests.py --ckpt <cache>/TF_s0.pt
```
