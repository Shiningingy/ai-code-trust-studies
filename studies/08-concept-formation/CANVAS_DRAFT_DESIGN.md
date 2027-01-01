# Round 3A: a draft canvas (draft 2 = draft 1 + blind review, not built)

Written by Claude 2026-12-31 night, for Allen to decide on. Nothing here is run. The blind review's CPU checks are in
`research/canvas_lincheck/` (lincheck.py, prem.py; random episodes with 1-20 shown facts, derive.closure).

## Where it comes from

His idea, recorded by Claude from Allen's own words (2026-12-31 night): can the definition of a square augment the
model? Give the model a tool, a visible space it can draw on and read back, so it can answer from its "thinking trace
on the draft". The LLM work (entries 22f, 22g) is only for comparison and for seeing visible reasoning; the small
model stays the focus.

What the evidence says so far:
- The move-answer rules (UNDO, SQUARE, PAIR) are where every pool arm loses. Errors fall back to "stays" (22b).
- With exactly the three premises and the right values, softmax SQUARE is 0.73 and hard-head 0.88, but extra true
  facts pull it down, and the model's own unsupported writes swamp the read (22c, 22d). Hop 1 reads around D, not
  along a stone-keyed chain (22e).
- The solvers that do solve it either follow stone identity (Claude agents) or assign coordinates (DeepSeek R1 1.5B's
  correct traces, and Allen's own drawing).
- Since the study moved from attributes to symbols, the "digit machine" route (D - small + large) is gone. The stones
  have no attributes. A canvas lets the model make its own: a position per stone, a displacement per potion.

## The idea in one paragraph

Draw each stone as a point and each potion as an arrow. A shown move X + p -> Y says "Y's point = X's point + p's
arrow". In this world that is exact: every move of a potion is the same displacement (+-e_a), opposite potions have
opposite arrows, and the true cube satisfies every shown move (checked). If the drawing is consistent, the square
closes by itself: A + p1 + p2 and A + p2 + p1 land on the same point, because vector addition commutes. SQUARE
becomes "the stone at D's point + p1's arrow"; UNDO becomes "q's arrow = minus p's arrow". Both follow from their own
premises' moves in 100% of items (SQUARE 1896, UNDO 2072). **PAIR does not (0 of 440):** its premises are 4 stays
and 3 moves, stays give no equation, so the fourth stone's point is free (draft 1 claimed PAIR; that was wrong). From
all shown moves of an episode, the linear constraints fix the answer for SQUARE 0.81, UNDO 0.81, PAIR 0.12 of items.

The canvas also carries some "whether" evidence: in a consistent drawing a stays target never lands on a stone (0 of
1023 in the ideal drawing), so "the target sits on a stone" is sound evidence of a move. "Whether" otherwise stays
with the network (STAYS, PSTAY, SIDE, CNT_S, CNT_P).

This is different from v1.0 (entry 14). There, the 8 corners and 6 moves were given and a hand-written belief
propagation did the binding. Here the network is trained end to end, as in rounds 2A-2E. What is given is only the
kind of space: points and arrows that add.

## Two versions (the given one first, as a check)

Same pattern as V1_TEM_DESIGN.md, where his decision was to run the given version first as a check, not as the claim.

**C-given (the drawing is done by a fixed step).** A fixed random sketch z0 per episode (no learned drawing
parameters), projected exactly onto the drawings that satisfy the move constraints: z = argmin ||z - z0||^2 subject
to P[o_f] - P[s_f] - V[p_f] = 0 for the move entries used (o_f != s_f). This is the limit of a large penalty mu; the
review found a finite mu puts the target between stones (SQUARE nearest-stone hit 0.22 at mu = 1, 0.71 at 10, 0.84
at 100, against a ceiling of about 0.81), and a learned mu could switch the canvas off. Solved in float64,
batched and differentiable. The constraints are homogeneous, so a projection always exists; the ||z - z0|| term
removes the global freedom, and a generic z0 never forces two stones onto one point unless the true cube would too.
Only the gate and the blend are learned.

Which entries enter the solve (review must-fix 3, from 22d's finding that the model's own unsupported writes swamp the
read): **C-given uses shown facts only.** **C-given-ink** also uses the inked scratch entries (their token after any
ov_tok override, never the true outcome), which is the literal "thinking trace on the draft". One wrong inked move is
an inconsistent constraint and pulls every connected stone; the solve's residual measures this and is logged.

**C-learned (the network draws).** No solve. Positions and arrows come from the network's own states: P[s] = Wp
times the mean state of the facts whose stone is s (each stone has 6 of the 48 query facts, so it is always
defined); V[p] = Wv times the mean state of the facts with potion p. Two extra losses:
- **Consistency, the definition of a square as a loss:** sum_f ||P[o_f] - P[s_f] - V[p_f]||^2 over the shown move
  facts ("draw so that the arrows add up"). It never gives the true positions.
- **Spread:** a hinge that keeps distinct stones at least a margin apart, which rules out the empty drawing and sets
  the scale.
The consistency weight and the margin are chosen on dev episodes before the probe. Their gradients flow into the pool
states; primary test 2 checks that this costs nothing elsewhere.

## How the canvas enters the answer

For a question (s, p), at every read (scratch rounds and the exam):
- target t = P[s] + V[p]
- canvas vote q(y) = softmax over the episode's stone tokens y != s of -||P[y] - t||^2 / tau (tau learned)
- canvas features c = (distance from t to the nearest stone, gap between the two nearest, the solve's residual or
  the consistency residual at s) (review: the pool state alone cannot tell whether P[s] is pinned)
- move gate m = sigmoid(w_m . [x, c] + b_m); blend a = sigmoid(w_a . [x, c] + b_a)
- answer = (1 - a) * pool + a * [(1 - m) * "stays" + m * q]; trained on the NLL of this mixture, and its log is what
  run_rows and the ink commit receive (both apply a softmax to "exam" / "step")
- initial values b_a = -2 (a about 0.12: the pool leads, the canvas still gets gradient) and b_m = 0. a and m are
  tracked during training: a -> 1 with m -> 0 is the collapse to "always stays" (about 0.55) and must be visible.

Every question records a, m, q, c and the pool answer, so each error can be traced to "trusted the pool", "wrong
whether" or "wrong where". At the end of an episode the canvas is a set of points that can be plotted. That gives
the "make it draw" and "speak" ideas a direct object: a translator reads the canvas.

## Arms (3 seeds each, 10k steps, softmax read, hard ink; everything else = ink-S-softmax)

| arm | canvas |
|---|---|
| base | none: ink-S-softmax retrained under this code (the paired baseline) |
| C-given | fixed random sketch, exact projection on shown moves, k = 3 |
| C-given-ink | as C-given, plus the inked scratch entries |
| C-learned | network draws, consistency + spread losses, k = 3 |
| C-noadd | as C-learned, but the target is MLP(P[s], V[p]) instead of P[s] + V[p], with the consistency loss in its own form ||P[o] - MLP(P[s], V[p])||^2 plus spread (control for the addition prior; review should-fix 1) |
| C-learned-2d | as C-learned with k = 2: a drawing on paper (a cube's 8 corners stay distinct in 2D for generic arrows) |

18 runs. By entry 15's timing (4 runs sharing the card), about 8-9 h overnight. The card is busy until the Qwen run
ends. Each arm also needs a 58 T1 run and an entry in the arm lists of 65 and 66.

## Tests

Primary (pre-registered; a result counts only if all 3 seeds show the same sign, as in round 2D, because seed-level
gaps vary widely: -18, -4 and -8 in 22b):
1. SQUARE and UNDO accuracy on the n_der = 1 items (65_rule_alts.py), C-learned minus base, with the episode
   bootstrap.
2. Inferred accuracy overall, C-learned minus base: the canvas must not cost the other rules.
3. C-learned minus C-noadd on SQUARE and UNDO: is it the addition that helps, or only the extra capacity?

Pre-registered negative control: PAIR gets no gain from the canvas (its answer does not follow linearly).

Secondary:
- The same three comparisons for C-given and C-given-ink (the check), and C-given-ink minus C-given: does drawing the
  model's own steps help or hurt?
- Per-rule accuracy for all arms, and error types (66_error_type.py).
- 22c/22d re-run (67, 68): premises only, premises + k extra facts, natural pool. The canvas must use the token after
  the ov_tok / ov_beta overrides. Does the drop with extra facts go away?
- Canvas use: the share of questions where the final answer equals the canvas answer, a and m by rule, m against the
  oracle's "moves / stays", and the solve residual against accuracy.
- Drawing quality: after the episode, does the canvas place the stones as a cube? (Fit the 8 points to a
  parallelepiped, residual against a shuffled control.) Plots for a few episodes.
- The DeepSeek / Qwen traces on the same puzzles as a side-by-side reference.

## Risks

- **C-given is close to a built-in solver for UNDO and SQUARE.** A gain there shows the network can use a drawing,
  not that it learned to draw. That is why it is the check and C-learned is the claim.
- **C-learned may not learn to draw.** The per-token mean of states may not carry a consistent position. The drawing
  may collapse despite the spread loss. Or the blend may learn a = 0 and ignore the canvas. Each failure shows in the
  canvas records.
- **Few facts, free points.** v1.0 found that with little evidence many worlds fit (entry 14). A linear drawing fixes
  only what the move entries imply. Where the facts leave a stone's point free, the target still lands somewhere, so
  q can be confidently wrong rather than spread out. The canvas features c are there so the gates can learn to
  distrust it.
- **The canvas's constraints are linear.** It knows nothing of "each corner holds one stone" or "an axis has two
  sides", and has no commitment step, both of which were essential in entry 14. ELIM, PAIR and the counting rules get
  no help.
- q chooses among the episode's 8 stones, the base among all 24 tokens. Minor, and shared with C-noadd.

## Questions for Allen

- Is C-given acceptable as the check, as the given cube was for v1.0?
- Is the consistency loss acceptable? It teaches "arrows add up" but never gives the right positions. The stronger
  alternative, supervising positions with the true corners, would be teaching the answer.
- k = 3 as the main canvas and k = 2 as the "paper" arm, or the other way round?

## Blind review of draft 1 (2026-12-31 night) and what changed

Applied: PAIR is not linear, so it becomes a negative control and the claim is dropped (must-fix 1). Exact projection
in float64 instead of a penalty mu (must-fix 2). Shown facts only in C-given, with the inked version as its own arm and
the residual logged (must-fix 3). C-noadd gets its own consistency loss (should-fix 1). Canvas features into the gates
and the "whether" wording corrected (should-fix 2). Mixture NLL, log-mixture to run_rows and the ink commit, initial
gate biases, a and m tracked (should-fix 3). All seeds same sign and UNDO in the primaries (should-fix 4). Consistency
weight and margin chosen on dev (should-fix 5). Notes applied: overrides respected; fixed random sketch for C-given;
58 T1 runs and the 65/66 arm lists. Not changed: the 8-vs-24 candidate set (minor, shared with the control).

Before code: this draft goes to Allen. Before the numbers count: a blind review of the code.
