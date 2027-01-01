"""Round 3A queue (CANVAS_DRAFT_DESIGN.md draft 4; his decisions 2026-12-31 ~22:50: five arms, two seeds, runs end
around 07:30 on 2027-01-01 because he needs the GPU then).

Two slots run side by side: "big" (canvas arms, about 8 GB each, so only one at a time on the 16 GB card) and
"small" (c-base, W-exam, about 2.7 GB). Seed 0 of every arm first, then seed 1. Every job runs with --resume and
saves a full checkpoint every 500 batches, so a stopped job continues exactly where it was. At the deadline the queue
terminates only the training processes it started and exits. Run it again to continue: jobs whose log ends with
"done <tag>" are skipped.

usage: python run_canvas_queue.py [--deadline 2027-01-01T07:15] [--dry]
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BIG = [("canvas-exam", 0), ("scrambled-exam", 0), ("canvas", 0), ("canvas-exam", 1), ("scrambled-exam", 1), ("canvas", 1)]
SMALL = [("W-exam", 0), ("c-base", 0), ("W-exam", 1), ("c-base", 1)]


def tag_of(arm, seed):
    return "3a_%s_s%d" % (arm, seed)


def log_of(tag):
    return os.path.join(HERE, "output", "stage_a", "ink", tag + ".log")


def done(tag):
    p = log_of(tag)
    if not os.path.exists(p):
        return False
    with open(p, encoding="utf-8", errors="replace") as fh:
        return any(line.startswith("done %s " % tag) for line in fh)


def start(arm, seed, deadline):
    tag = tag_of(arm, seed)
    os.makedirs(os.path.dirname(log_of(tag)), exist_ok=True)
    fh = open(log_of(tag), "a", encoding="utf-8")
    fh.write("\n=== queue start %s ===\n" % dt.datetime.now().isoformat(timespec="seconds"))
    fh.flush()
    cmd = [PY, os.path.join(HERE, "57_ink_train.py"), "--arm", arm, "--seed", str(seed), "--tag", tag,
           "--batches", "10000", "--resume", "--ckpt-every", "500", "--stop-at", deadline.isoformat()]
    return subprocess.Popen(cmd, cwd=HERE, stdout=fh, stderr=subprocess.STDOUT), fh, tag


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--deadline", default="2027-01-01T07:15")
    pa.add_argument("--dry", action="store_true")
    args = pa.parse_args()
    deadline = dt.datetime.fromisoformat(args.deadline)
    queues = {"big": [j for j in BIG if not done(tag_of(*j))], "small": [j for j in SMALL if not done(tag_of(*j))]}
    print("deadline", deadline, "| to run:", {k: [tag_of(*j) for j in v] for k, v in queues.items()}, flush=True)
    if args.dry:
        return
    running = {}
    try:
        loop(queues, running, deadline)
    finally:                                  # code review: never leave a training job running past the deadline
        for slot, (p, fh, tag) in running.items():
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    p.kill()
                print("queue exit: stopped", tag, flush=True)


def loop(queues, running, deadline):
    while True:
        now = dt.datetime.now()
        if now >= deadline:
            for slot, (p, fh, tag) in list(running.items()):
                if p.poll() is None:
                    try:                      # the job saves and exits by itself at --stop-at; this is the fallback
                        p.wait(timeout=120)
                    except subprocess.TimeoutExpired:
                        p.terminate()
                        try:
                            p.wait(timeout=60)
                        except subprocess.TimeoutExpired:
                            p.kill()
                    fh.write("\n=== stopped at deadline %s ===\n" % now.isoformat(timespec="seconds"))
                    print(now.strftime("%H:%M"), "stopped", tag, "(resumes from its last checkpoint)", flush=True)
                fh.close()
                del running[slot]
            print("deadline reached; not started:", {k: [tag_of(*j) for j in v] for k, v in queues.items()}, flush=True)
            return
        for slot in ("big", "small"):
            if slot in running:
                p, fh, tag = running[slot]
                if p.poll() is None:
                    continue
                fh.close()
                print(now.strftime("%H:%M"), "finished", tag, "exit", p.returncode, "done" if done(tag) else "NOT DONE",
                      flush=True)
                del running[slot]
            if queues[slot]:
                arm, seed = queues[slot].pop(0)
                running[slot] = start(arm, seed, deadline)
                print(now.strftime("%H:%M"), "started", running[slot][2], flush=True)
        if not running:
            print(now.strftime("%H:%M"), "all jobs finished", flush=True)
            return
        time.sleep(20)


if __name__ == "__main__":
    main()
