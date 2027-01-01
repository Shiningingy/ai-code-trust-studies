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

Round 2E (TEACHER_POOL_DESIGN.md): teach arms add the teacher's per-step feedback (all on the facts the step CE
uses: scratch, closure round >= 1, committed during the rounds):
  teach-R   step CE + read loss 0.5 x max(0, log tau - log(premise share + 1e-4)), tau = 0.5 (hinge, review S4), on
            facts with a written direct premise at the commit-round read, and on exam facts at the exam read; + rule
            CE 0.1 (rule_head on the commit readout)
  teach-Rc  teach-R with class-matched NON-premise targets (review M4): per premise f of g, a random fact that is
            not a premise of g, not g, with the same class against g (same stone / same potion / other) and the
            same shown status; drawn from a separate rng, so the data stream is unchanged
  teach-S   ink-S-softmax retrained under this code (the paired baseline, review S8)
  teach-H   step CE + hint: read logits of written direct premises + b, b = 3 -> 0 linearly over batches 0..7500
  teach-RW  no step CE; right -> -log p_k, wrong -> -log(1 - p_k) for the written token k (weight 0.5); check
            head BCE 0.1 (right / wrong of the written token)
  <arm>-left  continuation from <arm>'s checkpoint (--init), answer losses only, --batches 2500, --easy-steps 0,
            data seed = seed + 100
  <arm>-cont  the same continuation with the teacher kept (review S5)
Every 500 batches: gradient norm of each loss term separately (answer = per-event + exam, step, read, rule).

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
from model_ink import ARMS, RULES, build_ink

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
    prem = np.zeros((bs, NF, NF), bool)                       # 2E: prem[b, g, f] = f is a direct premise of g
    rule = np.full((bs, NF), -1, np.int64)                    # 2E: index in RULES of g's derive rule
    for b, (e, c) in enumerate(zip(eps, cut)):
        facts = [(s, p, int(e["table"][p, s])) for s, p in e["events"][:c]]
        clo, cr[b], _ = C.closure_arrays(facts)
        for (s, p), (_o, rl, pr, _r) in clo.items():
            if rl in RULES:
                rule[b, s * 6 + p] = RULES.index(rl)
                for s2, p2 in pr:
                    prem[b, s * 6 + p, s2 * 6 + p2] = True
        for s, p, _o in facts:
            shown[b, s * 6 + p] = True
        exam[b, rng.choice(np.flatnonzero(~shown[b]), 8, replace=False)] = True
    nb["cround"], nb["shown"], nb["exam"] = cr, shown, exam
    nb["prem"], nb["rule"] = prem, rule
    nb["stok"] = np.where(shown, nb["fy"], -1)
    return nb


CLS = np.full((NF, NF), 2)                                    # class of f against g: 0 same stone, 1 same potion, 2 other
_f = np.arange(NF)
CLS[(_f[:, None] % 6) == (_f[None, :] % 6)] = 1
CLS[(_f[:, None] // 6) == (_f[None, :] // 6)] = 0


def control_targets(rng, prem, shown):
    """teach-Rc: per premise of g, a class- and shown-matched non-premise of g (vectorised; a category short of
    candidates falls back to the same shown status, then to any non-premise). Returns (B, Q, Q) bool and the share of
    premise slots left unfilled."""
    eye = np.eye(NF, dtype=bool)[None]
    out = np.zeros_like(prem)
    keys = rng.random(prem.shape)
    sh = shown[:, None, :]

    def fill(cat):
        nonlocal out
        need = (prem & cat).sum(-1) - (out & cat).sum(-1)
        cand = cat & ~prem & ~eye & ~out
        k = np.where(cand, keys, -1.0)
        rank = np.argsort(np.argsort(-k, -1), -1)
        out = out | (cand & (rank < np.maximum(need, 0)[..., None]))

    for c in range(3):                                        # 1: same class and same shown status
        for st in (False, True):
            fill((CLS == c)[None] & (sh == st))
    for st in (False, True):                                  # 2: same shown status, any class
        fill(np.broadcast_to(sh == st, prem.shape))
    fill(np.ones_like(prem))                                  # 3: any non-premise
    return out, 1.0 - out.sum() / max(prem.sum(), 1)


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
    pa.add_argument("--init", default="", help="2E -left: checkpoint to continue from")
    pa.add_argument("--read-w", type=float, default=0.5)
    pa.add_argument("--read-tau", type=float, default=0.5)
    pa.add_argument("--rule-w", type=float, default=0.1)
    pa.add_argument("--check-w", type=float, default=0.1)
    pa.add_argument("--hint-b", type=float, default=3.0)
    pa.add_argument("--hint-end", type=int, default=7500)
    pa.add_argument("--ckpt-every", type=int, default=500, help="3A: full checkpoint (model, optimiser, rng) every N batches")
    pa.add_argument("--resume", action="store_true", help="3A: continue from the tag's full checkpoint if it exists")
    pa.add_argument("--stop-at", default="", help="3A: ISO time; save a full checkpoint and exit (not done) at this time")
    args = pa.parse_args()
    kind = ARMS[args.arm]
    assert ("left_of" in kind) == bool(args.init), "a -left arm needs --init, and only a -left arm takes it"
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
    if args.init:
        model.load_state_dict(torch.load(args.init, map_location=dev))
    opt = torch.optim.Adam(model.parameters(), lr=args.lr)
    cfg = dict(vars(args), kind=kind, n_params=sum(p.numel() for p in model.parameters()), torch=torch.__version__)
    json.dump(cfg, open(os.path.join(run_dir, "config.json"), "w"), indent=1)
    rng = np.random.default_rng(args.seed if args.data_seed is None else args.data_seed)
    ckpt_path = os.path.join(args.cache_dir, args.tag + "_ckpt.pt")
    resumed = args.resume and os.path.exists(ckpt_path)
    log = open(os.path.join(run_dir, "metrics.jsonl"), "a" if resumed else "w")
    snap_at = {int(x) for x in args.snapshot_at.split(",") if x.strip()}
    t0, it = time.time(), 0
    hist = {k: [] for k in ("loss", "ev", "exam", "step", "gnorm", "wround", "steps_n", "read", "rule", "check",
                            "ps_step", "ps_exam", "hint_b", "target_wrong", "ctrl_short")}
    tk = kind.get("teach")
    rng_c = np.random.default_rng(10_000 + args.seed)          # teach-Rc targets only (the data rng is untouched)
    gnorms = []
    wpr = []                                     # writes per round 0..T per sample (training batches)
    if resumed:                                  # 3A: exact continuation (same data stream and optimiser state)
        ck = torch.load(ckpt_path, map_location=dev, weights_only=False)
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["opt"])
        it = ck["it"]
        rng.bit_generator.state = ck["rng"]
        rng_c.bit_generator.state = ck["rng_c"]
        torch.set_rng_state(ck["torch_cpu"].cpu())
        torch.cuda.set_rng_state(ck["torch_cuda"].cpu(), dev)
        gnorms = ck["gnorms"]
        print("resumed %s at batch %d" % (args.tag, it), flush=True)

    def save_ckpt():
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "it": it, "rng": rng.bit_generator.state,
                    "rng_c": rng_c.bit_generator.state, "torch_cpu": torch.get_rng_state(),
                    "torch_cuda": torch.cuda.get_rng_state(dev), "gnorms": gnorms}, ckpt_path + ".tmp")
        os.replace(ckpt_path + ".tmp", ckpt_path)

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
        if "canvas_norm" in pr:
            print("          canvas read norm %.3f (pool %.3f)  marks/ep %.1f  strength %.3f  size %.2f" % (
                pr["canvas_norm"], pr["pool_norm"], pr["marks per episode"], pr["mark strength"] or 0,
                pr["mark size"] or 0), flush=True)
        model.train()

    if not resumed:
        evaluate()
    import datetime as _dt
    stop_at = _dt.datetime.fromisoformat(args.stop_at) if args.stop_at else None
    while it < args.batches:
        if stop_at is not None and _dt.datetime.now() >= stop_at:
            save_ckpt()
            print("stopped at %s, batch %d (resume with --resume)" % (args.stop_at, it), flush=True)
            return
        rf = args.repeat_frac if it < args.easy_steps else 0.0
        nb = make_batch(rng, args.bs, rf)
        bt = {k: torch.from_numpy(v).to(dev) for k, v in nb.items()}
        logits, M = model.write_events(bt, cut=bt["cut"], per_event=True)
        l_ev = C.T51.episode_mean_loss(logits, bt["qy"], bt["qmask"])
        teach = None
        if tk is not None:
            hb = args.hint_b * max(0.0, 1.0 - it / args.hint_end) if tk == "H" else 0.0
            Pt = bt["prem"]
            if tk == "Rc":
                pc, sh = control_targets(rng_c, nb["prem"], nb["shown"])
                Pt = torch.from_numpy(pc).to(dev)
                hist["ctrl_short"].append(sh)
            teach = {"P": Pt, "b": hb}
            hist["hint_b"].append(hb)
        r = model.think(M, bt["fs"], bt["fp"], bt["exam"], bt["shown"], bt["stok"], mode=kind["mode"], ink=kind["ink"],
                        teach=teach)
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
        committed = sel & (r["wround"] >= 1)
        if tk is not None:
            hist["ps_step"].append(float(r["ps_step"][committed & r["pav_step"]].mean()) if (committed & r["pav_step"]).any() else 0.0)
            ex_c = bt["exam"] & r["pav_exam"] & (bt["cround"] >= 1)
            hist["ps_exam"].append(float(r["ps_exam"][ex_c].mean()) if ex_c.any() else 0.0)
        l_read = l_rule = None
        if tk in ("R", "Rc"):
            rs = committed & r["pav_step"]
            ex_c = bt["exam"] & r["pav_exam"] & (bt["cround"] >= 1)
            nl = F.relu(np.log(args.read_tau) - torch.log(torch.cat([r["ps_step"][rs], r["ps_exam"][ex_c]]) + 1e-4))
            l_read = nl.mean() if nl.numel() else torch.zeros((), device=dev)
            tw = teach["P"][rs] & (r["tok"] >= 0)[:, None, :].expand(-1, NF, -1)[rs]
            wrong = (r["tok"] != bt["fy"])[:, None, :].expand(-1, NF, -1)[rs]
            hist["target_wrong"].append(float((tw & wrong).sum()) / max(float(tw.sum()), 1.0))
            rl = committed & (bt["rule"] >= 0)
            l_rule = F.cross_entropy(model.rule_head(r["x_step"][rl]), bt["rule"][rl]) if rl.any() else torch.zeros((), device=dev)
            loss = loss + args.read_w * l_read + args.rule_w * l_rule
            hist["read"].append(l_read.item()); hist["rule"].append(l_rule.item())
        if tk == "RW":
            lp = r["step"].log_softmax(-1)
            k = r["tok"].clamp(min=0)
            lpk = lp.gather(-1, k[..., None])[..., 0]
            right = (r["tok"] == bt["fy"])
            l_rw_all = torch.where(right, -lpk, -torch.log1p(-lpk.exp().clamp(max=1 - 1e-6)))
            l_rw = l_rw_all[committed].mean() if committed.any() else torch.zeros((), device=dev)
            l_chk = F.binary_cross_entropy_with_logits(model.check_head(r["x_step"][committed])[..., 0],
                                                       right[committed].float()) if committed.any() else torch.zeros((), device=dev)
            loss = loss + args.step_w * l_rw + args.check_w * l_chk
            l_step = l_rw
            hist["check"].append(l_chk.item())
        if it % 500 == 0:                                         # per-term gradient norms (review M4)
            params = [q for q in model.parameters() if q.requires_grad]
            row = {"batch": it}
            for nm, term in (("answer", l_ev + l_exam), ("step", l_step if kind["step"] or tk == "RW" else None),
                             ("read", l_read), ("rule", l_rule)):
                if term is not None and term.requires_grad:
                    gs_ = torch.autograd.grad(term, params, retain_graph=True, allow_unused=True)
                    row[nm] = float(torch.sqrt(sum((g_ ** 2).sum() for g_ in gs_ if g_ is not None)))
            gnorms.append(row)
            json.dump(gnorms, open(os.path.join(run_dir, "gnorms.json"), "w"))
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
        if it % args.ckpt_every == 0:
            save_ckpt()
    if it % args.eval_every != 0:
        evaluate()
    torch.save(model.state_dict(), os.path.join(args.cache_dir, args.tag + ".pt"))
    print("done", args.tag, "%.1f min" % ((time.time() - t0) / 60), flush=True)


if __name__ == "__main__":
    main()
