# E. How LLM solver agents solve the square puzzle

Date: 2026-12-31. Files: `research/llm_square/` (generator `gen_puzzles.py`, puzzles and code-checked answers `puzzles.json` / `answers.json`, the exact sets each solver saw `solver_sets/`, raw replies `solver_outputs.json`, scoring `score.py` → `scores.txt`).

## Summary

Eight solver agents (same model as the coordinator, no tools, no worked reasoning asked) each solved 10 square puzzles. Four were told the cube rules ("rules known"); four were told only that facts read "stone + potion -> stone" ("rules unknown"). All 80 answers were correct. Order, 4 or 10 extra facts, and a missing premise that had to be rebuilt from an opposite-potion pair changed nothing. The test sits at the ceiling, so it cannot show error types. What it does show is the plan. All eight described the same procedure: start from the question stone, look up the fact that produced it, find the base stone's other move, then read off the fourth corner of a square. They justify it by "moves on different bits commute". No one described coordinates, a drawing, elimination or guessing. The rules-unknown group did not abstain once. Every one of them invented the same assumption (independent axes that commute) and said so, and gave lower confidence (about 74 vs about 95).

## Setup

- World: 8 stones on cube corners, 6 potions (set one bit to 0 or 1), symbols redrawn for every puzzle.
- Square: A+p1->B, B+p2->C, A+p2->D (all moves, different axes); ask D+p1 -> ? (answer C).
- Conditions, 2 per solver each, so 8 per group x condition:
  - `min`: the three premises, canonical order.
  - `shuf`: the three premises, shuffled.
  - `k4` / `k10`: premises mixed with 4 or 10 other true facts (about half "stays" facts), random order.
  - `derive`: B+p2->C replaced by C+q2->B, plus a pair E+p2->F, F+q2->E. Solvers are told "each potion has an opposite that undoes its move".
- Every answer was checked by brute force over all worlds that fit the shown facts under the rules; each puzzle has exactly one possible answer. Under "rules unknown" the facts do not logically fix the answer, so "cannot be determined" was allowed. C still counts as correct.

## Accuracy (correct / puzzles)

| Group | min | shuf | k4 | k10 | derive | All |
|---|---|---|---|---|---|---|
| Rules known | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 40/40 |
| Rules unknown | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 40/40 |

"Cannot be determined": 0 of 40 in the rules-unknown group.

Mean stated confidence:

| Group | min | shuf | k4 | k10 | derive |
|---|---|---|---|---|---|
| Rules known | 96.5 | 96.2 | 94.8 | 93.9 | 90.2 |
| Rules unknown | 75.0 | 74.4 | 73.8 | 73.8 | 75.0 |

Accuracy did not move. Confidence did, a little, in the rules-known group: highest with only the premises, lower with extra facts, lowest when a premise had to be derived.

## Method groups

All eight methods contain the same core: a **square lookup anchored on the question stone**, justified by **commutativity**. They differ in where the search starts and what they do with "stays" facts.

1. **Backward from the question (5 of 8: S1, S4, S5, S6, S8).** Trace the question stone back to a base, then go around the other side.
   - S1: "Start from the question stone and trace its facts backward to a base stone that both potions in play can act on."
   - S5: "find the fact that produced the target stone from some base stone. Then look for a fact where that same base stone takes the question's potion."
   - S8, written as algebra: "X + q = S + r + q = S + q + r = Y + r."
2. **Search for a three-fact corner (2 of 8: S3, S7).** Find a base with two moves, then the third fact.
   - S7: "Look for a 'corner' of three facts: a base stone X where X + pA -> Y and X + pB -> Z both move the stone, and a third fact where one of those results takes the other potion."
3. **Global edge-path search (1 of 8: S2).** "Find the path from the question stone to a known stone, then look for a 'square'."

Shared elements:

- **Commutativity as the reason (8/8).** Rules known: "Potions that change different bits commute" (S1). Rules unknown: "assume moves along different axes commute" (S2).
- **Proving the two potions are on different axes (4/4 rules known).** "Two potions that both move the same stone must work on different bits" (S7). S1, S3 and S5 make the same check.
- **Reversing edges with opposites (8/8)** for the derive case. "A + p -> B gives B + opposite(p) -> A" (S6). "use a pair of facts that undo each other ... to show pB is pA's opposite, then rewrite a fact in the other direction" (S1).
- **Stays facts.** Three solvers say ignore them (S3, S7, S8). Four use them only as a check: "Self-loops ... mean the stone is already at the end of that potion's axis, so check that your answer fits them" (S2; similar in S1, S4, S5). S6 takes them as support for the axis idea. No one uses them to find the answer.
- **Ignoring distractors (6/8 say so outright).** "Ignore facts that never touch the square through the question stone" (S1).

Missing from every method: assigning coordinates to stones (S3 only says "work out which corner the question stone sits on"; S7 says the answer comes "without ever learning any label"), drawing the cube, elimination over candidates, and a default guess.

## Problem definitions

All eight named the same kind of problem:

- "commutative-square completion on a 3-bit hypercube ... analogy by path composition: if A + p = B and A + q = C, then C + p = B + q" (S1)
- "path composition on a hidden hypercube graph where you infer which edges are parallel" (S3)
- "the parallelogram rule, on the 3-cube: each potion is a set-bit-to-value operator" (S7)
- "Square (parallelogram) completion on a hidden commutative state graph ... analogy reasoning of the form A:B :: D:C" (S2)
- "Completing a commutative square in a labelled transition graph ... Strictly, the facts as stated only fix the answer if potions commute, and the puzzles never say they do" (S6)

The common words are commutative square, parallelogram, and analogy A:B :: D:C. Three of the four rules-unknown solvers noted that the answer rests on an unstated assumption. The fourth, S2, simply states it as an assumption.

## Effects of order and extra facts

- **Order:** none. min 16/16 vs shuf 16/16. Confidence is the same (96.5 vs 96.2 rules known).
- **Extra facts:** none on accuracy (k4 16/16, k10 16/16). Rules-known confidence fell 2-3 points. The methods explain why: the search starts from the question stone and follows stone identity, so a fact that does not share a stone with the chain is never looked at.
- **Missing premise (derive):** 16/16. Every method has an explicit step to turn a reversal fact into the missing forward edge.
- **Limits:** 8 puzzles per cell, one model family, all at ceiling. "No effect" here means "no effect visible at 100%". The puzzles are easy for a reader who has every fact in view at once.

## Errors

There were none. Wrong corner, answering D, and answering a stone from an extra fact never happened, so this run cannot describe error types. Finding LLM failure modes would need harder variants: two derived premises, decoy squares that share the question stone, or facts shown once and then hidden.

## Comparisons with the network

1. **Order: both are insensitive.** Trial order does not change the network's accuracy. The solvers scored 16/16 shuffled vs 16/16 canonical. For both, the facts act as a set, not a sequence. This supports the point that the order of drawing does not matter once every fact is available.
2. **Extra facts: opposite effects.** Adding 2-8 true facts lowers the network from 0.73 to 0.65 (the one-entry-per-head variant from 0.88 to 0.53). The solvers stayed at 32/32 with 4 or 10 extras. Their stated plan says why: each lookup is keyed on the stone produced by the step before ("find the fact that produced the target stone ... that same base stone takes the question's potion"). A fact that does not share that stone cannot be picked. Softmax attention over the pool has no such hard identity key, so similar but irrelevant facts take weight. The variant drops furthest with distractors, which suggests that "pick one entry" helps only when the right entry wins the selection.
3. **The same three-hop plan, but each hop chained.** The solvers' plan is exactly three lookups: (a) the fact X -> D under r; (b) A + p1 -> B; (c) B + r -> C. That matches the network's 3 hops. The difference is how the hops are keyed. Each solver hop uses a stone from the previous hop plus a potion from the question or the previous hop. A concrete test for the network: check whether hop 2's query depends on what hop 1 retrieved (the stone A), or only on the question.
4. **Full episode vs exactly three premises.** The network does better with the full episode (0.81-0.87) than with only the three right premises (0.73). The solvers needed only the three and lost nothing with more. So the network seems to use extra true facts as backup evidence, which a pure selector would not need. It also needs exactly the three premises present, while the solvers rebuilt a missing premise from an opposite pair (16/16 in `derive`). This is a capability the network is not shown to have.
5. **The rule is the part that transfers, not the coordinates.** No solver placed stones at coordinates or drew the cube. Even those told about 3-bit labels reduced the task to "two different-axis moves commute, so read the fourth corner". The rules-unknown solvers reached the same rule from the facts alone, with lower confidence. For the network, the useful target is therefore probably not "learn what a square is" as a picture. It is the relational rule: same potion means parallel edges, and two moves from one base close a face. Probing for a commutativity check (does the network treat B+p2 and D+p1 as the same slot?) matches what the solvers say they do.
