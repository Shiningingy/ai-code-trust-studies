# A small open-weight reasoning model on square puzzles (2026-12-31)

His idea: try an open-weight model weaker than today's LLMs, where the reasoning text is visible. Model:
DeepSeek-R1-Distill-Qwen-1.5B (Qwen2.5-Math-1.5B base, distilled on DeepSeek-R1 reasoning), bf16 on the RX 9070 XT,
dedicated venv E:\llm-gpu, cache E:\hf-cache. Script: qwen_square/run_qwen.py; puzzles from llm_square/gen_puzzles.py
(cube world, symbols redrawn per puzzle, each answer checked by brute force to be the only one). Rules-known prompt.
Sampling as DeepSeek recommends (temperature 0.6, top_p 0.95), no repetition penalty.

## Runs

1. Smoke, 2-letter stone codes ("QC"), 4096 tokens: 0/12 finished. The model split "QC" into two stones, Q and C,
   and invented a potion p7 (runs/r1q15_letters_2_4096tok.jsonl). Stones were then named with common words.
2. Smoke, word names, 8192 tokens: 1/12 finished (correct); the rest ran out of tokens (runs/r1q15_words_2.jsonl).
3. Main run, word names, 20 per condition, with a harness (his go): loop detection stops a row whose last 48 tokens
   already occurred twice in the last 1536; rows with no closed `</think>` after a 4096-token thinking budget get
   `</think> Answer:` appended and a short greedy continuation (budget forcing, as in s1). runs/r1q15_words_20_h4096.jsonl.

| condition | right | finished thinking by itself (right) | forced (right) | stopped as a loop | answered the query stone D |
|---|---|---|---|---|---|
| min (3 premises) | 4/20 | 3 (3) | 17 (1) | 2 | 11 |
| shuf | 1/20 | 0 | 20 (1) | 2 | 12 |
| +4 facts | 0/20 | 1 (0) | 19 (0) | 2 | 11 |
| +10 facts | 2/20 | 0 | 20 (2) | 2 | 10 |
| +20 facts | 1/20 | 0 | 20 (1) | 1 | 4 |
| derive a premise | 2/20 | 0 | 20 (2) | 1 | 12 |

Overall 10/120 right. It finishes its thinking within 4096 tokens on only 4 of 120 puzzles, and 3 of those 4 are right.
Where its answers land: the query stone D 60, another stone 27, another premise's stone 19, right 10, none 4.

## What the traces show (keyword counts over the 120 traces, plus reading samples)

- Coordinates ("drawing"): 72 traces assign 3-bit coordinates; the solved ones do exactly that (e.g. pebble = 000,
  garden = 001, forest = 101, marble = 100, so p4 flips z and marble + p4 = forest), checking the assignment against
  each fact.
- No square concept: "parallel" appears in 0 traces, "square" or "face" in 4, "commut" in 8.
- Wrong rule: 95 traces recast "sets a bit" as XOR / toggle / flip (true for moves, false for stays).
- A recurring misconception: 93 traces worry that the same potion appears in two facts ("p1 is used twice, which
  might mean..."; "if p9 is the same potion, how can applying it to falcon give two different stones?" - also a
  misreading of the facts). The idea that one potion labels several parallel edges, which is what a square is, is
  missing; 79 traces declare a contradiction or impossibility.
- When forced to answer, it mostly names the query stone D, the "nothing happens" default (60/120).

## Comparison with the network and the LLM solvers

- The network and this model share the fallback: when the target cannot be got out, answer "stays" (the network's
  move-item errors 0.26-0.41 "stays", 0.6 on PAIR; this model 50% D overall).
- The large LLM solvers (research/E) never used coordinates and always chained via the shared stone (parallelogram
  completion). This model uses coordinates when it succeeds, like his drawing, but lacks the parallel-edge idea, and
  its working memory fails long before the coordinates are complete (it re-derives, contradicts itself, loops).
- Binding failure at the symbol level: 2-letter codes were split into letters, so "one symbol = one stone" is not
  given for free at this size.
- Caveats: one model, one prompt, sampled once per puzzle; the budget is 4096 tokens; keyword counts are crude.
