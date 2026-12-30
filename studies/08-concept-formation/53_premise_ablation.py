"""Premise ablation: does a model's answer depend on the evidence a derivation needs? ("process marks")

His idea (2026-12-29): an exam answer is worth little without its working; is there a chain behind the
model's answer, or does it output the prior ("stays")? The model writes no working, but derive.py gives each
rule-inferred question a derivation that ends in shown experiments (its premises). We delete those premise
experiments from the episode and see whether the answer moves. Controls delete the same number of other
experiments that the derivation does not need (the question stays derivable, same answer).

Items (built once, model-independent, cached at E:/alchemy-s08/transfer/ablation_items.pkl, keyed on the
probe, the seed and a hash of the item code + derive.py):
  every probe question (probe_norew_300) inferred by a rule (not ELIM, not shown), with
  - leaf premises: the shown (s, p) its derivation rests on, expanded through derived premises;
  - ABL: premise experiments removed; kept only if derive.closure no longer reaches the question
    ("redundant" otherwise, counted);
  - CTLr (deletion control): the same number of random non-premise experiments removed;
  - both must leave the question derivable with the same answer and the answer nameable.
  Deletion confound (blind review 2026-12-29): premise experiments touch the asked stone s, potion p and
  answer o and are moves far more often than other experiments, so deletion also removes "s/p is
  familiar". A deletion control matched on those features was tried and was infeasible (185 of 2333 items).
  PRIMARY test is therefore SUBSTITUTION, which keeps length, positions and surface features:
  - SUB-ABL: each premise experiment is replaced, at its position, by an experiment of the same world that
    the episode does not show (never the asked pair), with the same features (touches s, touches o, uses p,
    is a move; level 2 exact, level 1 = touches s or o, uses p, move), such that derive.closure no longer
    reaches the question and the oracle is not certain of the answer (3 tries);
  - SUB-CTL: the same number of random non-premise experiments replaced the same way, question still
    derivable with the same answer;
  - flags (deletion): answer nameable after ABL; s and p still shown after ABL; oracle after ABL still
    certain; oracle probability of the answer after ABL / SUB-ABL (the ideal observer).
Main SUB subset: SUB-ABL and SUB-CTL both exist. Main DEL subset: nameable after ABL, has CTLr, oracle not
certain after ABL (reported split by whether s and p are still shown).

Per model: probability of the derived answer token, full / ABL / CTL; argmax change rates;
  dependence = mean(p_ctl) - mean(p_abl)  (= drop under ABL minus drop under the control);
  ideal = 1 - mean(oracle p after ABL), the dependence of a Bayes-ideal observer, as the scale.
Split by whether the full-episode answer was right; wrong answers split into "stays" vs other stone.
Pipeline checks: STAY (always the asked stone: dependence 0 by construction), RULES (derive.closure,
uniform over the 8 stones when not derived: dependence 0.875), and on one network: feeding copies of the
probe episodes reproduces the full probabilities; shown questions lose accuracy when their own experiment
is removed (recall).

Run: python 53_premise_ablation.py [device]    output: output/stage_a/transfer/ablation/
"""
import hashlib, importlib.util, inspect, json, os, pickle, sys, time
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import derive
import oracle as orc
from model_tf import build

spec = importlib.util.spec_from_file_location("t51", os.path.join(HERE, "51_transfer.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

CACHE = "E:/alchemy-s08/transfer"
OUT = os.path.join(HERE, "output", "stage_a", "transfer", "ablation")
RULES = ["STAYS", "UNDO", "PSTAY", "SQUARE", "CNT_S", "CNT_P", "SIDE", "PAIR"]
SEED = 2029


def facts_of(e, events):
    return [(s, p, orc.outcome(e["sigma"], e["pmap"], s, p)) for _, s, p in events]


def leaves(clo, key, memo):
    if key in memo:
        return memo[key]
    o, rule, prem, _ = clo[key]
    out = {key} if rule == "SEEN" else set()
    for q in prem:
        out |= leaves(clo, q, memo)
    memo[key] = out
    return out


def depth(clo, key, memo):
    if key in memo:
        return memo[key]
    o, rule, prem, _ = clo[key]
    d = 0 if rule == "SEEN" else 1 + max((depth(clo, q, memo) for q in prem), default=0)
    memo[key] = d
    return d


def nameable(e, events, s, o):
    if o == s:
        return True
    seen = {a for _, a, _ in events} | {orc.outcome(e["sigma"], e["pmap"], a, p) for _, a, p in events}
    return o in seen


def feat(e, v, s, o, p, level):
    a, q = v[1], v[2]
    b = orc.outcome(e["sigma"], e["pmap"], a, q)
    ts, to = s in (a, b), o in (a, b)
    if level == 2:
        return (ts, to, q == p, b != a)
    return (ts or to, q == p, b != a)


def pick_delete(g, e, ev, lf, s, p, o, tries=60):
    """Random deletion control: remove as many random non-premise experiments as there are premises,
    the question stays derivable with the same answer and nameable. Returns events or None."""
    prem = [j for j, v in enumerate(ev) if (v[1], v[2]) in lf]
    cand = [j for j, v in enumerate(ev) if (v[1], v[2]) not in lf]
    if len(cand) < len(prem):
        return None
    for _ in range(tries):
        drop = set(g.choice(cand, len(prem), replace=False).tolist())
        c = [v for j, v in enumerate(ev) if j not in drop]
        cc = derive.closure(facts_of(e, c))
        if (s, p) in cc and cc[(s, p)][0] == o and nameable(e, c, s, o):
            return c
    return None


def substitute(g, e, ev, idxs, s, p, o, want, tries=60):
    """Replace the experiments at idxs, in place, by experiments of the same world that the episode does not
    show (never the asked pair), with the same features relative to (s, o, p): level 2 = exact
    (touches s, touches o, uses p, move), level 1 = (touches s or o, uses p, move).
    want = "cut": the question must no longer be derivable; "keep": derivable with the same answer.
    The answer must stay nameable. Returns (events, level) or (None, None)."""
    shown = {(v[1], v[2]) for v in ev}
    free = [(a, q) for a in range(8) for q in range(6) if (a, q) not in shown and (a, q) != (s, p)]
    for lev in (2, 1):
        need, pool = {}, {}
        for j in idxs:
            need.setdefault(feat(e, ev[j], s, o, p, lev), []).append(j)
        for a, q in free:
            pool.setdefault(feat(e, (None, a, q), s, o, p, lev), []).append((a, q))
        if any(len(pool.get(f, [])) < len(js) for f, js in need.items()):
            continue
        for _ in range(tries):
            c = list(ev)
            for f, js in need.items():
                pick = g.choice(len(pool[f]), len(js), replace=False)
                for j, m in zip(js, pick):
                    c[j] = (ev[j][0],) + pool[f][int(m)]
            cc = derive.closure(facts_of(e, c))
            ok = ((s, p) not in cc) if want == "cut" else ((s, p) in cc and cc[(s, p)][0] == o)
            if ok and nameable(e, c, s, o):
                return c, lev
    return None, None


def code_key():
    src = "".join(inspect.getsource(f) for f in (build_items, leaves, depth, nameable, feat, pick_delete,
                                                  substitute, facts_of))
    src += open(os.path.join(HERE, "derive.py"), encoding="utf-8").read()
    return hashlib.sha1(src.encode()).hexdigest()


def oracle_p(W, e, events, x, o):
    b = orc.Belief(W)
    for _, a, q in events:
        b.add_experiment(a, q, orc.outcome(e["sigma"], e["pmap"], a, q))
    return float(b.outcome_probs()[x][o])


def build_items(probe, seed=SEED):
    path = os.path.join(CACHE, "ablation_items.pkl")
    key = dict(probe=probe["keys"], seed=seed, code=code_key())
    if os.path.exists(path):
        blob = pickle.load(open(path, "rb"))
        if blob.get("key") == key:
            return blob
        print("items cache stale (probe, seed or code changed): rebuilding", flush=True)
    t0 = time.time()
    W = orc.Worlds()
    items, counts = [], {"redundant (dropped)": 0, "no deletion control": 0, "no substitution (cut)": 0,
                         "substitution: oracle still certain on 3 tries": 0, "no substitution control": 0}
    for i, e in enumerate(probe["eps"]):
        ev = e["events"]
        assert len(set((v[1], v[2]) for v in ev)) == len(ev)
        clo = derive.closure(facts_of(e, ev))
        memo, dmemo = {}, {}
        for x in range(48):
            r = probe["rows"][i][x]
            if "inferred" not in r:
                continue
            rule = [gg for gg in r if gg.startswith("inf: ")][0][5:]
            if rule == "ELIM":
                continue
            s, p = x // 6, x % 6
            o = clo[(s, p)][0]
            lf = leaves(clo, (s, p), memo)
            abl = [v for v in ev if (v[1], v[2]) not in lf]
            k = len(ev) - len(abl)
            if (s, p) in derive.closure(facts_of(e, abl)):
                counts["redundant (dropped)"] += 1
                continue
            g = np.random.default_rng([seed, i, x])
            ctlr = pick_delete(g, e, ev, lf, s, p, o)
            counts["no deletion control"] += ctlr is None
            prem = [j for j, v in enumerate(ev) if (v[1], v[2]) in lf]
            cand = [j for j, v in enumerate(ev) if (v[1], v[2]) not in lf]
            abls, lev_s, po_s = None, None, None
            for _ in range(3):
                c, lv = substitute(g, e, ev, prem, s, p, o, "cut")
                if c is None:
                    break
                pc = oracle_p(W, e, c, x, o)
                if pc <= 0.999:
                    abls, lev_s, po_s = c, lv, pc
                    break
            if abls is None:
                counts["no substitution (cut)" if c is None else "substitution: oracle still certain on 3 tries"] += 1
            ctls, lev_c = None, None
            if len(cand) >= len(prem):
                drop = sorted(g.choice(cand, len(prem), replace=False).tolist())
                ctls, lev_c = substitute(g, e, ev, drop, s, p, o, "keep")
            counts["no substitution control"] += ctls is None
            po = oracle_p(W, e, abl, x, o)
            items.append(dict(i=i, x=x, rule=rule, o=o, k=k, depth=depth(clo, (s, p), dmemo),
                              abl=abl, ctlr=ctlr, abls=abls, abls_level=lev_s, ctls=ctls, ctls_level=lev_c,
                              name_abl=nameable(e, abl, s, o),
                              s_shown_abl=any(s in (v[1], orc.outcome(e["sigma"], e["pmap"], v[1], v[2])) for v in abl),
                              p_shown_abl=any(v[2] == p for v in abl),
                              det_after=po > 0.999, p_oracle_after=po, p_oracle_after_s=po_s))
        if i % 50 == 0:
            print("items: episode %d, %d items, %.1f min" % (i, len(items), (time.time() - t0) / 60), flush=True)
    del W
    blob = {"key": key, "items": items, "counts": counts}
    pickle.dump(blob, open(path, "wb"))
    return blob


# ------------------------------------------------------------------ answerers: eps -> probs (n, 48, 24)
def neural(model, dev, chunk=200):
    @torch.no_grad()
    def f(eps):
        model.eval()
        out = []
        for a in range(0, len(eps), chunk):
            ch = eps[a:a + chunk]
            bt = {k: torch.from_numpy(v).to(dev) for k, v in T.probe_batch(ch).items()}
            pr = torch.softmax(model(bt)["logits"].float(), -1).cpu().numpy()
            out += [pr[j, len(e["events"])] for j, e in enumerate(ch)]
        return np.stack(out)
    return f


def ref_stay(eps):
    out = np.zeros((len(eps), 48, 24))
    for j, e in enumerate(eps):
        for x in range(48):
            out[j, x, e["st"][x // 6]] = 1.0
    return out


def ref_rules(eps):
    out = np.zeros((len(eps), 48, 24))
    for j, e in enumerate(eps):
        clo = derive.closure(facts_of(e, e["events"]))
        for x in range(48):
            s, p = x // 6, x % 6
            if (s, p) in clo:
                out[j, x, e["st"][clo[(s, p)][0]]] = 1.0
            else:
                out[j, x, e["st"]] = 1.0 / 8
    return out


def pipeline_checks(fn, probe, items):
    eps = probe["eps"]
    full = fn(eps)
    again = fn([dict(e, events=list(e["events"])) for e in eps])
    d = float(np.abs(full - again).max())
    # recall: the shown questions whose own experiment ABL removes
    ok_f = ok_a = n = 0
    sub = items[:400]
    abl = fn([dict(eps[it["i"]], events=it["abl"]) for it in sub])
    for m, it in enumerate(sub):
        e = eps[it["i"]]
        kept = {(v[1], v[2]) for v in it["abl"]}
        for _, s, p in e["events"]:
            if (s, p) not in kept:
                x = s * 6 + p
                tok = int(e["st"][orc.outcome(e["sigma"], e["pmap"], s, p)])
                ok_f += int(full[it["i"], x].argmax() == tok)
                ok_a += int(abl[m, x].argmax() == tok)
                n += 1
    return dict(copy_max_abs_diff=d, recall_full=ok_f / n, recall_after_removal=ok_a / n, recall_n=n)


CONDS = ("abl", "ctlr", "abls", "ctls")


def score(fn, probe, items):
    eps = probe["eps"]
    full = fn(eps)
    pr = {}
    for c in CONDS:
        use = [n for n, it in enumerate(items) if it[c] is not None]
        out = fn([dict(eps[items[n]["i"]], events=items[n][c]) for n in use])
        pr[c] = {n: out[m] for m, n in enumerate(use)}
    rows = []
    for n, it in enumerate(items):
        e = eps[it["i"]]
        tok, stay_tok = int(e["st"][it["o"]]), int(e["st"][it["x"] // 6])
        pf = full[it["i"], it["x"]]
        r = dict(rule=it["rule"], stay_ans=it["o"] == it["x"] // 6, k=it["k"], depth=it["depth"],
                 main_d=it["name_abl"] and it["ctlr"] is not None and not it["det_after"],
                 main_s=it["abls"] is not None and it["ctls"] is not None,
                 det_after=it["det_after"], s_shown=it["s_shown_abl"], p_shown=it["p_shown_abl"],
                 po_abl=it["p_oracle_after"], po_abls=it["p_oracle_after_s"],
                 pf=float(pf[tok]), af=int(pf.argmax()), tok=tok, stay_tok=stay_tok)
        for c in CONDS:
            if n in pr[c]:
                q = pr[c][n][it["x"]]
                r["p_" + c], r["a_" + c] = float(q[tok]), int(q.argmax())
        rows.append(r)
    return rows


def agg(rs, a, c):
    rs = [r for r in rs if ("p_" + a) in r and ("p_" + c) in r]
    if not rs:
        return None
    mean = lambda R, f: float(np.mean([f(r) for r in R])) if R else None

    def block(R):
        if not R:
            return dict(n=0)
        return dict(n=len(R), p_full=mean(R, lambda r: r["pf"]), p_abl=mean(R, lambda r: r["p_" + a]),
                    p_ctl=mean(R, lambda r: r["p_" + c]),
                    dependence=mean(R, lambda r: r["p_" + c] - r["p_" + a]),
                    change_abl=mean(R, lambda r: r["af"] != r["a_" + a]),
                    change_ctl=mean(R, lambda r: r["af"] != r["a_" + c]))
    right = [r for r in rs if r["af"] == r["tok"]]
    wrong = [r for r in rs if r["af"] != r["tok"]]
    out = block(rs)
    po = "po_" + a
    out.update(acc_full=mean(rs, lambda r: r["af"] == r["tok"]), acc_abl=mean(rs, lambda r: r["a_" + a] == r["tok"]),
               acc_ctl=mean(rs, lambda r: r["a_" + c] == r["tok"]),
               ideal=(1 - mean(rs, lambda r: r[po])) if po in rs[0] and rs[0][po] is not None else None,
               right=block(right), wrong=block(wrong),
               wrong_is_stay=mean(wrong, lambda r: r["af"] == r["stay_tok"]),
               wrong_becomes_right_abl=mean(wrong, lambda r: r["a_" + a] == r["tok"]),
               k_mean=mean(rs, lambda r: r["k"]), depth_mean=mean(rs, lambda r: r["depth"]))
    return out


def summarise(rows):
    ms = [r for r in rows if r["main_s"]]
    md = [r for r in rows if r["main_d"]]
    res = {"SUB all rules": agg(ms, "abls", "ctls"),
           "SUB stay answers": agg([r for r in ms if r["stay_ans"]], "abls", "ctls"),
           "SUB move answers": agg([r for r in ms if not r["stay_ans"]], "abls", "ctls")}
    for ru in RULES:
        res["SUB " + ru] = agg([r for r in ms if r["rule"] == ru], "abls", "ctls")
    res.update({"DEL all rules": agg(md, "abl", "ctlr"),
                "DEL s and p still shown": agg([r for r in md if r["s_shown"] and r["p_shown"]], "abl", "ctlr"),
                "DEL s or p gone": agg([r for r in md if not (r["s_shown"] and r["p_shown"])], "abl", "ctlr"),
                "DEL oracle still certain (not in DEL main)": agg([r for r in rows if r["det_after"]], "abl", "ctlr"),
                "all items with SUB (k, depth reference)": agg([r for r in rows], "abls", "abls")})
    for ru in RULES:
        res["DEL " + ru] = agg([r for r in md if r["rule"] == ru], "abl", "ctlr")
    return res


def main():
    dev = torch.device(sys.argv[1] if len(sys.argv) > 1 else "cuda:1")
    os.makedirs(OUT, exist_ok=True)
    probe = T.build_probe(os.path.join(CACHE, "probe_norew_300.pkl"))
    blob = build_items(probe)
    items = blob["items"]
    stats = dict(items=len(items), counts=blob["counts"],
                 main_sub=sum(it["abls"] is not None and it["ctls"] is not None for it in items),
                 main_del=sum(it["name_abl"] and it["ctlr"] is not None and not it["det_after"] for it in items),
                 det_after_del=sum(it["det_after"] for it in items),
                 unnameable_abl=sum(not it["name_abl"] for it in items),
                 abls_levels={str(l): sum(it["abls_level"] == l for it in items) for l in (2, 1, None)},
                 ctls_levels={str(l): sum(it["ctls_level"] == l for it in items) for l in (2, 1, None)},
                 by_rule={ru: sum(it["rule"] == ru for it in items) for ru in RULES})
    print(json.dumps(stats), flush=True)
    res = {"stats": stats}
    m = build("fw-delta-h3").to(dev)
    m.load_state_dict(torch.load(os.path.join(CACHE, "Pcube_s0_post.pt"), map_location=dev))
    res["pipeline checks (Pcube_s0_post)"] = pipeline_checks(neural(m, dev), probe, items)
    print("pipeline checks", json.dumps(res["pipeline checks (Pcube_s0_post)"]), flush=True)
    answerers = [("REF stay", ref_stay), ("REF rules", ref_rules)]
    for arm in ["P0", "Prand", "Pgraph", "Pscr", "Pcube"]:
        for s in (0, 1, 2):
            tags = ["%s_s%d_post_b010000" % (arm, s), "%s_s%d_post" % (arm, s)] if arm == "P0" else \
                   ["%s_s%d" % (arm, s), "%s_s%d_post" % (arm, s)]
            answerers += [(t, t) for t in tags]
    for name, a in answerers:
        if isinstance(a, str):
            m = build("fw-delta-h3").to(dev)
            m.load_state_dict(torch.load(os.path.join(CACHE, a + ".pt"), map_location=dev))
            fn = neural(m, dev)
        else:
            fn = a
        res[name] = summarise(score(fn, probe, items))
        for g in ("SUB all rules", "DEL all rules"):
            r = res[name][g]
            print("%-22s %-4s n %d acc %.3f/%.3f/%.3f  p %.3f/%.3f/%.3f  dep %.3f (ideal %.3f)  change abl %.3f ctl %.3f" % (
                name, g[:3], r["n"], r["acc_full"], r["acc_abl"], r["acc_ctl"], r["p_full"], r["p_abl"], r["p_ctl"],
                r["dependence"], r["ideal"], r["change_abl"], r["change_ctl"]), flush=True)
        json.dump(res, open(os.path.join(OUT, "ablation.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
