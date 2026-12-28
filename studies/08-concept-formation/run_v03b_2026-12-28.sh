#!/bin/bash
# Step 3 v0.3b probe runs: the event-boundary reset (kc_reset_gap=2), queued 2026-12-28 evening after its
# blind review (AUTONOMOUS_LOG, "v0.3 event-boundary reset"). Untrained readouts only, ~1-2 min each.
# beta_kc stays 0.6 (the setting chosen before the reset existed); 0.75 is a sensitivity row (best on dev).
cd "$(dirname "$0")"
PY=E:/rocm-gpu/.venv/Scripts/python.exe
O=output/stage_a/step3/v03
run() { tag=$1; shift; $PY 48_reservoir.py --device cuda:1 --out $O/48v03_${tag}.txt "$@" > $O/48v03_${tag}.log 2>&1; echo "done $tag"; }
R="kc_reset_gap=2"
for s in 0 1 2; do
  run kc3_reset_s$s              --cfg kc3 --no-heads --seed $s --set $R
  run kc3_reset_shared_s$s       --cfg kc3 --no-heads --seed $s --set $R shared_id=True
  run kc3_reset_claw1_shared_s$s --cfg kc3 --no-heads --seed $s --set $R shared_id=True k_claw=1
  run kc3_reset_bkc075_shared_s$s --cfg kc3 --no-heads --seed $s --set $R shared_id=True beta_kc=0.75
done
run kc3_reset_claw1_s0  --cfg kc3 --no-heads --seed 0 --set $R k_claw=1
run kc_reset_s0         --cfg kc  --no-heads --seed 0 --set $R
run kc_reset_shared_s0  --cfg kc  --no-heads --seed 0 --set $R shared_id=True
touch E:/alchemy-s08/v03b_2026-12-28.done
