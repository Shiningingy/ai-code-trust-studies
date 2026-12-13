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
- **The cube is not there yet.** The world implied by the attention network's 48 answers forms the cube graph in 0.2% of late steps (oracle: 96%), and the geometry of its memory adds little beyond what co-occurrence in events gives for free. It answers question by question with local rules.
- Concept probes: which stones have appeared is decodable; potion opposites are not; stone distance only faintly.

Running now: two 10-hour attention runs, one on fresh data and one on a fixed set of 50,048 episodes with strong weight decay (the grokking setup), with hourly snapshots to see whether the cube forms with longer training.

## Related work

The closest study is Saha, Aminmansour and Fyshe, "Understanding the Staged Dynamics of Transformers in Learning Latent Structure" ([arXiv 2511.19328](https://arxiv.org/abs/2511.19328)): a small transformer trained on Alchemy learns recall before structure, in stages. Study 07 in this repository checked that paper's released data. Differences here: symbols carry no meaning across episodes, a recurrent (spreading-activation) network is compared with attention, and answers are scored against an exact oracle split into certain and open cases. Further related work is listed in [PLAN.md](PLAN.md).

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
| `14_cube_tests.py` | Is the cube in the network's answers or in its memory? |
| `05_plot_stage_a.py` | Figure of the first runs |

## How to run

Python 3.13, PyTorch 2.15 (CPU), NumPy, SciPy, Matplotlib; dm_alchemy (commit 68a26254) only for `01_oracle_check.py`. Checkpoints and the cached probe set are written to `--cache-dir` (default `E:\alchemy-s08`).

```
python 01_oracle_check.py
python 03_train.py --arch tf --minutes 90 --tag TF_s0
python 06_accuracy.py --ckpt <cache>/TF_s0.pt --arch tf
python 14_cube_tests.py --ckpt <cache>/TF_s0.pt
```
