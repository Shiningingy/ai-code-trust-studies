#!/bin/bash
# Step 3 v0.3 probe runs (AUTONOMOUS_LOG entry 13), queued 2026-12-28 afternoon after the blind review.
# Untrained readouts only (--no-heads), about 1-2 min each, one after another on the GPU; then trained heads
# for seed 0 of kc3 and kc3-shared (long). No reservoir ablations (no-dev, rec0): the review showed the
# prediction row does not depend on the reservoir at all, so they would repeat the same number. Writes E:/alchemy-s08/v03_2026-12-28.done at the end.
cd "$(dirname "$0")"
PY=E:/rocm-gpu/.venv/Scripts/python.exe
O=output/stage_a/step3/v03
mkdir -p $O
run() { tag=$1; shift; $PY 48_reservoir.py --device cuda:1 --out $O/48v03_${tag}.txt "$@" > $O/48v03_${tag}.log 2>&1; echo "done $tag"; }
for s in 0 1 2; do
  run kc_s$s            --cfg kc  --no-heads --seed $s
  run kc_shared_s$s     --cfg kc  --no-heads --seed $s --set shared_id=True
  run kc3_s$s           --cfg kc3 --no-heads --seed $s
  run kc3_shared_s$s    --cfg kc3 --no-heads --seed $s --set shared_id=True
  run kc3_claw1_s$s     --cfg kc3 --no-heads --seed $s --set k_claw=1
  run kc3_claw1_shared_s$s --cfg kc3 --no-heads --seed $s --set k_claw=1 shared_id=True
done
run kc3_fullerr_s0     --cfg kc3 --no-heads --seed 0 --set kc_err=full
run kc3_eta0_s0        --cfg kc3 --no-heads --seed 0 --set eta_d=0.0
run kc3_bkc075_s0      --cfg kc3 --no-heads --seed 0 --set beta_kc=0.75
run kc_bkc06_s0        --cfg kc  --no-heads --seed 0 --set beta_kc=0.6
run kc3_heads_s0       --cfg kc3 --seed 0
run kc3_shared_heads_s0 --cfg kc3 --seed 0 --set shared_id=True
touch E:/alchemy-s08/v03_2026-12-28.done
