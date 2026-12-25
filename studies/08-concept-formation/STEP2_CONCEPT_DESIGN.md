# Step 2a: concept first, then a translator that explains (design, 2026-12-25)

Zili Luo's idea (12-24 and 12-25): the network should form a concept first and then say it as a whole, not answer token by token. The translator should not write good language. It should give a rough account a person can check, for example, for "? p s":

    p1,s1 -> s2 ; p2,s2 -> s3 ; therefore p,s -> s3

He agreed to try this now, before the concept cells, as a small check of a combination of existing parts. Training is still backprop, so one thing changes at a time.

## What is built

```
events ──write──> fast-weight memory M   (as step 1: delta rule, d 128, 4 heads)
                       │  read by K = 8 concept slots, 3 rounds; slots also attend to each other
                       ▼
                  concept z (8 x 128)   ← formed WITHOUT the question ("concept first")
                  │                 │
     direct answer head       translator (2-layer decoder)
     question attends to z    question + z → "s p o RULE ; ... = answer"
```

- **The concept does not see the question.** In step 1 the question drove the reads, and that is how 3 reads chained facts. Here the chaining has to happen while the concept forms, before any question. This is the real test of "concept first".
- **Nothing reaches the answer except through z.** Both heads see only the question's two tokens and z, never M or the events. If z is wiped, they can only guess.
- **The direct answer head** keeps the step-1 output format, so the existing tests (06, 17, 14 cube, 33 square) run on it unchanged.
- **The translator** writes lines in a fixed grammar, each line `stone potion outcome RULE`, then `= answer`. Rules: SEEN, STAYS, UNDO, PSTAY, SQUARE, CNT_S, CNT_P, SIDE, PAIR (defined in `derive.py`). When there is no short local account, it writes `NOPROOF = answer`.

## Where the explanations it learns from come from

`derive.py` applies the rules to the shown experiments until nothing new follows, and writes the shortest proof found. Checked on the probe set (`34_derivation_coverage.py`):
- Every derived answer is the truth, and every proof passes the checker (1.000 for both). The rules derive nothing where the oracle is unsure.
- The rules reach **41%** of the answers the oracle is certain of without seeing them, **39% with a proof of at most 12 lines**. Coverage is highest early (87% after 1-3 events) and lowest in the middle (30% after 10-16 events). The rest is fixed only by the whole structure: the oracle's certainty there comes from ruling out worlds, not from a short chain.
- In training, the oracle is too slow to run on every batch, so "certain but no proof" and "open" are merged into NOPROOF.

## The honest limit

The translator learns to **imitate** derivations written by the rule engine. A valid explanation therefore shows that the concept holds enough to support that derivation. It does not show that the network thinks this way: it could find the answer one way and the words another. That is the same issue as chain-of-thought faithfulness in language models. Two checks address it partly:
1. **Agreement:** does the translator's conclusion match the direct answer, including when both are wrong?
2. **Edit test:** remove one experiment the explanation cites. Does the answer change more often than when an uncited experiment is removed?

## Runs and measures

Four runs, 20,000 steps each, easy start, seeds 0 and 1, on the GPU:
- **A, concept only:** direct head, translator off. Does a question-free concept keep the step-1 accuracy (3 reads: 0.85 determined, 0.67-0.69 on 3+ facts)?
- **B, concept + translator:** both heads, equal loss weight. Does learning to explain help or hurt the answers?

Measured on held-out probe episodes:
- **Answers:** 06, 17, 14 and 33 on the direct head.
- **Explanations:**
  - share fully valid by the checker;
  - share identical to the rule engine's;
  - conclusion = truth;
  - conclusion = direct answer;
  - NOPROOF used where a proof exists, and the reverse;
  - 10 examples printed as text.
- **Faithfulness:** the edit test above.
- **Symbol-free concept:** the same chemistry with redrawn symbols against a different chemistry. Is z closer for the first? This is a first look at whether the concept is free of the "language".

## Not in this step

- JEPA-style filling (2b: predict the whole episode's concept from part of it, with no answer loss). Collapse handling (target network or variance penalty) comes in then.
- Concept cells (mixed cells, each with its own attention).
- Any non-backprop rule.
