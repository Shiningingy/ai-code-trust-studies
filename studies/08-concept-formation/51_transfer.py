"""Indirect-concept study (INDIRECT_CONCEPT_DESIGN.md): stage 1 pre-training on other worlds, stage 2 short
post-training on Alchemy without rewards. Same networks as stage a (model_tf.build); new data (worlds.py).

Stage pre:  batches cycle over --fams (one family per batch, fixed order); target at step t = outcomes of
            the next --k experiments of the stream (worlds.batch_next); experiments repeat with --repeat-p.
Stage post: Alchemy = worlds cube3, max 20 experiments, no repeats, 4 random questions per step, true outcome
            (worlds.batch_teacher); easy start --repeat-frac for the first --easy-steps batches.
Loss: cross-entropy per target, averaged per episode, then over episodes with a target.
--init-from loads weights only: the optimiser always starts fresh (printed).

Evaluation (every --eval-every batches and at --snapshot-at, plus batch 0 and the end):
  alchemy  new probe set: 300 Alchemy episodes without rewards (data.make_episode, reward_cond none, seed 778),
           48 questions after the last event; groups from the exact oracle: shown / inferred / open (expected
           accuracy under the oracle's distribution); inferred split by derive.py rule (ELIM = no rule) and
           by the stage-a lookup solver (27_lookup_solver.py rules L0-L2): lookup-unclosed = inferred and not
           closed by those rules. Answers = argmax over all 24 stone tokens.
  next     (stage pre) held-out batches per family: accuracy on next-experiment targets, new pairs vs repeats.
  gate     (stage pre, cube families) held-out 2- / 4-cube episodes, all questions after the last event,
           accuracy per derive.py rule (generalised to n-cubes) and the 'stays' answer per rule.

usage: python 51_transfer.py --stage pre --fams cube2,cube4 --tag Pcube_s0 --seed 0 --batches 40000 --device cuda:1
       python 51_transfer.py --stage post --init-from E:/alchemy-s08/transfer/Pcube_s0.pt --tag Pcube_s0_post ...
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
import derive
import oracle as orc
import worlds as Wd
from model_tf import build

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- lookup solver (copied from 27_lookup_solver.py)
def close_rules(facts, level=2):
    known = {(s, p): o for s, p, o in facts}
    changed = True
    while changed:
        changed = False
        new = {}
        moves = [(s, p, o) for (s, p), o in known.items() if o != s]
        for s, p, o in moves:
            new[(o, p)] = o
        if level >= 2:
            partner = {}
            for s, p, o in moves:
                for s2, q, o2 in moves:
                    if s2 == o and o2 == s and q != p:
                        partner[p] = q; partner[q] = p
            for s, p, o in moves:
                q = partner.get(p)
                if q is not None:
                    new[(o, q)] = s
                    new[(s, q)] = s
        for k, v in new.items():
            if k not in known:
                known[k] = v
                changed = True
    return known


# ---------------------------------------------------------------- probe set (Alchemy, no rewards)
def world_key(e):
    return (tuple(e["sigma"]), tuple(e["pmap"]), tuple(e["st"]), tuple(e["pt"]), tuple(e["events"]))


def build_probe(path, n=300, seed=778):
    if os.path.exists(path):
        blob = pickle.load(open(path, "rb"))
        g = np.random.default_rng(seed)
        keys = [world_key(D.make_episode(g, reward_cond="none")) for _ in range(n)]
        assert blob["keys"] == keys, "probe cache does not match its generator: delete " + path
        return blob
    g = np.random.default_rng(seed)
    eps = [D.make_episode(g, reward_cond="none") for _ in range(n)]
    W = orc.Worlds()
    labs = []
    for e in eps:
        b = orc.Belief(W)
        for k, s, p in e["events"]:
            b.add_experiment(s, p, orc.outcome(e["sigma"], e["pmap"], s, p))
        labs.append(b.outcome_probs())
    del W
    rows = []                                    # per episode, per question: (group list, truth stone index)
    for e, lab in zip(eps, labs):
        facts = [(s, p, orc.outcome(e["sigma"], e["pmap"], s, p)) for k, s, p in e["events"]]
        shown = {(s, p) for s, p, _ in facts}
        clo = derive.closure(facts)
        look = close_rules(facts)
        r = []
        for x in range(48):
            s, p = x // 6, x % 6
            if (s, p) in shown:
                gs = ["shown"]
            elif lab[x].max() > 0.999:
                gs = ["inferred", "inf: " + (clo[(s, p)][1] if (s, p) in clo else "ELIM")]
                if (s, p) not in look:
                    gs.append("lookup-unclosed")
            else:
                gs = ["open"]
            r.append(gs)
        rows.append(r)
    blob = {"keys": [world_key(e) for e in eps], "eps": eps, "labs": labs, "rows": rows}
    pickle.dump(blob, open(path, "wb"))
    return blob


def probe_batch(eps):
    n = len(eps)
    T = max(1, max(len(e["events"]) for e in eps))
    bt = {k: np.zeros((n, T), np.int64) for k in ("a", "b", "c")}
    bt["typ"] = np.full((n, T), D.EV_PAD)
    s, p = np.repeat(np.arange(8), 6), np.tile(np.arange(6), 8)
    bt["qs"] = np.zeros((n, T + 1, 48), np.int64)
    bt["qp"] = np.zeros((n, T + 1, 48), np.int64)
    for i, e in enumerate(eps):
        L = len(e["events"])
        if L:
            bt["typ"][i, :L], bt["a"][i, :L], bt["b"][i, :L], bt["c"][i, :L] = D.encode(e)
        bt["qs"][i] = e["st"][s]
        bt["qp"][i] = e["pt"][p]
    return bt


GROUPS = ["shown", "inferred", "open", "lookup-unclosed"] + ["inf: " + r for r in derive.RULES[1:]] + ["inf: ELIM"]


@torch.no_grad()
def eval_alchemy(model, probe, dev, chunk=100):
    model.eval()
    acc = {g: [0.0, 0] for g in GROUPS}
    unname = {g: 0 for g in GROUPS}             # answer stone never appears in the episode: no one can name it
    eps = probe["eps"]
    for a in range(0, len(eps), chunk):
        ch = eps[a:a + chunk]
        bt = {k: torch.from_numpy(v).to(dev) for k, v in probe_batch(ch).items()}
        ans = model(bt)["logits"].argmax(-1).cpu().numpy()          # (n, T+1, 48)
        for j, e in enumerate(ch):
            L = len(e["events"])
            lab, rows = probe["labs"][a + j], probe["rows"][a + j]
            tok2idx = {int(t): k for k, t in enumerate(e["st"])}
            seen = {s for _, s, _ in e["events"]} | {orc.outcome(e["sigma"], e["pmap"], s, p) for _, s, p in e["events"]}
            for x in range(48):
                pred = int(ans[j, L, x])
                for gname in rows[x]:
                    if gname == "open":
                        ok = float(lab[x][tok2idx[pred]]) if pred in tok2idx else 0.0
                    else:
                        ok = float(tok2idx.get(pred, -1) == int(lab[x].argmax()))
                    acc[gname][0] += ok
                    acc[gname][1] += 1
                    top = int(lab[x].argmax())
                    unname[gname] += int(top not in seen and top != x // 6)
    model.train()
    counts = {g: v[1] for g, v in acc.items()}
    counts.update({"unnameable: " + g: v for g, v in unname.items()})
    return {g: (v[0] / v[1] if v[1] else None) for g, v in acc.items()}, counts


@torch.no_grad()
def eval_next(model, fams, dev, n=256, seed=999):
    model.eval()
    res = {}
    for fam in fams:
        g = np.random.default_rng([seed, sum(map(ord, fam))])
        nb, eps = Wd.batch_next(g, fam, n, k=1, repeat_p=0.3)
        bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        pred = model(bt)["logits"].argmax(-1).cpu().numpy()[..., 0]
        new_ok = new_n = rep_ok = rep_n = 0
        for i, e in enumerate(eps):
            for t, ev in enumerate(e["events"]):
                ok = int(pred[i, t] == nb["qy"][i, t, 0])
                if ev in e["events"][:t]:
                    rep_ok += ok; rep_n += 1
                else:
                    new_ok += ok; new_n += 1
        res[fam] = {"new": new_ok / max(new_n, 1), "repeat": rep_ok / max(rep_n, 1)}
    model.train()
    return res


@torch.no_grad()
def eval_gate(model, dev, n=200, seed=4242):
    """Held-out 2- and 4-cube episodes: accuracy per derive rule on all questions after the last event."""
    model.eval()
    res = {}
    for fam, ns, na in (("cube2", 4, 4), ("cube4", 16, 8)):
        g = np.random.default_rng([seed, ns])
        eps = [Wd.make_episode(g, fam, share=0.4) for _ in range(n)]
        T = max(1, max(len(e["events"]) for e in eps))
        Q = ns * na
        bt = {"typ": np.full((n, T), D.EV_PAD), "a": np.zeros((n, T), np.int64), "b": np.zeros((n, T), np.int64),
              "c": np.zeros((n, T), np.int64), "qs": np.zeros((n, T + 1, Q), np.int64),
              "qp": np.zeros((n, T + 1, Q), np.int64)}
        ss, pp = np.repeat(np.arange(ns), na), np.tile(np.arange(na), ns)
        for i, e in enumerate(eps):
            L = len(e["events"])
            if L:
                bt["typ"][i, :L], bt["a"][i, :L], bt["b"][i, :L], bt["c"][i, :L] = Wd.encode(e)
            bt["qs"][i] = e["st"][ss]
            bt["qp"][i] = e["pt"][pp]
        out = {}
        for a in range(0, n, 50):
            sub = {k: torch.from_numpy(v[a:a + 50]).to(dev) for k, v in bt.items()}
            out[a] = model(sub)["logits"].argmax(-1).cpu().numpy()
        acc, stay = {}, {}
        for i, e in enumerate(eps):
            ans = out[(i // 50) * 50][i % 50, len(e["events"])]
            facts = [(s, p, int(e["table"][p, s])) for s, p in e["events"]]
            clo = derive.closure(facts, n_s=ns, n_a=na)
            for (s, p), (o, rule, _, _) in clo.items():
                x = s * na + p
                a_ = acc.setdefault(rule, [0, 0])
                a_[0] += int(ans[x] == e["st"][o]); a_[1] += 1
                b_ = stay.setdefault(rule, [0, 0])
                b_[0] += int(o == s); b_[1] += 1
        res[fam] = {r: {"acc": v[0] / v[1], "stays": stay[r][0] / stay[r][1], "n": v[1]} for r, v in acc.items()}
    model.train()
    return res


def episode_mean_loss(logits, qy, qmask):
    ce = F.cross_entropy(logits.flatten(0, -2), qy.flatten(), reduction="none").view(qy.shape)
    m = qmask.float()
    per_ep = (ce * m).flatten(1).sum(1)
    cnt = m.flatten(1).sum(1)
    has = cnt > 0
    return (per_ep[has] / cnt[has]).mean()


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--stage", required=True, choices=("pre", "post"))
    pa.add_argument("--fams", default="cube2,cube4")
    pa.add_argument("--arch", default="fw-delta-h3")
    pa.add_argument("--k", type=int, default=4)
    pa.add_argument("--repeat-p", type=float, default=0.3)
    pa.add_argument("--repeat-frac", type=float, default=0.5)
    pa.add_argument("--easy-steps", type=int, default=500)
    pa.add_argument("--bs", type=int, default=128)
    pa.add_argument("--lr", type=float, default=1e-3)
    pa.add_argument("--seed", type=int, default=0)
    pa.add_argument("--data-seed", type=int, default=None)
    pa.add_argument("--batches", type=int, required=True)
    pa.add_argument("--eval-every", type=int, default=1000)
    pa.add_argument("--snapshot-at", default="")
    pa.add_argument("--init-from", default=None)
    pa.add_argument("--device", default="cpu")
    pa.add_argument("--threads", type=int, default=4)
    pa.add_argument("--tag", required=True)
    pa.add_argument("--cache-dir", default="E:/alchemy-s08/transfer")
    pa.add_argument("--no-gate", action="store_true")
    args = pa.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    dev = torch.device(args.device)
    run_dir = os.path.join(HERE, "output", "stage_a", "transfer", args.tag)
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(args.cache_dir, exist_ok=True)
    probe = build_probe(os.path.join(args.cache_dir, "probe_norew_300.pkl"))
    fams = args.fams.split(",")

    model = build(args.arch).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    if args.init_from:
        model.load_state_dict(torch.load(args.init_from, map_location=dev))
        print("weights from %s; optimiser state FRESH (not loaded)" % args.init_from, flush=True)
    cfg = dict(vars(args), n_params=sum(p.numel() for p in model.parameters()), torch=torch.__version__)
    json.dump(cfg, open(os.path.join(run_dir, "config.json"), "w"), indent=1)
    log = open(os.path.join(run_dir, "metrics.jsonl"), "w")
    rng = np.random.default_rng(args.seed if args.data_seed is None else args.data_seed)
    snap_at = {int(x) for x in args.snapshot_at.split(",") if x.strip()}
    t0, it, run_loss, n_targets, n_events = time.time(), 0, [], 0, 0

    def evaluate(final=False):
        row = {"batch": it, "minutes": round((time.time() - t0) / 60, 2),
               "train_loss": float(np.mean(run_loss[-200:])) if run_loss else None,
               "targets_seen": n_targets, "events_seen": n_events}
        row["alchemy"], counts = eval_alchemy(model, probe, dev)
        if it == 0:
            row["alchemy_counts"] = counts
        if args.stage == "pre":
            row["next"] = eval_next(model, fams, dev)
            if not args.no_gate and (final or it % 10000 == 0):
                row["gate"] = eval_gate(model, dev)
        log.write(json.dumps(row) + "\n")
        log.flush()
        al = row["alchemy"]
        print("batch %6d %6.1fm loss %.3f | alchemy shown %.3f inferred %.3f lookup-unclosed %.3f ELIM %.3f open %.3f%s"
              % (it, row["minutes"], row["train_loss"] or 0, al["shown"], al["inferred"], al["lookup-unclosed"],
                 al["inf: ELIM"], al["open"],
                 "" if args.stage == "post" else " | next " + " ".join("%s %.3f/%.3f" % (f, v["new"], v["repeat"])
                                                                       for f, v in row["next"].items())),
              flush=True)

    evaluate()
    while it < args.batches:
        if args.stage == "pre":
            fam = fams[it % len(fams)]
            nb, eps = Wd.batch_next(rng, fam, args.bs, k=args.k, repeat_p=args.repeat_p)
        else:
            rf = args.repeat_frac if it < args.easy_steps else 0.0
            nb, eps = Wd.batch_teacher(rng, "cube3", args.bs, n_query=4, max_exp=D.MAX_EXP, repeat_frac=rf)
        bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        logits = model(bt)["logits"]
        loss = episode_mean_loss(logits, bt["qy"], bt["qmask"])
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        run_loss.append(loss.item())
        n_targets += int(nb["qmask"].sum())
        n_events += int((nb["typ"] != D.EV_PAD).sum())
        it += 1
        if it in snap_at:
            torch.save(model.state_dict(), os.path.join(args.cache_dir, "%s_b%06d.pt" % (args.tag, it)))
        if it % args.eval_every == 0 or it in snap_at:
            evaluate(final=(it == args.batches))
            torch.save(model.state_dict(), os.path.join(args.cache_dir, args.tag + ".pt"))
    if it % args.eval_every != 0 and it not in snap_at:
        evaluate(final=True)
    torch.save(model.state_dict(), os.path.join(args.cache_dir, args.tag + ".pt"))
    print("done", args.tag, flush=True)


if __name__ == "__main__":
    main()
