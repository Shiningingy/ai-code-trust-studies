"""Round 2C trainer (STEP_POOL_DESIGN.md, draft 3): the ink pool. Arms differ only in how the scratch is written,
the read, and the step loss (model_ink.ARMS).

Data as 54_pool_train.py (cube3, no rewards, max 20 experiments, 4 random questions after every event, easy start),
one cut per episode uniform in 0..L, then 8 exam facts drawn uniformly among the facts not shown before the cut.
The cut and the exam draw come from the data stream, so the data are identical across arms for a data seed.

Loss = per-event answer loss (as 54)
     + mean CE of the 8 exam answers (final read after round T)
     + S arms: --step-w x step CE = sum of CE over derive-reachable non-shown scratch facts (closure round >= 1),
       at the round each is written (ink) or the last round (pencil), / their count; pooled over the batch.
Logs: loss parts, gradient norm before clipping, mean write round, writes per round, gate parameters (gs, gb, gc),
and the probe exam accuracy both with the ink and W-only (no scratch) at every eval (code review must-fix).

usage: python 57_ink_train.py --arm ink-S --seed 0 --tag ink-S_s0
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
import ink_common as IC
from model_ink import ARMS, build_ink

HERE = os.path.dirname(os.path.abspath(__file__))
NF = C.NF


def make_batch(rng, bs, rf):
    nb, eps = Wd.batch_teacher(rng, "cube3", bs, n_query=4, max_exp=D.MAX_EXP, repeat_frac=rf)
    L = np.array([len(e["events"]) for e in eps])
    cut = (rng.random(bs) * (L + 1)).astype(np.int64)
    nb["cut"] = cut
    nb["fs"] = np.stack([e["st"][C.FS_IDX] for e in eps])
    nb["fp"] = np.stack([e["pt"][C.FP_IDX] for e in eps])
    nb["fy"] = np.stack([e["st"][e["table"][C.FP_IDX, C.FS_IDX]] for e in eps])
    cr = np.zeros((bs, NF), np.int64)
    shown = np.zeros((bs, NF), bool)
    exam = np.zeros((bs, NF), bool)
    for b, (e, c) in enumerate(zip(eps, cut)):
        facts = [(s, p, int(e["table"][p, s])) for s, p in e["events"][:c]]
        _, cr[b], _ = C.closure_arrays(facts)
        for s, p, _o in facts:
            shown[b, s * 6 + p] = True
        exam[b, rng.choice(np.flatnonzero(~shown[b]), 8, replace=False)] = True
    nb["cround"], nb["shown"], nb["exam"] = cr, shown, exam
    nb["stok"] = np.where(shown, nb["fy"], -1)
    return nb


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--arm", required=True, choices=list(ARMS))
    pa.add_argument("--step-w", type=float, default=0.5)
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
    pa.add_argument("--cache-dir", default="E:/alchemy-s08/ink")
    pa.add_argument("--probe-dir", default="E:/alchemy-s08/transfer")
    args = pa.parse_args()
    kind = ARMS[args.arm]
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    dev = torch.device(args.device)
    run_dir = os.path.join(HERE, "output", "stage_a", "ink", args.tag)
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)
    probe = C.T51.build_probe(os.path.join(args.probe_dir, "probe_norew_300.pkl"))
    infos = [IC.episode_info(e) for e in probe["eps"]]
    rows = IC.build_rows(infos, seed=0)

    model = build_ink(args.arm).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    cfg = dict(vars(args), kind=kind, n_params=sum(p.numel() for p in model.parameters()), torch=torch.__version__)
    json.dump(cfg, open(os.path.join(run_dir, "config.json"), "w"), indent=1)
    log = open(os.path.join(run_dir, "metrics.jsonl"), "w")
    rng = np.random.default_rng(args.seed if args.data_seed is None else args.data_seed)
    snap_at = {int(x) for x in args.snapshot_at.split(",") if x.strip()}
    t0, it = time.time(), 0
    hist = {k: [] for k in ("loss", "ev", "exam", "step", "gnorm", "wround", "steps_n")}
    wpr = []                                     # writes per round 0..T per sample (training batches)

    def evaluate():
        row = {"batch": it, "minutes": round((time.time() - t0) / 60, 2)}
        for k, v in hist.items():
            if v:
                row[k] = float(np.mean(v[-200:]))
        row["probe"] = IC.eval_exam(model, probe["eps"], infos, rows, dev, kind, rows_group=probe["rows"])
        row["probe_w"] = IC.eval_exam(model, probe["eps"], infos, rows, dev, kind, no_ink=True)   # W-only read
        row["gs"] = model.gs.detach().cpu().tolist()
        row["gb"] = model.gb.detach().cpu().tolist()
        row["gc"] = model.gc.detach().cpu().tolist()
        if wpr:
            row["writes per round"] = np.mean(wpr[-200:], axis=0).tolist()
        log.write(json.dumps(row) + "\n")
        log.flush()
        pr = row["probe"]
        print("batch %6d %6.1fm loss %.3f gnorm %.2f | exam inferred %.3f d>=2 %.3f d>=3 %.3f ELIM %s open %s | "
              "written %.3f round %.2f | W-only d>=2 %.3f" % (it, row["minutes"], row.get("loss", 0), row.get("gnorm", 0),
                                           pr["inferred(derive)"], pr["depth>=2"], pr["depth>=3"],
                                           "%.3f" % pr.get("T51 inf: ELIM", float("nan")),
                                           "%.3f" % pr.get("T51 open", float("nan")), pr["written acc"],
                                           pr["mean write round"], row["probe_w"]["depth>=2"]), flush=True)
        model.train()

    evaluate()
    while it < args.batches:
        rf = args.repeat_frac if it < args.easy_steps else 0.0
        nb = make_batch(rng, args.bs, rf)
        bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        logits, M = model.write_events(bt, cut=bt["cut"], per_event=True)
        l_ev = C.T51.episode_mean_loss(logits, bt["qy"], bt["qmask"])
        r = model.think(M, bt["fs"], bt["fp"], bt["exam"], bt["shown"], bt["stok"], mode=kind["mode"], ink=kind["ink"])
        B = args.bs
        ce_exam = F.cross_entropy(r["exam"].flatten(0, 1), bt["fy"].flatten(), reduction="none").view(B, NF)
        l_exam = ce_exam[bt["exam"]].mean()
        loss = l_ev + l_exam
        l_step = torch.zeros((), device=dev)
        sel = (~bt["exam"]) & (~bt["shown"]) & (bt["cround"] >= 1)
        if kind["step"]:
            ce_step = F.cross_entropy(r["step"].flatten(0, 1), bt["fy"].flatten(), reduction="none").view(B, NF)
            l_step = (ce_step * sel.float()).sum() / sel.sum().clamp(min=1).float()
            loss = loss + args.step_w * l_step
        opt.zero_grad()
        loss.backward()
        gn = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        wr = r["wround"]
        hist["loss"].append(loss.item()); hist["ev"].append(l_ev.item()); hist["exam"].append(l_exam.item())
        hist["step"].append(l_step.item()); hist["gnorm"].append(float(gn))
        hist["wround"].append(float(wr[wr >= 1].float().mean()) if (wr >= 1).any() else 0.0)
        hist["steps_n"].append(float(sel.sum()) / B)
        wpr.append((torch.bincount(wr[wr >= 0].flatten(), minlength=model.T + 1).float() / B).cpu().numpy())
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
