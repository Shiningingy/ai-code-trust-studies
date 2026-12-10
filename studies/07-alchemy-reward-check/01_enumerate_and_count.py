"""Step 1. How many chemistries are there, and how many are 'complete'?

Counts the components dm_alchemy enumerates (potion maps, stone maps, graphs,
rotations), applies several readings of "complete", removes duplicates under several
notions of "the same chemistry", and lists the counts each reading gives.

Run:  python 01_enumerate_and_count.py [--dm-alchemy-src PATH] [--skip-full]
Output: output/01_counts.txt
"""
import argparse
import collections
import os

import alchemy_common as ac

HERE = os.path.dirname(os.path.abspath(__file__))


def observable_keys(chem):
    """Different notions of 'what one chemistry looks like from outside'."""
    app, lev = chem.appearance, chem.level
    with_reward = frozenset((app[s], lev[s], p, app[d], lev[d]) for s, p, d in chem.moves)
    no_reward = frozenset((app[s], p, app[d]) for s, p, d in chem.moves)
    no_potion = frozenset((app[s], lev[s], app[d], lev[d]) for s, p, d in chem.moves)
    no_appearance = frozenset((s, lev[s], p, d, lev[d]) for s, p, d in chem.moves)
    stones = frozenset(zip(app, lev))
    apps = frozenset(app)
    return {
        "stone tokens + potion colours on every move (what the model sees)": with_reward,
        "appearance + potion colours, reward dropped": no_reward,
        "appearance + reward, potion colours dropped": no_potion,
        "latent position + reward + potion colours, appearance dropped": no_appearance,
        "the set of 8 (appearance, reward) stones only": stones,
        "the set of 8 appearances only": apps,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dm-alchemy-src", default=ac.DEFAULT_SRC)
    parser.add_argument("--skip-full", action="store_true",
                        help="skip the pass over all 167,424 chemistries")
    args = parser.parse_args()
    out = ac.Tee(os.path.join(HERE, "output", "01_counts.txt"))
    ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)

    chems, info = ac.enumerate_complete_chemistries(args.dm_alchemy_src)
    sp = info["sp"]
    n_pm, n_sm, n_g, n_r = (info["potion_maps"], info["stone_maps"],
                            info["graphs"], info["rotations"])

    out("== Components enumerated by dm_alchemy ==")
    out("potion maps (P_permute x P_reflect):", n_pm)
    out("stone maps (S_reflect):", n_sm)
    out("graphs (G):", n_g)
    out("rotations (S_rotate):", n_r)
    total = n_pm * n_sm * n_g * n_r
    out("product = total chemistries:", total, "| equals 167,424:", total == 167424)
    out("")

    out("== Rotation matrices (perceived = inverse(rotation) x aligned) ==")
    for l, rot in enumerate(info["rotation_matrices"]):
        entries_ok = all(int(v) in (-1, 0, 1) for v in rot.reshape(-1))
        out("rotation", l, rot.tolist(), "| entries in {-1,0,1}:", entries_ok)
    out("")

    out("== Graphs by number of constraints, and readings of 'complete' ==")
    rows = info["graph_rows"]
    stats = [ac.graph_stats(g) for g, _, _ in rows]
    by_n = collections.Counter(n for _, _, n in rows)
    out("graphs per number of constraints:", dict(sorted(by_n.items())))
    edge_hist = collections.Counter(s["directed_edges"] for s in stats)
    out("graphs per number of directed moves:", dict(sorted(edge_hist.items())))
    per_graph = n_pm * n_sm * n_r
    readings = [
        ("every vertex has exactly 3 outgoing edges (the later paper's is_graph_complete)",
         lambda s: s["every_vertex_has_3_outgoing"]),
        ("24 directed moves in total", lambda s: s["directed_edges"] == 24),
        ("every vertex has at least 2 outgoing edges", lambda s: s["min_out"] >= 2),
        ("every vertex has at least 1 outgoing edge", lambda s: s["min_out"] >= 1),
        ("at most 1 cube edge missing (>= 22 directed moves)",
         lambda s: s["directed_edges"] >= 22),
    ]
    reading_counts = []
    for name, fn in readings:
        n_graphs = sum(1 for s in stats if fn(s))
        n_chem = n_graphs * per_graph
        reading_counts.append(n_chem)
        out("  reading: %s -> graphs %d, chemistries %d" % (name, n_graphs, n_chem))
    out("index of the complete graph in the sorted graph list:",
        info["complete_graph_indices"])
    out("")

    out("== Complete-graph chemistries: duplicates under each notion of 'the same' ==")
    out("chemistries built (potion map x stone map x rotation on the complete graph):",
        len(chems))
    assert all(len(c.moves) == 24 for c in chems)
    dedup_counts = []
    names = list(observable_keys(chems[0]).keys())
    for name in names:
        distinct = len({observable_keys(c)[name] for c in chems})
        dedup_counts.append(distinct)
        out("  distinct by %s: %d" % (name, distinct))
    out("")

    full_counts = []
    if not args.skip_full:
        out("== All %d chemistries (every graph): distinct observable tables ==" % total)
        potion_maps = ac.all_potion_maps(sp)
        stone_maps = sp.possible_stone_maps()
        rotations = info["rotation_matrices"]
        seen_with_reward = set()
        seen_no_reward = set()
        seen_complete = set()
        moves_hist = collections.Counter()
        built = 0
        for i, pm in enumerate(potion_maps):
            for j, sm in enumerate(stone_maps):
                for k, (g, _, _) in enumerate(rows):
                    for l, rot in enumerate(rotations):
                        c = ac.build_chem(sp, g, pm, sm, rot, built, i, j, l)
                        built += 1
                        keys = observable_keys(c)
                        key = keys[names[0]]
                        seen_with_reward.add(key)
                        seen_no_reward.add(keys[names[1]])
                        moves_hist[len(c.moves)] += 1
                        if len(c.moves) == 24:
                            seen_complete.add(key)
        out("chemistries built:", built)
        out("distinct tables (stone tokens + potion colours):", len(seen_with_reward))
        out("distinct tables with reward dropped:", len(seen_no_reward))
        out("chemistries per number of directed moves:", dict(sorted(moves_hist.items())))
        out("distinct tables among those with 24 moves:", len(seen_complete))
        full_counts = [built, len(seen_with_reward), len(seen_no_reward),
                       len(seen_complete)] + list(moves_hist.values())
        out("")

    out("== Counts under the definitions tried ==")
    all_counts = reading_counts + dedup_counts + full_counts
    out("counts obtained under the definitions tried:", sorted(set(all_counts)))
    out("complete-graph chemistries used in scripts 02 and 03:", len(chems))
    out.close()


if __name__ == "__main__":
    main()
