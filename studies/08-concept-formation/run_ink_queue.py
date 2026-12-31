"""Queue for round 2C (STEP_POOL_DESIGN.md draft 3): 14 runs of 57_ink_train.py (10k steps; compute cut 04:15, see STEP_POOL_DESIGN.md), --par at a time on one GPU. Seed 0 of every arm first, then
seed 1, then seed 2, so partial results stay balanced. Each run logs to output/stage_a/ink/<tag>/run.log.
A run whose log has its 'done' line is skipped (resume after a stop).
usage: python run_ink_queue.py [--par 3] [--device cuda:1] [--seeds 2] [--arms cmp-win,cmp,...] (2D)"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = {"ink-S": 2, "pencil-th-S": 2, "ink-soft-S": 2, "pencil-S": 2, "ink-O": 2, "pencil-O": 2, "ink-S-softmax": 2}

pa = argparse.ArgumentParser()
pa.add_argument("--par", type=int, default=3)
pa.add_argument("--device", default="cuda:1")
pa.add_argument("--seeds", default="", help="e.g. '2': run only these seeds, for every arm (overrides SEEDS)")
pa.add_argument("--arms", default="", help="round 2D: comma list of arms, run with seeds 0-2 (overrides SEEDS)")
args = pa.parse_args()
if args.arms:
    SEEDS = {a: 3 for a in args.arms.split(",")}

if args.seeds:
    jobs = [(arm, int(s)) for s in args.seeds.split(",") for arm in SEEDS]
else:
    jobs = [(arm, s) for s in range(3) for arm in SEEDS if s < SEEDS[arm]]
running = []


def done(tag):
    lg = os.path.join(HERE, "output", "stage_a", "ink", tag, "run.log")
    return os.path.exists(lg) and "done " + tag in open(lg, encoding="utf-8", errors="ignore").read()


print("queue: %d runs" % len(jobs), flush=True)
while jobs or running:
    still = []
    for p, t in running:
        if p.poll() is None:
            still.append((p, t))
        else:
            print(time.strftime("%H:%M:%S"), ("end" if p.returncode == 0 else "FAILED"), t, "exit", p.returncode, flush=True)
    running = still
    while jobs and len(running) < args.par:
        arm, s = jobs.pop(0)
        tag = "%s_s%d" % (arm, s)
        if done(tag):
            print("skip", tag, flush=True)
            continue
        d = os.path.join(HERE, "output", "stage_a", "ink", tag)
        os.makedirs(d, exist_ok=True)
        f = open(os.path.join(d, "run.log"), "w", encoding="utf-8")
        cmd = [sys.executable, "-u", os.path.join(HERE, "57_ink_train.py"), "--arm", arm, "--seed", str(s),
               "--tag", tag, "--device", args.device, "--batches", "10000", "--snapshot-at", "5000"]
        if arm.endswith("-left") or arm.endswith("-cont"):   # round 2E: the teacher leaves / stays (TEACHER_POOL_DESIGN.md)
            if not done("%s_s%d" % (arm[:-5], s)):              # parent must be finished (code review 3)
                print(time.strftime("%H:%M:%S"), "SKIP", tag, "parent not done", flush=True)
                f.close()
                continue
            cmd = cmd[:-4] + ["--batches", "2500", "--snapshot-at", "", "--easy-steps", "0", "--data-seed", str(s + 100),
                              "--init", os.path.join("E:/alchemy-s08/ink", "%s_s%d.pt" % (arm[:-5], s))]
        elif arm.startswith("teach-") or arm == "ink-O-softmax":
            cmd[-1] = "5000,7500"                          # 2E: a 7.5k snapshot too (review S7)
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=HERE)
        running.append((p, tag))
        print(time.strftime("%H:%M:%S"), "start", tag, "pid", p.pid, flush=True)
    time.sleep(20)
print(time.strftime("%H:%M:%S"), "queue done", flush=True)
