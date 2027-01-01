# G. Do Claude solver agents recall the square puzzles?

Date: 2026-12-31. Files: `research/llm_square/leak_check/` (the puzzles in both wordings, both prompt texts, all eight replies verbatim).

Question (Allen's): the Claude solver agents in E scored 80/80. Is that partly leakage, meaning the model has seen Alchemy or these puzzles in training?

## Setup

Eight fresh agents (same model as the E solvers), told to answer from memory with no tools. Each ran with 0 tool calls (from the usage record). No reasoning was asked. They answered only recognition questions and gave a one-line problem definition.

- **A, original wording (3 agents):** the first three puzzles of E's solver set S2 (min, k10, derive), framed as in E: "stone + potion -> stone", p-numbered potions, and the note "Each potion has an opposite potion that undoes its move".
- **B, neutral wording (3 agents):** the same three puzzles, framed as "item + operator -> item", with opN labels and "Each operator has an opposite operator".
- **C, Alchemy knowledge (2 agents):** asked directly what they remember of DeepMind's Alchemy (Wang et al. 2021), its symbolic version, and whether text transcripts or LLM text versions exist.

## Results

| | A original (3) | B neutral (3) |
|---|---|---|
| Format "familiar"? | yes in general, 3/3 | yes or partly as a general type, 3/3 (one "unsure") |
| Names DeepMind Alchemy | 3/3, confidence 55-60 | 0/3 |
| What else it names | in-context graph or state-transition tests (30-35) | TEM structural inference (45), CogEval / Park et al. 2024 in-context graphs (25-35), bAbI task 19 (20-30), automata / group word problems (20) |
| Recalls these exact puzzles or answers | no, 3/3 | no, 3/3 |
| Cue named | "stone", "potion", the opposite-potion note | none. Codes and opN "look generated to block recall" |
| Problem definition | hidden transition structure, commuting moves with inverses, likely a cube | hidden graph or map, commuting moves, inverses, walls. Read from P01 as "a square you close" |

C (both agents) recalls the design in detail and matches the paper's structure: a latent cube {-1,+1}^3; coloured potions in opposite pairs, each moving a stone along one axis; some edges removed; the chemistry redrawn every episode; an ideal observer; reward around +15 at the best corner. Neither recalls text transcripts of the form "stone + potion -> stone", and neither recalls any benchmark that turns DeepMind's Alchemy into text puzzles for language models. C1: "expect me to know the rules but not your items."

## What this shows

1. **No sign of instance leakage.** None of the six recalls the puzzles. This was expected, since each puzzle is generated fresh with random codes. The check rules out a memorised answer key, not prior knowledge.
2. **There is a concept-level prior, and the words "stone" and "potion" switch it on.** With the original wording, all three named Alchemy and its cube. With neutral wording, none did. The E solvers saw the original wording. So E's rules-unknown group (told only "stone + potion -> stone") could have pulled the cube from memory. This fits their 0/40 abstentions and their shared "independent axes that commute" assumption. For the rules-known group this matters less, because they were given the cube rules.
3. **The square idea does not need the Alchemy cue.** The neutral-wording agents still defined the task as closing squares with commuting, invertible moves, and they tied it to general graph and group ideas (TEM, bAbI, automata). Commutative-square completion is ordinary mathematics in the training data, so it is not specific to Alchemy.

## Limits

- Self-report about one's own training is weak evidence. A "no" does not prove absence.
- Three agents per arm, one model, three puzzles.
- The check does not measure whether the prior *changes accuracy*. Two tests would:
  - **Neutral rerun:** E's rules-unknown solvers again, with neutral wording. If they still score at the ceiling, the Alchemy cue is not needed.
  - **Counterfactual world:** a world where the square does not close, with a non-closing square among the shown facts. A solver that reads the data should drop square completion. One that applies a remembered template will still answer C.
