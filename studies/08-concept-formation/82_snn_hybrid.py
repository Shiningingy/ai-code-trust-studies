"""Spiking exploration S2: the script learner as the reasoning core on top of a spiking memory (his idea, log entry 47:
"this script-based experiment can also serve as the reasoning core to the Spike NN").

Memory: the spiking tag of 81_snn_conj.py (conjunction layer -> answer layer, one-shot local potentiation per episode,
same constants; env T_G=30, TAU_PRE=10, ETA_F=0.8 are the settings that worked there). After an entry's facts are
written, all 48 (stone, potion) pairs are asked; the recalled outcome is read from the answer layer with the fixed
token codes (a clean-up read-out: the token whose code is most active), or "nothing" if the layer stays below
MIN_SPIKES. The recalled facts then go to the script learner's rules (default: output/taggate_expand_nostop/s0).
Compared on the test sets: rules on the true facts vs rules on the recalled facts (accuracy on determined questions,
wrong answers, unknowns), plus the memory itself (shown facts recalled right / wrong / missed; false recalls of
pairs never shown).
Usage: python 82_snn_hybrid.py [per-level entries] [rules run] [seed]; writes output/snn_hybrid/result_s<seed>.json.
"""
import collections
import importlib.util
import json
import os
import sys
import time

import numpy as np
import torch

import taggate as TG

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("T_G", "30")
os.environ.setdefault("TAU_PRE", "10")
os.environ.setdefault("ETA_F", "0.8")
sys_argv = list(sys.argv)
sys.argv = [sys.argv[0], "fresh"]
_spec = importlib.util.spec_from_file_location("s81", os.path.join(HERE, "81_snn_conj.py"))
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
_spec2 = importlib.util.spec_from_file_location("a76", os.path.join(HERE, "76_process_audit.py"))
A = importlib.util.module_from_spec(_spec2)
sys.argv = [sys.argv[0]]
_spec2.loader.exec_module(A)
sys.argv = sys_argv
PER = int(sys.argv[1]) if len(sys.argv) > 1 else 64
RULES_RUN = sys.argv[2] if len(sys.argv) > 2 else "taggate_expand_nostop/s0"
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 0
MIN_SPIKES = 3
DEV, B = S.DEV, S.B


def recall_batch(batch, w_ic, code):
    """batch: list of (entry, stone tokens, potion tokens). Returns per entry a dict (s, p) -> (recalled stone or None)."""
    plans = []
    for e, st, pt in batch:
        steps, reads = [], []
        for s, p, o in e["input"]["facts"]:
            steps += [((int(st[s]), int(pt[p])), None)] * S.T_A + [((), int(st[o]))] * S.T_B + [((), None)] * S.T_G
        for s in range(8):
            for p in range(6):
                reads.append(((s, p), len(steps), len(steps) + S.T_A + S.T_R))
                steps += [((int(st[s]), int(pt[p])), None)] * S.T_A + [((), None)] * (S.T_R + S.T_G)
        plans.append((steps, reads))
    T = max(len(x) for x, _ in plans)
    n_in = w_ic.shape[0]
    rate = torch.zeros(T, len(batch), n_in, device=DEV)
    ydrive = torch.zeros(T, len(batch), S.N_R, device=DEV)
    for b, (steps, _r) in enumerate(plans):
        for t, (toks, y) in enumerate(steps):
            if toks:
                s, p = toks
                rate[t, b, s * S.G_IN:(s + 1) * S.G_IN] = S.R_IN / 1000
                rate[t, b, (S.N_ST + p) * S.G_IN:(S.N_ST + p + 1) * S.G_IN] = S.R_IN / 1000
            if y is not None:
                ydrive[t, b] = code[y] * S.W_YR
    nb = len(batch)
    vc = torch.zeros(nb, S.N_C, device=DEV)
    rc = torch.zeros_like(vc)
    xc = torch.zeros_like(vc)
    vr = torch.zeros(nb, S.N_R, device=DEV)
    F = torch.zeros(nb, S.N_C, S.N_R, device=DEV)
    rcount = torch.zeros(T, nb, S.N_R, device=DEV)
    dm, dpre = np.exp(-1 / S.TAU_M), np.exp(-1 / S.TAU_PRE)
    for t in range(T):
        inp = (torch.rand(nb, n_in, device=DEV) < rate[t]).float()
        vc = vc * dm + inp @ w_ic
        vc = torch.where(rc > 0, torch.zeros_like(vc), vc)
        sc = (vc >= S.V_TH).float()
        vc = torch.where(sc > 0, torch.zeros_like(vc), vc)
        rc = torch.clamp(rc - 1, min=0) + sc * S.T_REF
        vr = vr * dm + ydrive[t] + torch.bmm(sc[:, None, :], F)[:, 0]
        sr = (vr >= S.V_TH).float()
        vr = torch.where(sr > 0, torch.zeros_like(vr), vr)
        F += S.ETA_F * xc[:, :, None] * sr[:, None, :]
        F.clamp_(max=S.F_MAX)
        xc = xc * dpre + sc
        rcount[t] = sr
    out = []
    for b, (steps, reads) in enumerate(plans):
        e, st, _ = batch[b]
        inv = {int(tok): i for i, tok in enumerate(st)}
        got = {}
        for key, t0, t1 in reads:
            c = rcount[t0:t1, b].sum(0)
            if float(c.sum()) < MIN_SPIKES:
                got[key] = None
            else:
                got[key] = inv.get(int((code @ c).argmax()), -1)
        out.append(got)
    return out


def main():
    torch.manual_seed(SEED)
    g = torch.Generator().manual_seed(SEED)
    w_ic, code, _w = S.build(g)
    rules = A.parse_rules(os.path.join(HERE, "output", RULES_RUN, "rules.txt"))
    raw = [json.loads(x) for x in open("E:/alchemy-s08/curriculum/test.jsonl", encoding="utf-8")]
    rng = np.random.default_rng(SEED + 17)
    per = collections.defaultdict(list)
    for d in raw:
        if len(per[d["level"]]) < PER:
            per[d["level"]].append(d)
    tot = collections.defaultdict(collections.Counter)
    mem = collections.Counter()
    t0 = time.time()
    with torch.no_grad():
        for lv in range(1, 11):
            ents = per[lv]
            for i in range(0, len(ents), B):
                chunk = ents[i:i + B]
                batch = [(d, rng.choice(S.N_ST, 8, replace=False), rng.choice(S.N_PT, 6, replace=False)) for d in chunk]
                recalls = recall_batch(batch, w_ic, code)
                for (d, _st, _pt), got in zip(batch, recalls):
                    shown = {(s, p): o for s, p, o in d["input"]["facts"]}
                    for key, o in got.items():
                        if key in shown:
                            mem["shown_right" if o == shown[key] else ("shown_missed" if o is None else
                                                                        "shown_wrong")] += 1
                        else:
                            mem["unshown_silent" if o is None else "unshown_false"] += 1
                    rec_facts = [(s, p, o) for (s, p), o in got.items() if o is not None and o >= 0]
                    true_facts = [tuple(f) for f in d["input"]["facts"]]
                    for name, facts in (("true", true_facts), ("spiking", rec_facts)):
                        known, _c = TG.closure(facts, rules)
                        for (s, p), a in zip(d["input"]["questions"], d["meta"]["answers"]):
                            ans = known[(s, p)][0] if (s, p) in known else None
                            c = tot[(lv, name)]
                            if a["kind"] == "unknown":
                                c["unk_n"] += 1
                                c["unk_ok"] += ans is None
                            else:
                                c["det_n"] += 1
                                c["det_ok"] += ans == a["truth"]
                                c["det_wrong"] += ans is not None and ans != a["truth"]
            print("L%d done (%.0f s)" % (lv, time.time() - t0), flush=True)
    os.makedirs(os.path.join(HERE, "output", "snn_hybrid"), exist_ok=True)
    rows = []
    for lv in range(1, 11):
        r = {}
        for name in ("true", "spiking"):
            c = tot[(lv, name)]
            r[name] = dict(det=round(c["det_ok"] / max(1, c["det_n"]), 3), wrong=c["det_wrong"],
                           unk=round(c["unk_ok"] / c["unk_n"], 3) if c["unk_n"] else None, n=c["det_n"])
        rows.append((lv, r))
        print("L%-2d rules on true facts: det %.3f wrong %d | on spiking recall: det %.3f wrong %d%s" % (
            lv, r["true"]["det"], r["true"]["wrong"], r["spiking"]["det"], r["spiking"]["wrong"],
            "" if r["true"]["unk"] is None else " | unknown kept: true %.2f spiking %.2f" % (
                r["true"]["unk"], r["spiking"]["unk"])))
    n_sh = mem["shown_right"] + mem["shown_wrong"] + mem["shown_missed"]
    n_un = mem["unshown_silent"] + mem["unshown_false"]
    print("memory: shown facts recalled right %.3f, wrong %.3f, missed %.3f; unshown pairs silent %.3f, false %.3f" % (
        mem["shown_right"] / n_sh, mem["shown_wrong"] / n_sh, mem["shown_missed"] / n_sh,
        mem["unshown_silent"] / n_un, mem["unshown_false"] / n_un))
    json.dump(dict(per_level=PER, rules=RULES_RUN, seed=SEED, memory=dict(mem), levels=dict(rows),
                   settings=dict(T_G=S.T_G, TAU_PRE=S.TAU_PRE, ETA_F=S.ETA_F, MIN_SPIKES=MIN_SPIKES)),
              open(os.path.join(HERE, "output", "snn_hybrid", "result_s%d.json" % SEED), "w"), indent=1)


if __name__ == "__main__":
    main()
