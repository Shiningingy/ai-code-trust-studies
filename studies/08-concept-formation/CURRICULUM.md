# Teaching curriculum (levels 1-10)

Allen's design (2027-01-01), recorded by Claude from Allen's own words: "I think we need to move out of the BP. As BP
is somehow a beauty of force. But reasoning is from point to line to plane to space, it's a scaling ... a level of
teaching: level 1-10. In level 1, the facts is the effective potions + stones, given the model full episode with no
noise, this part can be small. Level 2 is episode minus one effective edge and ask for that missing edge etc. until
the final level is like the example question: no given closing, noise, multiple questions with some unknowns."
Later: "in the first few levels we only have a small amount of entries, like level 1 -> 10, level 2 -> 20, and we
shall use one-shot training ... 2k~5k entries in total is more than enough? even 1k might be enough."

His endpoints (levels 1, 2, 10) and the small size are his; levels 3-9 are Claude's fill-in, open to change.

## Files
- `curriculum.py`: the level generator and labeller; `71_make_curriculum.py`: builds the sets.
- Data on E: `E:/alchemy-s08/curriculum/train.jsonl` (1,780 entries, level order, shuffled within a level; each entry
  meant to be seen once), `test.jsonl` (200 per level, worlds not in train), `samples.txt`, `stats.txt`.
- Copies in the repo: `output/curriculum_stats.txt`, `output/curriculum_samples.txt`.

## Terms
- move: an experiment whose outcome is another stone (24 per world, 2 per cube edge); stay: the stone is unchanged
  (24 per world). Stays are the "noise" of the later levels.
- Each entry: a world (sigma, pmap), facts (s, p, o) in random order, 8 questions. Each question has the true outcome
  and a kind: shown (recall), derived (reached by derive.py's rules; rule, depth, direct premises stored), elim (the
  exact oracle is certain, no local rule reaches it), unknown (the facts leave several outcomes possible).
- Stones 0-7, potions 0-5 are episode indices; a trainer gives them fresh random tokens per entry, as in training.

## Levels (train sizes)
| Level | Facts | Questions | Train n |
|---|---|---|---|
| 1 whole structure | all 24 moves, no stays | 8 recall | 10 |
| 2 one move hidden | 23 moves | the hidden move (UNDO: its reverse is shown) + 7 recall | 20 |
| 3 one edge hidden | 22 moves (both directions of one edge gone) | the 2 hidden moves (SQUARE: the face's other 3 edges are shown) + 6 recall | 40 |
| 4 a few edges hidden | 2-3 edges gone | the hidden moves, each one step (depth 1) + recall | 60 |
| 5 chains | 5-8 random moves gone | the hidden moves, at least one needing 2 steps + recall | 100 |
| 6 stays added (noise) | 4-6 moves gone, 4-10 stays mixed in | hidden moves + unshown stays, all derivable | 150 |
| 7 half the experiments | 22-30 random experiments (moves and stays) | 8 unshown, derivable in at most 2 steps | 200 |
| 8 sparse, deeper | 12-20 random experiments | 8 unshown that the oracle is certain of, at least 3 deep (depth >= 2 or elim) | 300 |
| 9 training-like | 8-20 random experiments | 8 unshown, oracle certain, any depth | 400 |
| 10 exam-like | 6-12 random experiments, no closed cube face shown | 8 random unshown, at least 1 unknown and 1 deep | 500 |

Point, line, plane: level 2 is answered along one edge (a move and its undo), level 3 by closing a face (a plane), level
5 by chaining across faces.

## Open choices (for Allen)
1. Unknown answers: the data keeps the true outcome and the kind; a trainer can use an "unknown" label (as he answered
   the exam item) or the true outcome (Study 08's decision 4, true outcomes only).
2. Level 10 has many unknowns (about 55% of its questions); the exam row he solved had 6 of 8.
3. "Noise" is read as stays facts; other readings (wrong facts, repeated facts, reward events) are not in the data.
4. Dimension as a scale (cube1 line -> cube2 square -> cube3 cube, worlds.py already makes set-bit cubes of any size)
   is not used; levels are all in the 3-cube.
5. Level 1 asks only recall; it could also ask the stays, which all follow from the whole structure.
