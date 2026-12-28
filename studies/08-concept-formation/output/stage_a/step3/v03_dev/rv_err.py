"""Error attribution for shared=1, no reset: is a wrong pred answer the stone of the event that follows
(a) the shown event (A,B) itself, or (b) an event whose outcome (or reward-event stone / stone) token == A?"""
import sys, types
import numpy as np, torch
sys.path.insert(0, ".")
import data as D, model_reservoir as MR
from oracle import outcome
sys.argv = ["x", "none"]
exec(open(sys.argv[0] if False else r"C:/Users/shini/AppData/Local/Temp/claude/s/206550416987/scratchpad/rv_reset.py").read().split("cal_eps =")[0])
for mode in ("none", "reset2"):
    R = MR.Reservoir(dict(MR.DEFAULT, kc=True, fast_hebb=False, kc_rule="delta", kc_err="pos", eta_d=1.0, beta_kc=0.6, kc_reset_gap=2, shared_id=True), dev, 0)
    R.step = types.MethodType(make_step(mode), R); R.gain = 0.63
    rng2 = np.random.default_rng(99); E2 = [D.make_episode(rng2) for _ in range(128)]
    wrong = fa = fb = 0
    for a in range(0, 128, 32):
        ch = E2[a:a+32]
        q = np.stack([[[e["st"][x // 6], e["pt"][x % 6]] for x in range(48)] for e in ch])
        q49 = np.concatenate([q, np.full((len(ch), 1, 2), -1, q.dtype)], 1)
        out = R.run(ch, q49)
        P, _, _ = readout(R, out["pred"][:, :48], out["pred"][:, 48], q, True)
        for j, e in enumerate(ch):
            ev = e["events"]
            def last_tok(k):
                kind, s, p = ev[k]
                return e["st"][outcome(e["sigma"], e["pmap"], s, p)] if kind == D.EV_EXP else e["st"][s]
            nxt = [e["st"][ev[k+1][1]] for k in range(len(ev)-1)]
            for x in {s*6+p for k_, s, p in ev if k_ == D.EV_EXP}:
                s, p = x // 6, x % 6
                t = e["st"][outcome(e["sigma"], e["pmap"], s, p)]
                if P[j, x] == t: continue
                wrong += 1
                A = e["st"][s]
                ia = any(ev[k][0] == D.EV_EXP and ev[k][1] == s and ev[k][2] == p and nxt[k] == P[j, x] for k in range(len(ev)-1))
                ib = any(last_tok(k) == A and nxt[k] == P[j, x] for k in range(len(ev)-1))
                fa += ia; fb += ib
    print(mode, "wrong", wrong, "| = stone after the shown event itself", fa, "| = stone after an event ending in token A", fb)
