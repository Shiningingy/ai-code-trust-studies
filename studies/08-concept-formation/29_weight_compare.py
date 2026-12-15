"""Compare two trained networks by their weights (Study 08, 2026-12-14).

All attention runs started from the same weights (torch seed 0), so the starting point can be
rebuilt and each run's change measured. Default: the 20-hour fresh-data run (generalises)
against TF_grok2_s0 (memorised a fixed set of 10,112 episodes; weight decay 0.1).

Per block of the network:
  size      norm of the weights
  moved     how far training moved them, relative to the start: |W - W0| / |W0|
  same way  cosine between the two runs' changes (W_a - W0) and (W_b - W0): 1 = same change,
            0 = unrelated changes
  rank      effective number of directions in the change of the block's weight matrices
            (participation ratio of singular values): few = a focused change
Per attention head (decoder and encoder): cosine between the two runs' query-key matrices
W_Q W_K^T (what the head matches on) and value-output matrices (what it carries), each taken
as the change from the start.
Embedding geometry: correlation between the two runs of the token-to-token cosine tables of
stone and potion embeddings (token ids carry no meaning, so only their relations can match).
Sanity: each run's distance to the rebuilt seed-0 start vs to a seed-1 start.
"""
import argparse
import os

import numpy as np
import torch

from model_tf import build

ap = argparse.ArgumentParser()
ap.add_argument("--a", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--b", default=r"E:\alchemy-s08\TF_grok2_s0.pt")
ap.add_argument("--out", default=None)
args = ap.parse_args()


def init(seed):
    torch.manual_seed(seed)
    return {k: v.detach().clone() for k, v in build("tf").state_dict().items()}


W0, W1 = init(0), init(1)
A = torch.load(args.a, map_location="cpu")
Bm = torch.load(args.b, map_location="cpu")
na, nb = os.path.basename(args.a)[:-3], os.path.basename(args.b)[:-3]


def flat(sd, keys):
    return torch.cat([sd[k].flatten().float() for k in keys])


def cos(x, y):
    return float((x @ y) / (x.norm() * y.norm() + 1e-12))


def eff_rank(M):
    s = torch.linalg.svdvals(M)
    return float(s.sum() ** 2 / (s ** 2).sum()) if s.sum() > 0 else 0.0


lines = ["Weights: %s (a) vs %s (b), both started from torch seed 0" % (na, nb), ""]
keys = list(W0.keys())
fa, fb, f0, f1 = flat(A, keys), flat(Bm, keys), flat(W0, keys), flat(W1, keys)
lines.append("sanity: distance to the seed-0 start / to a seed-1 start: a %.1f / %.1f, b %.1f / %.1f"
             % ((fa - f0).norm(), (fa - f1).norm(), (fb - f0).norm(), (fb - f1).norm()))
lines.append("whole network: size a %.1f, b %.1f, start %.1f; moved a %.2f, b %.2f; same way %.3f"
             % (fa.norm(), fb.norm(), f0.norm(), (fa - f0).norm() / f0.norm(), (fb - f0).norm() / f0.norm(), cos(fa - f0, fb - f0)))
lines.append("")

BLOCKS = [("stone/potion/reward embeddings", ["stone.", "potion.", "reward."]), ("event roles + event MLP", ["role", "ev_mlp", "start"]),
          ("encoder layer 1", ["enc.layers.0."]), ("encoder layer 2", ["enc.layers.1."]), ("encoder layer 3", ["enc.layers.2."]),
          ("question MLP", ["q_mlp."]), ("decoder layer 1", ["dec.0."]), ("decoder layer 2", ["dec.1."]), ("read-out MLP", ["out."])]
lines.append("  %-32s | %7s %7s %7s | %7s %7s | %8s | %s" % ("block", "size a", "size b", "start", "moved a", "moved b", "same way", "rank of change a / b"))
for name, pre in BLOCKS:
    ks = [k for k in keys if any(k.startswith(p) for p in pre)]
    xa, xb, x0 = flat(A, ks), flat(Bm, ks), flat(W0, ks)
    mats = [k for k in ks if W0[k].dim() == 2 and min(W0[k].shape) > 8]
    ra = np.mean([eff_rank((A[k] - W0[k]).float()) for k in mats]) if mats else float("nan")
    rb = np.mean([eff_rank((Bm[k] - W0[k]).float()) for k in mats]) if mats else float("nan")
    lines.append("  %-32s | %7.1f %7.1f %7.1f | %7.2f %7.2f | %8.3f | %.1f / %.1f"
                 % (name, xa.norm(), xb.norm(), x0.norm(), (xa - x0).norm() / x0.norm(), (xb - x0).norm() / x0.norm(), cos(xa - x0, xb - x0), ra, rb))
lines.append("")

# ---------- per head ----------
d, H = 128, 4
dh = d // H


def heads(sd, prefix, in_name, out_name):
    Win, Wout = sd[prefix + in_name].float(), sd[prefix + out_name].float()
    Wq, Wk, Wv = Win[:d], Win[d:2 * d], Win[2 * d:]
    res = []
    for h in range(H):
        sl = slice(h * dh, (h + 1) * dh)
        qk = Wq[sl].T @ Wk[sl]                    # (d, d): what a query vector matches in a key vector
        ov = Wout[:, sl] @ Wv[sl]                 # (d, d): what is carried from the key position
        res.append((qk, ov))
    return res


lines.append("Per head: cosine between the two runs (match = query-key matrix, carry = value-output matrix);")
lines.append("  raw = the trained matrices; change = trained minus start. 'moved' = |change| / |start| for a and b")
lines.append("  %-10s | %9s %9s | %9s %9s | %s" % ("head", "match raw", "change", "carry raw", "change", "moved match a / b"))
for lname, prefix, i_n, o_n in ([("enc L%d" % (l + 1), "enc.layers.%d.self_attn." % l, "in_proj_weight", "out_proj.weight") for l in range(3)]
                                + [("dec L%d" % (l + 1), "dec.%d.att." % l, "in_proj_weight", "out_proj.weight") for l in range(2)]):
    ha, hb, h0 = heads(A, prefix, i_n, o_n), heads(Bm, prefix, i_n, o_n), heads(W0, prefix, i_n, o_n)
    for h in range(H):
        (qa, oa), (qb, ob), (q0, o0) = ha[h], hb[h], h0[h]
        lines.append("  %-10s | %9.3f %9.3f | %9.3f %9.3f | %.2f / %.2f"
                     % ("%s H%d" % (lname, h), cos(qa.flatten(), qb.flatten()), cos((qa - q0).flatten(), (qb - q0).flatten()),
                        cos(oa.flatten(), ob.flatten()), cos((oa - o0).flatten(), (ob - o0).flatten()),
                        (qa - q0).norm() / q0.norm(), (qb - q0).norm() / q0.norm()))
lines.append("")

# ---------- embedding geometry ----------
lines.append("Embedding geometry: correlation of token-to-token cosine tables (off-diagonal)")
for nm in ("stone.weight", "potion.weight"):
    def table(E):
        E = E.float(); E = E / E.norm(dim=1, keepdim=True)
        C = E @ E.T
        return C[~torch.eye(len(C), dtype=torch.bool)]
    ta, tb, t0 = table(A[nm]), table(Bm[nm]), table(W0[nm])
    lines.append("  %-14s a vs b %.3f | a vs start %.3f | b vs start %.3f | mean |cos| a %.3f, b %.3f, start %.3f"
                 % (nm.split(".")[0], float(np.corrcoef(ta, tb)[0, 1]), float(np.corrcoef(ta, t0)[0, 1]), float(np.corrcoef(tb, t0)[0, 1]),
                    ta.abs().mean(), tb.abs().mean(), t0.abs().mean()))
txt = "\n".join(lines)
print(txt)
if args.out:
    open(args.out, "w", encoding="utf-8").write(txt + "\n")
