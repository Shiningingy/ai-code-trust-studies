"""Step 2. What is constant about reward, appearance and potions across chemistries?

Over every complete-graph chemistry (see 01):
  1. reward multiset and the reward neighbour rule
  2. reward against appearance across chemistries (counts, entropies, best guess)
  3. potion colour against reward direction
  4. potion colour against the visible feature(s) it changes
  5. do the three appearance features tell the 8 stones apart
  7. other constants that could mark position

Run:  python 02_reward_and_appearance.py [--dm-alchemy-src PATH]
Output: output/02_reward_and_appearance.txt, output/02_appearance_reward.csv,
        output/02_potion_feature_change.csv
"""
import argparse
import collections
import csv
import itertools
import os
from fractions import Fraction

import numpy as np

import alchemy_common as ac

HERE = os.path.dirname(os.path.abspath(__file__))
RV = ac.REWARD_VALUES


def frac(n, d):
    f = Fraction(n, d)
    return "%d/%d = %.4f" % (f.numerator, f.denominator, float(f))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dm-alchemy-src", default=ac.DEFAULT_SRC)
    args = parser.parse_args()
    out = ac.Tee(os.path.join(HERE, "output", "02_reward_and_appearance.txt"))
    ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)
    chems, _ = ac.enumerate_complete_chemistries(args.dm_alchemy_src)
    n = len(chems)
    out("complete-graph chemistries checked:", n)
    out("reward values by level:", RV)
    out("")

    # ---------------------------------------------------------------- item 1
    out("== 1. Invariants ==")
    expected = collections.Counter({15: 1, 1: 3, -1: 3, -3: 1})
    multiset_bad = sum(
        1 for c in chems if collections.Counter(RV[l] for l in c.level) != expected)
    out("reward multiset is {+15, +1, +1, +1, -1, -1, -1, -3}: %d of %d chemistries, "
        "violations %d" % (n - multiset_bad, n, multiset_bad))
    moves_checked = step_bad = 0
    neighbour_rewards = collections.defaultdict(collections.Counter)
    neighbour_multisets = collections.defaultdict(collections.Counter)
    for c in chems:
        nbrs = collections.defaultdict(list)
        for s, p, d in c.moves:
            moves_checked += 1
            if abs(c.level[s] - c.level[d]) != 1:
                step_bad += 1
            neighbour_rewards[RV[c.level[s]]][RV[c.level[d]]] += 1
            nbrs[s].append(RV[c.level[d]])
        for s, lst in nbrs.items():
            neighbour_multisets[RV[c.level[s]]][tuple(sorted(lst))] += 1
    out("moves checked (24 per chemistry):", moves_checked)
    out("moves whose two stones are NOT one reward step apart (violations):", step_bad)
    for r in RV:
        out("  a %+d stone moves to rewards %s; its three neighbours are %s" % (
            r, dict(sorted(neighbour_rewards[r].items())),
            {k: v for k, v in sorted(neighbour_multisets[r].items())}))
    out("")

    # ---------------------------------------------------------------- item 2
    out("== 2. Reward against appearance, across chemistries ==")
    joint = collections.Counter()           # (appearance, reward) -> stone occurrences
    chems_with_app = collections.Counter()  # appearance -> number of chemistries
    for c in chems:
        for a, l in zip(c.appearance, c.level):
            joint[(a, RV[l])] += 1
        for a in set(c.appearance):
            chems_with_app[a] += 1
    total = sum(joint.values())
    out("stone occurrences (8 per chemistry):", total)
    all_apps = list(itertools.product((-1, 0, 1), repeat=3))
    csv_path = os.path.join(HERE, "output", "02_appearance_reward.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["colour", "size", "roundness", "colour_code", "size_code",
                    "roundness_code", "chemistries_containing_it",
                    "times_reward_-3", "times_reward_-1", "times_reward_+1",
                    "times_reward_+15"])
        for a in all_apps:
            names = [ac.FEATURE_VALUE_NAMES[f][v] for f, v in enumerate(a)]
            w.writerow(names + list(a) + [chems_with_app[a]] + [joint[(a, r)] for r in RV])
    out("per-appearance table written to output/02_appearance_reward.csv (27 rows)")
    occurring = [a for a in all_apps if chems_with_app[a]]
    out("appearances that occur at all: %d of 27" % len(occurring))
    out("appearances that never occur:",
        [ac.appearance_name(a) for a in all_apps if not chems_with_app[a]])
    by_zeros = collections.defaultdict(list)
    for a in occurring:
        by_zeros[sum(1 for v in a if v == 0)].append(chems_with_app[a])
    for z in sorted(by_zeros):
        out("  appearances with %d middle value(s): %d, each in %s chemistries" % (
            z, len(by_zeros[z]), sorted(set(by_zeros[z]))))
    profiles = collections.Counter(
        tuple(joint[(a, r)] for r in RV) for a in occurring)
    out("reward counts (-3, -1, +1, +15) per occurring appearance -> number of "
        "appearances with that profile:", dict(profiles))
    combos = sum(1 for a in all_apps for r in RV if joint[(a, r)])
    out("(appearance, reward) combinations that occur: %d of 108" % combos)

    reward_marginal = [sum(joint[(a, r)] for a in all_apps) for r in RV]
    h_r = ac.entropy_bits(reward_marginal)
    out("reward marginal over stone occurrences (-3, -1, +1, +15):", reward_marginal)
    out("H(reward) = %.6f bits" % h_r)

    def cond_entropy(key_fn):
        groups = collections.defaultdict(lambda: [0, 0, 0, 0])
        for (a, r), cnt in joint.items():
            groups[key_fn(a)][RV.index(r)] += cnt
        h = sum(sum(g) / total * ac.entropy_bits(g) for g in groups.values())
        best = sum(max(g) for g in groups.values())
        return h, best, len(groups)

    h, best, k = cond_entropy(lambda a: a)
    out("H(reward | appearance) = %.6f bits over %d appearances; information gained "
        "%.6f bits" % (h, k, h_r - h))
    out("best 'guess reward from appearance alone' rule: accuracy", frac(best, total))
    out("best constant guess (no appearance): accuracy", frac(max(reward_marginal), total))
    for f, fname in enumerate(ac.FEATURES):
        h, best, k = cond_entropy(lambda a, f=f: a[f])
        out("H(reward | %s) = %.6f bits (%d values); best guess accuracy %s" % (
            fname, h, k, frac(best, total)))
    for f, g in itertools.combinations(range(3), 2):
        h, best, k = cond_entropy(lambda a, f=f, g=g: (a[f], a[g]))
        out("H(reward | %s, %s) = %.6f bits; best guess accuracy %s" % (
            ac.FEATURES[f], ac.FEATURES[g], h, frac(best, total)))
    out("")

    # ---------------------------------------------------------------- item 3
    out("== 3. Potion colour against reward direction ==")
    direction = collections.defaultdict(collections.Counter)
    pair_opposite_bad = 0
    sign_patterns = collections.Counter()
    for c in chems:
        signs = {}
        for p in range(6):
            steps = {c.level[d] - c.level[s] for s, pp, d in c.moves if pp == p}
            label = "raises" if steps == {1} else "lowers" if steps == {-1} else "mixed"
            direction[p][label] += 1
            signs[p] = label
        for a, b in ac.POTION_PAIRS:
            if {signs[a], signs[b]} != {"raises", "lowers"}:
                pair_opposite_bad += 1
        sign_patterns[tuple(signs[a] for a, _ in ac.POTION_PAIRS)] += 1
    for p in range(6):
        d = direction[p]
        out("  %-9s raises reward on all 4 of its moves in %s of chemistries; lowers in "
            "%s; mixed within one chemistry in %d" % (
                ac.POTION_COLOURS[p], frac(d["raises"], n), frac(d["lowers"], n), d["mixed"]))
    out("pairs whose two colours do NOT go in opposite reward directions:", pair_opposite_bad,
        "of", 3 * n)
    out("direction of (red, orange, pink) jointly -> chemistries:",
        {"/".join(k): v for k, v in sorted(sign_patterns.items())})
    out("")

    # ---------------------------------------------------------------- item 4
    out("== 4. Potion colour against the visible feature(s) it changes ==")
    feat_sets = collections.defaultdict(collections.Counter)   # colour -> feature set -> chems
    n_changed = collections.defaultdict(collections.Counter)   # colour -> 1/2/3 -> chems
    by_rotation = collections.defaultdict(collections.Counter)
    not_constant = pair_not_reverse = 0
    delta_values = collections.Counter()
    for c in chems:
        deltas = {}
        for p in range(6):
            ds = {tuple(np.subtract(c.appearance[d], c.appearance[s]).tolist())
                  for s, pp, d in c.moves if pp == p}
            if len(ds) != 1:
                not_constant += 1
            delta = next(iter(ds))
            deltas[p] = delta
            changed = tuple(ac.FEATURES[f] for f in range(3) if delta[f] != 0)
            feat_sets[p][changed] += 1
            n_changed[p][len(changed)] += 1
            by_rotation[c.rotation_idx][len(changed)] += 1
            for v in delta:
                if v:
                    delta_values[abs(v)] += 1
        for a, b in ac.POTION_PAIRS:
            if tuple(-v for v in deltas[a]) != deltas[b]:
                pair_not_reverse += 1
    out("(chemistry, colour) cases where the colour's 4 moves do NOT all make the same "
        "appearance change:", not_constant, "of", 6 * n)
    out("pairs whose two colours do NOT make exactly opposite appearance changes:",
        pair_not_reverse, "of", 3 * n)
    csv_path = os.path.join(HERE, "output", "02_potion_feature_change.csv")
    all_sets = sorted({k for p in range(6) for k in feat_sets[p]}, key=lambda k: (len(k), k))
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["potion_colour"] + ["+".join(k) for k in all_sets])
        for p in range(6):
            w.writerow([ac.POTION_COLOURS[p]] + [feat_sets[p][k] for k in all_sets])
    for p in range(6):
        out("  %-9s changes 1 feature in %s, 2 features in %s, 3 features in %s" % (
            ac.POTION_COLOURS[p], frac(n_changed[p][1], n), frac(n_changed[p][2], n),
            frac(n_changed[p][3], n)))
        out("            which features -> chemistries:",
            {"+".join(k): v for k, v in sorted(feat_sets[p].items(), key=lambda kv: (len(kv[0]), kv[0]))})
    for r in sorted(by_rotation):
        out("  rotation %d: (chemistry, colour) cases by number of features changed: %s" % (
            r, dict(sorted(by_rotation[r].items()))))
    out("size of a single-feature step, counted over changed features (1 = to or from "
        "a middle value, 2 = between the two end values):", dict(sorted(delta_values.items())))
    out("per-colour table written to output/02_potion_feature_change.csv")
    out("")

    # ---------------------------------------------------------------- item 5
    out("== 5. Do the three appearance features tell the 8 stones apart? ==")
    distinct = collections.Counter(len(set(c.appearance)) for c in chems)
    out("distinct appearances per chemistry -> chemistries:", dict(distinct))
    for f, g in itertools.combinations(range(3), 2):
        d2 = collections.Counter(len({(a[f], a[g]) for a in c.appearance}) for c in chems)
        out("  using only %s + %s: distinct values per chemistry -> chemistries: %s" % (
            ac.FEATURES[f], ac.FEATURES[g], dict(sorted(d2.items()))))
    app_sets = collections.Counter(frozenset(c.appearance) for c in chems)
    out("different sets of 8 appearances across chemistries:", len(app_sets),
        "| chemistries per set:", sorted(app_sets.values()))
    out("")

    # ---------------------------------------------------------------- item 7
    out("== 7. Other constants that could mark position ==")
    dist_bad = antipode_bad = 0
    sig_distinct_bad = sig_one_per_pair_bad = raise_count_bad = reverse_bad = 0
    linear_bad = 0
    weights = collections.Counter()
    for c in chems:
        adj = collections.defaultdict(set)
        valid = collections.defaultdict(set)
        move = {}
        for s, p, d in c.moves:
            adj[s].add(d)
            valid[s].add(p)
            move[(s, p)] = d
        # (a) reward level = number of moves away from the -3 stone
        start = c.level.index(0)
        dist = {start: 0}
        frontier = [start]
        while frontier:
            nxt = []
            for u in frontier:
                for v in adj[u]:
                    if v not in dist:
                        dist[v] = dist[u] + 1
                        nxt.append(v)
            frontier = nxt
        if any(dist[i] != c.level[i] for i in range(8)):
            dist_bad += 1
        if dist[c.level.index(3)] != 3:
            antipode_bad += 1
        # (b) which potions work on a stone
        sigs = [frozenset(valid[i]) for i in range(8)]
        if len(set(sigs)) != 8:
            sig_distinct_bad += 1
        for i in range(8):
            if sorted(p // 2 for p in sigs[i]) != [0, 1, 2]:
                sig_one_per_pair_bad += 1
            raising = sum(1 for p in sigs[i] if c.level[move[(i, p)]] > c.level[i])
            if raising != 3 - c.level[i]:
                raise_count_bad += 1
        # (c) the other colour of the pair undoes the move
        for (s, p), d in move.items():
            if move.get((d, p ^ 1)) != s:
                reverse_bad += 1
        # (d) latent reward sum as a linear function of appearance
        a_mat = np.array(c.appearance, dtype=float)
        y = np.array([(-3, -1, 1, 3)[l] for l in c.level], dtype=float)
        w, *_ = np.linalg.lstsq(a_mat, y, rcond=None)
        if not np.allclose(a_mat @ w, y, atol=1e-9):
            linear_bad += 1
        weights[tuple(int(round(v)) for v in w)] += 1
    out("(a) reward level (-3=0, -1=1, +1=2, +15=3) equals the number of moves from the "
        "-3 stone: violations %d of %d chemistries" % (dist_bad, n))
    out("    the +15 stone is 3 moves from the -3 stone (opposite corner): violations %d"
        % antipode_bad)
    out("(b) the set of potion colours that have a valid move from a stone:")
    out("    chemistries where two stones share the same set: %d of %d" % (sig_distinct_bad, n))
    out("    stones whose set is not exactly one colour from each pair: %d of %d" % (
        sig_one_per_pair_bad, 8 * n))
    out("    stones where (number of its valid potions that raise reward) != 3 - reward "
        "level: %d of %d" % (raise_count_bad, 8 * n))
    out("(c) moves NOT undone by the other colour of the same pair: %d of %d" % (
        reverse_bad, 24 * n))
    out("(d) within one chemistry the latent reward sum (-3,-1,+1,+3) is an exact linear "
        "function w . (colour, size, roundness): chemistries where it is not: %d" % linear_bad)
    out("    distinct weight vectors w across chemistries: %d; chemistries per w: %s" % (
        len(weights), sorted(set(weights.values()))))
    zero_w = collections.Counter(sum(1 for v in w if v == 0) for w in weights.elements())
    out("    chemistries by number of features with weight 0 (feature carries no reward "
        "information there):", dict(sorted(zero_w.items())))
    out.close()


if __name__ == "__main__":
    main()
