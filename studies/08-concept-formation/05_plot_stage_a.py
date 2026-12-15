"""Figure for the first stage (a) runs: the oracle vs the two networks.

Reads output/stage_a/<run>/calibration.json and recall_check.txt; writes
output/stage_a/stage_a_first_runs.png.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output", "stage_a")
RUNS = [("N32_s0", "spreading, 90 min, normal start", "#f47230"),
        ("N32_easy_s0", "spreading, 20 min, easy start", "#257de0"),
        ("TF_s0", "attention, 90 min, normal start", "#00b894")]
ORACLE, TEXT, MUTED, GRID = "#191919", "#191919", "#666666", "#e6e6e6"

cal = {r: json.load(open(os.path.join(OUT, r, "calibration.json"))) for r, _, _ in RUNS}


def recall(run):
    rows = {}
    for line in open(os.path.join(OUT, run, "recall_check.txt")):
        parts = line.split()
        if parts and parts[0] in ("repeat", "stone_seen", "stone_new"):
            rows[parts[0]] = (float(parts[2]), float(parts[4]))     # acc, same-stone baseline
    return rows


plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": TEXT,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False})
fig, ax = plt.subplots(1, 3, figsize=(15, 4.6), gridspec_kw={"width_ratios": [1, 1.15, 1]})

# A: how much the oracle can know, by step
steps = [b["steps"] for b in cal["N32_s0"]["by_step"]]
x = range(len(steps))
share = [b["share_determined"] for b in cal["N32_s0"]["by_step"]]
ax[0].plot(x, share, color=ORACLE, lw=2, marker="o", ms=8)
for i, v in enumerate(share):
    if i in (2, 4, 6):
        ax[0].annotate("%.0f%%" % (100 * v), (i, v), textcoords="offset points", xytext=(-6, 9), color=TEXT)
ax[0].set_title("A. Questions the oracle is certain about", loc="left", color=TEXT)
ax[0].set_ylabel("share of questions")
ax[0].set_ylim(0, 1.05)

# B: accuracy where the oracle is certain
ax[1].axhline(1.0, color=ORACLE, lw=2, ls="--")
ax[1].text(len(steps) - 1, 1.015, "oracle (1.0)", ha="right", va="bottom", color=TEXT)
ax[1].axhline(0.5, color=MUTED, lw=1, ls=":")
ax[1].text(0.05, 0.515, "\"nothing happens\" guess (~0.5)", color=MUTED, va="bottom")
for r, name, col in RUNS:
    bs = cal[r]["by_step"]
    xs = [i for i, b in enumerate(bs) if b["det_acc"] is not None]
    ys = [bs[i]["det_acc"] for i in xs]
    ax[1].plot(xs, ys, color=col, lw=2, marker="o", ms=8, label=name)
ax[1].set_title("B. Accuracy where the oracle is certain", loc="left", color=TEXT)
ax[1].set_ylabel("share right")
ax[1].set_ylim(0, 1.1)
ax[1].legend(frameon=False, loc="lower left")

for a in ax[:2]:
    a.set_xticks(list(x))
    a.set_xticklabels(steps)
    a.set_xlabel("events shown so far")

# C: recall check
kinds = [("repeat", "exact repeat\n(recall)"), ("stone_seen", "seen stone,\nnew potion (inference)"),
         ("stone_new", "stone not\nseen yet")]
w = 0.26
rc = {r: recall(r) for r, _, _ in RUNS}
for j, (r, name, col) in enumerate(RUNS):
    for i, (k, _) in enumerate(kinds):
        v = rc[r][k][0]
        ax[2].bar(i + (j - 1) * (w + 0.02), v, w, color=col, label=name if i == 0 else None)
        ax[2].text(i + (j - 1) * (w + 0.02), v + 0.015, "%.0f%%" % (100 * v), ha="center", color=TEXT, fontsize=9)
for i, (k, _) in enumerate(kinds):
    base = rc["N32_s0"][k][1]
    ax[2].plot([i - 0.42, i + 0.42], [base, base], color=ORACLE, lw=1.5, ls=":")
ax[2].text(2.42, rc["N32_s0"]["stone_new"][1] + 0.12, "dotted: always\n\"nothing happens\"", ha="right", color=MUTED, fontsize=9)
ax[2].set_xticks(range(3))
ax[2].set_xticklabels([lab for _, lab in kinds])
ax[2].set_ylim(0, 1.18)
ax[2].set_title("C. Recall check (full-length episodes)", loc="left", color=TEXT)
ax[2].set_ylabel("share right")
ax[2].legend(frameon=False, loc="upper right", fontsize=8.5)

for a in ax:
    a.grid(axis="y", color=GRID, lw=0.8)
    a.set_axisbelow(True)

fig.suptitle("Study 08 stage (a), trained on true outcomes only: spreading network (32 nodes) vs attention, same data and test set",
             x=0.01, ha="left", color=TEXT, fontsize=12)
fig.tight_layout(rect=(0, 0, 1, 0.95))
path = os.path.join(OUT, "stage_a_first_runs.png")
fig.savefig(path, dpi=130, facecolor="white")
print(path)
