"""Round 2E tests (TEACHER_POOL_DESIGN.md): what the teacher left behind. Inference only, probe_norew_300, the same
rows as 58 (ink_common.build_rows seed 0). No hint at test (measure mode: b = 0, no loss).

T14a premise share of the read (null left out, mean over hops and heads, renormalised over the entries; the
     quantity teach-R's read loss trains), on probe facts with closure depth >= 1 and at least one written direct
     premise: at the commit round of written scratch facts, and at the exam read of scored exam facts. Floor: the
     share of the written entries that are premises (uniform read), on the same facts.
T14b AUROC for right vs wrong exam answers (scored, depth >= 1 and >= 2): raw confidence (max probability); the
     check head's P(right) (arms with one); and a post-hoc logistic head on the detached exam readout, fitted on
     the even probe episodes and tested on the odd ones (review S6: the baseline for teach-RW's check head is this
     head on teach-S). Check-head and post-hoc AUROC are also given on the odd episodes alone.
T15  chain effect (TEACHER_POOL_DESIGN.md draft 2, primary 1), big probe (2000 episodes, seed 991): every (g, m, p),
     g a scored exam fact at closure depth >= 2, m a direct premise of g (not shown, written at round >= 1), p a
     direct premise of m (not shown, written at round >= 1 and before m), p not a direct premise of g and not g.
     Write rounds frozen to the clean run. Conditions: p -> a wrong stone (m free); the same with m frozen at its
     clean token AND clean beta (code review must-fix 1: beta enters every read as log beta); control: a written non-shown entry of p's round outside g's derivation tree -> a wrong stone.
     Per item: answer changed, and the drop in the probability of the clean answer. Corruption choices are drawn
     from an rng seeded by the item key, so arms share them where their clean tokens agree. Per-item arrays with
     keys "episode_g_m_p" -> tests_teach/t15_<tag>.npz.

usage: python 63_teach_tests.py --only teach-R_s0,...  (writes output/stage_a/ink/tests_teach/tests_teach.json)
"""
import argparse
import importlib.util
import json
import os
import time

import numpy as np
import torch

import pool_common as C
import ink_common as IC

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output", "stage_a", "ink", "tests_teach")
NF = C.NF
_s = importlib.util.spec_from_file_location("t58", os.path.join(HERE, "58_ink_tests.py"))
T58 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T58)
_s6 = importlib.util.spec_from_file_location("t60", os.path.join(HERE, "60_slice_tests.py"))
T60 = importlib.util.module_from_spec(_s6)
_s6.loader.exec_module(T60)


def prem_matrix(info):
    P = np.zeros((NF, NF), bool)
    for (s, p), (_o, rl, pr, _r) in info["clo"].items():
        if rl != "SEEN":
            for s2, p2 in pr:
                P[s * 6 + p, s2 * 6 + p2] = True
    return P


@torch.no_grad()
def run(model, kind, eps, infos, rows, dev, chunk=256):
    model.eval()
    out = {k: [] for k in ("ps_step", "pav_step", "ps_exam", "pav_exam", "floor_exam", "floor_step", "wround", "exam_p",
                           "chk", "x", "chk_step", "conf_step", "tok")}
    for a in range(0, len(rows), chunk):
        ch = rows[a:a + chunk]
        bt, exam, shown, stok = IC.row_tensors(eps, infos, ch, dev)
        P = torch.from_numpy(np.stack([prem_matrix(infos[i]) for i, _, _ in ch])).to(dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"],
                        teach={"P": P, "b": 0.0, "measure": True})
        written = r["wround"] >= 0
        pw = P & written[:, None, :] & ~torch.eye(NF, dtype=torch.bool, device=dev)[None]
        navail = (written[:, None, :] & ~torch.eye(NF, dtype=torch.bool, device=dev)[None]).sum(-1).clamp(min=1)
        out["floor_exam"].append((pw.sum(-1).float() / navail.float()).cpu().numpy())
        wr_ = r["wround"]                                             # commit-round floor (code review 4)
        before = (wr_[:, None, :] >= 0) & (wr_[:, None, :] < wr_[:, :, None]) & ~torch.eye(NF, dtype=torch.bool, device=dev)[None]
        out["floor_step"].append(((P & before).sum(-1).float() / before.sum(-1).clamp(min=1).float()).cpu().numpy())
        out["conf_step"].append(r["top_p"][..., 0].cpu().numpy())
        out["tok"].append(r["tok"].cpu().numpy())
        for k in ("ps_step", "pav_step", "ps_exam", "pav_exam", "wround"):
            out[k].append(r[k].cpu().numpy())
        out["exam_p"].append(r["exam"].float().softmax(-1).cpu().numpy())
        out["x"].append(r["x_exam"].float().cpu().numpy())
        if hasattr(model, "check_head"):
            out["chk"].append(torch.sigmoid(model.check_head(r["x_exam"])[..., 0]).cpu().numpy())
            out["chk_step"].append(torch.sigmoid(model.check_head(r["x_step"])[..., 0]).cpu().numpy())
    return {k: np.concatenate(v) for k, v in out.items() if v}


def auroc(score, ok):
    pos, neg = score[ok], score[~ok]
    if len(pos) == 0 or len(neg) == 0:
        return None
    return float(T58.auroc(pos, neg))


def t14(model, kind, eps, infos, rows, dev):
    r = run(model, kind, eps, infos, rows, dev)
    res = {}
    # step: written scratch facts (round >= 1) with depth >= 1 and a premise written before their commit round
    ps, fl, sconf, schk, sok = [], [], [], [], []
    for j, (i, ex, sc) in enumerate(rows):
        cr = infos[i]["cr"]
        m = (r["wround"][j] >= 1) & (cr >= 1) & r["pav_step"][j]
        ps.append(r["ps_step"][j][m])
        fl.append(r["floor_step"][j][m])
        w = r["wround"][j] >= 1                                       # written scratch steps
        sconf.append(r["conf_step"][j][w])
        sok.append(r["tok"][j][w] == infos[i]["tok"][w])
        if "chk_step" in r:
            schk.append(r["chk_step"][j][w])
    ps = np.concatenate(ps)
    res["step premise share"] = float(ps.mean()) if ps.size else None
    res["step premise floor (uniform)"] = float(np.concatenate(fl).mean()) if ps.size else None
    res["step n"] = int(ps.size)
    sconf, sok = np.concatenate(sconf), np.concatenate(sok)
    res["steps: n / n wrong"] = [int(sok.size), int((~sok).sum())]
    res["AUROC conf steps"] = auroc(sconf, sok)
    if schk:
        res["AUROC check steps"] = auroc(np.concatenate(schk), sok)
    ex_ps, ex_fl, conf, chk, right, dep, xs, odd = [], [], [], [], [], [], [], []
    for j, (i, ex, sc) in enumerate(rows):
        cr = infos[i]["cr"][ex]
        keep = sc & (cr >= 1)
        ans = r["exam_p"][j, ex].argmax(-1)
        ok = ans == infos[i]["tok"][ex]
        pav = r["pav_exam"][j, ex]
        ex_ps.append(r["ps_exam"][j, ex][keep & pav])
        ex_fl.append(r["floor_exam"][j, ex][keep & pav])
        conf.append(r["exam_p"][j, ex].max(-1)[keep])
        right.append(ok[keep])
        dep.append(cr[keep])
        xs.append(r["x"][j, ex][keep])
        odd.append(np.full(int(keep.sum()), i % 2 == 1))
        if "chk" in r:
            chk.append(r["chk"][j, ex][keep])
    ex_ps, ex_fl = np.concatenate(ex_ps), np.concatenate(ex_fl)
    res["exam premise share"] = float(ex_ps.mean())
    res["exam premise floor (uniform)"] = float(ex_fl.mean())
    res["exam n"] = int(ex_ps.size)
    conf, right, dep = np.concatenate(conf), np.concatenate(right), np.concatenate(dep)
    xs, odd = np.concatenate(xs), np.concatenate(odd)
    post = posthoc(xs, right, ~odd, np.concatenate([np.full(int(m_.sum()), i) for i, m_ in
                                                    ((rows[j][0], rows[j][2] & (infos[rows[j][0]]["cr"][rows[j][1]] >= 1))
                                                     for j in range(len(rows)))]))
    res["exam: n / n wrong (all, odd)"] = [int(right.size), int((~right).sum()), int((~right[odd]).sum())]
    for nm, m in (("depth>=1", dep >= 1), ("depth>=2", dep >= 2)):
        res["AUROC conf " + nm] = auroc(conf[m], right[m])
        res["AUROC conf odd " + nm] = auroc(conf[m & odd], right[m & odd])
        res["AUROC posthoc odd " + nm] = auroc(post[m & odd], right[m & odd])
        if chk:
            ck = np.concatenate(chk)
            res["AUROC check " + nm] = auroc(ck[m], right[m])
            res["AUROC check odd " + nm] = auroc(ck[m & odd], right[m & odd])
    return res


def _fit_lin(X, Y, fm, l2, steps=500):
    torch.manual_seed(0)
    lin = torch.nn.Linear(X.shape[1], 1)
    opt = torch.optim.Adam(lin.parameters(), lr=0.01)
    for _ in range(steps):
        opt.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(lin(X[fm])[:, 0], Y[fm]) + l2 * (lin.weight ** 2).sum()
        loss.backward()
        opt.step()
    return lin


def posthoc(x, y, fit, ep, grid=(1e-3, 1e-2, 1e-1, 1.0, 10.0)):
    """Logistic head on standardised readouts, fitted on the rows in `fit`; L2 chosen by 3-fold cross-validation over
    episodes within the fit rows (code review 2: a fixed small L2 overfits ~50 wrong answers with 128 features)."""
    mu, sd = x[fit].mean(0), x[fit].std(0) + 1e-6
    X = torch.from_numpy((x - mu) / sd).float()
    Y = torch.from_numpy(y.astype(np.float32))
    fold = ep % 3
    best, best_auc = grid[0], -1.0
    for l2 in grid:
        aucs = []
        for f_ in range(3):
            tr = torch.from_numpy(fit & (fold != f_))
            te = fit & (fold == f_)
            lin = _fit_lin(X, Y, tr, l2)
            with torch.no_grad():
                sc = lin(X)[:, 0].numpy()
            a_ = auroc(sc[te], y[te])
            if a_ is not None:
                aucs.append(a_)
        if aucs and np.mean(aucs) > best_auc:
            best, best_auc = l2, float(np.mean(aucs))
    lin = _fit_lin(X, Y, torch.from_numpy(fit), best)
    with torch.no_grad():
        return lin(X)[:, 0].numpy()


def t15(model, kind, eps, infos, rows, dev):
    clean = IC.run_rows(model, eps, infos, rows, dev, kind)
    wr, tok = clean["wround"], clean["tok"]
    items = []
    for j, (i, ex, sc) in enumerate(rows):
        inf = infos[i]
        for q, g in enumerate(ex):
            if not sc[q] or inf["cr"][g] < 2:
                continue
            dg = set(T60.prem_of(inf, g))
            for m in sorted(dg):
                if inf["shown"][m] or wr[j, m] < 1:
                    continue
                for p in sorted(set(T60.prem_of(inf, m))):
                    if p in dg or p == g or inf["shown"][p] or not (1 <= wr[j, p] < wr[j, m]):
                        continue
                    items.append((j, q, int(g), int(m), int(p)))
    n = len(items)
    out = {"n": n}
    if not n:
        return out, None
    base = np.array([it[0] for it in items])
    qs = np.array([it[1] for it in items])
    rr = [rows[k] for k in base]
    ovr = wr[base].astype(np.int64)
    p_clean = clean["exam_p"][base, np.array([it[2] for it in items])]          # (n, S)
    ans0 = p_clean.argmax(-1)
    keys = np.array(["%d_%d_%d_%d" % (rows[it[0]][0], it[2], it[3], it[4]) for it in items])
    ov = {k: np.full((n, NF), -1) for k in ("p free", "p frozen", "p ctrl")}
    ovb = np.full((n, NF), -1.0)                                      # "m frozen": m's clean beta too (code review 1)
    has_c = np.zeros(n, bool)
    for k_, (j, q, g, m, p) in enumerate(items):
        i = rows[j][0]
        e = eps[i]
        rng = np.random.default_rng([i, g, m, p])
        tree_g = set(np.flatnonzero(infos[i]["S"][g]).tolist()) | {g}
        ov["p free"][k_, p] = T58.wrong_stone(rng, e, tok[j, p])
        ov["p frozen"][k_, p] = ov["p free"][k_, p]
        ov["p frozen"][k_, m] = tok[j, m]
        ovb[k_, m] = clean["beta"][j, m]
        cands = [c for c in np.flatnonzero(wr[j] == wr[j, p]) if c not in tree_g and not infos[i]["shown"][c]]
        if cands:
            c = int(rng.choice(cands))
            ov["p ctrl"][k_, c] = T58.wrong_stone(rng, e, tok[j, c])
            has_c[k_] = True
    arr = {"key": keys, "episode": np.array([rows[it[0]][0] for it in items]), "ctrl valid": has_c,
           "depth": np.array([infos[rows[it[0]][0]]["cr"][it[2]] for it in items])}
    for key, o in ov.items():
        res = IC.run_rows(model, eps, infos, rr, dev, kind, ov_tok=o, ov_round=ovr,
                          ov_beta=ovb if key == "p frozen" else None)
        pc = res["exam_p"][np.arange(n), np.array([it[2] for it in items])]
        arr["changed " + key] = (pc.argmax(-1) != ans0).astype(np.int8)
        arr["drop " + key] = (p_clean[np.arange(n), ans0] - pc[np.arange(n), ans0]).astype(np.float32)
    for k in ("p free", "p frozen", "p ctrl"):
        msk = has_c if k == "p ctrl" else np.ones(n, bool)
        out["changed " + k] = float(arr["changed " + k][msk].mean())
        out["drop " + k] = float(arr["drop " + k][msk].mean())
    out["chain (drop free - frozen)"] = out["drop p free"] - out["drop p frozen"]
    out["chain (changed free - frozen)"] = out["changed p free"] - out["changed p frozen"]
    out["over ctrl (drop, valid items)"] = float((arr["drop p free"] - arr["drop p ctrl"])[has_c].mean())
    out["n ctrl valid"] = int(has_c.sum())
    return out, arr


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--only", required=True)
    pa.add_argument("--snap", action="store_true")
    pa.add_argument("--out", default=OUT)
    pa.add_argument("--no-t15", action="store_true")
    args = pa.parse_args()
    os.makedirs(args.out, exist_ok=True)
    dev = torch.device(args.device)
    probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
    eps = probe["eps"]
    infos = [IC.episode_info(e) for e in eps]
    rows = IC.build_rows(infos, seed=0)
    if not args.no_t15:
        epsB = T58.big_probe()
        infB = [IC.episode_info(e) for e in epsB]
        rowsB = IC.build_rows(infB, seed=0)
    snap_name = ("_snap%s" % os.environ.get("INK_SNAP", "5000")) if args.snap else ""
    path = os.path.join(args.out, "tests_teach%s.json" % snap_name)
    res = json.load(open(path)) if os.path.exists(path) else {}
    for tag in [t for t in args.only.split(",") if t]:
        t0 = time.time()
        model, kind = T58.load(tag, dev, snap=args.snap)
        res[tag] = {"T14": t14(model, kind, eps, infos, rows, dev)}
        if not args.no_t15:
            res[tag]["T15"], arr = t15(model, kind, epsB, infB, rowsB, dev)
            if arr is not None:
                np.savez_compressed(os.path.join(args.out, "t15_%s%s.npz" % (tag, snap_name)), **arr)
        json.dump(res, open(path, "w"), indent=1, default=float)
        print(tag, "%.0fs" % (time.time() - t0), res[tag]["T14"], flush=True)


if __name__ == "__main__":
    main()
