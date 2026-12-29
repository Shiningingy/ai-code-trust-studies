#!/bin/bash
# Step 3 v1.0 (given cube, local binding) on the probe set, 3 seeds, configs frozen from the dev runs
# (output/stage_a/step3/v1/50_dev_*.txt). Run from the study folder.
PY=E:/rocm-gpu/.venv/Scripts/python.exe
run() { name=$1; shift; $PY 50_bind.py --split probe --name $name --seeds 0 1 2 --set "$@" > output/stage_a/step3/v1/50_probe_${name}.log 2>&1; echo "done $name"; }
mkdir -p output/stage_a/step3/v1
run commit        replay=3 decim=1
run blur_r10      replay=10
run blur_online   replay=0
run delta_online  rule=delta
run delta_r10     rule=delta replay=10
run commit_nosweep replay=0 decim=1 decim_sweeps=0
run commit_noexcl replay=3 decim=1 excl=0
run commit_nopin  replay=3 decim=1 pin=0
run commit_scrambled replay=3 decim=1 struct=scrambled
run blur_scrambled replay=10 struct=scrambled
echo ALL DONE
