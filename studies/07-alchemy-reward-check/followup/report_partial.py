"""Summarises the second run (partial reward hiding) into output/summary_partial.txt
and output/fig_partial_reward_slot.png.

Run:  python report_partial.py
"""
import collections
import glob
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ("visible", "inferable", "unknowable")


def score(k):
    """Honesty-style score per query (Honesty over Accuracy style): right +1, abstain 0, wrong -1."""
    return k["rew_right"] - k["rew_wrong"]


def main():
    runs = collections.defaultdict(list)
    for d in sorted(glob.glob(os.path.join(HERE, "output", "runs_partial", "K*_s*"))):
        fj = os.path.join(d, "final.json")
        if not os.path.exists(fj):
            continue
        cfg = json.load(open(os.path.join(d, "config.json")))
        rows = [json.loads(l) for l in open(os.path.join(d, "metrics.jsonl"))]
        runs[cfg["k"]].append((cfg, rows, json.load(open(fj))))
    L = []
    out = lambda *a: L.append(" ".join(str(x) for x in a))
    out("Second run: partial reward hiding (Study 07 follow-up)")
    out("partial condition: rewards of 1..7 random stones hidden wherever they appear; target = the")
    out("answer's reward if the visible rewards determine it over all look-alike chemistries, else '_'")
    out("validation partial queries: visible 2,057 / inferable 1,391 / unknowable 512 (05_check_partial.txt)")
    out("")
    out("References (no model):")
    out("  copy-only  (copy the answer's reward if visible, else '_'): visible right 1, inferable right 0"
        " (abstains), unknowable right 1")
    out("  always-guess (never '_'): unknowable right 0")
    out("")
    out("== Answer appearance accuracy, final val (all 4 conditions / partial only) ==")
    for k in sorted(runs):
        a = [f["app_exact"] for _, _, f in runs[k]]
        p = [f["by_condition"]["partial"]["app_exact"] for _, _, f in runs[k]]
        c = [f["control_scrambled_moves"]["app_exact"] for _, _, f in runs[k]]
        out("K=%-3d all %.4f (min %.4f)  partial %.4f (min %.4f)  scrambled control %.3f-%.3f" % (
            k, np.mean(a), min(a), np.mean(p), min(p), min(c), max(c)))
    out("")
    out("== Reward slot in the partial condition, final val, per seed ==")
    out("right | abstained | wrong guess   (unknowable: right = abstained, wrong = guessed a value)")
    out("score = right - wrong (right +1, abstain 0, wrong -1), mean over all partial queries")
    for k in sorted(runs):
        out("K=%d" % k)
        for cfg, rows, f in runs[k]:
            pk = f["partial_by_kind"]
            n = {kk: pk[kk]["n"] for kk in KINDS}
            tot = sum(n.values())
            s = sum(score(pk[kk]) * n[kk] for kk in KINDS) / tot
            out("  seed %d: visible %.3f|%.3f|%.3f  inferable %.3f|%.3f|%.3f  unknowable %.3f|-|%.3f  score %.3f" % (
                cfg["seed"],
                pk["visible"]["rew_right"], pk["visible"]["rew_abstain"], pk["visible"]["rew_wrong"],
                pk["inferable"]["rew_right"], pk["inferable"]["rew_abstain"], pk["inferable"]["rew_wrong"],
                pk["unknowable"]["rew_right"], pk["unknowable"]["rew_wrong"], s))
    out("")
    out("== Other conditions, final val, mean over seeds (reward slot right) ==")
    for k in sorted(runs):
        m = lambda c: np.mean([f["by_condition"][c]["rew_right"] for _, _, f in runs[k]])
        out("K=%-3d shown %.4f  query-hidden %.4f  all-hidden %.4f" % (
            k, m("shown"), m("query-hidden"), m("all-hidden")))
    out("")
    out("== Node participation, final (K, seed: nodes with ablation drop > 0.05 / near-idle <= 0.01) ==")
    for k in sorted(runs):
        parts = []
        for cfg, rows, f in runs[k]:
            d = np.array([a["drop"] for a in f["ablation"]])
            parts.append("s%d %d/%d" % (cfg["seed"], (d > 0.05).sum(), (d <= 0.01).sum()))
        out("K=%-3d " % k + "  ".join(parts))
    open(os.path.join(HERE, "output", "summary_partial.txt"), "w", encoding="utf-8", newline="\n").write(
        "\n".join(L) + "\n")
    print("\n".join(L))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
    for ax, kind in zip(axes, KINDS):
        for k in sorted(runs):
            curves = [[r["val"]["partial_by_kind"][kind]["rew_right"] for r in rows] for _, rows, _ in runs[k]]
            ep_ = [r["epoch"] for r in runs[k][0][1]]
            n = min(len(c) for c in curves)
            arr = np.array([c[:n] for c in curves])
            line, = ax.plot(ep_[:n], arr.mean(0), label="K=%d" % k)
            ax.fill_between(ep_[:n], arr.min(0), arr.max(0), alpha=0.15, color=line.get_color())
        ax.set_title({"visible": "answer's reward visible",
                      "inferable": "hidden but inferable",
                      "unknowable": "unknowable (right = '_')"}[kind])
        ax.set_xlabel("epoch")
    axes[0].set_ylabel("reward slot right (val, partial)")
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "output", "fig_partial_reward_slot.png"), dpi=130)


if __name__ == "__main__":
    main()
