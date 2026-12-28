"""Allen's question (2026-12-28 afternoon): in "s7+p3 -> s12" and "s7+p5 -> s4", does s7 activate the same cells?
Measures, for the v0.2 KC layer (cfg kc, seed 0), which KCs fire at each round of one event, and the overlap
between events that share the stone, share the potion, or share nothing. The KC layer does not depend on the
reservoir (PN channels -> KC only), so no reservoir run is needed. Tokens are arbitrary pool indices.
Run: python output/stage_a/step3/v02_dev/kc_overlap.py  (from the study folder)"""
import sys, os
sys.path.insert(0, os.getcwd())
import numpy as np, torch
import model_reservoir as MR

R = MR.Reservoir(dict(MR.DEFAULT, kc=True, fast_hebb=False), "cpu", 0)
c = R.c
STEP = ["stone", "stone", "potion", "potion", "outcome", "outcome", "rest", "rest"]


def event_kcs(s, p, o):
    """KC sets per round for one event (stone s, potion p, outcome o), starting from silence."""
    st = R.init_state((1,))
    rounds = [R._chan(0, s)] * 2 + [R._chan(1, p)] * 2 + [R._chan(2, o)] * 2 + [np.zeros(R.P, np.float32)] * 2
    out = []
    for ch in rounds:
        pn, kc, kctr = R.kc_step(st, torch.tensor(ch)[None])
        st.update(pn=pn, kc=kc, kctr=kctr)
        out.append(set(torch.nonzero(kc[0]).flatten().tolist()))
    return out


def jac(a, b):
    return len(a & b) / max(1, len(a | b))


events = {"s7+p3->s12": (7, 3, 12), "s7+p5->s4": (7, 5, 4), "s9+p3->s2": (9, 3, 2), "s1+p8->s20": (1, 8, 20)}
K = {k: event_kcs(*v) for k, v in events.items()}
print(f"n_kc {c['n_kc']}, k_act {R.k_act} (APL keeps the top {c['kc_frac']:.0%}), claws {c['k_claw']}, "
      f"pn_decay {c['pn_decay']}, kc_theta {c['kc_theta']}")
print("\nactive KCs per round:")
for k in events:
    print(f"  {k:12s}", [len(x) for x in K[k]])
pairs = [("s7+p3->s12", "s7+p5->s4", "same stone"), ("s7+p3->s12", "s9+p3->s2", "same potion"),
         ("s7+p3->s12", "s1+p8->s20", "nothing shared")]
print("\nJaccard overlap of the active KC sets, per round (1 = same cells, 0 = disjoint):")
print("  " + " ".join(f"{s:>7s}" for s in STEP))
for a, b, lab in pairs:
    print("  " + " ".join(f"{jac(x, y):7.2f}" for x, y in zip(K[a], K[b])) + f"   {lab}")

# claws: how many KCs listen to stone-role s7 at all, and to s7 together with p3
s7, p3, p5 = R.role_off[0] + 7, R.role_off[1] + 3, R.role_off[1] + 5
W = R.Wkc.numpy() > 0
print(f"\nKCs with a claw on stone s7: {W[:, s7].sum()};  on s7 and p3: {(W[:, s7] & W[:, p3]).sum()};"
      f"  on s7 and p5: {(W[:, s7] & W[:, p5]).sum()}")
# reservoir input cells: stone role vs outcome role of the same token
a, b = set(R.in_cells[0][7]), set(R.in_cells[2][7])
print(f"reservoir input cells for s7: as stone {len(a)}, as outcome {len(b)}, shared {len(a & b)}")
