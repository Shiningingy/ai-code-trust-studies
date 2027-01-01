# Round 3A: a draft canvas (draft 4 = draft 3 + blind review; not built)

Written by Claude 2026-12-31 night, for Allen to decide on. Nothing here is run.

## Where it comes from

His idea, recorded by Claude from Allen's own words (2026-12-31 night): give the model a tool, a visible space it can
draw on and read back, so it can answer from its "thinking trace on the draft". The LLM work (entries 22f, 22g) is
only for comparison and for seeing visible reasoning; the small model stays the focus.

His correction to drafts 1-2, recorded by Claude from Allen's own words (~22:40): no limitations on the canvas; it is
just something to draw a draft on. The purpose is to expose the model to a geometric representation. What to draw,
where, and how to read it is the model's task to figure out, including the meaning of the final shape and how to
interpret it.

So drafts 1-2 are dropped. They built the answer mechanism in: each stone a point, each potion an arrow, a given
solve or a loss that made the arrows add up. What is kept from them, as things to *measure* rather than impose: in
this world every move of a potion is the same displacement, so a drawing where arrows add up would answer SQUARE and
UNDO from their premises (100% of items), but not PAIR (0 of 440); the checks are in `research/canvas_lincheck/`.

Why a canvas at all: the move-answer rules (UNDO, SQUARE, PAIR) are where every pool arm loses and errors fall back to
"stays" (22b); the solvers that succeed follow stone identity (Claude agents) or assign coordinates (DeepSeek R1
1.5B's correct traces, Allen's own drawing); and since the study moved from attributes to symbols, the stones have no
attributes to compute with. A canvas offers the model a place to give them some.

## What the canvas is

A blank grid per episode, H x W = 32 x 32 cells, C = 16 ink channels. Nothing on it means anything until the model
draws.

**Drawing.** A mark has a position (x, y) in [0, 1]^2, an ink vector (C channels), a size (starts at about 2 cells,
floor 1, cap 6, so a blot cannot cover the canvas and turn it into a bag) and a strength in [0, 1], so the model can
choose not to draw. It is added as a Gaussian blot, like layers of pencil. What a mark stands for (a stone, the fact,
an arrow's end, nothing) is the model's choice.

A mark is computed from [the entry's token embedding ; the entry's read result], so an entry can place its mark
relative to marks already on the canvas. Order (review must-fix 1):
- **Shown facts** draw one at a time in event order. Each first reads (W and the canvas as it stands), then draws.
  About 20 small steps per episode. In the current model shown facts have no read, so without this their marks would
  be a hash of random token ids and could not express any relation.
- **Inked scratch facts**: several commit in the same round (about 6-10 in ink-S-softmax). They draw one at a time
  in order of confidence, each re-reading the canvas first. If that is too slow (measured on the first 200 steps),
  they draw together and the design states the limit.
- **Test hooks**: ov_tok / ov_beta change the token part of the mark's input but not the read part; a new hook
  ov_mark replaces or erases a given entry's mark.

**Reading.** Three generic operations, all learned (the third added after Allen asked whether a look can return
everything on the canvas, or whether the model decides where to look):
- **glance** (the whole picture, coarse): a small convolutional network turns the whole canvas into a coarse map
  (8 x 8), computed once per canvas state and shared by all readers; the reader takes what it needs from it with its
  own query. This is the only operation that sees the shape as a whole, which the model needs if it is to read "the
  meaning of the final shape". Like peripheral vision: the gist of everything at once, no detail.
- **look at** (where -> what): the reader names a position and gets the ink there (bilinear sample of a small
  convolutional feature map, no BatchNorm, so it sees the local pattern, not one pixel).
- **find** (what -> where): the reader names a pattern; soft attention over the cells returns where it is (the
  attention-weighted coordinates) and what it found there.
So the model decides where to look ("look at"), can search everything for a pattern ("find"), and can see the
whole picture coarsely ("glance"). One canvas read per read, after the pool's hops (not per hop: the review estimated 6-13 GB of attention maps per hop
at batch 128), with K = 2 steps, each free to use the result of the one before (for example: find X, then look
somewhere relative to where X is). The result is added to the reader's state through an output projection
initialised at zero, so the canvas starts silent and must earn its weight; its norm is logged against the pool
read's.

**The one built-in choice.** Positions are values the model can get back ("find" returns coordinates) and use
("look at" takes them). That is what makes it a space rather than one more memory; nothing says what the coordinates
mean. Everything else is left to the model and trained only by the answer loss, as in rounds 2A-2E. No consistency
loss, no given solve, no position supervision.

## Arms (3 seeds each, 10k steps, softmax read, hard ink; everything else = ink-S-softmax)

| arm | what it has |
|---|---|
| base | ink-S-softmax retrained under this code (the paired baseline) |
| canvas | base + the canvas |
| W-exam | base, but the pool entries are hidden at the exam read (W only), trained that way |
| canvas-exam | canvas, with the pool entries hidden at the exam read (W and the canvas) |
| scrambled-exam | canvas-exam with a fixed random permutation of the 1024 cells between drawing and reading |

The scrambled canvas is the geometry control (review must-fix 2, replacing draft 3's bag). It keeps everything a
canvas gives that is not geometry: the same grid, parameters and steps, marks that sum at one spot (a location as a
per-stone slot), and find-then-look (a read keyed on what the previous step found, the piece entry 22e found
missing). Only "near" and relative offsets lose their meaning. "Look where X is" still works; "look just right of X"
does not.

W-exam is needed because W alone already answers a lot (0.76 at depth >= 2 untrained, not comparable), and because
with the pool present the canvas may simply be redundant. The pool-hidden exam is where a canvas effect is most
likely to show.

15 runs. By round 2C's timing (46 min per base run, serially), about 11-12 h before the canvas overhead; the overhead
is measured on the first 200 steps before queueing. The card is busy until the Qwen run ends.

## Tests

Primary (pre-registered; a result counts only if all 3 seeds show the same sign, as in round 2D):
1. SQUARE and UNDO accuracy on the n_der = 1 items (65_rule_alts.py), canvas-exam minus W-exam, episode bootstrap.
2. The same, canvas-exam minus scrambled-exam: does the geometry matter, beyond slots and keyed reads?
3. Inferred accuracy overall, canvas minus base: with the pool present, the canvas must not cost the other rules.
Primary 1 is also reported for canvas minus base, as a secondary.

Does the model use the canvas (secondary):
- Exam accuracy per rule with the canvas read switched off (out of distribution), and with another episode's canvas
  swapped in.
- Causal edits with ov_mark, as in 22c: erase the marks of a SQUARE item's three premises against three matched other
  marks; move one mark and see whether the answer follows it.
- Whole-canvas translation by a few cells: a reader that uses positions relative to each other should be unchanged,
  an absolute code breaks.
- Clutter: each mark's strength against whether its write was correct (22d: the model's own unsupported writes
  swamped the read).

What did it draw (secondary; measured, never trained for). Marks belong to facts, and a fact has two stones (s and
o, the same when nothing happens), so the measures are defined at the fact level:
- Per episode, regress mark position on [corner(s), corner(o)] with an affine map, and compare R^2 with a
  shuffled-corner null. Affine fits are invariant to the cube's 48 symmetries, which is why the fit is per episode:
  the oracle's corner labels are arbitrary, and a probe across episodes would fail a perfect drawing. A 2D affine
  image of a cube keeps parallelograms.
- pos(stone) defined from the marks of facts where the stone is the outcome (alternatives reported beside it).
  Then: arrows (is the offset pos(Y) - pos(X) the same for every move of a potion in the episode?) and square
  closure (|pos(C) - pos(D) - (pos(B) - pos(A))| against shuffled quadruples).
- Mark sizes and strengths: distributions, by arm.
- Plots of final canvases for a sample of episodes (ink projected to colour), each mark labelled with its fact.
- The DeepSeek / Qwen traces on the same puzzles as a side-by-side reference.

## Risks

- **The model may ignore the canvas.** The pool already answers most questions, and gradient takes the easy path.
  The zero-initialised output may stay near zero. The pool-hidden arms force the issue; the off-switch, swap and
  edits measure it.
- **It may draw, but not geometry.** Positions as slot codes, not a layout. The scrambled control and the
  translation, arrow and closure measures tell this apart from a drawing where place carries structure. Either answer
  is a finding.
- **Optimisation.** Gradients through Gaussian blots vanish when marks are tiny or far apart (hence the size floor).
- **Few facts.** With little evidence many worlds fit (entry 14); a drawing cannot fix what the facts leave open.
- **Serial drawing is slow.** About 20 shown + about 45 scratch draws per episode, each with a read. Timing decides
  whether scratch facts draw serially.

## Implementation notes

- The "W only" evaluation (no_ink) switches the canvas off too.
- Three seeds with a same-sign rule is weak, but matches the study's history.
- Each arm needs a 58 T1 run and an entry in the arm lists of 65 and 66.

## Related work (from memory, to check before writing it up)

DRAW (Gregor et al. 2015) writes to a canvas with Gaussian attention; Neural Map (Parisotto and Salakhutdinov 2017)
gives agents a 2D memory; the brain's "where" and "what" pathways (dorsal and ventral) are the same split as "find"
and "look at"; TEM (Whittington et al. 2020) separates a structure code from content.

## Questions for Allen

- The one built-in choice: "find" returns coordinates and "look at" takes them. Is that acceptable as the minimum that
  makes it a space? (Without it, the positions could only be used through ink, and the canvas would be one more
  memory.)
- The arms: five, with the pool-hidden pair (W-exam vs canvas-exam) as the main test. Keep all five, or drop the
  plain canvas arm to save about 2.5 h?
- Size: 32 x 32 with 16 ink channels, or smaller / larger?
- glance at 8 x 8: coarse enough to be cheap, fine enough to show a cube's outline?

## Blind review of draft 3 (2026-12-31 night) and what changed

Applied: shown facts read then draw in event order, scratch facts serially by confidence if affordable (must-fix 1);
scrambled canvas replaces the bag as the geometry control (must-fix 2); the cube measure is a per-episode affine fit
against a shuffled null (must-fix 3); fact-level measures and a stated pos(stone) (should-fix 4); W-exam arm and
canvas-exam minus W-exam as primary 1 (should-fix 5); mark input = [token ; read], ov_mark hook (should-fix 6);
strength vs correctness logged (should-fix 7); canvas swap and translation tests (should-fix 8); one canvas read per
read, time measured first, 2C timing for the estimate (should-fix 9); zero-initialised output, norm logged, size cap
(should-fix 10); notes on BatchNorm and the W-only evaluation.

Before code: this draft goes to Allen. Before the numbers count: a blind review of the code.

## As built (2026-12-31 ~23:00) and the blind code review

Deviations from draft 4, decided on the measured timing (canvas arms 0.47-0.49 s/batch, 8 GB):
- Shown facts draw one at a time in a random order per episode (training: random; evaluation: a fixed order computed
  from the episode's own tokens, so every test script draws the same canvas for the same episode), not event order.
  The data generator shuffles events anyway.
- Scratch entries committed in the same round draw together, from that round's read state; they do not see each
  other's marks.

Code review (no must-fix; no leak; resume exact). Applied before the queue was restarted (the first start ran about
5 minutes): the evaluation drawing order per episode instead of per row position; "look at" pads with the border value
instead of zero; every job stops itself at --stop-at and the queue terminates its children in a finally block.
Reading of the results, from the review:
- Primary 1 (canvas-exam minus W-exam) is not a test of the canvas as such: W-exam gives the exam read no channel to
  the scratch work or the shown entries, and canvas-exam restores one. A gain may mean any memory helps. Primary 2
  (minus scrambled-exam) is the canvas test.
- The scrambled control scrambles before the 3x3 convolution, so "look at" also loses local-pattern features, not only
  relative position. Probably minor (the convolution can use the centre cell), but a limit of the control.
- Ink is unbounded; the size cap of 6 cells (Gaussian spread) still lets one blot cover about half the canvas; the
  logged "pool_norm" is x - q0, which includes the W read and feed-forward layers, not the pool read alone.
