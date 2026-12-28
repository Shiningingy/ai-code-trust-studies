# v0.2 development sweep (2026-12-28, 01:10-01:25)

Scripts Claude used to choose the kc defaults, on development episodes generated in the scripts
(np.random.default_rng(99) for the recall set, (5) for calibration), never the probe. Results are the
table in AUTONOMOUS_LOG entry 12; the console output was not saved.

Run from the study folder: `python <script> <path to the v0.1 model_reservoir.py> cuda:1`
(kc_ideal.py takes only the device). Get the v0.1 file with
`git show 52d1459:studies/08-concept-formation/model_reservoir.py`.

| Script | What |
|---|---|
| kc_check.py | kc off == v0.1 (equivalence); first KC settings |
| kc_check2.py | PN decay, gating, claws, KC sparseness at a fixed recurrent gain 0.39 |
| kc_check3.py | recurrence, KC gain, refractoriness, reservoir fast Hebb |
| kc_check4.py | KC gain x PN decay x reservoir fast Hebb |
| kc_check5.py | controls at the chosen setting; calibration |
| kc_ideal.py | idealised KC memory with no reservoir |

Caveats (from the code review):
- The defaults changed during the sweep (gain_kc 1.0 -> 0.2, kc_gate off -> on, kc_frac 0.05 -> 0.02), and
  kc_check*.py set some keys explicitly and inherit the rest from DEFAULT. Rerun now, the early scripts
  use the final defaults for keys they do not set, so their numbers will differ from the log.
- The recall in these scripts is the first version: no blank-question subtraction, no exclusion of the
  question's own input cells. The probe row in 48_reservoir.py has both fixes.
- No development phase in the sweep; the probe runs have one. Seed 0 was used for tuning, so seeds 1 and
  2 of cfg kc are the clean replicates.
