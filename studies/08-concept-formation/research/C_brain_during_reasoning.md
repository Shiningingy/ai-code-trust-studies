# C. What the brain does while a person reasons through a problem

Researched 2026-12-31. Every citation was checked against a PubMed abstract (fetched through NCBI E-utilities) or Crossref metadata. "Verified" means I read the abstract. "Partly verified" means the metadata is confirmed but I could not read the abstract.

## Summary

Three findings bear on the model. First, the brain's cost of reasoning jumps when two relations must be **integrated** (held and combined at once). Neither item count nor distractors drive that jump. Prefrontal patients and fMRI both show a step from 1 to 2 relations, even when difficulty is otherwise matched. This matches the model's finding (b) closely. Second, humans have a hard ceiling of about four related variables. Beyond it they cope in one of two ways. They split the problem into serial steps ("segmentation"), or they compress several variables into one chunk ("conceptual chunking"), and the chunk hides some of the relational detail. Third, retrieval and integration are separable in the brain. One region tracks how hard a memory is to retrieve. Another tracks how much has to be combined. The hippocampus links separate episodes by feeding retrieved content back in as a new input. This mostly supports the idea "extract the useful pieces first, then mix them." But the brain's evidence for a weighted *blend* during reading is indirect. The leading symbolic-connectionist model (LISA) binds by timing, one role at a time. Language areas are not needed for deduction or advanced maths.

## Q1. Relational integration and capacity

- **Christoff et al. 2001, NeuroImage 14:1136** (verified). On Raven-style problems, prefrontal activation appeared for 2- vs 1-relational problems but not for 1- vs 0-relational ones. Left rostrolateral PFC stayed selective even when trials were matched on response time and accuracy.
- **Kroger et al. 2002, Cerebral Cortex 12:477** (verified). Relational complexity was varied parametrically against matched difficulty from added distractors. Both raised parietal and dorsolateral activity. Only high relational complexity selectively recruited anterior left PFC. **Integration is not the same as general load.**
- **Waltz et al. 1999, Psychological Science 10:119** (partly verified: metadata only, publisher page refused access). Secondary summaries report that prefrontal patients with normal IQ failed two-relation problems but solved one-relation problems.
- **Bunge et al. 2005, Cerebral Cortex 15:239** (verified). In verbal analogy, anterior left inferior PFC tracked retrieval difficulty (associative strength). Left frontopolar cortex ignored retrieval difficulty and tracked integration demand. **Retrieval and integration are separable computations.**
- **Krawczyk 2012, Brain Research 1428:13** (verified; review). Prefrontal areas are domain-general for relational reasoning.
- **Halford, Wilson & Phillips 1998, BBS 21:803** (verified). Capacity is set by the number of related dimensions, with a soft limit of one quaternary relation. Bigger problems are handled by *segmentation* (serial sub-steps) or *conceptual chunking*, which collapses dimensions "at the cost of making some relational information inaccessible."
- **Halford et al. 2005, Psychological Science 16:70** (verified). Accuracy and speed dropped from 3-way to 4-way interactions. 5-way interactions were at chance.
- **Cowan 2001, BBS 24:87** (verified). A central short-term capacity of about four chunks.
## Q2. Deduction and mathematics versus language

- **Monti et al. 2007, NeuroImage 37:1005** (verified). Complex-minus-simple deduction activated a network separate from language areas. It splits into "core" regions (left rostral BA10p, medial BA8) that perform the deduction and "support" regions (frontal BA6/47, parietal BA7/40) that hold the argument's structure.
- **Monti, Parsons & Osherson 2009, PNAS 106:12554** (verified). Logical inference recruited the core regions. Linguistic inference recruited perisylvian language areas. Both shared the frontoparietal support areas.
- **Amalric & Dehaene 2016, PNAS 113:4909** (verified). In professional mathematicians, true/false judgments on advanced maths statements activated bilateral frontal, intraparietal and ventral temporal regions. Language and general-semantics areas were spared.
- **Fedorenko & Varley 2016, Ann NY Acad Sci 1369:132** (verified) and **Fedorenko, Piantadosi & Gibson 2024, Nature 630:575** (verified). Patients with global aphasia still do arithmetic and logic. Language is a tool for communication, not the medium of thought.
- **Duncan 2010, Trends in Cognitive Sciences 14:172** (verified). The multiple-demand frontoparietal system builds "mental programs" from sub-tasks. It focuses on the content of the current step, reorganises quickly, and keeps **successive task steps robustly separated**.
- **Dehaene et al. 2003, Cognitive Neuropsychology 20:487** (verified). Three parietal circuits for number: the intraparietal sulcus holds quantity (a "number line"), the left angular gyrus holds verbal number facts, and the posterior superior parietal cortex directs attention along the number line.

## Q3. Time course of multi-step solving

- **Anderson & Fincham 2014, Cognitive Science 38:322** (verified) and **Anderson, Pyke & Fincham 2016, Psychological Science 27:1215** (verified). Multivoxel pattern analysis combined with hidden (semi-)Markov models found four stages: encode, plan, solve, respond. Planning time grows with problem novelty. Solving time grows with the number of calculations.
- **Pinheiro-Chagas, Piazza & Dehaene 2019, Cortex 114:124** (verified). MEG decoding of arithmetic showed a cascade of overlapping stages. Operands and the operation could be decoded. **The internally computed result could not be decoded.**
- **Jaworska et al. 2022, eLife 11:e73651** (verified). In MEG during XOR/OR/AND, there were four stages. The third was a nonlinear, task-specific integration of the inputs in temporal-parietal cortex.
- **Kurth-Nelson et al. 2016, Neuron 91:194** (verified). In a non-spatial path task, the brain replayed about four states in fast sequences (around 120 ms), moving **backward** along permitted paths.
- **Kounios & Beeman 2014, Annual Review of Psychology 65:71** (verified) and **Salvi et al. 2016, Thinking & Reasoning 22:443** (verified). Insight solutions come with inward-focused attention. They are more often correct than analytic ones, and analytic solvers make more wrong commitments.

## Q4. How errors arise

- **Oberauer & Lin 2017, Psychological Review 124:21** (verified). Retrieval depends on the *relative* activation of all candidates. Non-targets intrude in proportion to how close they are to the target in context space. A *similar* non-target can **improve** recall. One item sits in a focus of attention, held more precisely and shielded from interference.
- **Bays, Catalao & Husain 2009, Journal of Vision 9(10):7** (verified). Many apparent memory failures turn out to be errors in location memory, meaning a feature reported from the wrong item. Once those are counted, a shared-resource model fits without fixed slots.
- **Fürst & Hitch 2000, Memory & Cognition 28:774** (verified). In mental addition, storing the problem uses the phonological loop. Carrying, the handling of an intermediate result, loads executive control, and the cost grows with the number of carries.
- **Halford et al. 1998** (above). Chunking prevents overload but makes the relations inside the chunk inaccessible. This is a predicted error source when a later step needs them.

## Insights for the model

1. **Separate "relational load" from "pool load" (Kroger 2002; Christoff 2001).** Give each test item two counts: premises, and the number of facts that must be tied through a shared stone. Regress the hard-read accuracy loss on both. Then add irrelevant distractor facts to the pool without changing the rule. Prediction: distractors raise loss evenly across rules. The shared-stone count explains the SQUARE/UNDO/PAIR loss. This would formalise finding (b).
2. **Hard retrieval plus an explicit integrator (Bunge 2005; Monti 2007 core/support).** Variant: each head reads exactly one slot (hard), then a small learned module combines the retrieved slots, for example an MLP over pairs, or a pair attention keyed on matching stones. If this recovers the 13-23 points, the soft blend was doing *integration*, not retrieval. This is a direct test of "extract, then mix."
3. **Segmentation instead of blending (Halford 1998).** Keep top-1 reads but raise hops from 3 to 6 or 9. If accuracy returns, the blend was standing in for serial steps. If it does not, the blend carries something serial steps cannot, perhaps a compressed "chunk."
4. **Is the blended read a conceptual chunk? (Halford 1998.)** On SQUARE and UNDO items, train a linear probe on the soft read vector to decode the *composed* relation, such as the shared stone or the net potion effect. Compare it with probes on the single best slot. Halford predicts the chunk encodes the joint relation but loses detail about each part. Test both halves of that prediction.
5. **Check whether the model chains through the shared stone (Koster 2018; Zeithamova 2012; Kurth-Nelson 2016).** Look at whether the hop-2 attention moves to slots that share a stone with what hop 1 retrieved. Also test whether the order runs backward from the answer. This is a measurement only, with no new training.
6. **Classify errors as intrusions (Oberauer & Lin 2017).** For wrong answers of the soft model, count how often the output equals the outcome stored in a near-neighbour slot, one sharing a stone or a potion with a true premise. Do the same for the top-k model. Oberauer predicts soft errors are similarity intrusions, and that nearby agreeing slots *help*. That could explain why the teacher in finding (c), which forces textbook premises, loses points.

Finding (d) fits Duncan (2010), who reports that steps are kept robustly separated, and Anderson's stage work. A cheap check is to compare how distinct the per-hop read vectors are across the three supervision regimes.

## Where the analogy breaks

- fMRI shows *where* integration costs effort, not *how* it is computed. No cited study shows the brain computing a softmax-weighted average of stored facts.
- The best human binding model, LISA (**Hummel & Holyoak 2003, Psychological Review 110:220**, verified), binds roles by temporal synchrony. That is serial time-sharing, not a simultaneous blend. Human reasoning may therefore look more like segmentation than like soft attention.
- Pinheiro-Chagas et al. could not decode internally computed results. Evidence for discrete, slot-like intermediate facts in human heads is weak. The working-memory "slots vs shared resource" debate (Bays 2009) is unsettled.
- Human capacity limits (about 4) come from biology. The model's top-k limit is imposed by us, and its 12 reads (3 hops x 4 heads) do not correspond to human chunks.
- The language-independence results matter little here, because the model has no language channel.
- The hippocampal studies (Zeithamova, Koster, REMERGE: **Kumaran & McClelland 2012, Psychological Review 119:573**, verified) concern linking episodes in long-term memory over minutes to days. The model's pool is read within one forward pass.
