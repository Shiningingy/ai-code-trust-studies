"""Round 3A: plot what the model drew (needs matplotlib; the system Python has it, the study venv does not).

usage: python research/canvas_plot.py <canvas_dump.npz> [out.png]
One panel per episode: the canvas (16 ink channels projected to colour by PCA over all dumped canvases), each mark as
a circle (radius = its size, opacity = its strength) labelled with its fact "A+2>C" (episode stone letters A-H,
potion index 0-5). White labels: shown facts (drawn first); yellow: the model's own inked steps (wrong ones in red).
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

d = np.load(sys.argv[1])
out = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1].replace(".npz", ".png")
cv = d["canvas"]                                            # (n, C, G, G)
n, C, G, _ = cv.shape
X = cv.transpose(0, 2, 3, 1).reshape(-1, C)
X = X - X.mean(0)
_, _, vt = np.linalg.svd(X[:: max(1, len(X) // 20000)], full_matrices=False)
rgb = (cv.transpose(0, 2, 3, 1) @ vt[:3].T)
lo, hi = np.percentile(rgb, 1), np.percentile(rgb, 99)
rgb = np.clip((rgb - lo) / (hi - lo + 1e-9), 0, 1)
L = "ABCDEFGH"
cols = 4
rows = (n + cols - 1) // cols
fig, axs = plt.subplots(rows, cols, figsize=(4.2 * cols, 4.2 * rows))
for j in range(n):
    ax = axs.flat[j]
    ax.imshow(rgb[j], extent=(0, 1, 1, 0), interpolation="nearest")
    mr = d["mark_round"][j]
    for f in np.flatnonzero(mr >= 0):
        x, y = d["mark_pos"][j, f]
        s, p, o = f // 6, f % 6, int(d["truth"][j, f])
        st = float(d["mark_str"][j, f, 0])
        c = "w" if mr[f] == 0 else ("y" if d["tok_written"][j, f] == d["tok_true"][j, f] else "r")
        ax.add_patch(plt.Circle((x, y), float(d["mark_size"][j, f, 0]) / G, fill=False, lw=0.8,
                                color=c, alpha=max(0.15, st)))
        lab = "%s+%d>%s" % (L[s], p, L[o])
        ax.text(x, y, lab, fontsize=5, color=c, alpha=max(0.3, st), ha="center", va="center")
    nr = int(d["right"][j].sum())
    ax.set_title("episode %d: %d shown, %d inked, exam %d/%d right" % (
        int(d["episode"][j]), int((mr == 0).sum()), int((mr > 0).sum()), nr, int(d["exam"][j].sum())), fontsize=7)
    ax.set_xticks([]); ax.set_yticks([])
for ax in list(axs.flat)[n:]:
    ax.axis("off")
plt.tight_layout()
plt.savefig(out, dpi=150)
print("wrote", out)
