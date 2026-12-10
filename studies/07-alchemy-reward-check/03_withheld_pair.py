"""Step 3. Reward as a locator in the withheld-potion-pair task (item 6).

Task: all 8 moves of one potion pair are hidden. The 16 remaining moves split the
8 stones into two halves of 4. A query gives a start stone and one withheld potion
that has a valid move from it; the answer is the stone that move reaches.

Queries are enumerated for every complete-graph chemistry x every withheld pair x
every start stone x the withheld potion valid from that stone.

Run:  python 03_withheld_pair.py [--dm-alchemy-src PATH]
Output: output/03_withheld_pair.txt
"""
import argparse
import collections
import itertools
import os
from fractions import Fraction

import alchemy_common as ac

HERE = os.path.dirname(os.path.abspath(__file__))
RV = ac.REWARD_VALUES


def frac(f):
    f = Fraction(f)
    return "%d/%d = %.4f" % (f.numerator, f.denominator, float(f))


def halves(chem, pair):
    """Connected components of the stones under the 16 visible moves."""
    parent = list(range(8))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for s, p, d in chem.moves:
        if p // 2 != pair:
            parent[find(s)] = find(d)
    comp = collections.defaultdict(list)
    for i in range(8):
        comp[find(i)].append(i)
    return list(comp.values()), [find(i) for i in range(8)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dm-alchemy-src", default=ac.DEFAULT_SRC)
    args = parser.parse_args()
    out = ac.Tee(os.path.join(HERE, "output", "03_withheld_pair.txt"))
    ac.header(out, os.path.basename(__file__), args.dm_alchemy_src)
    chems, _ = ac.enumerate_complete_chemistries(args.dm_alchemy_src)
    n = len(chems)
    out("complete-graph chemistries:", n)

    n_cases = n_queries = half_shape_bad = valid_potion_bad = 0
    nbr_same = collections.Counter()
    nbr_other = collections.Counter()
    cand_total = collections.Counter()          # number of reward-adjacent stones
    cand_same = collections.Counter()           # ... of which in the start's own half
    cand_other = collections.Counter()          # ... of which in the other half
    answer_in_cand = 0
    by_level = collections.defaultdict(collections.Counter)  # start level -> n other-half candidates
    acc_any8 = acc_adjacent = acc_adjacent_other = Fraction(0)
    acc_other_half_only = Fraction(0)
    acc_by_level = collections.defaultdict(Fraction)
    n_by_level = collections.Counter()

    # 6e bookkeeping
    sig_rule = collections.Counter()            # other-half stones sharing the start's visible potions
    sig_rule_wrong = 0
    hamming = collections.defaultdict(lambda: [Fraction(0), 0])     # n features changed -> [acc, n]
    euclid = collections.defaultdict(lambda: [Fraction(0), 0])
    matchings = collections.defaultdict(collections.Counter)
    matchings_true_missing = collections.Counter()
    groups_no_reward = collections.defaultdict(list)   # visible signature -> [(chem, pair)]
    groups_with_reward = collections.defaultdict(list)

    for c in chems:
        move = {(s, p): d for s, p, d in c.moves}
        valid = collections.defaultdict(set)
        for s, p, d in c.moves:
            valid[s].add(p)
        for pair in range(3):
            n_cases += 1
            comps, comp_of = halves(c, pair)
            if sorted(len(x) for x in comps) != [4, 4]:
                half_shape_bad += 1
                continue
            visible = [(s, p, d) for s, p, d in c.moves if p // 2 != pair]
            groups_no_reward[frozenset(
                (c.appearance[s], p, c.appearance[d]) for s, p, d in visible)].append((c, pair))
            groups_with_reward[frozenset(
                (c.appearance[s], c.level[s], p, c.appearance[d], c.level[d])
                for s, p, d in visible)].append((c, pair))

            # ---- whole-matching checks (one per chemistry x withheld pair)
            h0, h1 = comps
            true_match = {}
            for s in h0:
                p = next(q for q in ac.POTION_PAIRS[pair] if (s, q) in move)
                true_match[s] = move[(s, p)]
            n_struct = n_disp = n_step = n_step_same_dir = 0
            truth = tuple(true_match[s] for s in h0)
            for perm in itertools.permutations(h1):
                phi = dict(zip(h0, perm))
                struct = all(
                    (phi[s], p) in move and move[(phi[s], p)] == phi[d]
                    for s, p, d in visible if s in phi)
                disp = len({tuple(b - a for a, b in zip(c.appearance[s], c.appearance[phi[s]]))
                            for s in h0}) == 1
                steps = [c.level[phi[s]] - c.level[s] for s in h0]
                step = all(abs(x) == 1 for x in steps)
                same_dir = step and len(set(steps)) == 1
                n_struct += struct
                n_disp += disp
                n_step += step
                n_step_same_dir += same_dir
                if perm == truth:
                    for flag, name in ((struct, "potion-consistent"),
                                       (disp, "same appearance change for all 4"),
                                       (step, "every pair one reward step apart"),
                                       (same_dir, "one step, same direction for all 4")):
                        if not flag:
                            matchings_true_missing[name] += 1
            matchings["potion-consistent"][n_struct] += 1
            matchings["same appearance change for all 4"][n_disp] += 1
            matchings["every pair one reward step apart"][n_step] += 1
            matchings["one step, same direction for all 4"][n_step_same_dir] += 1

            # ---- per-query checks
            for s in range(8):
                potions = [q for q in ac.POTION_PAIRS[pair] if (s, q) in move]
                if len(potions) != 1:
                    valid_potion_bad += 1
                    continue
                n_queries += 1
                answer = move[(s, potions[0])]
                other = [u for u in range(8) if comp_of[u] != comp_of[s]]
                assert answer in other

                # 6a
                nbrs = [move[(s, p)] for p in valid[s]]
                nbr_same[sum(1 for u in nbrs if comp_of[u] == comp_of[s])] += 1
                nbr_other[sum(1 for u in nbrs if comp_of[u] != comp_of[s])] += 1

                # 6b
                cand = [u for u in range(8) if abs(c.level[u] - c.level[s]) == 1]
                c_other = [u for u in cand if u in other]
                cand_total[len(cand)] += 1
                cand_same[len(cand) - len(c_other)] += 1
                cand_other[len(c_other)] += 1
                answer_in_cand += answer in cand

                # 6c
                lvl = c.level[s]
                by_level[lvl][len(c_other)] += 1
                n_by_level[lvl] += 1

                # 6d
                acc_any8 += Fraction(1, 8)
                acc_other_half_only += Fraction(1, 4)
                acc_adjacent += Fraction(int(answer in cand), len(cand))
                a3 = Fraction(int(answer in c_other), len(c_other))
                acc_adjacent_other += a3
                acc_by_level[lvl] += a3

                # 6e: stones in the other half on which the same visible potions work
                vis_sig = frozenset(p for p in valid[s] if p // 2 != pair)
                same_sig = [u for u in other
                            if frozenset(p for p in valid[u] if p // 2 != pair) == vis_sig]
                sig_rule[len(same_sig)] += 1
                if same_sig != [answer]:
                    sig_rule_wrong += 1

                # 6e: appearance-only shortcuts, split by how many features the hidden move changes
                changed = sum(1 for a, b in zip(c.appearance[s], c.appearance[answer]) if a != b)
                ham = {u: sum(1 for a, b in zip(c.appearance[s], c.appearance[u]) if a != b)
                       for u in other}
                best = [u for u in other if ham[u] == min(ham.values())]
                hamming[changed][0] += Fraction(int(answer in best), len(best))
                hamming[changed][1] += 1
                euc = {u: sum((a - b) ** 2 for a, b in zip(c.appearance[s], c.appearance[u]))
                       for u in other}
                best = [u for u in other if euc[u] == min(euc.values())]
                euclid[changed][0] += Fraction(int(answer in best), len(best))
                euclid[changed][1] += 1

    out("(chemistry, withheld pair) cases:", n_cases)
    out("cases where the 16 visible moves do NOT split the stones into two halves of 4:",
        half_shape_bad)
    out("stones with other than exactly one valid withheld potion:", valid_potion_bad)
    out("queries (chemistry x withheld pair x start stone):", n_queries)
    out("")

    out("== 6a. The start stone's three cube neighbours ==")
    out("neighbours in the start stone's own half -> queries:", dict(nbr_same))
    out("neighbours in the other half -> queries:", dict(nbr_other))
    out("")

    out("== 6b. Reward-adjacent candidates (stones one reward step from the start) ==")
    mean = lambda cnt: Fraction(sum(k * v for k, v in cnt.items()), sum(cnt.values()))
    out("number of candidates among the 8 stones -> queries:", dict(sorted(cand_total.items())))
    out("  mean:", frac(mean(cand_total)))
    out("candidates in the wrong (start's own) half -> queries:", dict(sorted(cand_same.items())))
    out("  mean:", frac(mean(cand_same)))
    out("candidates in the other half -> queries:", dict(sorted(cand_other.items())))
    out("  mean:", frac(mean(cand_other)))
    out("true answer is among the candidates:", frac(Fraction(answer_in_cand, n_queries)),
        "(%d of %d)" % (answer_in_cand, n_queries))
    out("")

    out("== 6c. Correct half known: does reward alone single out the answer? ==")
    unique = sum(cnt[1] for cnt in by_level.values())
    out("exactly one stone in the other half is one reward step from the start:",
        frac(Fraction(unique, n_queries)), "(%d of %d)" % (unique, n_queries))
    for lvl in range(4):
        cnt = by_level[lvl]
        out("  start reward %+3d: queries %d; other-half candidates -> queries %s; "
            "singled out in %s" % (RV[lvl], n_by_level[lvl], dict(sorted(cnt.items())),
                                   frac(Fraction(cnt[1], n_by_level[lvl]))))
    out("")

    out("== 6d. Accuracy of simple strategies (uniform choice among candidates) ==")
    out("(i)   any of the 8 stones:", frac(acc_any8 / n_queries))
    out("(ii)  any reward-adjacent stone anywhere in the cube:", frac(acc_adjacent / n_queries))
    out("(iii) any reward-adjacent stone in the other half:", frac(acc_adjacent_other / n_queries))
    for lvl in range(4):
        out("        start reward %+3d: %s" % (RV[lvl], frac(acc_by_level[lvl] / n_by_level[lvl])))
    out("for scale: any of the 4 stones in the other half, reward ignored:",
        frac(acc_other_half_only / n_queries))
    out("")

    out("== 6e. With all reward information removed ==")
    out("-- Rule A: the answer is the stone in the other half on which the same two "
        "visible potion colours have valid moves as on the start stone --")
    out("other-half stones matching the start's visible-potion set -> queries:", dict(sig_rule))
    out("queries where that stone is not unique or not the answer:", sig_rule_wrong,
        "of", n_queries)
    out("-- Whole matchings between the two halves (24 possible per case) that satisfy "
        "a constraint -> number of (chemistry, pair) cases --")
    for name in ("potion-consistent", "same appearance change for all 4",
                 "every pair one reward step apart", "one step, same direction for all 4"):
        out("  %-36s matchings allowed -> cases: %s; cases where the true matching fails "
            "it: %d" % (name, dict(sorted(matchings[name].items())), matchings_true_missing[name]))
    out("  (potion-consistent = each visible potion that moves stone x to y also moves "
        "x's partner to y's partner)")
    out("-- Appearance-only shortcuts on a single query, by how many features the hidden "
        "move changes --")
    for label, table in (("fewest features differing from the start", hamming),
                         ("smallest squared distance on the -1/0/+1 feature codes", euclid)):
        tot_acc = sum(v[0] for v in table.values())
        tot_n = sum(v[1] for v in table.values())
        out("  %s: accuracy %s" % (label, frac(tot_acc / tot_n)))
        for k in sorted(table):
            out("      hidden move changes %d feature(s): %s over %d queries" % (
                k, frac(table[k][0] / table[k][1]), table[k][1]))

    def group_report(groups, label):
        out("-- Chemistries that look identical through %s --" % label)
        sizes = collections.Counter(len(v) for v in groups.values())
        out("  distinct visible pictures: %d; (chemistry, pair) cases per picture -> "
            "pictures: %s" % (len(groups), dict(sorted(sizes.items()))))
        q_total = q_app_amb = q_rew_amb = 0
        rew_options = collections.Counter()
        layouts = collections.Counter()
        dir_amb = 0
        example = None
        for members in groups.values():
            answers_app = collections.defaultdict(set)
            answers_rew = collections.defaultdict(set)
            holders = collections.defaultdict(list)
            layout = set()
            for c, pair in members:
                move = {(s, p): d for s, p, d in c.moves}
                layout.add(frozenset(zip(c.appearance, c.level)))
                for s in range(8):
                    for q in ac.POTION_PAIRS[pair]:
                        if (s, q) in move:
                            key = (c.appearance[s], q)
                            d = move[(s, q)]
                            answers_app[key].add(c.appearance[d])
                            answers_rew[key].add(RV[c.level[d]])
                            holders[key].append((c.cid, RV[c.level[d]]))
            layouts[len(layout)] += 1
            # a start stone for which both withheld colours are valid somewhere in the group
            starts = collections.Counter(k[0] for k in answers_app)
            if any(v > 1 for v in starts.values()):
                dir_amb += 1
            for key in answers_app:
                q_total += 1
                q_app_amb += len(answers_app[key]) > 1
                q_rew_amb += len(answers_rew[key]) > 1
                rew_options[len(answers_rew[key])] += 1
                if example is None and len(answers_rew[key]) > 1:
                    seen = {}
                    for cid, r in holders[key]:
                        seen.setdefault(r, cid)
                    example = (key, seen)
        out("  distinct (start appearance, withheld colour) queries across pictures:", q_total)
        out("  queries whose answer APPEARANCE differs between look-alike chemistries:", q_app_amb)
        out("  queries whose answer REWARD differs between look-alike chemistries:", q_rew_amb)
        out("  number of different answer rewards per query -> queries:",
            dict(sorted(rew_options.items())))
        out("  different reward layouts per picture -> pictures:", dict(sorted(layouts.items())))
        out("  pictures in which the same start stone takes one withheld colour in some "
            "look-alikes and the other colour in others: %d of %d" % (dir_amb, len(groups)))
        if example:
            key, seen = example
            out("  example: start %s + %s -> answer reward by chemistry id: %s" % (
                ac.appearance_name(key[0]), ac.POTION_COLOURS[key[1]],
                {"%+d" % r: cid for r, cid in sorted(seen.items())}))

    group_report(groups_no_reward,
                 "appearances + the 16 visible moves, no reward anywhere")
    group_report(groups_with_reward,
                 "appearances + rewards + the 16 visible moves (the task as posed)")
    out.close()


if __name__ == "__main__":
    main()
