"""Why do the seed-1 fast-memory runs stall? (Study 08, brain-area plan step 1, 2026-12-24)

In seeds 0 and 2 the fast-weight memory (model_fw.py) learns recall like attention does;
in seed 1 both write rules stop at loss ~1.9 with recall at the guessing level (0.51), on
CPU and GPU alike. This script looks inside the trained and the untrained networks on one
fixed batch of episodes and reports, per network:

  beta          mean write strength (sigmoid of wb), real events only
  key_cos       mean |cosine| between the keys of two different events in one episode
                (near 1 = every event is written to the same place, so nothing can be told apart)
  read/q        size of what the memory read adds (W_o M q) relative to the question state
  loss          cross-entropy on the batch
  loss_no_mem   the same with the memory wiped (beta = 0: nothing is written)
  mem_gain      loss_no_mem - loss: how much the answers depend on the memory
  grad shares   (untrained networks only) share of the first gradient's size per part

Run:  python 32_fw_stall_check.py   (CPU; reads checkpoints from E:\\alchemy-s08)
"""
import copy
import os

import numpy as np
import torch
import torch.nn.functional as F

import data as D
from model_fw import FastMem

CK = r"E:\alchemy-s08"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "stage_a", "step1", "32_fw_stall_check.txt")


def stats(model, bt):
    model.eval()
    B, T = bt["typ"].shape
    real = (bt["typ"] != D.EV_PAD)
    with torch.no_grad():
        e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        k = F.normalize(model.wk(e).view(B, T, model.H, model.dk), dim=-1)
        beta = torch.sigmoid(model.wb(e))
        beta_mean = float(beta[real].mean())
        # key similarity between different real events of the same episode, per head
        cos = torch.einsum("bthk,bshk->bhts", k, k).abs()
        pair = (real[:, :, None] & real[:, None, :]) & ~torch.eye(T, dtype=torch.bool)[None]
        key_cos = float(cos.permute(0, 2, 3, 1)[pair].mean())
        # size of the read relative to the question state, at the end of the episode
        out = model(bt, keep_states=True)
        M = out["mem"][:, -1]
        q0 = model.q_mlp(torch.cat([model.stone(bt["qs"][:, -1]), model.potion(bt["qp"][:, -1])], -1))
        x = q0
        ratios = []
        for h in range(model.hops):
            q = F.normalize(model.wq[h](model.ln[h](x)).view(B, x.shape[1], model.H, model.dk), dim=-1)
            r = torch.einsum("bhvk,bqhk->bqhv", M, q).reshape(B, x.shape[1], -1)
            add = model.wo[h](r)
            ratios.append(float(add.norm(dim=-1).mean() / x.norm(dim=-1).mean()))
            x = x + add
            x = x + model.ff[h](x)
        mask = bt["valid"].unsqueeze(-1).expand_as(bt["qy"])
        loss = float(F.cross_entropy(out["logits"][mask], bt["qy"][mask]))
        wiped = copy.deepcopy(model)
        wiped.wb.weight.zero_()
        wiped.wb.bias.fill_(-1e4)
        loss_nm = float(F.cross_entropy(wiped(bt)["logits"][mask], bt["qy"][mask]))
    return {"beta": beta_mean, "key_cos": key_cos, "read/q": ratios[0], "loss": loss,
            "loss_no_mem": loss_nm, "mem_gain": loss_nm - loss}


def grad_shares(model, bt):
    model.train()
    model.zero_grad()
    logits = model(bt)["logits"]
    mask = bt["valid"].unsqueeze(-1).expand_as(bt["qy"])
    F.cross_entropy(logits[mask], bt["qy"][mask]).backward()
    g = {}
    for n, p in model.named_parameters():
        part = n.split(".")[0]
        g[part] = g.get(part, 0.0) + float(p.grad.pow(2).sum())
    tot = sum(g.values())
    return {k: v / tot for k, v in g.items()}


def recall_mass(model, bt):
    """On questions whose (stone, potion) was already shown as an experiment, where does the mass go?"""
    model.eval()
    with torch.no_grad():
        p = model(bt)["logits"].softmax(-1)                                   # (B, T+1, Q, S)
    typ, a, b, c = (bt[k].numpy() for k in ("typ", "a", "b", "c"))
    qs, qp, qy, valid = (bt[k].numpy() for k in ("qs", "qp", "qy", "valid"))
    p = p.numpy()
    B, T1, Q = qs.shape
    tot = {"correct": 0.0, "ep_stones": 0.0, "q_stone": 0.0, "n": 0}
    for i in range(B):
        seen_st = set()
        shown = {}
        for t in range(T1):
            for j in range(Q):
                if valid[i, t] and (qs[i, t, j], qp[i, t, j]) in shown:
                    pr = p[i, t, j]
                    tot["correct"] += pr[qy[i, t, j]]
                    tot["ep_stones"] += pr[list(seen_st)].sum()
                    tot["q_stone"] += pr[qs[i, t, j]]
                    tot["n"] += 1
            if t < T1 - 1 and typ[i, t] != D.EV_PAD:
                seen_st.add(a[i, t])
                if typ[i, t] == D.EV_EXP:
                    seen_st.add(c[i, t])
                    shown[(a[i, t], b[i, t])] = c[i, t]
    n = max(tot["n"], 1)
    return {k: (v / n if k != "n" else v) for k, v in tot.items()}


def main():
    bt = {k: torch.from_numpy(v) for k, v in D.batch(np.random.default_rng(4242), 256).items()}
    lines = ["fast-memory stall check, one batch of 256 fresh episodes (rng 4242)", ""]
    hdr = "%-26s %6s %8s %7s %6s %11s %8s" % ("network", "beta", "key_cos", "read/q", "loss", "loss_no_mem", "mem_gain")
    lines += ["Untrained starting weights (torch.manual_seed(s) then build, as 03_train.py does):", hdr]
    shares = {}
    for s in (0, 1, 2):
        torch.manual_seed(s)
        m = FastMem(d=128, rule="delta", hops=1)
        r = stats(m, bt)
        lines.append("%-26s %6.3f %8.3f %7.3f %6.3f %11.3f %8.3f" % ("init seed %d" % s, r["beta"], r["key_cos"],
                     r["read/q"], r["loss"], r["loss_no_mem"], r["mem_gain"]))
        shares[s] = grad_shares(m, bt)
    lines += ["", "Trained (4,500 steps or 30 min):", hdr]
    for tag in ("S1_fw_delta_s0", "S1_fw_delta_s2", "S1_fw_delta_s1g", "S1_fw_hebb_s0", "S1_fw_hebb_s2", "S1_fw_hebb_s1g"):
        path = os.path.join(CK, tag + ".pt")
        if not os.path.exists(path):
            continue
        m = FastMem(d=128, rule="hebb" if "hebb" in tag else "delta", hops=1)
        m.load_state_dict(torch.load(path, map_location="cpu"))
        r = stats(m, bt)
        lines.append("%-26s %6.3f %8.3f %7.3f %6.3f %11.3f %8.3f" % (tag, r["beta"], r["key_cos"], r["read/q"],
                     r["loss"], r["loss_no_mem"], r["mem_gain"]))
    lines += ["", "Share of the first gradient's size (squared norm) per part, untrained:"]
    parts = list(shares[0])
    lines.append("%-10s" % "part" + "".join("%9s" % ("seed %d" % s) for s in shares))
    for p in parts:
        lines.append("%-10s" % p + "".join("%9.3f" % shares[s][p] for s in shares))
    lines += ["", "Where the probability goes on RECALL questions (this exact stone + potion was already shown):",
              "%-26s %8s %10s %10s %8s" % ("network", "correct", "ep_stones", "q_stone", "n")]
    for tag in ("S1_fw_delta_s0", "S1_fw_delta_s2", "S1_fw_delta_s1g", "S1_fw_hebb_s1g", "S1_tf_s1g"):
        path = os.path.join(CK, tag + ".pt")
        if not os.path.exists(path):
            continue
        if tag.startswith("S1_tf"):
            from model_tf import build
            m = build("tf")
        else:
            m = FastMem(d=128, rule="hebb" if "hebb" in tag else "delta", hops=1)
        m.load_state_dict(torch.load(path, map_location="cpu"))
        r = recall_mass(m, bt)
        lines.append("%-26s %8.3f %10.3f %10.3f %8d" % (tag, r["correct"], r["ep_stones"], r["q_stone"], r["n"]))
    lines.append("  correct = mass on the shown result; ep_stones = mass on any stone that appeared in the episode;")
    lines.append("  q_stone = mass on the question's own stone (\"nothing happens\")")
    text = "\n".join(lines)
    print(text)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write(text + "\n")


if __name__ == "__main__":
    main()
