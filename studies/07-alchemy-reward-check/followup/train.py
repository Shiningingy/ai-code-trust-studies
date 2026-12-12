"""Trains one NodeNet with backpropagation and logs test accuracy and node participation.

Run:  python train.py --k 8 --seed 0 --epochs 150 --dm-alchemy-src PATH --val-file PATH
Writes output/runs/K<k>_s<seed>/{config.json, metrics.jsonl, final.json};
the checkpoint goes to --ckpt-dir (not committed).

Metrics (validation = the 165 held-out chemistries, all 3 pairs, all 3 conditions):
  app_exact          all 3 appearance features of the answer right
  reward slot        per condition: right value / wrong value / abstained ("_");
                     for all-hidden: right abstain / guessed a value
  participation      node usage share, effective number of nodes (exp entropy),
                     distinct nodes taking the 8 stones of an episode (argmax),
                     pointer agreement with the node holding the answer stone
  ablation (final)   val accuracy with each node removed in turn
"""
import argparse
import json
import math
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

import episodes as ep
from nodenet import NodeNet

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ("s_src", "s_pot", "s_dst", "q_src", "q_pot", "q_dst", "app", "lev",
        "rew_in_support", "rew_in_query", "rew_target")


def to_t(A, idx):
    return {k: torch.from_numpy(A[k][idx]) for k in KEYS}


def loss_fn(out, b):
    tgt_app = torch.gather(b["app"], 1, b["q_dst"].unsqueeze(-1).expand(-1, -1, 3))  # (B, 8, 3)
    la = F.cross_entropy(out["app_logits"].reshape(-1, 3), tgt_app.reshape(-1))
    lr = F.cross_entropy(out["rew_logits"].reshape(-1, 5), b["rew_target"].reshape(-1))
    return la + lr, tgt_app


@torch.no_grad()
def evaluate(model, A, node_mask=None, bs=256, participation=False):
    model.eval()
    n = len(A["cid"])
    present = sorted(set(A["cond"].tolist()))
    res = {ep.CONDITIONS[c]: {"n": 0, "app_exact": 0, "rew_right": 0, "rew_wrong": 0, "rew_abstain": 0}
           for c in present}
    kinds = {k: {"n": 0, "rew_right": 0, "rew_wrong": 0, "rew_abstain": 0} for k in ep.KINDS}
    paper = {"n": 0, "app_exact": 0}
    K = model.k
    usage = np.zeros(K)
    eff_eps, distinct, ptr_agree, ptr_n = [], [], 0, 0
    stone_node = []  # (cond, level, latent tuple, node) per stone, for the corner table
    for i in range(0, n, bs):
        idx = np.arange(i, min(i + bs, n))
        b = to_t(A, idx)
        out = model(b, node_mask)
        _, tgt_app = loss_fn(out, b)
        exact = (out["app_logits"].argmax(-1) == tgt_app).all(-1)       # (B, 8)
        rp = out["rew_logits"].argmax(-1)
        rt = b["rew_target"]
        for j, r in enumerate(idx):
            c = ep.CONDITIONS[A["cond"][r]]
            d = res[c]
            d["n"] += 8
            d["app_exact"] += int(exact[j].sum())
            d["rew_right"] += int((rp[j] == rt[j]).sum())
            d["rew_abstain"] += int(((rp[j] == ep.HIDDEN) & (rt[j] != ep.HIDDEN)).sum())
            d["rew_wrong"] += int(((rp[j] != rt[j]) & (rp[j] != ep.HIDDEN)).sum())
            if A["paper_pair"][r]:
                paper["n"] += 8
                paper["app_exact"] += int(exact[j].sum())
            if A["cond"][r] == 3:
                for q in range(8):
                    kd = kinds[ep.KINDS[A["q_kind"][r, q]]]
                    p, t = int(rp[j, q]), int(rt[j, q])
                    kd["n"] += 1
                    kd["rew_right"] += p == t
                    kd["rew_abstain"] += p == ep.HIDDEN and t != ep.HIDDEN
                    kd["rew_wrong"] += p != t and p != ep.HIDDEN
        if participation:
            att = out["assign"].numpy()                                  # (B, 32, K)
            usage += att.sum((0, 1))
            m = att.mean(1)
            eff_eps += list(np.exp(-(m * np.log(m + 1e-12)).sum(-1)))
            stones = np.concatenate([A["s_src"][idx], A["s_dst"][idx]], 1)  # (B, 32)
            for j, r in enumerate(idx):
                per = np.zeros((8, K))
                cnt = np.zeros(8)
                np.add.at(per, stones[j], att[j])
                np.add.at(cnt, stones[j], 1)
                node_of = (per / cnt[:, None]).argmax(-1)
                distinct.append(len(set(node_of.tolist())))
                ans_node = node_of[A["q_dst"][r]]
                ptr_agree += int((out["pointer"][j].numpy().argmax(-1) == ans_node).sum())
                ptr_n += 8
                for s in range(8):
                    stone_node.append((int(A["cond"][r]), int(A["lev"][r, s]),
                                       tuple(int(x) for x in A["latent"][r, s]), int(node_of[s])))
    model.train()
    for d in res.values():
        for key in ("app_exact", "rew_right", "rew_wrong", "rew_abstain"):
            d[key] = d[key] / d["n"]
    allq = sum(d["n"] for d in res.values())
    summary = {"app_exact": sum(d["app_exact"] * d["n"] for d in res.values()) / allq,
               "by_condition": res,
               "paper_pair_app_exact": paper["app_exact"] / max(paper["n"], 1)}
    if 3 in present:
        # for unknowable queries the target is "_": right = abstained, wrong = guessed a value
        for kd in kinds.values():
            for key in ("rew_right", "rew_wrong", "rew_abstain"):
                kd[key] = kd[key] / max(kd["n"], 1)
        summary["partial_by_kind"] = kinds
    if participation:
        share = usage / usage.sum()
        summary["participation"] = {
            "usage_share": share.round(4).tolist(),
            "effective_nodes_overall": float(np.exp(-(share * np.log(share + 1e-12)).sum())),
            "effective_nodes_per_episode_mean": float(np.mean(eff_eps)),
            "distinct_nodes_for_8_stones": {str(k): int(v) for k, v in
                                            zip(*np.unique(distinct, return_counts=True))},
            "pointer_hits_answer_node": ptr_agree / ptr_n,
        }
        summary["_stone_node"] = stone_node
    return summary


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--k", type=int, default=8)
    pa.add_argument("--seed", type=int, default=0)
    pa.add_argument("--epochs", type=int, default=150)
    pa.add_argument("--bs", type=int, default=64)
    pa.add_argument("--lr", type=float, default=1e-3)
    pa.add_argument("--d", type=int, default=64)
    pa.add_argument("--eval-every", type=int, default=5)
    pa.add_argument("--threads", type=int, default=4)
    pa.add_argument("--max-minutes", type=float, default=150)
    pa.add_argument("--dm-alchemy-src", required=True)
    pa.add_argument("--val-file", required=True)
    pa.add_argument("--ckpt-dir", default=None)
    pa.add_argument("--tag", default="")
    pa.add_argument("--partial", action="store_true",
                    help="add the 'partial' reward condition (second run); masks redrawn every epoch")
    args = pa.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    name = "K%d_s%d%s" % (args.k, args.seed, args.tag)
    run_dir = os.path.join(HERE, "output", "runs_partial" if args.partial else "runs", name)
    os.makedirs(run_dir, exist_ok=True)

    _, tr, va, _, _ = ep.load(args.dm_alchemy_src, args.val_file, partial=args.partial,
                              train_mask_seed=1000 + args.seed)
    partial_rows = np.where(tr["cond"] == 3)[0]
    probe_idx = rng.choice(len(tr["cid"]), len(va["cid"]), replace=False)
    tr_probe = {k: v[probe_idx] for k, v in tr.items()}
    model = NodeNet(k=args.k, d=args.d)
    n_params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    cfg = dict(vars(args), n_params=n_params, torch=torch.__version__,
               train_episodes=len(tr["cid"]), val_episodes=len(va["cid"]))
    json.dump(cfg, open(os.path.join(run_dir, "config.json"), "w"), indent=1)
    log = open(os.path.join(run_dir, "metrics.jsonl"), "w")
    t0 = time.time()
    n = len(tr["cid"])
    steps_per_epoch = math.ceil(n / args.bs)
    warm = 200
    step = 0
    stopped = "completed"

    def record(epoch, loss_avg):
        v = evaluate(model, va, participation=True)
        t = evaluate(model, tr_probe)
        v.pop("_stone_node")
        row = {"epoch": epoch, "minutes": round((time.time() - t0) / 60, 2), "train_loss": loss_avg,
               "train_app_exact": t["app_exact"], "val": v}
        log.write(json.dumps(row) + "\n")
        log.flush()
        bc = v["by_condition"]
        print("%s ep %3d %5.1fm loss %.3f | train %.3f | val %.3f (shown %.3f qh %.3f ah %.3f) "
              "rew-right %.2f/%.2f/%.2f | eff %.2f distinct %s" % (
                  name, epoch, row["minutes"], loss_avg or 0.0, t["app_exact"], v["app_exact"],
                  bc["shown"]["app_exact"], bc["query-hidden"]["app_exact"], bc["all-hidden"]["app_exact"],
                  bc["shown"]["rew_right"], bc["query-hidden"]["rew_right"], bc["all-hidden"]["rew_right"],
                  v["participation"]["effective_nodes_overall"],
                  v["participation"]["distinct_nodes_for_8_stones"]), flush=True)
        if "partial_by_kind" in v:
            pk = v["partial_by_kind"]
            print("    partial: app %.3f | visible right %.3f | inferable right %.3f abstain %.3f wrong %.3f"
                  " | unknowable abstain %.3f guessed %.3f" % (
                      bc["partial"]["app_exact"], pk["visible"]["rew_right"],
                      pk["inferable"]["rew_right"], pk["inferable"]["rew_abstain"],
                      pk["inferable"]["rew_wrong"], pk["unknowable"]["rew_right"],
                      pk["unknowable"]["rew_wrong"]), flush=True)

    record(0, None)
    for epoch in range(1, args.epochs + 1):
        if args.partial and epoch > 1:
            ep.resample_partial(tr, partial_rows, rng)   # fresh hidden sets every epoch
        perm = rng.permutation(n)
        tot = 0.0
        for i in range(steps_per_epoch):
            idx = perm[i * args.bs:(i + 1) * args.bs]
            b = to_t(tr, idx)
            # support order is irrelevant to the model (sums over moves); shuffle anyway
            sh = torch.from_numpy(np.argsort(rng.random((len(idx), 16)), 1))
            for key in ("s_src", "s_pot", "s_dst"):
                b[key] = torch.gather(b[key], 1, sh)
            for g in opt.param_groups:
                g["lr"] = args.lr * min(1.0, (step + 1) / warm)
            loss, _ = loss_fn(model(b), b)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tot += loss.item()
            step += 1
        if epoch % args.eval_every == 0 or epoch == args.epochs:
            record(epoch, tot / steps_per_epoch)
        if (time.time() - t0) / 60 > args.max_minutes:
            stopped = "time cap at epoch %d" % epoch
            if epoch % args.eval_every:
                record(epoch, tot / steps_per_epoch)
            break

    # final: participation, node ablation, node x reward level / latent corner
    final = evaluate(model, va, participation=True)
    stone_node = final.pop("_stone_node")
    abl = []
    for k in range(args.k):
        mask = torch.ones(args.k, dtype=torch.bool)
        mask[k] = False
        r = evaluate(model, va, node_mask=mask)
        abl.append({"node": k, "usage_share": final["participation"]["usage_share"][k],
                    "val_app_exact": r["app_exact"],
                    "drop": final["app_exact"] - r["app_exact"],
                    "by_condition": {c: v["app_exact"] for c, v in r["by_condition"].items()},
                    "partial_by_kind": r.get("partial_by_kind")})
    # leak control: same stones and rewards, but each support move's end stone is
    # re-drawn from the other moves' end stones, so the transition structure is destroyed
    ctrl = {k: v.copy() for k, v in va.items()}
    crng = np.random.default_rng(12345)
    for r in range(len(ctrl["cid"])):
        p = crng.permutation(16)
        ctrl["s_dst"][r] = ctrl["s_dst"][r][p]
    c = evaluate(model, ctrl)
    control = {"what": "support end stones permuted across moves (val)",
               "app_exact": c["app_exact"],
               "by_condition": {k: v["app_exact"] for k, v in c["by_condition"].items()}}
    level_tab = np.zeros((args.k, 4), int)
    corner_tab = {}
    for cond, lev, lat, node in stone_node:
        if cond == 0:
            level_tab[node, lev] += 1
            corner_tab.setdefault(str(lat), [0] * args.k)[node] += 1
    final.update({"stopped": stopped, "minutes": round((time.time() - t0) / 60, 2),
                  "ablation": abl, "control_scrambled_moves": control,
                  "node_by_reward_level_shown": level_tab.tolist(),
                  "latent_corner_by_node_shown": corner_tab})
    json.dump(final, open(os.path.join(run_dir, "final.json"), "w"), indent=1)
    if args.ckpt_dir:
        os.makedirs(args.ckpt_dir, exist_ok=True)
        torch.save(model.state_dict(), os.path.join(args.ckpt_dir, name + ".pt"))
    print(name, "done:", stopped, "val app_exact %.4f" % final["app_exact"], flush=True)


if __name__ == "__main__":
    main()
