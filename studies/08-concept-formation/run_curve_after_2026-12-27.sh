#!/bin/bash
# Queued 2026-12-27 night (his go): his memory curve. Waits for the overnight queue, then trains cn-notr
# with a snapshot every 2 minutes and measures the concept's space and compressibility per snapshot.
PY=/e/rocm-gpu/.venv/Scripts/python.exe
LOG=/e/alchemy-s08
cd /g/PhD-Prototype-s08/studies/08-concept-formation
while [ ! -f $LOG/overnight_2026-12-27.done ]; do sleep 120; done
$PY 03_train.py --arch cn-notr --tag S2e_curve_s0 --seed 0 --device cuda:1 --batches 20000 --minutes 600 \
  --eval-every 1000 --threads 4 --repeat-frac 0.5 --easy-steps 500 --snapshot-every 2 > $LOG/S2e_curve_s0.log 2>&1
$PY 49_memory_curve.py --glob "E:/alchemy-s08/S2e_curve_s0_m*.pt" --out output/stage_a/step2/49_memory_curve_s0.txt \
  > $LOG/49_memory_curve_s0.log 2>&1
echo done > $LOG/curve_2026-12-27.done
