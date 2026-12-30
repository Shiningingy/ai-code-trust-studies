"""Queue for round 2A: 16 runs of 54_pool_train.py, --par at a time on one GPU. Seed 0 of every arm first, then
seed 1, then seed 2, so partial results stay balanced. Each run logs to output/stage_a/pool/<tag>/run.log.
A run whose log has its 'done' line is skipped (resume after a stop).
usage: python run_pool_queue.py [--par 4] [--device cuda:1]"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SEEDS = {"R0-cut": 3, "O": 3, "S-flat": 2, "S-all": 2, "S-wrong": 3, "S-first": 3}

pa = argparse.ArgumentParser()
pa.add_argument("--par", type=int, default=4)
pa.add_argument("--device", default="cuda:1")
args = pa.parse_args()

jobs = [(arm, s) for s in range(3) for arm in SEEDS if s < SEEDS[arm]]
running = []


def done(tag):
    lg = os.path.join(HERE, "output", "stage_a", "pool", tag, "run.log")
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
        d = os.path.join(HERE, "output", "stage_a", "pool", tag)
        os.makedirs(d, exist_ok=True)
        f = open(os.path.join(d, "run.log"), "w", encoding="utf-8")
        p = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "54_pool_train.py"), "--arm", arm, "--seed", str(s),
                              "--tag", tag, "--device", args.device], stdout=f, stderr=subprocess.STDOUT, cwd=HERE)
        running.append((p, tag))
        print(time.strftime("%H:%M:%S"), "start", tag, "pid", p.pid, flush=True)
    time.sleep(20)
print(time.strftime("%H:%M:%S"), "queue done", flush=True)
