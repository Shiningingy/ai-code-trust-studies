#!/bin/bash
# Overnight queue, 2026-12-27 (Allen asleep). AUTONOMOUS_LOG entries 10 and 11.
# A. Step 2d seed 1: the four tight-concept runs (GPU, about 100 min in parallel).
# B. Step 3 v0 reservoir: leave-one-out on the information-gain measure, 2 seeds, then memory settings.
PY=/e/rocm-gpu/.venv/Scripts/python.exe
OUT=output/stage_a/step3
LOG=/e/alchemy-s08
cd /g/PhD-Prototype-s08/studies/08-concept-formation
mkdir -p $OUT

for b in 32 16 8 4; do
  $PY 03_train.py --arch cn-notr-b$b --tag S2d_b${b}_s1 --seed 1 --device cuda:1 --batches 20000 --minutes 600 \
    --eval-every 2000 --threads 2 --repeat-frac 0.5 --easy-steps 500 > $LOG/S2d_b${b}_s1.log 2>&1 &
done

run3() {   # name, then 48_reservoir.py arguments
  local name=$1; shift
  $PY 48_reservoir.py "$@" --out $OUT/48_$name.txt > $LOG/48_$name.log 2>&1
}
jobs_b=()
for s in 0 1; do
  for c in base full no-refractory no-set_dev no-fast_hebb no-sequential no-lif no-inhib; do
    jobs_b+=("${c}_s$s --cfg $c --seed $s")
  done
done
jobs_b+=("full_eta02_s0 --cfg full --set eta_f=0.2")
jobs_b+=("full_eta001_s0 --cfg full --set eta_f=0.01")
jobs_b+=("full_nodecay_s0 --cfg full --set decay_f=0.0")
jobs_b+=("full_hebball_s0 --cfg full --set hebb_all=True")
jobs_b+=("full_grid10_s0 --cfg full --grid 10")
jobs_b+=("base_grid10_s0 --cfg base --grid 10")
jobs_b+=("full_tok4_s0 --cfg full --set tok_rounds=4 rest_rounds=4")

for j in "${jobs_b[@]}"; do
  run3 $j &
  while [ $(jobs -rp | wc -l) -ge 7 ]; do sleep 20; done   # 4 training runs + 3 reservoir runs
done
wait
echo "overnight queue done" > $LOG/overnight_2026-12-27.done
