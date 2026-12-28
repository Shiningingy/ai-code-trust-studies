# Hypercube family of worlds: design note (draft, 2026-12-27)

Status: a note to think with, not a plan he has approved. Nothing here is built yet.

## Why

Step 2 showed that the concept z holds the whole world: a swapped-in concept makes the network answer in the donor's world (43). But the cube itself lives in the slow weights: in worlds that keep Alchemy's surface statistics but are not cubes, the network still applies the cube rule (33). His question (2026-12-27, recorded by Claude from Zili Luo's own words):

> "if we do make something like a pyramid world, it should have a different slow weights matrix as the world is different. but the model it-self by this archtecture can not tell what kind of world it is in... despite we can add an additional layer to classify what world its given, but we need to somehow train the classifer each time if we add more shape of world. I mean the model is lacking of the scaling on its own?... as the base rule here is somehow easy. like the reduction formula. could we somehow extend this to n-th world?"

He then made it precise: the hypercube family is what he means ("超立方体 is what i'm taking about"). And he does not want the solution to depend on enumerating worlds: "you dont need to know all the possibilities to slove the alchemy... the most foundmental is the p + s relation".

The test this enables: if the slow weights hold the rule (what a potion does) and each episode's fast memory holds the shape, a network trained on small n should handle a larger n it never saw.

## The family

- **World n:** stones sit on the 2^n corners of {0,1}^n; there are 2n potions. Alchemy is n = 3.
- **A potion = (axis a, value d) and means "set bit a to d".** If the stone's bit a is already d, nothing happens; otherwise the stone moves one step along axis a. The current code's "flip bit a if it differs from d" is the same thing.
- **Partners:** the two potions of one axis (set to 0, set to 1) undo each other.
- **The same potion always pushes in the same direction:** every stone it moves goes along the same axis the same way (parallel edges).
- **Unknown per episode:** where each stone sits (stone to corner), and which potion is which (axis, value), including which potions are partners.

## The ladder: each level adds one kind of rule

| n | stones / potions | (stone, potion) pairs | new at this level |
|---|---|---|---|
| 1 | 2 / 2 | 4 | what "set" means: STAYS and UNDO. The partner is forced, so one observation fixes the world |
| 2 | 4 / 4 | 16 | the partner is uncertain and must be found from evidence; the SQUARE rule (A then B = B then A) |
| 3 | 8 / 6 | 48 | nothing new in kind; more of the same, more combinations (Alchemy) |
| 4 | 16 / 8 | 128 | nothing new in kind; every rule that holds at n = 3 holds here |

This is also his "childhood before Alchemy" idea in concrete form: a natural curriculum, where n = 1 teaches what a potion does, n = 2 teaches partners and squares, and n >= 3 asks only to apply them at a larger size.

## Input format (decision open)

The network now gets only events (stone, potion, outcome) and questions (stone, potion); it is never told which symbols the episode has. With n fixed at 3 that never mattered. With n varying, the network has to judge n itself.

- **A. No inventory (proposed main):** as now. The network must infer n from the symbols it meets and how they move. This tests "the model knows what world it is in".
- **B. Inventory event (control):** a first event lists the episode's stone and potion symbols, so n is given. Separates "cannot infer n" from "cannot infer the structure".
- **Leak to handle:** questions use the episode's own symbols, so the answer head can see a potion's symbol even if no experiment used it. The concept z cannot (it reads only the memory). Option: ask only about symbols seen in events, plus a share of questions about unseen ones, scored separately.

Fits the current code: the stone pool (24) and potion pool (16) cover n = 4 (16 stones, 8 potions). The networks do not hard-code 8 stones or 6 potions (the answer head picks one of the 24 stone tokens); the generator and the oracle do. Rewards are left out at first (their meaning, the sum of bits, generalises, but adds a second question).

## Referee (what is certain)

- Truth is trivial for any n (the set rule).
- "Certain vs open" today comes from enumerating the 4.8M cube worlds. That is a referee's method, not a model of solving, and it does not scale: at n = 4 it is out of reach.
- Plan: constraint propagation, as in a sudoku: each potion moves exactly half the stones, each stone is moved by exactly n potions, one stone per corner, partners undo each other. Check it against the enumeration at n = 2 and 3, where both are possible. The local rule engine (derive.py) already reaches 39% of the certain answers at n = 3 without enumerating; the rest need these global constraints.

## Experiments, in order

- **E0, no training:** the current cube network (cn-notr) on n = 2 and n = 4 episodes (8 stones and 6 potions no longer hold). Expected: it forces the cube. Measure: accuracy on shown and inferred questions, and what world its answers imply.
- **E1:** train on n = 1, 2, 3 mixed; test on n = 4, never seen, formats A and B. Success = it infers a 4-dimensional structure within an episode. Expected honestly: neural networks extrapolate poorly to larger sizes than trained on, so a failure is likely and still informative.
- **E2:** curriculum n = 1, then 2, then 3, against mixed, and against cube only: does the childhood make the cube come sooner?
- **E3 (later):** a second family with a different rule (triangle, tetrahedron: every pair of corners joined, no axes, no squares). Here the rule itself changes, so the network has to tell which family it is in.

Measures: accuracy split as now (shown / inferred / open); the implied-world test generalised (do the answers form the n-cube graph?); a probe for n read from the concept.

## Open: something he senses is missing

His words: "i still think we are lacking of something that i cant precisely express." Not resolved. Candidates Claude offered for him to accept or reject, none of them his:

1. **No representation of the world's kind:** z holds this world's facts, but nothing in the network stands for "this is an n-cube" as a type it could compare or reuse.
2. **The rule is never represented, only its consequences:** "a potion sets a bit" is spread over the slow weights; nothing can be inspected, transferred or changed as the rule.
3. **No objects with properties:** a stone is not a thing with coordinates; it is a token whose relations are mixed into z (46: the world is entangled with the symbols).
4. **All learning of structure happens across episodes, by backprop:** within an episode only facts are stored; the network cannot learn a new kind of rule while it plays.
5. **It does not choose its experiments:** a child probes; this network is shown random experiments.

His reply (2026-12-27): "i think its all this kind of things, its not just a single aspect... brain itself is a very complex system, dispite disabling some of it(injury) will not disable the whole brain. and a small model itself cannot expose to everything." His proposed first move: form the concept without the output part, then mount readouts (see PLAN.md, discussion notes 2026-12-27).
