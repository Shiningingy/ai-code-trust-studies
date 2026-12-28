# v0.3 development files (2026-12-28 afternoon; AUTONOMOUS_LOG entry 13)

All on development episodes (`make_episode` with rng 99; calibration rng 5), never the probe. Seed-0 wiring,
128 episodes, no development phase (the probe runs in `48_reservoir.py` do run it; that changes only the
evoked row, not the prediction row, which uses no reservoir state).

| file | what |
|---|---|
| `eq_check.py` | defaults (kc_rule hebb, shared_id off) vs v0.2 (`git show 1b617dc:studies/08-concept-formation/model_reservoir.py`): max diff 0; calibrate and develop equal |
| `tune.py` | the tuning script; the committed version holds the runs of `tune_4.txt` |
| `tune_1.txt` | earlier run list: hebb, hebb shared; delta (error on all cells) with gain_kc 0.2/0.5/1.0 x eta_d 0.5/1.0; delta shared g0.2/g0.5. gain_kc has no effect on the prediction row (it only scales Wk's drive into the reservoir) |
| `tune_2.txt` | earlier run list: delta with kc_err full/pos x beta_kc 0 (= 0.85) / 0.6 x eta_d 0.1/0.3/1.0, role-split (added the kc_err and beta_kc switches before this run) |
| `tune_3.txt` | earlier run list: dev baselines (stays, votes); delta pos eta 1 with beta_kc 0 / 0.4 / 0.6 / 0.75, role-split and shared |
| `tune_4.txt` | ablations of the chosen setting (kc3 = delta, pos, eta_d 1, beta_kc 0.6): 1 claw, eta_d 0, full error, hebb with beta_kc 0.6; role-split and shared |
| `blocking.py` / `.txt` | Wk weight onto the correct outcome's cells split by KC kind (conjunction of A and B / A only / B only / other), hebb vs delta |

To reproduce tune_1..3, edit the `runs` list in `tune.py` to the settings above (the readout and scoring code
did not change between runs).
