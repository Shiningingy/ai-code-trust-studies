#!/bin/bash
# 2026-12-28 ~03:45: seed 1 of his memory curve (seed 0 showed a memorise -> rule dip at batch 500-750 and a
# late shrink; one seed). Runs alongside the v0.2 queue; snapshots are by batch, so sharing changes only speed.
PY=/e/rocm-gpu/.venv/Scripts/python.exe
LOG=/e/alchemy-s08
cd /g/PhD-Prototype-s08/studies/08-concept-formation
SNAP=50,100,200,300,400,500,600,750,1000,1500,2000,3000,4000,5000,6000,8000,10000,12500,15000,17500,20000
$PY 03_train.py --arch cn-notr --tag S2e_curve_s1 --seed 1 --device cuda:1 --batches 20000 --minutes 600 \
  --eval-every 1000 --threads 4 --repeat-frac 0.5 --easy-steps 500 --snapshot-at $SNAP > $LOG/S2e_curve_s1.log 2>&1
$PY 49_memory_curve.py --glob "E:/alchemy-s08/S2e_curve_s1_b*.pt" --out output/stage_a/step2/49_memory_curve_s1.txt \
  > $LOG/49_memory_curve_s1.log 2>&1
echo done > $LOG/curve_s1_2026-12-28.done
