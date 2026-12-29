#!/bin/bash
# Indirect-concept study, round 1 (INDIRECT_CONCEPT_DESIGN.md): 3-read delta memory, arms P-cube / P-scramble /
# P-random / P-graph (stage 1, 40k steps, then stage 2 on Alchemy, 10k steps) and P0 (Alchemy from scratch, 50k),
# seeds 0-2. At most 4 jobs share the RX 9070 XT (cuda:1). Stage-2 data seed paired across arms (5000 + seed).
# Run from the study folder. Each job writes output/stage_a/transfer/<tag>.log.
PY=E:/rocm-gpu/.venv/Scripts/python.exe
O=output/stage_a/transfer
C=E:/alchemy-s08/transfer
SNAP=100,250,500,1000,2000,5000,10000
mkdir -p $O

job_arm() {   # arm fams seed
    arm=$1; fams=$2; s=$3; tag=${arm}_s${s}
    $PY 51_transfer.py --stage pre --fams $fams --tag $tag --seed $s --batches 40000 --device cuda:1 \
        --cache-dir $C > $O/$tag.log 2>&1 || { echo "FAILED $tag pre"; return; }
    $PY 51_transfer.py --stage post --init-from $C/$tag.pt --tag ${tag}_post --seed $s --data-seed $((5000 + s)) \
        --batches 10000 --snapshot-at $SNAP --device cuda:1 --cache-dir $C > $O/${tag}_post.log 2>&1 \
        || { echo "FAILED $tag post"; return; }
    echo "done $tag $(date +%H:%M)"
}
job_p0() {
    s=$1; tag=P0_s${s}_post
    $PY 51_transfer.py --stage post --tag $tag --seed $s --data-seed $((5000 + s)) --batches 50000 \
        --snapshot-at $SNAP,20000,40000,50000 --device cuda:1 --cache-dir $C > $O/$tag.log 2>&1 \
        || { echo "FAILED $tag"; return; }
    echo "done $tag $(date +%H:%M)"
}

jobs_list=()
for s in 0 1 2; do
    jobs_list+=("job_arm Pcube cube2,cube4 $s" "job_arm Pscr scr2,scr4 $s" "job_arm Prand rand2,rand4 $s"
                "job_arm Pgraph grid3x3,grid3x4,ring7,ring9 $s" "job_p0 $s")
done
echo "start $(date +%H:%M), ${#jobs_list[@]} jobs"
for j in "${jobs_list[@]}"; do
    while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
    $j &
    sleep 5
done
wait
echo "ALL DONE $(date +%H:%M)"
