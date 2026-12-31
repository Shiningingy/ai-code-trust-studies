# D. Assembling new knowledge from known parts: replay, cognitive maps, compositional inference

Written by a research subagent, 2026-12-31. Every citation below was checked against its abstract on a
primary record (Europe PMC / PubMed metadata, arXiv, ICLR/OpenReview). For Schwartenbeck et al. 2023 the
full text (PMC10914680) was also read. Anything not checked is marked UNVERIFIED.

## Summary

The brain does not answer a new problem by fetching one stored fact. Three lines of evidence agree.
(1) Hippocampal-prefrontal replay **assembles** stored elements into candidate wholes, one candidate per
fast sequence, and the candidates move from sure parts to unsure parts until they settle on the answer.
(2) What gets reused is a **structure code kept apart from the item code**: the abstract position in a
learned structure is represented separately and is then bound to whatever items fill it in this
episode. (3) Generalisation needs **recurrence over many co-active memories**: retrieved content is fed
back as new input, and inferences come from the overlap of several episodes, not from one. For the
model, this argues that the soft blend over slots is doing real work (it is how two facts sharing a stone
get combined), and that what the model lacks is an explicit, episode-free position code for the slots.

## Q1. Human replay and inference

- **Liu, Dolan, Kurth-Nelson & Behrens (2019), Cell 178:640-652** (verified). After learning an ordering
  rule, people saw new objects in scrambled order. At rest, replay followed the order implied by the rule,
  not the order seen. It ran time-compressed and reversed after reward. A code **factorised into sequence
  position and sequence identity came about 50 ms before the object's sensory code**. Answer to the
  structure/content question: yes, in this task the abstract slot ("position 2 of sequence A") is
  reactivated first and the specific item follows.
- **Kurth-Nelson, Economides, Dolan & Dayan (2016), Neuron 91:194-204** (verified). In a non-spatial
  path task over six objects, object-free MEG periods showed fast sequences of about four objects in
  about 120 ms. They ran **backward** along permissible paths.
- **Schwartenbeck, Baram, Liu, ... Kurth-Nelson & Behrens (2023), Cell 186:4885-4897** (verified, full
  text). People built silhouettes from nine blocks. fMRI: frontal cortex and hippocampus held
  **conjunctive codes of "block X in relation R"** (e.g. "on top of something") that generalise across
  stimuli and combine into the whole. MEG: **each replay sequence is a hypothesis about one
  configuration**. Order: early replay is unspecific, aimed at the fully predictable block; late replay
  links the correctly inferred blocks to it. More sequences link correct blocks than absent ones. Caveat
  from the paper: **no significant link between replay strength and accuracy or reaction time**.

What is assembled, in what order: element-in-relation codes; position/structure first, then item;
predictable parts first, uncertain parts later, converging over many short cycles.

## Q2. Cognitive maps for abstract spaces

- **Whittington et al. (2020), Cell 183:1249-1263 (TEM)** (verified). Medial entorhinal cells form a
  basis for **structure**; hippocampal cells **bind that basis to sensory input**. Across environments
  the hippocampal code remaps, but the structural relation to grid cells is preserved. Reuse of a
  structure with new items = keep the structure code, rebind the items.
- **Behrens et al. (2018), Neuron 100:490-509** (verified, review). Map-like codes seen in space may be a
  general way to organise any relational knowledge, which is what allows generalisation and inference.
- **Constantinescu, O'Reilly & Behrens (2016), Science 352:1464-1468** (verified). Navigating a 2-D
  conceptual space produced the hexagonal grid-like fMRI signal seen in spatial navigation.
- **Mark, Moran, Parr, Kennerley & Behrens (2020), Nat. Commun. 11:4783** (verified). People who had the
  right structural prior from day 1 inferred unseen transitions in a new graph on day 2. Structure is
  transferred as an abstract basis set, independent of stimuli and size.
- **Dusek & Eichenbaum (1997), PNAS 94:7109-7114** (verified). Rats with the hippocampus disconnected
  learned each overlapping odour pair but **failed transitive inference**: they learned facts, not the
  relational organisation.
- **Whittington, Warren & Behrens (2022), ICLR** (verified). A transformer with recurrent position
  encodings is closely related to TEM and reproduces place and grid cells. This is the most direct
  bridge to an attention-based model.

How binding works in these accounts: an item is stored as a **conjunction** of "where in the structure"
and "what". Retrieval queries by position (structure) and returns content.

## Q3. Schemas and fast learning

- **Tse et al. (2007), Science 316:76-82** (verified). Once rats had a schema of flavour-place pairs, new
  pairs learned in one trial became hippocampus-independent within about a day.
- **Tse et al. (2011), Science 333:891-895** (verified). New schema-consistent learning switched on
  immediate-early genes in prelimbic mPFC; blocking that area stopped both new learning and recall.
- **Zeithamova, Dominick & Preston (2012), Neuron 75:168-179** (verified). Reinstating related memories
  while encoding a new event (hippocampus + vmPFC) predicted later inference across events.
- **Barron, Dolan & Behrens (2013), Nat. Neurosci. 16:1492-1498** (verified). A never-experienced
  option was evaluated by **co-activating several independent memories** in hippocampus and mPFC.

## Q4. Iterative / recurrent inference

- **Kumaran & McClelland (2012), Psych. Review 119:573-616, REMERGE** (verified, model). Separate
  (orthogonal) episodic codes still generalise **if retrieved output recirculates**. Recurrent similarity
  over many stored episodes finds higher-order relations such as transitivity.
- **Koster et al. (2018), Neuron 99:1342-1354** (verified). Ultra-high-field fMRI: retrieved
  information re-enters superficial entorhinal cortex as new input ("big-loop recurrence"); this
  connectivity correlated with inference performance.
- **Kay et al. (2020), Cell 180:552-567** (verified). Rat hippocampus alternates between two possible
  futures at 8 Hz, **one option per ~125 ms cycle**: alternatives are separated in time, not blended.
- **Pfeiffer & Foster (2013), Nature 497:74-79** (verified). Pre-run sequences run from the current
  position to a remembered goal, even for new start-goal pairs.
- **Wills et al. (2005), Science 308:873-876** (verified). Place cells switch abruptly between two
  stored maps as shape changes gradually: attractor settling.
- **Ramsauer et al. (2021), ICLR, "Hopfield Networks is All You Need"** (verified). Softmax attention is
  one update of a modern Hopfield network. Fixed points are of three kinds: a global average over all
  patterns, **metastable states averaging a subset**, and single patterns. Early transformer layers tend
  to global averaging, later ones to partial averaging.
- Predictive-coding iteration as a mechanism for problem solving: not searched; UNVERIFIED.

What each cycle reads: in REMERGE and big-loop accounts, the previous cycle's retrieved output becomes
part of the next query. In Schwartenbeck, the content shifts from sure to unsure elements.

## Insights for the model

1. **The blend is the inference, not noise.** REMERGE, Barron 2013 and Hopfield metastable states all
   get new relations from several memories active at once. Finding (a)/(b) fits: SQUARE, UNDO and PAIR
   need two facts tied by a shared stone. *Measurement:* effective slots read per head per hop
   (exp of attention entropy), split by rule. Prediction: higher on SQUARE/UNDO/PAIR than on one-fact
   rules, and the top slots share a stone. Also check whether hop 1 is broad and hop 3 narrow, as
   Ramsauer report for layers.
2. **Soft teacher instead of a single-premise teacher.** Finding (c) supervises one "textbook" premise.
   REMERGE and Zeithamova suggest the useful read is the set of related episodes. *Variant:* teacher
   target = uniform mass over all slots that share the stone (or lie on the same cube face) with the
   query. Prediction: recovers most of the 5-point loss on SQUARE/UNDO.
3. **Factorise each slot into a structure key and a content value.** Liu 2019 (position code before item
   code), TEM, and Schwartenbeck (block-in-relation codes) all keep "where in the structure" apart from
   "which symbol". *Measurement first:* linear probe for the stone's cube corner (up to symmetry) from
   slot keys vs. slot values, across episodes. Prediction from (d): weak in keys. *Variant:* this is
   option 2 of `V1_TEM_DESIGN.md`; attention keyed on the structure part only.
4. **More recurrence helps the relational rules most.** Koster 2018 and REMERGE tie inference to
   feeding retrieved output back. *Measurement:* accuracy by rule for 1-5 hops (retrained or not).
   Prediction: one-fact rules saturate at 1 hop; SQUARE/UNDO keep gaining.
5. **Hard selection may work across time, not within one read.** Kay 2020 separates alternatives
   one per cycle; Schwartenbeck replays one configuration per sequence. *Measurement:* overlap between
   heads' attention maps. If heads hold different candidates, a variant can make the hops sample
   candidates (top-1 per hop, scored and kept or dropped) rather than forcing top-k inside a hop.
   Ordering from Schwartenbeck: derive high-confidence facts first; test whether the model's rounds
   already do this.
6. **Keep raw entries; compress structure, not episodes.** Finding (d) matches REMERGE: separate
   episodic codes generalise at read time, so compressing them at write time loses the relations.
   Tse 2007 says what speeds learning is a stable schema. *Variant:* compress only the
   episode-invariant cube part, keep the per-episode facts raw.

## Where the analogy breaks

- **Time.** Replay and theta are sequences in milliseconds. The model's hops have no time and the heads
  run in parallel. "One hypothesis per cycle" has no direct match in a single softmax read.
- **Measurement.** Human replay is MEG "sequenceness" from classifiers; fMRI codes are averaged over
  seconds. Both show correlation, not mechanism. Schwartenbeck found no link between replay strength
  and accuracy.
- **Blending is not superposition.** A softmax mix is a weighted vector average. Co-activation of
  neurons is not shown to average values linearly.
- **Structure source.** TEM and the grid-code work use spatial or continuous 2-D spaces learned over a
  lifetime. The Alchemy cube is a discrete 3-bit graph, and the potions (actions) are also redrawn
  symbols, which TEM does not face.
- **Transformer = hippocampus is a model claim** (Whittington 2022), not a measured fact.
- **Schema studies are in rats over days**; the model's "schema" forms over training steps, and its
  per-episode binding is in activations, not plasticity.

## Sources

Europe PMC abstract records (PMIDs 31280961, 37804832, 27321922, 33181068, 30359611, 27313047,
32963219, 9192700, 17412951, 21737703, 22794270, 24013592, 22775499, 30236285, 32004462, 23594744,
15879220, 40065185); PMC10914680 full text; arxiv.org/abs/2112.04035 (ICLR 2022, OpenReview PDF header);
arxiv.org/abs/2008.02217 (ICLR 2021 poster page). Also relevant, verified: Bakermans et al. (2025),
Nat. Neurosci. 28:1061-1072: hippocampal memories as compositions of reusable primitives, built in replay.
