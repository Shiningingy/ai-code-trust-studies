"""Round 2A trainer (POOL_PROCESS_DESIGN.md, draft 3): the pool thinks in rounds; arms differ only in the rounds
and the round losses.

Data: Alchemy without rewards = worlds cube3, max 20 experiments, no repeats, 4 random questions after every
event with the true outcome (as 51_transfer --stage post; easy start --repeat-frac for --easy-steps batches).
Every arm draws one cut per episode (uniform 0..L) from the same data stream, so the data are identical across
arms for a given --data-seed.

Model: model_pool.PoolRounds (fw-delta-h3 with the rounds, no new parameters). --rounds 1 = the plain read only.

Loss = per-event answer loss (as round 1 of the transfer study)
     + --cut-w x mean CE of the LAST model round over all 48 facts at the cut (true outcomes)
     + --round-w x mean over model rounds r of the round loss (S arms only):
         sum of CE over the selected facts / number of facts the closure has by round r (shown included),
       so S-wrong and S-first get less gradient as they improve; the selected count is logged ('active', per
       episode, and 'active_shown': how many of them are shown facts, i.e. recall rather than a derived step).
       Sums and counts are pooled over the batch (not averaged per episode first), so episodes with late cuts
       weigh more in the round loss; the same in every S arm (code review 2026-12-29).
  S-flat's target set is the closure facts of round <= R (the same set as S-all's last round), so facts the
  closure reaches only after round R (about 2.5%) get no round target in any arm.
Arms:
  R0-cut   rounds 1                       cut loss only (the same 48 targets as O, no rounds)
  O        rounds 4                       cut loss only (outcome supervision)
  S-flat   rounds 4  every round: all facts the closure has by round R (no order)
  S-all    rounds 4  round r: the facts the closure has by round r (derive's order)
  S-wrong  rounds 4  round r: those of S-all whose readout is wrong (argmax != derive's answer)
  S-first  rounds 4  round r: per question, only its first wrong step (pool_common.first_wrong), also when the
                     question's own final answer is right (his rule: the professor corrects the method)
Closure (derive.closure) of the experiments up to the cut is computed on the fly (CPU); the oracle is not used
in training. Derive's answers equal the true outcomes on the facts it reaches.

usage: python 54_pool_train.py --arm S-first --seed 0 --tag S-first_s0 --device cuda:1
"""
import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

import data as D
import worlds as Wd
import pool_common as C
from model_pool import PoolRounds

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ("R0-cut", "O", "S-flat", "S-all", "S-wrong", "S-first")


def make_batch(rng, bs, rf):
    nb, eps = Wd.batch_teacher(rng, "cube3", bs, n_query=4, max_exp=D.MAX_EXP, repeat_frac=rf)
    L = np.array([len(e["events"]) for e in eps])
    cut = (rng.random(bs) * (L + 1)).astype(np.int64)                          # uniform 0..L
    nb["cut"] = cut
    nb["fs"] = np.stack([e["st"][C.FS_IDX] for e in eps])
    nb["fp"] = np.stack([e["pt"][C.FP_IDX] for e in eps])
    nb["fy"] = np.stack([e["st"][e["table"][C.FP_IDX, C.FS_IDX]] for e in eps])
    cr, cv, steps = [], [], []
    for e, c in zip(eps, cut):
        facts = [(s, p, int(e["table"][p, s])) for s, p in e["events"][:c]]
        clo, r_, v_ = C.closure_arrays(facts)
        cr.append(r_); cv.append(v_); steps.append(clo)
    nb["cround"] = np.stack(cr)
    return nb, eps, np.stack(cv), steps


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--arm", required=True, choices=ARMS)
    pa.add_argument("--rounds", type=int, default=4)
    pa.add_argument("--cut-w", type=float, default=1.0)
    pa.add_argument("--round-w", type=float, default=0.5)
    pa.add_argument("--repeat-frac", type=float, default=0.5)
    pa.add_argument("--easy-steps", type=int, default=500)
    pa.add_argument("--bs", type=int, default=128)
    pa.add_argument("--lr", type=float, default=1e-3)
    pa.add_argument("--seed", type=int, default=0)
    pa.add_argument("--data-seed", type=int, default=None)
    pa.add_argument("--batches", type=int, default=20000)
    pa.add_argument("--eval-every", type=int, default=1000)
    pa.add_argument("--snapshot-at", default="10000")
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--threads", type=int, default=2)
    pa.add_argument("--tag", required=True)
    pa.add_argument("--cache-dir", default="E:/alchemy-s08/pool")
    pa.add_argument("--probe-dir", default="E:/alchemy-s08/transfer")
    args = pa.parse_args()
    R = 1 if args.arm == "R0-cut" else args.rounds
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    dev = torch.device(args.device)
    run_dir = os.path.join(HERE, "output", "stage_a", "pool", args.tag)
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)
    probe = C.T51.build_probe(os.path.join(args.probe_dir, "probe_norew_300.pkl"))

    model = PoolRounds(rounds=R, d=128, heads=4, rule="delta", hops=3).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    cfg = dict(vars(args), R=R, n_params=sum(p.numel() for p in model.parameters()), torch=torch.__version__)
    json.dump(cfg, open(os.path.join(run_dir, "config.json"), "w"), indent=1)
    log = open(os.path.join(run_dir, "metrics.jsonl"), "w")
    rng = np.random.default_rng(args.seed if args.data_seed is None else args.data_seed)
    snap_at = {int(x) for x in args.snapshot_at.split(",") if x.strip()}
    t0, it = time.time(), 0
    hist = {"loss": [], "ev": [], "cut": [], "round": [], "active": [], "active_shown": [], "due": []}

    def evaluate():
        row = {"batch": it, "minutes": round((time.time() - t0) / 60, 2)}
        for k, v in hist.items():
            if v:
                row[k] = np.mean(v[-200:], axis=0).tolist()
        row["rounds"] = C.eval_rounds(model, probe, dev)
        log.write(json.dumps(row) + "\n")
        log.flush()
        fr = row["rounds"]
        print("batch %6d %6.1fm loss %.3f | inferred %s | lookup-unclosed %.3f ELIM %.3f open %.3f%s" % (
            it, row["minutes"], row.get("loss", 0) or 0, "/".join("%.3f" % x["inferred"] for x in fr),
            fr[-1]["lookup-unclosed"], fr[-1]["inf: ELIM"], fr[-1]["open"],
            (" | active " + "/".join("%.1f" % a for a in row["active"])) if row.get("active") else ""), flush=True)

    evaluate()
    while it < args.batches:
        rf = args.repeat_frac if it < args.easy_steps else 0.0
        nb, eps, cval, clos = make_batch(rng, args.bs, rf)
        bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        out = model(bt)
        l_ev = C.T51.episode_mean_loss(out["logits"], bt["qy"], bt["qmask"])
        lg = out["rounds"]["logits"]
        B = args.bs
        ce = [F.cross_entropy(l.flatten(0, 1), bt["fy"].flatten(), reduction="none").view(B, C.NF) for l in lg]
        l_cut = ce[-1].mean()
        loss = l_ev + args.cut_w * l_cut
        l_round = torch.zeros((), device=dev)
        if args.arm.startswith("S-"):
            cr = bt["cround"]
            with torch.no_grad():
                wrong = torch.stack([l.argmax(-1) != bt["fy"] for l in lg], 1)       # (B, R, 48)
            if args.arm == "S-first":
                wn, crn = wrong.cpu().numpy(), nb["cround"]
                sel_first = np.stack([C.first_wrong(C.steps_matrix(clos[b]), crn[b], wn[b])[0] for b in range(B)])
                sel_first = torch.from_numpy(sel_first).to(dev)                      # (B, R, 48)
            terms, active, active_shown, due = [], [], [], []
            for r in range(R):
                have = (cr >= 0) & (cr <= r + 1)
                if args.arm == "S-flat":
                    sel = (cr >= 0) & (cr <= R)
                    den = sel
                elif args.arm == "S-all":
                    sel, den = have, have
                elif args.arm == "S-wrong":
                    sel, den = have & wrong[:, r], have
                else:
                    sel, den = sel_first[:, r], have
                terms.append((ce[r] * sel.float()).sum() / den.sum().clamp(min=1).float())
                active.append(float(sel.sum()) / B)
                active_shown.append(float((sel & (cr == 0)).sum()) / B)
                due.append(float(den.sum()) / B)
            l_round = torch.stack(terms).mean()
            loss = loss + args.round_w * l_round
            hist["active"].append(active)
            hist["active_shown"].append(active_shown)
            hist["due"].append(due)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        hist["loss"].append(loss.item()); hist["ev"].append(l_ev.item()); hist["cut"].append(l_cut.item())
        hist["round"].append(l_round.item())
        it += 1
        if it in snap_at:
            torch.save(model.state_dict(), os.path.join(args.cache_dir, "%s_b%06d.pt" % (args.tag, it)))
        if it % args.eval_every == 0:
            evaluate()
            torch.save(model.state_dict(), os.path.join(args.cache_dir, args.tag + ".pt"))
    if it % args.eval_every != 0:
        evaluate()
    torch.save(model.state_dict(), os.path.join(args.cache_dir, args.tag + ".pt"))
    print("done", args.tag, "%.1f min" % ((time.time() - t0) / 60), flush=True)


if __name__ == "__main__":
    main()
