"""Shared helpers: load the pure-Python chemistry modules of dm_alchemy by path
and turn each chemistry into a plain record (stones, appearances, rewards, moves).

Nothing here is specific to one check. The three numbered scripts import it.

dm_alchemy is NOT installed as a package. `dm_alchemy/__init__.py` imports the
Docker / gRPC environment loader, which is not needed for chemistries, so two
empty stand-in packages are registered and only
`dm_alchemy/types/{helpers,stones_and_potions,graphs}.py` are executed, unmodified.
"""
import collections
import itertools
import math
import os
import sys
import types

import numpy as np

# A checkout of dm_alchemy next to these scripts; override with --dm-alchemy-src PATH.
DEFAULT_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dm_alchemy_src")

# Perceived-potion index -> colour name. Index = pair * 2 + (0 for dir -1, 1 for
# dir +1). Names from dm_alchemy/types/unity_python_conversion.py
# (POTION_COLOUR_AT_PERCEIVED_POTION); "turquoise" is "CYAN" in the later paper's code.
POTION_COLOURS = ("red", "green", "orange", "yellow", "pink", "turquoise")
POTION_PAIRS = ((0, 1), (2, 3), (4, 5))
PAIR_NAMES = ("red/green", "orange/yellow", "pink/turquoise")

# Reward level 0..3 -> value shown. dm_alchemy stores the latent sum (-3,-1,1,3) and
# the environment pays 15 for the top stone (RewardWeights bonus 12). The later
# paper's text says +15; its released JSON writes the top stone as 3.
REWARD_VALUES = (-3, -1, 1, 15)

FEATURES = ("colour", "size", "roundness")
FEATURE_VALUE_NAMES = (
    {-1: "blue", 0: "purple", 1: "red"},
    {-1: "small", 0: "medium", 1: "large"},
    {-1: "pointy", 0: "medium_round", 1: "round"},
)

Chem = collections.namedtuple(
    "Chem",
    "cid potion_map_idx stone_map_idx rotation_idx "
    "latent appearance level moves potion_map stone_map rotation")
# latent[i]      latent coords of stone i (tuple of 3 in {-1,+1})
# appearance[i]  perceived coords of stone i (colour, size, roundness), each in {-1,0,+1}
# level[i]       reward level 0..3 of stone i (index into REWARD_VALUES)
# moves          list of (src stone, potion colour index, dst stone); 24 in a complete graph


def load_dm_alchemy(src_root):
    """Imports dm_alchemy.types.stones_and_potions and .graphs from a source checkout."""
    pkg_dir = os.path.join(src_root, "dm_alchemy")
    if not os.path.isdir(os.path.join(pkg_dir, "types")):
        raise SystemExit("dm_alchemy source not found under " + src_root)
    sys.dont_write_bytecode = True  # leave the checkout untouched (no __pycache__)
    for name, path in (("dm_alchemy", pkg_dir),
                       ("dm_alchemy.types", os.path.join(pkg_dir, "types"))):
        mod = types.ModuleType(name)
        mod.__path__ = [path]
        sys.modules[name] = mod
    from dm_alchemy.types import graphs, stones_and_potions  # noqa: E402
    return stones_and_potions, graphs


def all_potion_maps(sp):
    """All 48 potion maps: 6 axis permutations x 8 direction assignments.

    Same order as the later paper's code (itertools.permutations, then
    itertools.product([-1, 1], repeat=3)), so that indices line up with theirs.
    """
    maps = []
    for dim_map in itertools.permutations(range(3)):
        for dir_map in itertools.product([-1, 1], repeat=3):
            maps.append(sp.PotionMap(list(dim_map), list(dir_map)))
    assert len(maps) == sp.PotionMap.num_types
    return maps


def all_graphs_sorted(graphs_mod):
    """All graphs of dm_alchemy's prior, sorted the way the later paper's code sorts them.

    Returns a list of (graph, constraint, number_of_constraints).
    """
    constraints = graphs_mod.possible_constraints()
    distr = list(graphs_mod.graph_distr(constraints).items())
    cons = [graphs_mod.constraint_from_graph(g) for g, _ in distr]
    ncons = graphs_mod.get_num_constraints(cons)
    rows = sorted(zip(distr, ncons, cons), key=lambda x: (x[2], str(x[1])))
    return [(g, c, n) for (g, _), n, c in rows]


def graph_stats(graph):
    """Out-degree facts used to decide whether a graph is 'complete'."""
    nodes = graph.node_list.nodes
    edges = graph.edge_list.edges
    out = [len(edges.get(n, {})) for n in nodes]
    return {
        "nodes": len(nodes),
        "directed_edges": sum(out),
        "min_out": min(out),
        "max_out": max(out),
        "every_vertex_has_3_outgoing": len(nodes) == 8 and all(d == 3 for d in out),
    }


def build_chem(sp, graph, potion_map, stone_map, rotation, cid, pm_idx, sm_idx, rot_idx):
    """Turns one (potion map, stone map, graph, rotation) into a plain record.

    Uses dm_alchemy's own conversions: latent stone -> aligned stone
    (StoneMap.apply_inverse) -> perceived stone (unalign with the rotation), and
    latent potion -> perceived potion (PotionMap.apply_inverse).
    """
    reward_weights = sp.RewardWeights(coefficients=[1, 1, 1], offset=0, bonus=12)
    nodes = graph.node_list.nodes
    pos = {n: i for i, n in enumerate(nodes)}
    latent, appearance, level = [], [], []
    for n in nodes:
        lat = sp.LatentStone(np.array(n.coords))
        aligned = stone_map.apply_inverse(lat)
        perceived = sp.unalign(aligned, rotation)
        value = int(reward_weights(n.coords))
        assert value in REWARD_VALUES
        assert sp.poss_reward_to_index(int(perceived.reward)) == REWARD_VALUES.index(value)
        latent.append(tuple(int(c) for c in n.coords))
        appearance.append(tuple(int(c) for c in perceived.perceived_coords))
        level.append(REWARD_VALUES.index(value))
    moves = []
    for n, targets in graph.edge_list.edges.items():
        for m, (_, potion) in targets.items():
            perceived_potion = potion_map.apply_inverse(potion.latent_potion())
            moves.append((pos[n], int(perceived_potion.index()), pos[m]))
    return Chem(cid, pm_idx, sm_idx, rot_idx, tuple(latent), tuple(appearance),
                tuple(level), tuple(sorted(moves)), potion_map, stone_map, rotation)


def enumerate_complete_chemistries(src_root=DEFAULT_SRC):
    """Every (potion map, stone map, rotation) on the one graph with no missing edge.

    `cid` is the position the chemistry has in the full 48 x 8 x 109 x 4 enumeration
    (potion map, stone map, graph, rotation; rotation fastest), which is the episode
    id used in the later paper's released data.
    Returns (list of Chem, info dict).
    """
    sp, graphs_mod = load_dm_alchemy(src_root)
    potion_maps = all_potion_maps(sp)
    stone_maps = sp.possible_stone_maps()
    rotations = sp.possible_rotations()
    graph_rows = all_graphs_sorted(graphs_mod)
    complete_idx = [k for k, (g, _, _) in enumerate(graph_rows)
                    if graph_stats(g)["every_vertex_has_3_outgoing"]]
    chems = []
    n_g, n_r, n_s = len(graph_rows), len(rotations), len(stone_maps)
    for i, pm in enumerate(potion_maps):
        for j, sm in enumerate(stone_maps):
            for k in complete_idx:
                for l, rot in enumerate(rotations):
                    cid = ((i * n_s + j) * n_g + k) * n_r + l
                    chems.append(build_chem(sp, graph_rows[k][0], pm, sm, rot, cid, i, j, l))
    info = {
        "potion_maps": len(potion_maps),
        "stone_maps": n_s,
        "graphs": n_g,
        "rotations": n_r,
        "complete_graph_indices": complete_idx,
        "graph_rows": graph_rows,
        "rotation_matrices": rotations,
        "sp": sp,
        "graphs_mod": graphs_mod,
    }
    return chems, info


def entropy_bits(counts):
    total = sum(counts)
    return -sum(c / total * math.log2(c / total) for c in counts if c)


def appearance_name(app):
    return "/".join(FEATURE_VALUE_NAMES[f][v] for f, v in enumerate(app))


class Tee:
    """Prints to the console and to an output file at once."""

    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._fh = open(path, "w", encoding="utf-8", newline="\n")

    def __call__(self, *args):
        line = " ".join(str(a) for a in args)
        print(line)
        self._fh.write(line + "\n")

    def close(self):
        self._fh.close()


def header(out, script_name, src_root):
    import platform
    import subprocess
    out("script:", script_name)
    out("python:", platform.python_version(), "| numpy:", np.__version__)
    try:
        import scipy
        out("scipy:", scipy.__version__)
    except ImportError:
        pass
    try:
        commit = subprocess.run(["git", "-C", src_root, "rev-parse", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", src_root, "status", "--porcelain"],
                               capture_output=True, text=True, check=True).stdout.strip()
        out("dm_alchemy commit:", commit, "| working tree:",
            "clean (no patches)" if not dirty else "MODIFIED: " + dirty)
    except Exception as e:  # git missing or not a checkout
        out("dm_alchemy commit: unknown (" + str(e) + ")")
    out("")
