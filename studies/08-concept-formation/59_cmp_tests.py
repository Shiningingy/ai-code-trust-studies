"""Round 2D tests (COMPRESS_POOL_DESIGN.md draft 2, review applied). Inference only, on top of 58_ink_tests.py
(T1-T4, T7, T8, run unchanged on the 2D arms). Checkpoints E:/alchemy-s08/ink/<tag>.pt.

T9  opening (open arms; exam read; scored exam facts the closure reaches): open rate, distinct steps opened over
    the 3 hops, window size, opened step age (newest block step minus opened step). Premise hit: the opened block
    holds a direct derive premise of the reader, vs size-weighted random block, always step 0, always the largest
    block; per-entry premise rate (premises in the opened block / its size) vs the same over all blocks.
    Bracket (review must-fix 3): exam accuracy (depth >= 2) when the exam read opens the model's choice, nothing,
    a uniform random block, a size-weighted random block, the oracle block (most direct premises of the reader);
    the forced ones also "fully readable" (code review: without it a forced block keeps the model's own log w_s,
    so a block the model ranks low stays nearly unread).
    Reported on readers that have at least one direct premise in a block.
T10 what a block holds (block arms; probe300): low-rank bilinear probe v = (A B_s) * (P q), logits v . E[stone
    tokens of the episode], target = the token written in step s for that fact. Half the episodes train, half
    test. Floor: the block of the same step index from a shuffled episode. Stratified by step size, and on facts
    whose outcome moves the stone ("stays" is guessable from the query alone: floor about 0.9 in the smoke test).
T11 rule space (cmp-open-rule; big probe): MLP probe from [z, e_a + e_b, e_a * e_b] to (potions) same axis yes/no,
    (stones) Hamming distance 0-3 of their corners. 1000 episodes train, 1000 test. Floors: z from a shuffled
    episode; z of a random-init model of the arm.
T12 mediation (every arm incl. full; big probe; frozen write order): exam fact g (scored, closure depth >= 2),
    m = a written non-shown direct premise of g, p = a written non-shown direct premise of m written before m.
      corrupt m (direct premise)          vs control: an unrelated written entry of m's round
      corrupt p, m free                   vs control: an unrelated written entry of p's round
      corrupt p, m frozen at its clean token
    answer-changed rates; mediated share = (p free - p frozen) / p free; later writes changed among p's derive
    descendants vs non-descendants (written after p); opened block at g changed. Item-level results are kept
    for the bootstrap of the pre-registered sequential rule (tests_cmp_items.npz).
usage: python 59_cmp_tests.py --only tag1,tag2 [--n12 1500]
"""
import argparse
import importlib.util
import json
import os
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

import pool_common as C
import ink_common as IC
from model_ink import ARMS, build_ink

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("INK_CACHE", "E:/alchemy-s08/ink")
OUT = os.path.join(HERE, "output", "stage_a", "ink", "tests_cmp")
NF = C.NF
_s = importlib.util.spec_from_file_location("t58", os.path.join(HERE, "58_ink_tests.py"))
T58 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(T58)


def prem_of(info, f):
    k = (f // 6, f % 6)
    return [s * 6 + p for s, p in info["clo"][k][2]] if k in info["clo"] else []


@torch.no_grad()
def run(model, kind, eps, infos, rows, dev, ov_tok=None, ov_round=None, force=None, full=False, chunk=256):
    """Like IC.run_rows plus the 2D exam-read outputs. force: numpy (n, 48) long for model.force_open."""
    model.eval()
    if hasattr(model, "force_full"):
        model.force_full = full
    out = {}
    for a in range(0, len(rows), chunk):
        ch = rows[a:a + chunk]
        bt, exam, shown, stok = IC.row_tensors(eps, infos, ch, dev)
        _, M = model.write_events(bt, cut=bt["cut"], per_event=False)
        kw = {}
        if ov_tok is not None:
            kw["ov_tok"] = torch.from_numpy(ov_tok[a:a + chunk].astype(np.int64)).to(dev)
        if ov_round is not None:
            kw["ov_round"] = torch.from_numpy(ov_round[a:a + chunk].astype(np.int64)).to(dev)
        if hasattr(model, "force_open"):
            model.force_open = None if force is None else torch.from_numpy(force[a:a + chunk].astype(np.int64)).to(dev)
        r = model.think(M, bt["fs"], bt["fp"], exam, shown, stok, mode=kind["mode"], ink=kind["ink"], want=True, **kw)
        part = {"exam_p": r["exam"].float().softmax(-1), "tok": r["tok"], "wround": r["wround"]}
        for k in ("window", "opened", "block_null", "block_mask", "blocks", "z"):
            if r.get(k) is not None:
                part[k] = r[k]
        for k, v in part.items():
            out.setdefault(k, []).append(v.float().cpu().numpy() if v.dtype == torch.bfloat16 else v.cpu().numpy())
    if hasattr(model, "force_open"):
        model.force_open, model.force_full = None, False
    return {k: np.concatenate(v) for k, v in out.items()}


def answers(res, rows):
    return np.stack([res["exam_p"][j, ex].argmax(-1) for j, (i, ex, sc) in enumerate(rows)])


def step_members(wround, tok_written):
    return {s: np.flatnonzero(wround == s) for s in np.unique(wround[wround >= 0])}


# ------------------------------------------------------------------ T9
def t9(model, kind, eps, infos, rows, dev, clean, rng):
    stok_right = lambda res: None
    c = model.c
    if not c["open"]:
        return None
    items = []                                                   # (row j, slot q, fact g, premise set)
    for j, (i, ex, sc) in enumerate(rows):
        for q, g in enumerate(ex):
            if sc[q] and infos[i]["cr"][g] >= 1:
                items.append((j, q, g, set(prem_of(infos[i], g))))
    op = clean["opened"]                                         # (n, 48, hops)
    bm = clean["block_mask"]                                     # (n, S)
    wr = clean["wround"]
    st = {"n": len(items)}
    hit, h_size, h0, hl, per_e, per_e_all, opened_any, distinct, age = [], [], [], [], [], [], [], [], []
    for j, q, g, prem in items:
        blocks = np.flatnonzero(bm[j])
        if len(blocks) == 0:
            continue
        sizes = np.array([(wr[j] == s).sum() for s in blocks])
        has = np.array([any(wr[j][pf] == s for pf in prem) for s in blocks])
        npre = np.array([sum(wr[j][pf] == s for pf in prem) for s in blocks])
        sel = op[j, g]
        sel = sel[sel >= 0]
        opened_any.append(len(sel) > 0)
        if len(sel) == 0:
            continue
        distinct.append(len(set(sel.tolist())))
        s0 = sel[0]
        k = int(np.flatnonzero(blocks == s0)[0]) if (blocks == s0).any() else None
        if k is None:
            continue
        age.append(blocks.max() - s0)
        hit.append(has[k])
        h_size.append(float((has * sizes).sum() / sizes.sum()))
        h0.append(has[0] if blocks[0] == 0 else False)
        hl.append(has[int(np.argmax(sizes))])
        per_e.append(npre[k] / sizes[k])
        per_e_all.append(npre.sum() / sizes.sum())
    st.update({"opened share": float(np.mean(opened_any)) if opened_any else None,
               "distinct steps over hops": float(np.mean(distinct)) if distinct else None,
               "opened age mean": float(np.mean(age)) if age else None,
               "window size": float(clean["window"].sum(-1).mean()),
               "premise hit: opened": float(np.mean(hit)) if hit else None,
               "premise hit: size-weighted random": float(np.mean(h_size)) if h_size else None,
               "premise hit: always step 0": float(np.mean(h0)) if h0 else None,
               "premise hit: largest block": float(np.mean(hl)) if hl else None,
               "per-entry premise rate: opened": float(np.mean(per_e)) if per_e else None,
               "per-entry premise rate: all blocks": float(np.mean(per_e_all)) if per_e_all else None,
               "null weight (exam read, mean)": float(clean["block_null"].mean())})
    # bracket
    n = len(rows)
    forces = {"model": np.full((n, NF), -1), "none": np.full((n, NF), -2), "random": np.full((n, NF), -2),
              "size-weighted": np.full((n, NF), -2), "oracle": np.full((n, NF), -2)}
    elig = np.zeros((n, 8), bool)
    for j, (i, ex, sc) in enumerate(rows):
        blocks = np.flatnonzero(bm[j])
        if len(blocks) == 0:
            continue
        sizes = np.array([(wr[j] == s).sum() for s in blocks], float)
        for q, g in enumerate(ex):
            prem = prem_of(infos[i], g)
            cnt = np.array([sum(wr[j][pf] == s for pf in prem) for s in blocks])
            forces["random"][j, g] = rng.choice(blocks)
            forces["size-weighted"][j, g] = rng.choice(blocks, p=sizes / sizes.sum())
            if cnt.max() > 0:
                forces["oracle"][j, g] = blocks[int(np.argmax(cnt))]
                elig[j, q] = sc[q] and infos[i]["cr"][g] >= 2
    ovr = clean["wround"].astype(np.int64)                       # frozen order: only the exam read differs
    br = {"n eligible (depth>=2, premise in a block)": int(elig.sum())}
    truth = np.stack([infos[i]["tok"][ex] for (i, ex, sc) in rows])
    for name, fo in forces.items():
        for full in ((False, True) if name in ("random", "size-weighted", "oracle") else (False,)):
            res = run(model, kind, eps, infos, rows, dev, ov_round=ovr, force=fo, full=full)
            br[name + (" (fully readable)" if full else "")] = float((answers(res, rows) == truth)[elig].mean()) if elig.any() else None
    st["bracket exam acc"] = br
    return st


# ------------------------------------------------------------------ T10
def t10(model, kind, eps, infos, rows, dev, clean, rng, steps=600):
    if model.c["blocks"] is None:
        return None
    Bk = clean["blocks"]                                         # (n, S, d)
    wr, tok = clean["wround"], clean["tok"]
    data = []                                                    # (row, step, fact, target idx in st, size)
    n_foreign = n_all = 0                                        # written token not among the episode's 8 stones
    for j, (i, ex, sc) in enumerate(rows):
        st = eps[i]["st"]
        for s in np.unique(wr[j][wr[j] >= 1]):
            mem = np.flatnonzero(wr[j] == s)
            for f in mem:
                hit = np.flatnonzero(st == tok[j, f])
                n_all += 1
                if not hit.size:
                    n_foreign += 1
                    continue
                data.append((j, s, f, int(hit[0]), len(mem)))
    data = np.array(data)
    ep = np.array([rows[j][0] for j in data[:, 0]])
    uniq = np.unique(ep)
    tr_eps = set(rng.permutation(uniq)[:len(uniq) // 2].tolist())
    is_tr = np.array([e in tr_eps for e in ep])
    d = Bk.shape[-1]
    with torch.no_grad():
        fsq = torch.tensor([f // 6 for f in data[:, 2]]), torch.tensor([f % 6 for f in data[:, 2]])
        st_tok = np.stack([eps[rows[j][0]]["st"] for j in data[:, 0]])
        sfs = torch.from_numpy(np.stack([eps[rows[j][0]]["st"][f // 6] for j, f in zip(data[:, 0], data[:, 2])])).to(dev)
        sfp = torch.from_numpy(np.stack([eps[rows[j][0]]["pt"][f % 6] for j, f in zip(data[:, 0], data[:, 2])])).to(dev)
        qv = model.q_mlp(torch.cat([model.stone(sfs), model.potion(sfp)], -1)).float()
        E = model.stone(torch.from_numpy(st_tok).to(dev)).float()                     # (N, 8, d)
    blk = torch.from_numpy(Bk[data[:, 0], data[:, 1]]).to(dev).float()
    # floor: same step index, block from another row (shuffled episode)
    perm = rng.permutation(len(rows))
    sh_rows = perm[data[:, 0]]
    sh = torch.from_numpy(Bk[sh_rows, data[:, 1]]).to(dev).float()
    y = torch.from_numpy(data[:, 3]).to(dev)
    out = {"n facts": int(len(data)), "written token not in the episode": n_foreign, "of written": n_all}
    for name, X in (("block", blk), ("shuffled floor", sh)):
        torch.manual_seed(0)
        A, P = nn.Linear(d, 64).to(dev), nn.Linear(d, 64).to(dev)
        Wo = nn.Linear(64, d).to(dev)
        opt = torch.optim.Adam(list(A.parameters()) + list(P.parameters()) + list(Wo.parameters()), 3e-3, weight_decay=1e-4)
        tri = torch.from_numpy(np.flatnonzero(is_tr)).to(dev)
        tei = torch.from_numpy(np.flatnonzero(~is_tr)).to(dev)
        f = lambda idx: torch.einsum("nd,nkd->nk", Wo(A(X[idx]) * P(qv[idx])), E[idx])
        for it in range(steps):
            b = tri[torch.randint(len(tri), (512,), device=dev)]
            loss = F.cross_entropy(f(b), y[b])
            opt.zero_grad(); loss.backward(); opt.step()
        with torch.no_grad():
            pred = f(tei).argmax(-1)
            ok = (pred == y[tei]).cpu().numpy()
        size = data[~is_tr, 4]
        moved = data[~is_tr, 3] != data[~is_tr, 2] // 6            # the outcome is not the fact's own stone
        out[name] = {"all": float(ok.mean()), "outcome moves the stone": float(ok[moved].mean()) if moved.any() else None,
                     "share moving": float(moved.mean()), "size 1": float(ok[size == 1].mean()) if (size == 1).any() else None,
                     "size 2-3": float(ok[(size >= 2) & (size <= 3)].mean()) if ((size >= 2) & (size <= 3)).any() else None,
                     "size 4+": float(ok[size >= 4].mean()) if (size >= 4).any() else None}
    return out


# ------------------------------------------------------------------ T11
def t11(model, kind, eps, infos, rows, dev, clean, rng, tag, steps=800):
    if not model.c["rule"]:
        return None
    first = {}
    for j, (i, ex, sc) in enumerate(rows):
        first.setdefault(i, j)
    epi = np.array(sorted(first))
    jj = np.array([first[i] for i in epi])
    arm = tag.rsplit("_s", 1)[0]
    torch.manual_seed(123)
    rnd = build_ink(arm).to(dev)
    rres = run(rnd, ARMS[arm], eps, infos, [rows[j] for j in jj], dev)
    zs = {"z": clean["z"][jj], "shuffled floor": clean["z"][jj][rng.permutation(len(jj))], "random-init floor": rres["z"]}
    emb_model = {"z": model, "shuffled floor": model, "random-init floor": rnd}
    tr = np.zeros(len(epi), bool)
    tr[rng.permutation(len(epi))[:len(epi) // 2]] = True
    out = {"n episodes": int(len(epi))}
    for task in ("potion same axis", "stone hamming"):
        X_idx, ys = [], []
        for k, i in enumerate(epi):
            e = eps[i]
            if task == "potion same axis":
                ax = e["pmap"] // 2
                for a in range(6):
                    for b in range(a + 1, 6):
                        X_idx.append((k, e["pt"][a], e["pt"][b])); ys.append(int(ax[a] == ax[b]))
            else:
                cor = e["sigma"]
                for a in range(8):
                    for b in range(a + 1, 8):
                        X_idx.append((k, e["st"][a], e["st"][b])); ys.append(bin(int(cor[a]) ^ int(cor[b])).count("1"))
        X_idx = np.array(X_idx)
        y = torch.tensor(ys, device=dev)
        ncls = 2 if task == "potion same axis" else 4
        res_t = {"base rate (majority)": float(np.bincount(ys).max() / len(ys))}
        for name, Z in zs.items():
            m = emb_model[name]
            with torch.no_grad():
                emb = (m.potion if task == "potion same axis" else m.stone)
                ea = emb(torch.from_numpy(X_idx[:, 1]).to(dev)).float()
                eb = emb(torch.from_numpy(X_idx[:, 2]).to(dev)).float()
                zz = torch.from_numpy(Z[X_idx[:, 0]]).to(dev).float()
                X = torch.cat([zz, ea + eb, ea * eb], -1)
            torch.manual_seed(0)
            net = nn.Sequential(nn.Linear(X.shape[1], 128), nn.ReLU(), nn.Linear(128, ncls)).to(dev)
            opt = torch.optim.Adam(net.parameters(), 2e-3, weight_decay=1e-3)
            istr = torch.from_numpy(tr[X_idx[:, 0]]).to(dev)
            tri, tei = torch.nonzero(istr).flatten(), torch.nonzero(~istr).flatten()
            for it in range(steps):
                b = tri[torch.randint(len(tri), (1024,), device=dev)]
                loss = F.cross_entropy(net(X[b]), y[b])
                opt.zero_grad(); loss.backward(); opt.step()
            with torch.no_grad():
                res_t[name] = float((net(X[tei]).argmax(-1) == y[tei]).float().mean())
        out[task] = res_t
    return out


# ------------------------------------------------------------------ T12
def t12(model, kind, eps, infos, rows, dev, clean, rng, n12):
    wr, tok = clean["wround"], clean["tok"]
    items = []
    for j, (i, ex, sc) in enumerate(rows):
        inf = infos[i]
        for q, g in enumerate(ex):
            if not sc[q] or inf["cr"][g] < 2:
                continue
            ms = [m for m in prem_of(inf, g) if not inf["shown"][m] and wr[j, m] >= 1]
            rng.shuffle(ms)
            for m in ms:
                ps = [p for p in prem_of(inf, m) if not inf["shown"][p] and 1 <= wr[j, p] < wr[j, m]]
                if ps:
                    items.append((j, q, g, m, int(rng.choice(ps))))
                    break
    items = [items[k] for k in rng.permutation(len(items))[:n12]]
    if not items:
        return {"n": 0}, None
    base = np.array([it[0] for it in items])
    rr = [rows[k] for k in base]
    ovr = wr[base].astype(np.int64)
    ans0 = answers(clean, rows)[base, [it[1] for it in items]]

    def ctrl(j, f, avoid):
        cands = [c for c in np.flatnonzero(wr[j] == wr[j, f]) if c not in avoid and not infos[rows[j][0]]["shown"][c]]
        return int(rng.choice(cands)) if cands else None

    conds = {}
    ov = {k: np.full((len(items), NF), -1) for k in ("m", "m ctrl", "p free", "p ctrl", "p frozen")}
    has_c = {"m ctrl": np.zeros(len(items), bool), "p ctrl": np.zeros(len(items), bool)}
    for n_, (j, q, g, m, p) in enumerate(items):
        e = eps[rows[j][0]]
        tree_g = set(np.flatnonzero(infos[rows[j][0]]["S"][g]))
        ov["m"][n_, m] = T58.wrong_stone(rng, e, tok[j, m])
        ov["p free"][n_, p] = T58.wrong_stone(rng, e, tok[j, p])
        ov["p frozen"][n_, p] = ov["p free"][n_, p]
        ov["p frozen"][n_, m] = tok[j, m]
        for key, f in (("m ctrl", m), ("p ctrl", p)):
            c = ctrl(j, f, tree_g | {g})
            if c is not None:
                ov[key][n_, c] = T58.wrong_stone(rng, e, tok[j, c])
                has_c[key][n_] = True
    for key, o in ov.items():
        res = run(model, kind, eps, infos, rr, dev, ov_tok=o, ov_round=ovr)
        a = answers(res, rr)[np.arange(len(items)), [it[1] for it in items]]
        conds[key] = (a != ans0, res)
    changed = {k: v[0] for k, v in conds.items()}
    out = {"n": len(items)}
    out["answer changed"] = {k: float(changed[k][has_c[k]].mean()) if k in has_c else float(changed[k].mean())
                             for k in changed}
    pf, pz = changed["p free"].mean(), changed["p frozen"].mean()
    out["mediated share"] = float((pf - pz) / pf) if pf > 0 else None
    # later writes: descendants of p vs non-descendants written after p
    res_pf = conds["p free"][1]
    dch, nch = [], []
    for n_, (j, q, g, m, p) in enumerate(items):
        S = infos[rows[j][0]]["S"]
        later = np.flatnonzero((wr[j] > wr[j, p]) & ~infos[rows[j][0]]["shown"])
        ch = res_pf["tok"][n_][later] != tok[j][later]
        desc = S[later, p]
        dch += ch[desc].tolist(); nch += ch[~desc].tolist()
    out["later writes changed: descendants of p"] = float(np.mean(dch)) if dch else None
    out["later writes changed: non-descendants"] = float(np.mean(nch)) if nch else None
    out["n descendants / non"] = [len(dch), len(nch)]
    if "opened" in clean:
        o0 = clean["opened"][base, [it[2] for it in items]]
        o1 = res_pf["opened"][np.arange(len(items)), [it[2] for it in items]]
        out["opened block at g changed (p free)"] = float((o0 != o1).any(-1).mean())
    item_arr = {k: changed[k].astype(np.int8) for k in changed}
    item_arr.update({k + " valid": v for k, v in has_c.items()})
    item_arr["key"] = np.array(["%d_%d_%d" % (rows[it[0]][0], it[2], it[3]) for it in items])
    return out, item_arr


def main():
    pa = argparse.ArgumentParser()
    pa.add_argument("--device", default="cuda:1")
    pa.add_argument("--only", required=True)
    pa.add_argument("--n12", type=int, default=1500)
    pa.add_argument("--out", default=OUT)
    args = pa.parse_args()
    os.makedirs(args.out, exist_ok=True)
    dev = torch.device(args.device)
    probe = C.T51.build_probe(os.path.join(os.path.dirname(CACHE), "transfer", "probe_norew_300.pkl"))
    eps3 = probe["eps"]
    inf3 = [IC.episode_info(e) for e in eps3]
    rows3 = IC.build_rows(inf3, seed=0)
    epsB = T58.big_probe()
    infB = [IC.episode_info(e) for e in epsB]
    rowsB = IC.build_rows(infB, seed=0)
    path = os.path.join(args.out, "tests_cmp.json")
    res = json.load(open(path)) if os.path.exists(path) else {}
    for tag in [t for t in args.only.split(",") if t]:
        t0 = time.time()
        model, kind = T58.load(tag, dev)
        rng = np.random.default_rng(59)
        r = {}
        is_cmp = hasattr(model, "c")
        if is_cmp:
            c3 = run(model, kind, eps3, inf3, rows3, dev)
            r["T10"] = t10(model, kind, eps3, inf3, rows3, dev, c3, rng)
        cB = run(model, kind, epsB, infB, rowsB, dev)
        if is_cmp:
            r["T9"] = t9(model, kind, epsB, infB, rowsB, dev, cB, rng)
            r["T11"] = t11(model, kind, epsB, infB, rowsB, dev, cB, rng, tag)
        r["T12"], items = t12(model, kind, epsB, infB, rowsB, dev, cB, rng, args.n12)
        if items is not None:
            np.savez(os.path.join(args.out, "items_%s.npz" % tag), **items)
        res[tag] = r
        json.dump(res, open(path, "w"), indent=1, default=float)
        print(tag, "%.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
