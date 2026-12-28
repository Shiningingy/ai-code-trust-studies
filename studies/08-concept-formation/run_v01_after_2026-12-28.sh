#!/bin/bash
# Queued 2026-12-28 00:15 after the code review: waits for the overnight queue (step 2d seed 1), then
# 1. his memory curve: cn-notr with batch-based snapshots (GPU alone), then 49_memory_curve.py
# 2. step 3 v0.1 (review fixes): base, full, each switch off, seed 0, two at a time
PY=/e/rocm-gpu/.venv/Scripts/python.exe
LOG=/e/alchemy-s08
OUT=output/stage_a/step3
cd /g/PhD-Prototype-s08/studies/08-concept-formation
while [ ! -f $LOG/overnight_2026-12-27.done ]; do sleep 120; done
SNAP=50,100,200,300,500,750,1000,1500,2000,3000,4000,5000,6000,8000,10000,12500,15000,17500,20000
$PY 03_train.py --arch cn-notr --tag S2e_curve_s0 --seed 0 --device cuda:1 --batches 20000 --minutes 600 \
  --eval-every 1000 --threads 4 --repeat-frac 0.5 --easy-steps 500 --snapshot-at $SNAP > $LOG/S2e_curve_s0.log 2>&1
$PY 49_memory_curve.py --glob "E:/alchemy-s08/S2e_curve_s0_b*.pt" --out output/stage_a/step2/49_memory_curve_s0.txt \
  > $LOG/49_memory_curve_s0.log 2>&1 &
for c in base full no-refractory no-set_dev no-fast_hebb no-sequential no-lif no-inhib; do
  $PY 48_reservoir.py --cfg $c --seed 0 --out $OUT/48v01_${c}_s0.txt > $LOG/48v01_${c}_s0.log 2>&1 &
  while [ $(jobs -rp | wc -l) -ge 3 ]; do sleep 20; done
done
wait
echo done > $LOG/v01_2026-12-28.done
