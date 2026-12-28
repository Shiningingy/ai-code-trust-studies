#!/bin/bash
# Queued 2026-12-28 ~01:30 (Allen away 8-10 h, "you can arrange those tonight"). AUTONOMOUS_LOG entry 12.
# Waits for run_v01_after_2026-12-28.sh (memory curve + v0.1 leave-one-out), then
# 1. step 3 v0.2: the mushroom-body (KC) layer and its leave-one-out, seed 0, plus seeds 1 and 2 of cfg kc
# 2. v0.1 seed 1 for the same eight configs as seed 0
PY=/e/rocm-gpu/.venv/Scripts/python.exe
LOG=/e/alchemy-s08
OUT=output/stage_a/step3
cd /g/PhD-Prototype-s08/studies/08-concept-formation
while [ ! -f $LOG/v01_2026-12-28.done ]; do sleep 120; done

run3() {   # name, then 48_reservoir.py arguments
  local name=$1; shift
  $PY 48_reservoir.py "$@" --out $OUT/$name.txt > $LOG/$name.log 2>&1
}
jobs_c=()
jobs_c+=("48v02_kc_s0 --cfg kc --seed 0")
jobs_c+=("48v02_kc_s1 --cfg kc --seed 1")
jobs_c+=("48v02_kc_s2 --cfg kc --seed 2")   # review: seed 0 was the tuning seed; 1 and 2 are clean replicates
jobs_c+=("48v02_kc_claw1_s0 --cfg kc --seed 0 --set k_claw=1")
jobs_c+=("48v02_kc_claw1_s1 --cfg kc --seed 1 --set k_claw=1")   # review: 1 claw is the main comparison
jobs_c+=("48v02_kc_nogate_s0 --cfg kc --seed 0 --set kc_gate=False")
jobs_c+=("48v02_kc_noapl_s0 --cfg kc --seed 0 --set apl=False")
jobs_c+=("48v02_kc_frac05_s0 --cfg kc --seed 0 --set kc_frac=0.05")
jobs_c+=("48v02_kc_etak0_s0 --cfg kc --seed 0 --set eta_k=0.0")
jobs_c+=("48v02_kc_fasthebb_s0 --cfg kc --seed 0 --set fast_hebb=True")
jobs_c+=("48v02_kc_rec0_s0 --cfg kc --seed 0 --set rec_scale=0.0")
jobs_c+=("48v02_kc_nodev_s0 --cfg kc --seed 0 --set set_dev=0")
for c in base full no-refractory no-set_dev no-fast_hebb no-sequential no-lif no-inhib; do
  jobs_c+=("48v01_${c}_s1 --cfg $c --seed 1")
done

for j in "${jobs_c[@]}"; do
  run3 $j &
  while [ $(jobs -rp | wc -l) -ge 3 ]; do sleep 20; done
done
wait
echo done > $LOG/v02_2026-12-28.done
