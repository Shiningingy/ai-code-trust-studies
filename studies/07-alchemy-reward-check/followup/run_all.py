"""Runs the sweep: K in {2, 4, 8, 16, 32} x seeds 0..4, 40 epochs, eval every epoch.

Run:  python run_all.py --dm-alchemy-src PATH --val-file PATH --ckpt-dir PATH
Second run (partial reward hiding):
      python run_all.py ... --partial --ks 8,4,16 --epochs 60   -> output/runs_partial/
Four runs at a time, 3 CPU threads each. Console output of every run goes to
output/runs/<name>/console.txt.
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
KS = (8, 4, 16, 2, 32)
SEEDS = (0, 1, 2, 3, 4)


def run(k, seed, a):
    name = "K%d_s%d" % (k, seed)
    d = os.path.join(HERE, "output", "runs_partial" if a.partial else "runs", name)
    os.makedirs(d, exist_ok=True)
    cmd = [sys.executable, "-B", os.path.join(HERE, "train.py"), "--k", str(k), "--seed", str(seed),
           "--epochs", str(a.epochs), "--eval-every", "1", "--threads", "3", "--max-minutes", "60",
           "--dm-alchemy-src", a.dm_alchemy_src, "--val-file", a.val_file,
           "--ckpt-dir", os.path.join(a.ckpt_dir, "partial") if a.partial else a.ckpt_dir]
    if a.partial:
        cmd.append("--partial")
    with open(os.path.join(d, "console.txt"), "w") as fh:
        rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=HERE).returncode
    print(name, "exit", rc, flush=True)
    return rc


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--dm-alchemy-src", required=True)
    pa.add_argument("--val-file", required=True)
    pa.add_argument("--ckpt-dir", required=True)
    pa.add_argument("--partial", action="store_true", help="second run: add the partial condition")
    pa.add_argument("--ks", default=None, help="comma list; default 8,4,16,2,32 (first run)")
    pa.add_argument("--epochs", type=int, default=40)
    a = pa.parse_args()
    ks = tuple(int(x) for x in a.ks.split(",")) if a.ks else KS
    jobs = [(k, s) for k in ks for s in SEEDS]
    with ThreadPoolExecutor(4) as ex:
        rcs = list(ex.map(lambda ks: run(ks[0], ks[1], a), jobs))
    print("all done; failures:", sum(r != 0 for r in rcs), flush=True)


if __name__ == "__main__":
    main()
