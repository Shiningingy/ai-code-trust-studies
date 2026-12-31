# What the four literature reviews say together (2026-12-31)

Asked for by him after round 2E: "spawn some agents on research those areas and see if we can get some insights...
we will wait for the results from agents research before actually going into the top-k". Four agents, one topic
each; every citation was checked against a primary abstract unless the file marks it otherwise.

- A_storage_vs_recall.md: pattern separation / completion, reconstructive recall, selection after retrieval.
- B_mixing_and_binding.md: mixed selectivity, illusory conjunctions and swap errors, binding schemes.
- C_brain_during_reasoning.md: relational integration (RLPFC), relational complexity, deduction vs language,
  stages of problem solving.
- D_compositional_replay.md: replay, cognitive maps (TEM), schemas, iterative inference.

## Where they agree

1. **His idea, "extract the useful pieces, then mix them", has support; pure hard top-k inside one read has
   little.** All four find selection followed by combination. Where the brain does pick one thing at a time, it
   does so across cycles in time (theta alternation between candidates, Kay 2020; one role per time step in LISA,
   Hummel and Holyoak 2003; humans split problems above about four variables into serial steps, Halford 1998), not
   by narrowing a single read. Our hard reads narrowed each read and kept only 3 hops.
2. **Retrieval and integration are separate jobs** (prefrontal selection after retrieval, Badre and Wagner 2007;
   core vs support regions, Monti 2007; Bunge 2005). In our model one softmax read does both. The blend may be
   doing the integration (D: softmax attention is one step of a modern Hopfield network, Ramsauer 2021; REMERGE).
3. **Binding goes through a shared index.** Working-memory swap errors come from noise in the cue feature, and
   non-spatial features seem bound only through a shared index (Schneegans and Bays 2017). In Alchemy the shared
   stone is that index, and the losses sit exactly where two entries must be tied through it.
4. **Errors should look like swaps or intrusions**: a wrong answer equal to a neighbouring entry's result, or the
   stone of one premise joined with the result of another (Reinitz 1992; Oberauer and Lin 2017; Bays).
5. **Rule type, not premise count**: integration cost jumps when two relations must be held at once, apart from
   distractors and difficulty (Christoff 2001; Kroger 2002). This fits entries 21 and 22b: items with 4+ premises
   lose least; SQUARE, UNDO, PAIR lose most.

## Where they disagree with what we found

- A and D suggest a softer teacher that accepts any valid premise set. Entry 22b undercuts this for SQUARE and
  PAIR: those facts almost always have one derivation, so the teacher's target was already the only one, and the
  cost stayed. It may still matter for UNDO, where loss grows with the number of alternatives.
- In the brain a mixed reactivation is usually harmful and control resolves it; in the model the blend helps.
  None of the reviews found direct evidence that the brain computes a weighted blend of stored facts.

## Candidate next steps (none started; his choice)

Measurements on the saved checkpoints, no training (minutes each):
- M1, error type: on wrong SQUARE / UNDO / PAIR answers, how often the output equals another pool entry's result,
  or the result of an entry with the right potion but the wrong stone (A4, B3, C6).
- M2, what each head reads, by rule: effective number of entries per head per hop; whether hop 2 moves to entries
  that share a stone with what hop 1 read (C5, D1, D5); overlap between heads (A2, D5).
- M3, stone as index: swap the stone part of two entries and see whether the answer follows (B4).

Model variants (training, one round each):
- V1, serial instead of narrow (A1, C3, D4, D5, all four reviews): hard top-1 reads with more hops (6 or 9), each
  query including the previous read. If SQUARE / UNDO / PAIR recover, the blend was standing in for serial steps.
- V2, retrieve then integrate (C2, A3, B5): each head reads one entry; a small learned module combines the
  retrieved entries (pairwise, with a stone-match flag). If it recovers, the blend was doing integration.
- V3, stone-keyed read (B4): hop 1 picks a stone, hop 2 reads only entries with that stone.
- Longer term (D3): keep a stone's structural position (cube corner) apart from its redrawn symbol, as in
  V1_TEM_DESIGN.md.

## Since then (AUTONOMOUS_LOG entry 22b, same day)

- M1 (error type) was run (66_error_type.py): no swap signature. A premise's result other than the query stone is
  chosen at or below chance in every rule and arm. Errors on move answers fall back to "stays" (clean on PAIR) or,
  for the teacher arms on SQUARE, land on stones no read entry supplied. Point 4 above (errors as swaps) is not
  what these models do, at this coarse level.
- The losing rules (UNDO, SQUARE, PAIR) are exactly the move-answer rules; every narrowed arm keeps the stays
  answers. "Relational" and "move answer" cannot be separated with these rules, so point 3 (binding through the
  shared stone) and "reading the target stone out of an entry" remain two open readings.
- The softer teacher (accept any valid premise set) is unlikely to help: SQUARE and PAIR facts have one derivation.
