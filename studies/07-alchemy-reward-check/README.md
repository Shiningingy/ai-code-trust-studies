# Study 07: Alchemy chemistries: is reward a position marker?

A check of the data, with no model run, on the chemistries of DeepMind's Alchemy benchmark (Wang et al. 2021, [arXiv 2102.02926](https://arxiv.org/abs/2102.02926)) as they are reused in "Understanding the Staged Dynamics of Transformers in Learning Latent Structure" (Saha, Aminmansour and Fyshe, [arXiv 2511.19328](https://arxiv.org/abs/2511.19328)). Every number below is printed by a script in this folder and saved under `output/`.

**Status: data check complete (run 2026-12-07). Not peer reviewed. No model was trained or run, so nothing here says which cue a trained model uses.**

## The question

The later paper trains a small transformer on Alchemy as a prediction task: given example moves from one chemistry, predict the stone that a potion leads to. Each stone is written as three appearance features and a reward, and the paper reports that accuracy falls sharply when the reward is hidden on every stone at test time. A chemistry is a cube of 8 stones, which reads to me like a small state machine. So I asked two things about the data itself:

1. Does reward work as a position marker on that cube?
2. With no reward shown anywhere, can the answer still be worked out?

## Result in short

- **Reward is a position coordinate.** In all 1,536 complete chemistries the reward level of a stone equals its number of moves from the -3 stone, and every move changes reward by exactly one step (36,864 moves, 0 exceptions).
- **Reward says nothing about appearance.** Knowing a stone's appearance gives 0 bits about its reward, and the best guess of reward from appearance is 3/8, the same as a constant guess.
- **Without any reward, the appearance of the answer is still determined.** In the withheld-potion-pair task, the answer is the one stone in the other half that accepts the same two visible potion colours as the start stone: 36,864 of 36,864 queries (1,536 chemistries x 3 withheld pairs x 8 start stones).
- **Without any reward, the reward of the answer is not determined.** Chemistries that look identical without reward disagree on the answer's reward for every query; all four reward values occur.
- **As a locator, reward alone is weak.** With the correct half known, reward singles out the answer in 1/4 of the queries.
- **Count.** This enumeration gives 1,536 complete chemistries, and the data released with the later paper holds the same 1,536 (all 258,048 of its example lines were reproduced).

What this does not show is in [Not done or not verified](#not-done-or-not-verified). In particular, whether the paper's accuracy counts the reward part of the answer was not checked.

## Who did what

The question is mine. The scripts were written and run with Claude Code under my direction.

## The set of chemistries

A chemistry is one choice of potion map (48), stone map (8), graph (109) and rotation (4). `01` builds these from dm_alchemy's own functions and gets 48 x 8 x 109 x 4 = 167,424, the paper's total.

"Complete" here means every one of the 8 stones has 3 outgoing moves, the same test as `is_graph_complete` in the later paper's code. Exactly 1 of the 109 graphs passes, so the set is 48 x 8 x 4 = **1,536 chemistries**. All 1,536 differ in what a model would see.

The data released with the later paper holds 1,371 training + 165 validation = 1,536 complete chemistries in each of the three datasets checked, and their ids equal this set (`04`).

## Scripts

| File | What it does | Output |
|---|---|---|
| `alchemy_common.py` | Loads dm_alchemy's `types/stones_and_potions.py` and `types/graphs.py` by path and turns each chemistry into a plain record: 8 stones (latent position, appearance, reward) and 24 moves (stone, potion colour, stone). | none |
| `01_enumerate_and_count.py` | Counts components, readings of "complete", and duplicates under six notions of "the same chemistry"; also builds all 167,424. | `output/01_counts.txt` |
| `02_reward_and_appearance.py` | Items 1 to 5 and 7: reward multiset, neighbour rule, reward against appearance, potion colour against reward direction and against visible features, other constants. | `output/02_reward_and_appearance.txt`, `output/02_appearance_reward.csv`, `output/02_potion_feature_change.csv` |
| `03_withheld_pair.py` | Item 6: the withheld-potion-pair task, over 1,536 chemistries x 3 pairs x 8 start stones = 36,864 queries. | `output/03_withheld_pair.txt` |
| `04_compare_released_data.py` | Reads six released train/validation files and replays every support and query line on the chemistry with the same id here. | `output/04_released_data.txt` |

## How it was run

- Python 3.13.0, numpy 2.5.5, scipy 1.18.1 (`output/environment_pip_freeze.txt`). Only numpy and scipy are used; the other packages in that list were installed and turned out not to be needed.
- dm_alchemy: `https://github.com/google-deepmind/dm_alchemy`, commit `68a26254b5c0f15e84fa0c15d66bf0c626ede8e0` (2023-04-04), cloned into `dm_alchemy_src` inside this folder (not included in the repository).
- **Patches to dm_alchemy: none.** The package is not installed. Its `__init__.py` imports the Docker and gRPC environment loader, so `alchemy_common.py` registers two empty stand-in packages and runs only `types/helpers.py`, `types/stones_and_potions.py` and `types/graphs.py` as they are. Each output file records the commit and that the working tree is clean.

Commands (PowerShell, from this folder):

```powershell
git clone https://github.com/google-deepmind/dm_alchemy.git dm_alchemy_src
git -C dm_alchemy_src checkout 68a26254b5c0f15e84fa0c15d66bf0c626ede8e0
python -m venv .venv
.venv\Scripts\python.exe -m pip install numpy scipy
.venv\Scripts\python.exe -B 01_enumerate_and_count.py
.venv\Scripts\python.exe -B 02_reward_and_appearance.py
.venv\Scripts\python.exe -B 03_withheld_pair.py
.venv\Scripts\python.exe -B 04_compare_released_data.py --data-dir <folder with the six files below>
```

The files under `output/` are from the run of 2026-12-07. Two changes were made after that run, and the scripts were not run again: the default location of the dm_alchemy checkout (a path on my machine became `dm_alchemy_src` in this folder), and one comparison at the end of `01` was taken out, together with its three lines in `output/01_counts.txt`.

`01` takes about 30 seconds (it builds all 167,424 chemistries; `--skip-full` leaves that out). The others take a few seconds. All scripts accept `--dm-alchemy-src PATH`.

`04` needs six files from the later paper's anonymous repository, saved in `--data-dir` under the short names on the left. They were fetched with `curl` from `https://anonymous.4open.science/api/repo/alchemy_latent_structure-C24E/file/<path>` and are not copied here; their SHA-256 hashes are in `output/04_released_data.txt`.

| Saved as | Path in the repository |
|---|---|
| `heldout_train.json`, `heldout_val.json` | `src/data/shuffled_held_out_exps_generated_data_enhanced/compositional_chemistry_samples_167424_80_unique_stones_{train,val}_shop_1_qhop_1_single_held_out_color_4_edges_exp_seed_0.json` |
| `decomp_train_shop2.json.tar.gz`, `decomp_val_shop2.json.tar.gz` | `src/data/decomposition_tar/decompositional_chemistry_samples_167424_80_unique_stones_{train,val}_shop_2_qhop_1_seed_0.json.tar.gz` |
| `comp_train_qhop2.json`, `comp_val_qhop2.json` | `src/data/complete_graph_composition_fully_shuffled_balanced_grouped_by_unique_end_state_generated_data/compositional_chemistry_samples_167424_80_unique_stones_{train,val}_shop_1_qhop_2_seed_0.json` |

None of that repository's code was run. Its generation scripts were read to learn the enumeration order and the completeness test.

## Conventions

- Reward values are -3, -1, +1, +15. dm_alchemy stores the latent sum (-3, -1, +1, +3) and the environment pays 15 for the top stone. The later paper's text says +15; its released JSON writes that stone as 3.
- Potion colours by index: red, green, orange, yellow, pink, turquoise; pairs red/green, orange/yellow, pink/turquoise (dm_alchemy's `POTION_COLOUR_AT_PERCEIVED_POTION`). The later paper's code calls turquoise CYAN.
- Appearance is (colour, size, roundness), each coded -1, 0, +1: blue/purple/red, small/medium/large, pointy/medium_round/round.
- "Half" in item 6 is a connected component of the stones under the 16 visible moves.

## Results

Source files: `01` = `output/01_counts.txt`, `02` = `output/02_reward_and_appearance.txt`, `03` = `output/03_withheld_pair.txt`, `04` = `output/04_released_data.txt`.

| Item | Result | Source |
|---|---|---|
| Set | 48 potion maps x 8 stone maps x 109 graphs x 4 rotations = 167,424; 1 complete graph; 1,536 complete chemistries, all distinct to a model | `01` |
| Set | Released data: 1,371 train + 165 validation = 1,536 in each of 3 datasets; ids equal this set; 258,048 of 258,048 support and query lines reproduced | `04` |
| 1 | Reward multiset is {+15, +1, +1, +1, -1, -1, -1, -3} in 1,536 of 1,536; 0 violations | `02` |
| 1 | Neighbour rule: 36,864 moves checked, 0 not exactly one reward step. Neighbours of -3 are (-1, -1, -1); of -1 are (-3, +1, +1); of +1 are (-1, -1, +15); of +15 are (+1, +1, +1) | `02` |
| 2 | 20 of 27 appearances occur: 8 with no middle value (384 chemistries each) and 12 with one middle value (768 each). Every occurring appearance carries the rewards in the ratio 1 : 3 : 3 : 1 | `02`, `02_appearance_reward.csv` |
| 2 | 80 of 108 (appearance, reward) combinations occur | `02` |
| 2 | H(reward) = 1.811278 bits; H(reward given appearance) = 1.811278 bits; information gained 0. Same for each single feature and each pair of features | `02` |
| 2 | Best guess of reward from appearance alone: 3/8, equal to the best constant guess | `02` |
| 3 | Each of the six colours raises reward in 768 chemistries and lowers it in 768. Never mixed within one chemistry. The two colours of a pair always go opposite ways (0 exceptions of 4,608) | `02` |
| 4 | Each colour changes one feature in 1/2 of chemistries and two features in 1/2, never three. Each of the six feature sets (colour, size, roundness, colour+size, colour+roundness, size+roundness) occurs in 256 chemistries for every colour | `02`, `02_potion_feature_change.csv` |
| 4 | Within one chemistry a colour makes the same appearance change on all 4 of its moves (0 exceptions of 9,216), and its pair partner makes the exact opposite change (0 of 4,608) | `02` |
| 5 | The three features give 8 distinct appearances in 1,536 of 1,536. Any two features alone give only 4 or 6 distinct values | `02` |
| 6a | Of the start stone's 3 neighbours, 2 are in its own half and 1 in the other, in 36,864 of 36,864 queries | `03` |
| 6b | Reward-adjacent stones: 3 (9,216 queries) or 4 (27,648), mean 3.75. In the start's own half: always 2. In the other half: 1 or 2, mean 1.75. The answer is always among them | `03` |
| 6c | Half known: reward singles out the answer in 9,216 of 36,864 = 1/4. By start reward: -3 always, +15 always, -1 never, +1 never (two candidates each time) | `03` |
| 6d | (i) any of 8 stones: 1/8. (ii) any reward-adjacent stone: 13/48 = 0.2708. (iii) any reward-adjacent stone in the other half: 5/8 = 0.6250. Any stone in the other half, reward ignored: 1/4 | `03` |
| 6e | Answer appearance without reward: determined. Grouping the 4,608 (chemistry, pair) cases by appearances + 16 visible moves gives 288 pictures of 16 look-alikes each; 0 of 4,608 queries have look-alikes that disagree on the answer's appearance | `03` |
| 6e | Answer reward without reward: not determined. Each picture has 8 reward layouts, and all 4 reward values occur as the answer for every one of the 4,608 queries | `03` |
| 6e | With rewards shown on the 16 visible moves: 2,304 pictures of 2 look-alikes; 0 of 36,864 queries disagree on appearance or reward | `03` |
| 6e | Whole matchings between the halves (24 possible): potion-consistent 1; same appearance change for all four 1; one reward step for every pair 2; one step in the same direction 2 | `03` |
| 6e | Single-query shortcuts on appearance: "fewest features differing" 1/2 (right when the hidden move changes one feature, always wrong when it changes two); "nearest on the -1/0/+1 codes" 1/1 | `03` |
| 7 | Reward level equals the number of moves from the -3 stone in 1,536 of 1,536; the +15 stone is always 3 moves from the -3 stone | `02` |
| 7 | The set of potion colours with a valid move from a stone is different for all 8 stones in every chemistry, and is always one colour from each pair | `02` |
| 7 | In the withheld task, the answer is the one stone in the other half that accepts the same two visible colours as the start stone: 36,864 of 36,864 | `03` |
| 7 | (Number of valid potions that raise a stone) = 3 minus its reward level: 0 exceptions of 12,288 | `02` |
| 7 | Within one chemistry the latent reward sum is an exact linear function of (colour, size, roundness). 32 weight vectors occur, 48 chemistries each. In 1,152 chemistries one feature has weight 0 | `02` |

## Not done or not verified

- The anonymous repository's `README.md` returned 404 through the API, so it was not read. The 15 colour-pairing variants and the alternative reward structures in that code were not analysed (pairing index 0 and the original reward layout only).
- The paper's models were not run. Nothing here says which cue a trained model uses.
- Token order, support-line order and other properties of the serialised training examples were not checked for leaks. The checks here are on the chemistries themselves.
- The withheld-pair numbers cover all three pairs for every chemistry. The released data withholds one randomly chosen pair per chemistry (`04` lists the split).
