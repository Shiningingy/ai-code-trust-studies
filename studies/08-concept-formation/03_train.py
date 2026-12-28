"""Stage (a): train the spreading network on true outcomes only, and compare its
predictions with the oracle after every event (decision 4's test).

Run:  python 03_train.py --minutes 60 [--nodes 32 --seed 0]
Writes output/stage_a/<tag>/{config.json, metrics.jsonl, calibration.json};
probe set (fixed episodes + oracle labels) cached in --cache-dir; checkpoint there too.

Comparison on the probe set, for all 48 experiments after every step: outcomes are
grouped into bins the model can name: each stone seen so far (and the query stone),
plus one bin "a stone not seen yet". Measures:
  TV          total variation distance between model and oracle bins (0 = identical)
  determined  oracle certain (one outcome): model accuracy and mean top probability
  open        oracle uncertain: mean model top probability, share with top >= 0.9
              (overconfident) and the oracle's own top probability for comparison
"""
import argparse
import json
import os
import pickle
import time

import numpy as np
import torch
import torch.nn.functional as F

import data as D
import explain_data as XD
import oracle as orc
from model_tf import build

HERE = os.path.dirname(os.path.abspath(__file__))


def probe_tensors(eps):
    n = len(eps)
    T = max(1, max(len(e["events"]) for e in eps))
    bt = {k: np.zeros((n, T), np.int64) for k in ("a", "b", "c")}
    bt["typ"] = np.full((n, T), D.EV_PAD)
    s = np.repeat(np.arange(8), 6)
    p = np.tile(np.arange(6), 8)
    bt["qs"] = np.zeros((n, T + 1, 48), np.int64)
    bt["qp"] = np.zeros((n, T + 1, 48), np.int64)
    for i, ep in enumerate(eps):
        L = len(ep["events"])
        if L:
            bt["typ"][i, :L], bt["a"][i, :L], bt["b"][i, :L], bt["c"][i, :L] = D.encode(ep)
        bt["qs"][i] = ep["st"][s]
        bt["qp"][i] = ep["pt"][p]
    return {k: torch.from_numpy(v) for k, v in bt.items()}


@torch.no_grad()
def calibration(model, eps, labels, bt):
    model.eval()
    probs = model(bt)["logits"].softmax(-1).cpu().numpy()   # (n, T+1, 48, POOL)
    model.train()
    rows = []
    for i, ep in enumerate(eps):
        for t, lab in enumerate(labels[i]):
            pm = probs[i, t][:, ep["st"]]                      # (48, 8): model prob per episode stone
            po = lab["outcome"]                                # (48, 8)
            for e in range(48):
                s = e // 6
                known = lab["seen"].copy()
                known[s] = True
                m_bins = np.append(pm[e][known], 1 - pm[e][known].sum())
                o_bins = np.append(po[e][known], po[e][~known].sum())
                det = po[e].max() == 1
                rows.append((t, ep["cond"], det, 0.5 * np.abs(m_bins - o_bins).sum(),
                             m_bins.max(), o_bins.max(), int(m_bins.argmax() == o_bins.argmax())))
    rows = np.array(rows, dtype=object)
    t_arr = rows[:, 0].astype(int)
    det = rows[:, 2].astype(bool)
    tv, mtop, otop, agree = (rows[:, k].astype(float) for k in (3, 4, 5, 6))
    res = {"tv_mean": float(tv.mean()),
           "determined": {"n": int(det.sum()), "acc": float(agree[det].mean()), "top": float(mtop[det].mean())},
           "open": {"n": int((~det).sum()), "top": float(mtop[~det].mean()),
                    "overconfident": float((mtop[~det] >= 0.9).mean()), "oracle_top": float(otop[~det].mean())},
           "by_step": []}
    for lo, hi in ((0, 0), (1, 3), (4, 6), (7, 9), (10, 12), (13, 16), (17, 28)):
        m = (t_arr >= lo) & (t_arr <= hi)
        if not m.any():
            continue
        d, o = m & det, m & ~det
        res["by_step"].append({"steps": "%d-%d" % (lo, hi), "n": int(m.sum()), "share_determined": float(d.sum() / m.sum()),
                               "tv": float(tv[m].mean()),
                               "det_acc": float(agree[d].mean()) if d.any() else None,
                               "det_top": float(mtop[d].mean()) if d.any() else None,
                               "open_top": float(mtop[o].mean()) if o.any() else None,
                               "open_oracle_top": float(otop[o].mean()) if o.any() else None,
                               "open_overconfident": float((mtop[o] >= 0.9).mean()) if o.any() else None})
    res["by_reward_condition"] = {c: float(tv[rows[:, 1] == c].mean()) for c in D.REWARD_CONDS}
    return res


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--nodes", type=int, default=32)
    pa.add_argument("--arch", default="spread",
                    help="spread | tf (attention positive control, model_tf.py) | fw-delta / fw-hebb [-h<hops>] (fast memory, model_fw.py)")
    pa.add_argument("--d", type=int, default=None, help="default 64 (spread), 128 (tf)")
    pa.add_argument("--rounds", type=int, default=2)
    pa.add_argument("--bs", type=int, default=128)
    pa.add_argument("--lr", type=float, default=1e-3)
    pa.add_argument("--seed", type=int, default=0)
    pa.add_argument("--minutes", type=float, default=60)
    pa.add_argument("--eval-every", type=int, default=1000)
    pa.add_argument("--threads", type=int, default=8)
    pa.add_argument("--probe-n", type=int, default=300)
    pa.add_argument("--cache-dir", default=r"E:\alchemy-s08")
    pa.add_argument("--tag", default=None)
    pa.add_argument("--weight-decay", type=float, default=0.0, help="> 0: AdamW with this decoupled weight decay")
    pa.add_argument("--snapshot-every", type=float, default=0.0, help="minutes between kept snapshots (0 = none)")
    pa.add_argument("--snapshot-at", default="", help="comma-separated batch numbers at which to keep a snapshot (<tag>_bNNNNNN.pt)")
    pa.add_argument("--fixed-batches", type=int, default=0,
                    help="> 0: a fixed training set of this many batches, cycled in shuffled order every epoch (grokking setup)")
    pa.add_argument("--max-exp", type=int, default=D.MAX_EXP, help="training episodes only; the probe set keeps 20")
    pa.add_argument("--repeat-frac", type=float, default=0.0, help="share of training queries repeating a shown experiment")
    pa.add_argument("--easy-steps", type=int, default=0,
                    help="> 0: --repeat-frac applies only to the first this many batches, then plain queries (an easy start)")
    pa.add_argument("--init-from", default=None,
                    help="continue from these weights (a .pt state dict); its <name>_opt.pt optimiser state is loaded too if present")
    pa.add_argument("--trace-every", type=int, default=0,
                    help="> 0: every this many batches, write per-layer weight norm, weight change, gradient size and "
                         "slow-gradient share to trace.jsonl (use the fixed set's size for one row per pass)")
    pa.add_argument("--grokfast-alpha", type=float, default=0.0,
                    help="> 0: Grokfast (Lee et al. 2024, arXiv 2405.20233): add lambda x an EMA of past gradients "
                         "to each gradient, amplifying the slow part; typical alpha 0.98")
    pa.add_argument("--grokfast-lambda", type=float, default=2.0)
    pa.add_argument("--device", default="cpu", help="cpu, or cuda:1 for the RX 9070 XT (cuda:0 is the integrated GPU)")
    pa.add_argument("--batches", type=int, default=0,
                    help="> 0: stop after this many training batches (a step budget, fair across hardware); --minutes still caps the time")
    pa.add_argument("--aux-weight", type=float, default=1.0, help="step 2a: weight of the translator loss (cn models)")
    pa.add_argument("--tr-episodes", type=int, default=32, help="step 2a: episodes per batch given explanation targets")
    pa.add_argument("--data-seed", type=int, default=None,
                    help="seed for the training episodes (default = --seed); give a new one when continuing, or old episodes repeat")
    args = pa.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    tag = args.tag or ("TF_s%d" % args.seed if args.arch == "tf" else "N%d_s%d" % (args.nodes, args.seed))
    run_dir = os.path.join(HERE, "output", "stage_a", tag)
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)

    cache = os.path.join(args.cache_dir, "probe_%d.pkl" % args.probe_n)
    if os.path.exists(cache):
        eps, labels = pickle.load(open(cache, "rb"))
    else:
        t0 = time.time()
        W = orc.Worlds()
        eps, labels = D.probe_set(W, np.random.default_rng(777), args.probe_n)
        del W
        pickle.dump((eps, labels), open(cache, "wb"))
        print("probe set built in %.0f s" % (time.time() - t0), flush=True)
    dev = torch.device(args.device)
    pbt = {k: v.to(dev) for k, v in probe_tensors(eps).items()}

    model = build(args.arch, args.nodes, args.d, args.rounds).to(dev)
    if args.weight_decay > 0:
        opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    else:
        opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    if args.init_from:
        model.load_state_dict(torch.load(args.init_from))
        opt_path = args.init_from[:-3] + "_opt.pt"
        if os.path.exists(opt_path):
            opt.load_state_dict(torch.load(opt_path))
        print("continuing from %s (optimiser state %s)" % (args.init_from, "loaded" if os.path.exists(opt_path) else "fresh"), flush=True)
    next_snap = args.snapshot_every
    snap_at = {int(x) for x in args.snapshot_at.split(",") if x.strip()}
    cfg = dict(vars(args), n_params=sum(p.numel() for p in model.parameters()), torch=torch.__version__)
    json.dump(cfg, open(os.path.join(run_dir, "config.json"), "w"), indent=1)
    log = open(os.path.join(run_dir, "metrics.jsonl"), "w")
    rng = np.random.default_rng(args.seed if args.data_seed is None else args.data_seed)
    t0, it, run_loss, aux_hist = time.time(), 0, [], []

    def group_of(name):
        parts = name.split(".")
        return ".".join(parts[:3]) if parts[0] == "enc" else ".".join(parts[:2]) if parts[0] == "dec" else parts[0]
    named = list(model.named_parameters())
    groups = sorted({group_of(n) for n, _ in named}, key=[group_of(n) for n, _ in named].index)
    gf_ema = {}                                                  # Grokfast's gradient EMA (changes training)
    tr = None
    if args.trace_every:                                         # trace only measures, never changes training
        tr = {"file": open(os.path.join(run_dir, "trace.jsonl"), "w"),
              "w_prev": {n: q.detach().clone() for n, q in named},
              "g_ema": {n: torch.zeros_like(q) for n, q in named},
              "g_sq": {g: 0.0 for g in groups}, "n": 0, "loss": []}

    def write_trace():
        row = {"batch": it, "minutes": round((time.time() - t0) / 60, 2),
               "loss_mean": float(np.mean(tr["loss"])), "loss_std": float(np.std(tr["loss"])), "layers": {}}
        for g in groups:
            w2 = d2 = e2 = 0.0
            for n, q in named:
                if group_of(n) != g:
                    continue
                w2 += float(q.detach().pow(2).sum())
                d2 += float((q.detach() - tr["w_prev"][n]).pow(2).sum())
                e2 += float(tr["g_ema"][n].pow(2).sum())
                tr["w_prev"][n] = q.detach().clone()
            g_rms = (tr["g_sq"][g] / max(tr["n"], 1)) ** 0.5    # typical size of one step's gradient
            row["layers"][g] = {"w_norm": w2 ** 0.5, "w_change": d2 ** 0.5, "grad": g_rms,
                                "slow_share": (e2 ** 0.5) / g_rms if g_rms > 0 else None}
            tr["g_sq"][g] = 0.0
        tr["n"], tr["loss"] = 0, []
        tr["file"].write(json.dumps(row) + "\n")
        tr["file"].flush()

    def evaluate():
        c = calibration(model, eps, labels, pbt)
        row = {"batch": it, "minutes": round((time.time() - t0) / 60, 1),
               "train_loss": float(np.mean(run_loss[-200:])) if run_loss else None, "calib": c}
        if aux_hist:
            row["aux_loss"] = float(np.mean(aux_hist[-200:]))
        log.write(json.dumps(row) + "\n")
        log.flush()
        torch.save(model.state_dict(), os.path.join(args.cache_dir, tag + ".pt"))   # kept current, so a crash loses little
        torch.save(opt.state_dict(), os.path.join(args.cache_dir, tag + "_opt.pt"))  # so the run can be continued exactly
        bs = {b["steps"]: b for b in c["by_step"]}
        if aux_hist:
            print("  translator loss %.3f" % row["aux_loss"], flush=True)
        print("batch %6d %5.1fm loss %.3f | TV %.3f | determined acc %.3f top %.3f | open top %.3f (oracle %.3f) overconf %.3f"
              % (it, row["minutes"], row["train_loss"] or 0, c["tv_mean"], c["determined"]["acc"],
                 c["determined"]["top"], c["open"]["top"], c["open"]["oracle_top"], c["open"]["overconfident"]),
              flush=True)
        return c

    fixed, order = None, []
    if args.fixed_batches:
        fixed = [{k: torch.from_numpy(v).to(dev) for k, v in D.batch(rng, args.bs, max_exp=args.max_exp,
                                                                      repeat_frac=args.repeat_frac).items()}
                 for _ in range(args.fixed_batches)]
        print("fixed training set: %d batches, %d episodes" % (len(fixed), len(fixed) * args.bs), flush=True)
    evaluate()
    while (time.time() - t0) / 60 < args.minutes and not (args.batches and it >= args.batches):
        if fixed is not None:
            if not order:
                order = list(rng.permutation(len(fixed)))
            bt = fixed[order.pop()]
        else:
            rf = args.repeat_frac if not args.easy_steps or it < args.easy_steps else 0.0
            nb, bt_eps = D.batch(rng, args.bs, max_exp=args.max_exp, repeat_frac=rf, return_eps=True)
            if getattr(model, "translator", False) and args.aux_weight > 0:   # step 2a: explanation targets
                nb.update(XD.batch(bt_eps, rng, n_ep=args.tr_episodes))
            bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        out = model(bt)
        logits = out["logits"]                               # (B, T+1, Q, POOL)
        mask = bt["valid"].unsqueeze(-1).expand_as(bt["qy"])
        loss = F.cross_entropy(logits[mask], bt["qy"][mask])
        if hasattr(model, "aux_loss") and args.aux_weight > 0:
            aux = model.aux_loss(bt, out)
            if aux is not None:
                aux_hist.append(aux.item())
                loss = loss + args.aux_weight * aux
        opt.zero_grad()
        loss.backward()
        if tr is not None:                                       # raw gradient, before Grokfast and clipping
            with torch.no_grad():
                for n, q in named:
                    if q.grad is None:
                        continue
                    tr["g_sq"][group_of(n)] += float(q.grad.pow(2).sum())
                    tr["g_ema"][n].mul_(0.98).add_(q.grad, alpha=0.02)
            tr["n"] += 1
            tr["loss"].append(loss.item())
        if args.grokfast_alpha > 0:
            with torch.no_grad():
                for n, q in named:
                    if q.grad is None:
                        continue
                    if n not in gf_ema:
                        gf_ema[n] = q.grad.detach().clone()
                    else:
                        gf_ema[n].mul_(args.grokfast_alpha).add_(q.grad, alpha=1 - args.grokfast_alpha)
                    q.grad.add_(gf_ema[n], alpha=args.grokfast_lambda)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        run_loss.append(loss.item())
        it += 1
        if tr is not None and it % args.trace_every == 0:
            write_trace()
        if it % args.eval_every == 0:
            evaluate()
        if args.snapshot_every and (time.time() - t0) / 60 >= next_snap:
            torch.save(model.state_dict(), os.path.join(args.cache_dir, "%s_m%04d.pt" % (tag, round(next_snap))))
            next_snap += args.snapshot_every
        if it in snap_at:
            torch.save(model.state_dict(), os.path.join(args.cache_dir, "%s_b%06d.pt" % (tag, it)))
    final = evaluate()
    json.dump(final, open(os.path.join(run_dir, "calibration.json"), "w"), indent=1)
    torch.save(model.state_dict(), os.path.join(args.cache_dir, tag + ".pt"))
    print("done", tag, flush=True)


if __name__ == "__main__":
    main()
