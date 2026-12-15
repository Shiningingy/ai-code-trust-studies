# Study 07 follow-up: does a small K-node model learn the withheld-pair task, and do all its nodes contribute?

A light trial, run 2026-12-12 (one night, CPU only). Zili Luo's hypothesis: the Alchemy chemistry has 8 stones, so a model built from 8 modular nodes should learn the task, and all 8 nodes should take part. This is a test of whether that idea works at all, not a comparison with the paper's transformer, and a negative or confusing result was an accepted outcome.

Every number below is printed by a script in this folder and saved under `output/`.

## Short answer

1. **It learns.** With K = 8 nodes, all 5 seeds reach 100% on the 165 held-out chemistries (answer appearance, all 3 features) by epoch 2 or 3. With the support moves scrambled (same stones, wrong links) accuracy falls to 0.26 to 0.30, near the 0.25 chance of guessing within the right half, so the model reads the transition structure. (`summary.txt`)
2. **8 is enough, but this sweep does not show 8 is special.** K = 2 fails (mean 0.43). K = 4 solves 4 of 5 seeds, more slowly (epochs 5 to 17; one seed ends at 0.91). K = 8, 16 and 32 solve every seed within 3 epochs.
3. **At K = 8, most nodes contribute, not all.** Removing one node at a time: 6, 7, 8, 8 and 6 nodes cost more than 5 points of accuracy (mean 7.0 of 8); two seeds have one node whose removal costs nothing. Given more nodes, the count of single nodes that matter does not track 8: K = 16 gives 6 to 8, K = 32 gives 2 to 7 (with 17 to 22 near-idle). (`fig_nodes_used.png`)
4. **The nodes do not form one-node-per-stone.** At K = 8 the 8 stones of an episode land on 4.5 to 5.3 different nodes on average (largest-weight node per stone), and even with 32 nodes on at most 7.3. The answer pointer seldom points at the node that holds the answer stone (0.11 to 0.70 at K = 8). Whatever the model learns, it is spread across nodes, not a clean 8-state machine.
5. **Reward slot.** For K >= 8: right reward value in 100% of "shown" and "query-hidden" queries, and "_" in 100% of "all-hidden" queries, never a wrong guess. The all-hidden case is easy by construction (no reward appears anywhere in its input); see Limits.

## Decisions made with Zili Luo (2026-12-12, night)

| # | Decision | His ruling |
|---|---|---|
| D1 | Which chemistries | The paper's 1,536 complete chemistries and its released split, 1,371 train / 165 validation |
| D2 | Comparison | None. Success = held-out accuracy rises clearly above chance (1/8, 1/4 from Study 07) |
| D3 | Training | Backpropagation first; forward-forward possibly later on the same model |
| -  | Reward slot | His idea: input `(a, b, c, _)` with the reward hidden, and see whether the model outputs `_` when the reward cannot be known |
| -  | Assignment | Learned soft assignment (not "stone k -> node k"), so that whether all 8 nodes contribute is a real question |
| -  | Defaults accepted | Node = small private MLP; one readout; withheld-pair task only, all 3 pairs; K = 4, 8, 16 added as a check on "8"; CPU; numbered as a Study 07 follow-up |

Claude's additions within those rulings: K = 2 and 32 and 5 seeds instead of 3 (each run takes minutes); no penalty that pushes nodes to be used or unused, so that collapse onto a few nodes would show up as a result; the scrambled-moves control.

## Task and data

Withheld-pair task, as in Study 07 item 6 and the paper: in one chemistry the 8 moves of one potion pair are hidden; the 16 visible moves are the support; each of the 8 hidden moves is a query (start stone + withheld potion -> which stone?).

- Chemistries: built by `../alchemy_common.py` from dm_alchemy (commit `68a2625`, unpatched). Validation ids read from the paper's `heldout_val.json` (sha256 `76dbcc73...`, same hash as Study 07); training = the other 1,371.
- Unlike the paper, every chemistry is used with all 3 withheld pairs (the paper withholds one per chemistry). The held-out set is still held out by chemistry. Accuracy on just the paper's withheld pair is reported separately (`paper-pair subset`) and is the same.
- Three reward conditions per (chemistry, pair):

| Condition | Rewards in the input | Correct reward-slot output |
|---|---|---|
| shown | all | the answer's reward |
| query-hidden | support shows rewards, query stone's is `_` | the answer's reward (the answer stone always appears in the support: 32,904 of 32,904 train, 3,960 of 3,960 val) |
| all-hidden | none | `_` (Study 07: all 4 values are possible for every query) |

- Sizes: 12,339 training episodes, 1,485 validation episodes (98,712 and 11,880 queries).
- `00_check_data.py`: the Study 07 rule (other half, same two visible potions; no reward used) gives exactly one stone and it equals the target in 98,712 of 98,712 training and 11,880 of 11,880 validation queries; no reward token leaks into any all-hidden episode.

## Model (`nodenet.py`)

1. The 16 support moves give 32 stone observations (start and end of each move), duplicates included. The model is not told there are 8 stones or which observations are the same stone.
2. K nodes, each with its own learned starting state, compete for the observations (slot attention, Locatello et al. 2020): each observation spreads one unit of weight over the K nodes.
3. A soft state machine: for each potion colour p, `T[p, k, l]` = sum over support moves with colour p of (start weight on node k) x (end weight on node l).
4. Three rounds of message passing along T, both directions; each node updates with its own private MLP.
5. The query stone is assigned to nodes the same way; with the potion it forms a query; a pointer (softmax over nodes) picks an answer mix; heads read the answer's 3 appearance features and the reward slot (-3, -1, +1, +15 or `_`).

The model sums over support moves, so their order cannot leak. Parameters: 0.33M (K = 2) to 3.1M (K = 32); 0.88M at K = 8.

Training (`train.py`): Adam, learning rate 1e-3 with 200 warm-up steps, batch 64 episodes, gradient clip 1.0, 40 epochs, loss = cross-entropy on the 3 features + cross-entropy on the reward slot, evaluation on the validation set after every epoch. "Solved" uses the paper's Appendix E rule (accuracy >= 0.95 for 3 evaluations in a row).

## Results

Full tables: `output/summary.txt`. Per-run curves: `output/runs/K<k>_s<seed>/metrics.jsonl`; final state, per-node ablation, node x reward-level and node x latent-corner counts: `final.json`.

| K | Seeds solved | Epoch solved | Final val accuracy (mean / min) | Scrambled-moves control | Nodes that matter (drop > 0.05), per seed | Near-idle nodes (drop <= 0.01) |
|---|---|---|---|---|---|---|
| 2 | 0/5 | - | 0.431 / 0.240 | 0.16-0.27 | 2, 2, 2, 2, 2 | 0 |
| 4 | 4/5 | 5, 6, 7, 17 | 0.983 / 0.914 | 0.27-0.30 | 4, 4, 4, 4, 4 | 0 |
| 8 | 5/5 | 2, 2, 2, 2, 3 | 1.000 / 1.000 | 0.26-0.30 | 6, 7, 8, 8, 6 | 1, 0, 0, 0, 1 |
| 16 | 5/5 | 2, 2, 2, 2, 2 | 1.000 / 1.000 | 0.27-0.28 | 7, 6, 8, 6, 7 | 5, 6, 4, 7, 6 |
| 32 | 5/5 | 2, 2, 3, 3, 3 | 1.000 / 1.000 | 0.27-0.29 | 2, 4, 7, 6, 5 | 21, 22, 21, 17, 19 |

![validation accuracy](output/fig_val_accuracy.png)

![nodes used](output/fig_nodes_used.png)

Usage (orange crosses) and importance (blue dots) part ways above K = 8: at K = 32 about 20 to 25 nodes receive weight, but only 2 to 7 of them cost more than 5 points when removed alone.

## Limits

- **Single-node removal undercounts shared work.** If two nodes can stand in for each other, removing either alone costs little, so "nodes that matter" is a lower bound on what the model uses. The low counts at K = 32 may mean redundancy rather than few nodes. Removing groups of nodes was not done.
- **The task is easy for this architecture.** Solved in 2 to 3 epochs, so the trial cannot tell a model that tracks the 8 stones from one that found another route. The paper's slow, staged learning is not reproduced here, and nothing here is comparable with it: different architecture, learning rate (paper 1e-4), data (all 3 pairs) and size.
- **The all-hidden abstention is easy.** In that condition no reward appears anywhere in the input, so "output `_`" can be read off the input. The harder test, hiding only some rewards, is the second run below.
- **"Which node holds which stone"** uses the largest-weight node per stone, averaged over that stone's observations. A stone's weight can be split over several nodes; the soft weights are in the checkpoints, not analysed further.
- Node x latent-corner tables are saved but not interpreted: without a canonical labelling of the corners across chemistries (and with no reward, chemistries come in groups of 16 that look alike, Study 07), they are hard to read.
- One task, one architecture, one learning rate, 5 seeds per K, 40 epochs. Forward-forward not tried (D3).

## Second run: hide only some rewards (2026-12-12, Zili Luo's choice of next step)

The all-hidden abstention above is easy, so Zili Luo chose the harder test: hide some rewards and see whether the model abstains only when the answer's reward truly cannot be known.

**Condition "partial"** (added as a fourth condition to the other three; `episodes.resample_partial`): in each episode the rewards of a random 1 to 7 of the 8 stones are hidden wherever those stones appear. Each query's target is the answer's reward if every look-alike chemistry that agrees with all visible rewards gives the same answer reward, else `_`. Training masks are redrawn every epoch; validation masks are fixed (seed 777) and the same for every run. Each query falls into one kind:

| Kind | Meaning | Correct output | Validation queries |
|---|---|---|---|
| visible | the answer stone's own reward is shown | its reward (can be copied) | 2,057 |
| inferable | hidden, but fixed by the other visible rewards through the cube | its reward | 1,391 |
| unknowable | not fixed | `_` | 512 |

`05_check_partial.py`: the look-alike groups rebuild Study 07 exactly (288 groups of 16, 8 reward layouts each), and a second, brute-force derivation over the chemistries disagrees with 0 of 3,960 validation and 0 of 32,904 training labels. With 3 or fewer stones hidden the answer's reward is always recoverable; unknowable queries appear only from 4 hidden stones on, mixed with inferable ones, so the number of hidden stones alone does not tell the model when to abstain.

A model that only copies visible rewards and abstains otherwise would score 0 on inferable queries; anything above 0 there needs inference through the cube.

**Results** (K = 4, 8, 16 x 5 seeds, 60 epochs; `output/summary_partial.txt`, `output/runs_partial/`, figure below):

| K | Answer appearance, partial | Inferable: right reward | Unknowable: abstained | Score (right +1, abstain 0, wrong -1) |
|---|---|---|---|---|
| 4 | 0.994-1.000 | 0.985-1.000 | 0.977-1.000 | 0.986-1.000 |
| 8 | 0.983-1.000 | 0.953-1.000 | 0.875-1.000 | 0.919-1.000 |
| 16 | 0.993-1.000 | 0.984-0.999 | 0.990-0.998 | 0.988-0.998 |

![reward slot, partial](output/fig_partial_reward_slot.png)

- **The model infers hidden rewards and abstains mostly where it should.** Inferable rewards are right in 95 to 100% of queries (copy-only: 0%), and unknowable queries get `_` in 87.5 to 100% (14 of 15 runs at 97.7% or more). Wrong guesses on unknowable queries: 0 to 2.3% in 14 runs.
- The weakest number, K = 8 seed 3, is the last epoch only: that run scored 1.00 inferable / 1.00 unknowable at epochs 56 to 59 and dipped to 0.953 / 0.875 at epoch 60 (`runs_partial/K8_s3/metrics.jsonl`). The learning rate is constant, so the last epoch can wobble; the reported value is the last epoch for every run, not the best.
- **K = 4 now solves every seed** (answer appearance >= 0.994), with more epochs and the extra condition; it is the slowest to learn when to abstain (figure, right panel). So the second run also does not single out 8.
- Node use at K = 8: 6 or 7 nodes matter by single-node removal, 0 to 2 near-idle; K = 16: 5 to 9 matter, 3 to 9 near-idle.
- Limits: `_` is still a taught label, so the result is "learned when the answer's reward is fixed by what is shown", given exact labels; it is not self-discovered uncertainty. Labels assume every chemistry in a look-alike group is equally possible, as in the data. Not checked: which visible rewards the model relies on, or how it behaves on hiding patterns outside 1 to 7 random stones.

## Related work found during planning (not read in full)

- Wang, Shou, Gong, Duan, Jiang. "No Answer is Better Than Wrong Answer: A Reflection Model for Document Level Machine Reading Comprehension." Findings of EMNLP 2020. https://aclanthology.org/2020.findings-emnlp.370/ . Zili Luo's source for the reward-slot idea. Abstract only: a two-step training procedure "to identify the no-answer and wrong-answer cases" on Natural Questions.
- "Honesty over Accuracy" (arXiv 2511.11500): scores a right answer +1, an abstention 0, a wrong answer negative. Search-result summary only.
- Cortes, DeSalvo, Mohri. "Learning with Rejection" (2016); the reject option goes back to Chow (1970). From memory, not checked.
- Slot attention: Locatello et al., "Object-Centric Learning with Slot Attention" (NeurIPS 2020); used as the assignment step here.

## How it was run

- Python 3.13.0; torch 2.15.0+cpu, numpy 2.5.5, scipy 1.18.1, matplotlib 3.11.2 (`output/environment_pip_freeze.txt`). CPU only (AMD Ryzen 7 9800X3D); the AMD GPU was not used.
- dm_alchemy at commit `68a26254b5c0f15e84fa0c15d66bf0c626ede8e0`, unpatched, in `E:\alchemy-s07f\dm_alchemy_src`. `heldout_val.json` fetched from the paper's anonymous repository as in Study 07 (path in `../README.md`) and checked by hash.

```powershell
$e  = "E:\alchemy-s07f"
$py = "$e\venv\Scripts\python.exe"
& $py -B 00_check_data.py --dm-alchemy-src "$e\dm_alchemy_src" --val-file "$e\released\heldout_val.json"
& $py -B run_all.py      --dm-alchemy-src "$e\dm_alchemy_src" --val-file "$e\released\heldout_val.json" --ckpt-dir "$e\ckpt"
& $py -B report.py
# second run (partial reward hiding)
& $py -B 05_check_partial.py --dm-alchemy-src "$e\dm_alchemy_src" --val-file "$e\released\heldout_val.json"
& $py -B run_all.py --partial --ks 8,4,16 --epochs 60 --dm-alchemy-src "$e\dm_alchemy_src" --val-file "$e\released\heldout_val.json" --ckpt-dir "$e\ckpt"
& $py -B report_partial.py
```

`run_all.py` runs K in {2, 4, 8, 16, 32} x seeds 0 to 4, four at a time with 3 threads each; the whole sweep took under an hour. Checkpoints stay in `E:\alchemy-s07f\ckpt` and are not committed.
