"""Round 2C helpers: the test-time exam split, batched runs of InkPool.think on probe episodes, evaluation.

Test split (STEP_POOL_DESIGN.md): per episode the non-shown facts are split into groups of 8 (fixed seed); a short
last group is filled up with facts already examined (not scored), so every pass has 8 exam facts as in training.
"""
import numpy as np
import torch

import oracle as orc
import pool_common as C

NF, FS, FP = C.NF, C.FS_IDX, C.FP_IDX


def episode_info(e):
    facts = C.probe_facts(e)
    clo, cr, cv = C.closure_arrays(facts)
    truth = C.probe_truth(e)
    shown = np.zeros(NF, bool)
    for s, p, o in facts:
        shown[s * 6 + p] = True
    return dict(facts=facts, clo=clo, cr=cr, S=C.steps_matrix(clo), truth=truth, tok=e["st"][truth], shown=shown)


def build_rows(infos, seed=0):
    """Returns list of (episode index, exam idx (8,), scored (8,) bool)."""
    rng = np.random.default_rng(seed)
    rows = []
    for i, inf in enumerate(infos):
        ns = rng.permutation(np.flatnonzero(~inf["shown"]))
        groups = [ns[a:a + 8] for a in range(0, len(ns), 8)]
        if len(groups[-1]) < 8:
            short = groups[-1]
            fill = rng.choice(np.setdiff1d(ns, short), 8 - len(short), replace=False)
            rows.append((i, np.concatenate([short, fill]), np.r_[np.ones(len(short), bool), np.zeros(len(fill), bool)]))
            groups = groups[:-1]
        for g in groups:
            rows.append((i, g, np.ones(8, bool)))
    return rows


def row_tensors(eps, infos, rows, dev):
    idx = [r[0] for r in rows]
    bt = C.probe_tensors([eps[i] for i in idx], dev)
    B = len(rows)
    exam = np.zeros((B, NF), bool)
    shown = np.stack([infos[i]["shown"] for i in idx])
    stok = np.stack([np.where(infos[i]["shown"], infos[i]["tok"], -1) for i in idx])
    for j, r in enumerate(rows):
        exam[j, r[1]] = True
    return bt, torch.from_numpy(exam).to(dev), torch.from_numpy(shown).to(dev), torch.from_numpy(stok).to(dev)


@torch.no_grad()
def run_rows(model, eps, infos, rows, dev, kind, chunk=256, ov_tok=None, ov_round=None, no_ink=False, want=False,
             ov_beta=None):
    """kind: dict with mode, ink. ov_tok / ov_round: numpy (len(rows), 48) or None. Returns numpy dict: exam_p
    (n, 48, S) probabilities, step_tok, tok, wround, top_tok, top_p, beta; weights (n, 48 g, 48 f) exam-read gate weight summed over hops and heads, if want."""
    model.eval()
    out = {}
    for a in range(0, len(rows), chunk):
        ch = rows[a:a + chunk]
        bt, exam, shown, stok = row_tensors(eps, infos, ch, dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        kw = {}
        if ov_tok is not None:
            kw["ov_tok"] = torch.from_numpy(ov_tok[a:a + chunk]).to(dev)
        if ov_round is not None:
            kw["ov_round"] = torch.from_numpy(ov_round[a:a + chunk]).to(dev)
        if ov_beta is not None:                                              # 2E T15: frozen beta (-1 = off)
            kw["ov_beta"] = torch.from_numpy(ov_beta[a:a + chunk]).float().to(dev)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"],
                        no_ink=no_ink, want=want, **kw)
        part = {"exam_p": r["exam"].float().softmax(-1), "step_tok": r["step"].argmax(-1), "tok": r["tok"],
                "wround": r["wround"], "top_tok": r["top_tok"], "top_p": r["top_p"], "beta": r["beta"]}
        if want:
            part["weights"] = torch.stack(r["weights"], 1).sum((1, 2))         # (B, g, f) summed over hops, heads
        for k in ("mark_pos", "mark_ink", "mark_size", "mark_str", "mark_round", "canvas"):   # round 3A canvas
            if k in r:
                part[k] = r[k]
        for k in ("canvas_norm", "pool_norm"):
            if isinstance(r.get(k), float):
                part[k] = torch.tensor([r[k]] * len(ch))
        for k, v in part.items():
            out.setdefault(k, []).append(v.cpu().numpy())
    return {k: np.concatenate(v) for k, v in out.items()}


def exam_correct(res, infos, rows):
    """(n, 8) bool right, (n, 8) scored mask, (n, 8) closure round, fact idx."""
    n = len(rows)
    right = np.zeros((n, 8), bool)
    sc = np.zeros((n, 8), bool)
    cr = np.zeros((n, 8), int)
    fidx = np.zeros((n, 8), int)
    for j, (i, ex, scored) in enumerate(rows):
        ans = res["exam_p"][j, ex].argmax(-1)
        right[j] = ans == infos[i]["tok"][ex]
        sc[j] = scored
        cr[j] = infos[i]["cr"][ex]
        fidx[j] = ex
    return right, sc, cr, fidx


def eval_exam(model, eps, infos, rows, dev, kind, rows_group=None, no_ink=False):
    """Exam accuracy by closure-depth group (and the T51 groups if rows_group given: per-episode list of group
    lists, as probe['rows'])."""
    res = run_rows(model, eps, infos, rows, dev, kind, no_ink=no_ink)
    right, sc, cr, fidx = exam_correct(res, infos, rows)
    out = {"n": int(sc.sum())}
    for k in ("canvas_norm", "pool_norm"):                                   # round 3A canvas
        if k in res:
            out[k] = float(res[k].mean())
    if "mark_round" in res:
        mk = res["mark_round"] >= 0
        out["marks per episode"] = float(mk.sum(1).mean())
        out["mark strength"] = float(res["mark_str"][..., 0][mk].mean()) if mk.any() else None
        out["mark size"] = float(res["mark_size"][..., 0][mk].mean()) if mk.any() else None
    m = sc & (cr >= 1)
    out["inferred(derive)"] = float(right[m].mean())
    for name, sel in (("depth>=2", cr >= 2), ("depth>=3", cr >= 3), ("depth1", cr == 1), ("depth2", cr == 2),
                      ("depth3", cr == 3), ("depth4+", cr >= 4), ("unreached", cr < 0)):
        mm = sc & sel
        out[name] = float(right[mm].mean()) if mm.any() else None
    if rows_group is not None:
        acc = {}
        for j, (i, ex, scored) in enumerate(rows):
            for q, f in enumerate(ex):
                if not scored[q]:
                    continue
                for g in rows_group[i][f][0] if isinstance(rows_group[i][f], tuple) else rows_group[i][f]:
                    a = acc.setdefault(g, [0, 0])
                    a[0] += right[j, q]
                    a[1] += 1
        for g in ("inferred", "open", "inf: ELIM"):
            if g in acc:
                out["T51 " + g] = acc[g][0] / acc[g][1]
    if not no_ink:
        # written values (non-shown scratch facts written during the rounds): accuracy, by closure depth
        wr = res["wround"]
        ok, n_ = 0, 0
        for j, (i, ex, scored) in enumerate(rows):
            m2 = (wr[j] >= 1)
            ok += int((res["tok"][j][m2] == infos[i]["tok"][m2]).sum())
            n_ += int(m2.sum())
        out["written acc"] = ok / max(n_, 1)
        out["mean write round"] = float(wr[wr >= 1].mean())
    return out
