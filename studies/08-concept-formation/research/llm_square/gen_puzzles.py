"""Generate square puzzles for LLM solver agents and check every answer by brute force.

World: 8 stones on cube corners (3-bit coords, distinct); 6 potions, each sets one axis
bit to 0 or 1. Square: A+p1->B, B+p2->C, A+p2->D (all moves, p1/p2 on different axes);
query D+p1 -> ? ; answer C.

Conditions:
  min      three premises, canonical order
  shuf     three premises, random order
  k4       premises + 4 other true facts (mix of stays and moves), random order
  k10      premises + 10 other true facts, random order
  derive   B+p2->C replaced by C+q2->B (q2 = opposite of p2) plus a demo pair
           E+p2->F, F+q2->E; solvers are told each potion has an opposite that undoes it.

Uniqueness check: enumerate every world consistent with the shown facts under the
rules (injective stone->corner map, injective potion->(axis,value) map) and collect
the possible results of the query. Answer is "determined" iff exactly one stone.

Usage: python gen_puzzles.py  -> writes puzzles.json, solver_sets/*.txt, answers.json
"""
import itertools
import json
import os
import random

OUT = os.path.dirname(os.path.abspath(__file__))
LETTERS = "BCDFGHJKLMNPQRSTVWXZ"
CONDS = ["min", "shuf", "k4", "k10", "derive"]


def apply(coord, potion):
    axis, val = potion
    c = list(coord)
    c[axis] = val
    return tuple(c)


def make_world(rng):
    corners = list(itertools.product([0, 1], repeat=3))
    rng.shuffle(corners)
    names = set()
    while len(names) < 8:
        names.add(rng.choice(LETTERS) + rng.choice(LETTERS))
    stones = dict(zip(sorted(names, key=lambda _: rng.random()), corners))
    nums = rng.sample(range(1, 10), 6)
    slots = [(a, v) for a in range(3) for v in (0, 1)]
    rng.shuffle(slots)
    potions = {f"p{n}": s for n, s in zip(nums, slots)}
    return stones, potions


def name_of(stones, coord):
    return next(k for k, v in stones.items() if v == coord)


def all_facts(stones, potions):
    out = []
    for s, c in stones.items():
        for p, pv in potions.items():
            out.append((s, p, name_of(stones, apply(c, pv))))
    return out


def possible_answers(facts, query_stone, query_potion):
    """Brute force over all worlds consistent with facts (rules known)."""
    snames = sorted({f[0] for f in facts} | {f[2] for f in facts} | {query_stone})
    pnames = sorted({f[1] for f in facts} | {query_potion})
    slots = [(a, v) for a in range(3) for v in (0, 1)]
    corners = list(itertools.product([0, 1], repeat=3))
    answers = set()
    # symmetry: fix first potion to (axis 0, value 1) — cube symmetries act transitively on potions
    for prest in itertools.permutations([s for s in slots if s != (0, 1)], len(pnames) - 1):
        pmap = {pnames[0]: (0, 1)}
        pmap.update(zip(pnames[1:], prest))
        # backtrack stones
        smap = {}

        def ok_partial():
            for s, p, t in facts:
                if s in smap and t in smap and apply(smap[s], pmap[p]) != smap[t]:
                    return False
            return True

        def bt(i):
            if i == len(snames):
                res = apply(smap[query_stone], pmap[query_potion])
                hit = [k for k, v in smap.items() if v == res]
                answers.add(hit[0] if hit else "<unnamed corner>")
                return
            used = set(smap.values())
            for c in corners:
                if c in used:
                    continue
                smap[snames[i]] = c
                if ok_partial():
                    bt(i + 1)
                del smap[snames[i]]

        bt(0)
    return answers


def fmt(f):
    return f"{f[0]} + {f[1]} -> {f[2]}"


def make_puzzle(rng, cond):
    while True:
        stones, potions = make_world(rng)
        inv = {v: k for k, v in potions.items()}
        A = rng.choice(list(stones))
        ca = stones[A]
        ax1, ax2 = rng.sample(range(3), 2)
        p1 = inv[(ax1, 1 - ca[ax1])]
        p2 = inv[(ax2, 1 - ca[ax2])]
        B = name_of(stones, apply(ca, potions[p1]))
        C = name_of(stones, apply(stones[B], potions[p2]))
        D = name_of(stones, apply(ca, potions[p2]))
        prem = [(A, p1, B), (B, p2, C), (A, p2, D)]
        extra_note = ""
        if cond == "min":
            facts = prem
        elif cond == "shuf":
            facts = prem[:]
            while facts == prem:
                rng.shuffle(facts)
        elif cond in ("k4", "k10"):
            k = 4 if cond == "k4" else 10
            pool = [f for f in all_facts(stones, potions)
                    if f not in prem and f != (D, p1, C)]
            stays = [f for f in pool if f[0] == f[2]]
            moves = [f for f in pool if f[0] != f[2]]
            n_st = k // 2 if cond == "k4" else 4
            extra = rng.sample(stays, n_st) + rng.sample(moves, k - n_st)
            facts = prem + extra
            rng.shuffle(facts)
        else:  # derive
            q2 = inv[(ax2, ca[ax2])]
            others = [s for s in stones if s not in (A, B, C, D) and stones[s][ax2] == ca[ax2]]
            E = rng.choice(others)
            F = name_of(stones, apply(stones[E], potions[p2]))
            facts = [(A, p1, B), (C, q2, B), (A, p2, D), (E, p2, F), (F, q2, E)]
            rng.shuffle(facts)
            extra_note = "Each potion has an opposite potion that undoes its move."
        ans = possible_answers(facts, D, p1)
        if ans == {C}:
            break
    return {
        "cond": cond, "facts": [fmt(f) for f in facts], "query": f"{D} + {p1} -> ?",
        "answer": C, "D": D, "A": A, "B": B, "p1": p1, "p2": p2, "note": extra_note,
        "premises": [fmt(f) for f in prem],
        "true_coords": {k: "".join(map(str, v)) for k, v in stones.items()},
        "true_potions": {k: f"axis{v[0]}={v[1]}" for k, v in potions.items()},
    }


def main():
    rng = random.Random(20261231)
    n_solvers = 8
    allp = []
    os.makedirs(os.path.join(OUT, "solver_sets"), exist_ok=True)
    for s in range(n_solvers):
        group = "known" if s % 2 == 0 else "unknown"
        plist = []
        for cond in CONDS:
            for _ in range(2):
                plist.append(make_puzzle(rng, cond))
        rng.shuffle(plist)
        lines = []
        for i, p in enumerate(plist, 1):
            p["solver"] = f"S{s+1}"
            p["group"] = group
            p["pid"] = f"P{i:02d}"
            allp.append(p)
            lines.append(f"{p['pid']}")
            if p["note"]:
                lines.append(f"  (Note: {p['note']})")
            for f in p["facts"]:
                lines.append(f"  {f}")
            lines.append(f"  Question: {p['query']}")
            lines.append("")
        with open(os.path.join(OUT, "solver_sets", f"S{s+1}_{group}.txt"), "w") as fh:
            fh.write("\n".join(lines))
    with open(os.path.join(OUT, "puzzles.json"), "w") as fh:
        json.dump(allp, fh, indent=1)
    with open(os.path.join(OUT, "answers.json"), "w") as fh:
        json.dump({f"{p['solver']}.{p['pid']}": {"cond": p["cond"], "answer": p["answer"],
                                                 "D": p["D"]} for p in allp}, fh, indent=1)
    print("puzzles:", len(allp))


if __name__ == "__main__":
    main()
