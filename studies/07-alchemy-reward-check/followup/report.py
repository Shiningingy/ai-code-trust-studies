"""Summarises every run under output/runs into output/summary.txt and two figures.

Run:  python report.py
"""
import collections
import glob
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CONDS = ("shown", "query-hidden", "all-hidden")
NEEDED, IDLE = 0.05, 0.01   # ablation drop thresholds (val app_exact, absolute)


def first_solved(rows, thr=0.95, hold=3):
    """Paper's convergence rule (Appendix E): accuracy >= 0.95 held for 3 evaluations."""
    acc = [r["val"]["app_exact"] for r in rows]
    for i in range(len(acc) - hold + 1):
        if all(a >= thr for a in acc[i:i + hold]):
            return rows[i]["epoch"]
    return None


def main():
    runs = collections.defaultdict(list)
    for d in sorted(glob.glob(os.path.join(HERE, "output", "runs", "K*_s*"))):
        fj = os.path.join(d, "final.json")
        if not os.path.exists(fj):
            continue
        cfg = json.load(open(os.path.join(d, "config.json")))
        rows = [json.loads(l) for l in open(os.path.join(d, "metrics.jsonl"))]
        runs[cfg["k"]].append((cfg, rows, json.load(open(fj))))
    lines = []
    out = lambda *a: lines.append(" ".join(str(x) for x in a))
    out("Node-model trial on the withheld-pair task (Study 07 follow-up)")
    out("validation = 165 held-out chemistries x 3 pairs x 3 reward conditions = 11,880 queries")
    out("chance: any of 8 stones 0.125; any stone in the other half 0.25 (Study 07)")
    out("")
    out("== Accuracy (answer appearance, all 3 features) ==")
    out("K   seeds  params   solved*  epoch solved (per seed)   final val: mean  min    paper-pair subset  scrambled-moves control")
    for k in sorted(runs):
        R = runs[k]
        fs = [first_solved(rows) for _, rows, _ in R]
        acc = [f["app_exact"] for _, _, f in R]
        pp = [f["paper_pair_app_exact"] for _, _, f in R]
        cc = [f["control_scrambled_moves"]["app_exact"] for _, _, f in R]
        out("%-3d %-6d %-8d %d/%-5d %-25s %.4f %.4f  %.4f             %.3f-%.3f" % (
            k, len(R), R[0][0]["n_params"], sum(x is not None for x in fs), len(R),
            ",".join("-" if x is None else str(x) for x in fs), np.mean(acc), min(acc),
            np.mean(pp), min(cc), max(cc)))
    out("* solved = val accuracy >= 0.95 for 3 evaluations in a row (the paper's Appendix E rule); one evaluation per epoch")
    out("")
    out("== Reward slot, final, mean over seeds (right value | wrong value | abstained) ==")
    out("for all-hidden the right output is '_': right = abstained, wrong = guessed a value")
    for k in sorted(runs):
        parts = []
        for c in CONDS:
            m = lambda key: np.mean([f["by_condition"][c][key] for _, _, f in runs[k]])
            parts.append("%s %.4f | %.4f | %.4f" % (c, m("rew_right"), m("rew_wrong"), m("rew_abstain")))
        out("K=%-3d " % k + "   ".join(parts))
    out("")
    out("== Node participation, final (validation) ==")
    out("eff = exp(entropy) of node usage share; per-ep = same inside one episode, averaged;")
    out("needed = nodes whose removal drops val accuracy by > %.2f; idle = drop <= %.2f;" % (NEEDED, IDLE))
    out("distinct = how many different nodes the 8 stones of an episode land on (argmax)")
    for k in sorted(runs):
        out("K=%d" % k)
        for cfg, rows, f in runs[k]:
            p = f["participation"]
            drops = np.array([a["drop"] for a in f["ablation"]])
            dist = p["distinct_nodes_for_8_stones"]
            tot = sum(dist.values())
            mean_dist = sum(int(a) * b for a, b in dist.items()) / tot
            out("  seed %d: eff %.2f  per-ep %.2f  needed %d  idle %d  max drop %.3f  "
                "distinct mean %.2f %s  pointer->answer node %.3f" % (
                    cfg["seed"], p["effective_nodes_overall"], p["effective_nodes_per_episode_mean"],
                    (drops > NEEDED).sum(), (drops <= IDLE).sum(), drops.max(), mean_dist,
                    dict(sorted(dist.items(), key=lambda x: int(x[0]))), p["pointer_hits_answer_node"]))
    out("")
    out("== Per-node ablation, K=8 (drop in val accuracy when the node is removed; usage share) ==")
    for cfg, rows, f in runs.get(8, []):
        out("  seed %d: " % cfg["seed"] + "  ".join(
            "n%d %.3f (%.2f)" % (a["node"], a["drop"], a["usage_share"]) for a in f["ablation"]))
    open(os.path.join(HERE, "output", "summary.txt"), "w", encoding="utf-8", newline="\n").write(
        "\n".join(lines) + "\n")
    print("\n".join(lines))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4))
    for k in sorted(runs):
        curves = [[r["val"]["app_exact"] for r in rows] for _, rows, _ in runs[k]]
        ep_ = [r["epoch"] for r in runs[k][0][1]]
        n = min(len(c) for c in curves)
        arr = np.array([c[:n] for c in curves])
        line, = ax.plot(ep_[:n], arr.mean(0), label="K=%d" % k)
        ax.fill_between(ep_[:n], arr.min(0), arr.max(0), alpha=0.15, color=line.get_color())
    ax.axhline(0.125, ls=":", c="grey"); ax.axhline(0.25, ls="--", c="grey")
    ax.set_xlabel("epoch"); ax.set_ylabel("val accuracy (answer appearance)")
    ax.set_title("Held-out chemistries; band = min-max over seeds; dotted 1/8, dashed 1/4")
    ax.legend(); fig.tight_layout()
    fig.savefig(os.path.join(HERE, "output", "fig_val_accuracy.png"), dpi=130)

    fig, ax = plt.subplots(figsize=(6, 4))
    for k in sorted(runs):
        for cfg, rows, f in runs[k]:
            drops = np.array([a["drop"] for a in f["ablation"]])
            ax.scatter(k, (drops > NEEDED).sum(), c="C0", alpha=0.6)
            ax.scatter(k, f["participation"]["effective_nodes_overall"], c="C1", marker="x", alpha=0.6)
    ks = sorted(runs)
    ax.plot(ks, ks, ls=":", c="grey", label="all nodes")
    ax.set_xscale("log", base=2); ax.set_yscale("log", base=2)
    ax.set_xticks(ks); ax.set_xticklabels(ks); ax.set_yticks([1, 2, 4, 8, 16, 32]); ax.set_yticklabels([1, 2, 4, 8, 16, 32])
    ax.scatter([], [], c="C0", label="needed nodes (ablation drop > %.2f)" % NEEDED)
    ax.scatter([], [], c="C1", marker="x", label="effective nodes (usage entropy)")
    ax.set_xlabel("K (nodes given)"); ax.set_ylabel("nodes"); ax.legend(fontsize=8); fig.tight_layout()
    fig.savefig(os.path.join(HERE, "output", "fig_nodes_used.png"), dpi=130)


if __name__ == "__main__":
    main()
