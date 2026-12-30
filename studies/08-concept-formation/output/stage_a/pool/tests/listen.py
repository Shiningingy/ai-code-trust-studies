"""Where does a question's scratch read go? For each inferred question g (closure round 1..4), share of the
|weight| it puts on: its direct premises, its full derivation tree, facts sharing its stone, facts sharing its
potion; vs the chance share (count / 47). Also |W read| vs |D read| per round. Analysis only."""
import os, sys, json
import numpy as np, torch
REPO = "G:/PhD-Prototype-s08/studies/08-concept-formation"
sys.path.insert(0, REPO); os.chdir(REPO)
import importlib.util
import pool_common as C
from model_pool import PoolRounds

dev = torch.device("cuda:1")
probe = C.T51.build_probe("E:/alchemy-s08/transfer/probe_norew_300.pkl")
eps = probe["eps"]
info = []
for e in eps:
    clo, cr, cv = C.closure_arrays(C.probe_facts(e))
    S = C.steps_matrix(clo)
    prem = np.zeros((48, 48), bool)
    for (s, p), (o, rule, pr, rnd) in clo.items():
        for (s2, p2) in pr:
            prem[s * 6 + p, s2 * 6 + p2] = True
    info.append((cr, S, prem))
FS, FP = C.FS_IDX, C.FP_IDX
same_s = (FS[:, None] == FS[None, :]); same_p = (FP[:, None] == FP[None, :])
eye = np.eye(48, dtype=bool)

def run(tag):
    m = PoolRounds(rounds=4, d=128, heads=4, rule="delta", hops=3).to(dev)
    m.load_state_dict(torch.load("E:/alchemy-s08/pool/%s.pt" % tag, map_location=dev)); m.eval()
    rec = []
    orig = m.read_pool
    def hooked(M, x, Kf=None, Vf=None, bf=None):
        B, Q, _ = x.shape
        if Kf is None:
            return orig(M, x, Kf, Vf, bf)
        not_self = ~torch.eye(Q, dtype=torch.bool, device=x.device)
        denom = bf.sum(1, keepdim=True) - bf + 1.0
        wf = bf[:, None, None, :] * not_self[None, None]
        W_list, D_list, Wn, Dn = [], [], [], []
        for h in range(m.hops):
            q = torch.nn.functional.normalize(m.wq[h](m.ln[h](x)).view(B, Q, m.H, m.dk), dim=-1)
            rW = torch.einsum("bhvk,bqhk->bqhv", M, q)
            sim = torch.einsum("bfhk,bghk->bhgf", Kf, q) * wf / denom[:, None, :, None]
            rD = torch.einsum("bhgf,bfhv->bghv", sim, Vf)
            W_list.append(sim.abs().sum(1).cpu())          # (B, g, f) summed over heads
            Wn.append(rW.flatten(2).norm(dim=-1).cpu()); Dn.append(rD.flatten(2).norm(dim=-1).cpu())
            r = rW + rD
            x = x + m.wo[h](r.reshape(B, Q, m.H * m.dv)); x = x + m.ff[h](x)
            for j in range(m.ff_blocks - 1):
                x = x + m.ff_extra[h * (m.ff_blocks - 1) + j](x)
        rec.append((torch.stack(W_list, 1), torch.stack(Wn, -1), torch.stack(Dn, -1)))
        return x, torch.zeros(B, Q, m.hops, device=x.device)
    m.read_pool = hooked
    out = {}
    with torch.no_grad():
        for a in range(0, len(eps), 100):
            ch = eps[a:a + 100]; rec.clear()
            bt = C.probe_tensors(ch, dev)
            _, M = m.write_events(bt, cut=bt["cut"], per_event=False)
            m.rounds(M, bt["fs"], bt["fp"], R=4)
            for ri, (w, wn, dn) in enumerate(rec):         # ri 0 = model round 2
                w = w.numpy(); wn = wn.numpy(); dn = dn.numpy()
                for b in range(len(ch)):
                    cr, S, prem = info[a + b]
                    for g in np.flatnonzero((cr >= 1) & (cr <= 4)):
                        ww = w[b, :, g, :].sum(0); ww[g] = 0; tot = ww.sum()
                        d = out.setdefault(ri, {k: [] for k in
                            ["prem", "prem_ch", "tree", "tree_ch", "stone", "potion", "top_prem", "D_over_W"]})
                        pm = prem[g] & ~eye[g]; tr = S[g] & ~eye[g]
                        d["prem"].append(ww[pm].sum() / tot); d["prem_ch"].append(pm.sum() / 47)
                        d["tree"].append(ww[tr].sum() / tot); d["tree_ch"].append(tr.sum() / 47)
                        d["stone"].append(ww[same_s[g] & ~eye[g]].sum() / tot)
                        d["potion"].append(ww[same_p[g] & ~eye[g]].sum() / tot)
                        d["top_prem"].append(bool(pm[int(ww.argmax())]))
                        d["D_over_W"].append((dn[b, g] / wn[b, g]).mean())
    return {ri + 2: {k: float(np.mean(v)) for k, v in d.items()} for ri, d in out.items()}

res = {t: run(t) for t in sys.argv[1:]}
print(json.dumps(res, indent=1))
