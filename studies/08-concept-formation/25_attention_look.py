"""Which events does a question read? A small, readable look (Study 08, 2026-12-14).

Zili Luo's question: events reach the question through attention, so which events does
each question pick? For a few episodes (default 3), at the last step, a few questions of
each kind (shown / rule-fixed but not shown / open) are shown with every decoder head's
attention weight on START and on each event.

Things to know when reading it:
- The question attends to ENCODER STATES, one per event. After 3 encoder layers each state
  is its event plus what it read from earlier events, so "weight on event 5" means "on the
  state at event 5", which may also carry earlier events.
- Weights add up to 1 over START and the events; nothing is cut out. START is the
  "nothing to read" slot (an attention sink).
- Marked events: "same" = the shown experiment itself (for shown questions); "needed" = an
  experiment in a smallest set of shown experiments that fixes the answer, checked exactly
  over all worlds (as in 17_miss_depth.py; sets of up to 3; more than one smallest set may
  exist, the first found is marked).

Writes a text file and an HTML page with one table per question.
"""
import argparse
import html
import importlib
import itertools
import os
import pickle

import numpy as np
import torch

import oracle as orc
from model_tf import build

train = importlib.import_module("03_train")
ap = argparse.ArgumentParser()
ap.add_argument("--ckpt", default=r"E:\alchemy-s08\TF_long2_s0.pt")
ap.add_argument("--probe", default=r"E:\alchemy-s08\probe_300.pkl")
ap.add_argument("--episodes", type=int, default=3)
ap.add_argument("--per-kind", type=int, default=2)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default="output/stage_a/inside/25_attention_look")
args = ap.parse_args()
rng = np.random.default_rng(args.seed)

model = build("tf")
model.load_state_dict(torch.load(args.ckpt, map_location="cpu"))
model.eval()
eps, labels = pickle.load(open(args.probe, "rb"))
W = orc.Worlds()
COL = [np.ascontiguousarray(W.table[:, e]) for e in range(48)]


def fixes(facts, s, p):
    m = np.ones(len(COL[0]), bool)
    for a, b, c in facts:
        m &= COL[a * 6 + b] == c
    out = COL[s * 6 + p][m]
    return bool((out == out[0]).all())


LET = "ABCDEFGH"


def stone_name(ep, s):
    return "%s(corner %s, level %d)" % (LET[s], format(int(ep["sigma"][s]), "03b"), orc.level(ep["sigma"], s))


def potion_name(ep, p):
    k = int(ep["pmap"][p])
    return "P%d(axis %d, %s)" % (p, k // 2, "+" if k % 2 else "-")


# episodes with at least 8 experiments
pick = [i for i, ep in enumerate(eps) if sum(1 for e in ep["events"] if e[0] == 0) >= 8][:args.episodes]

txt, page = [], []
for i in pick:
    ep = eps[i]
    T = len(ep["events"])
    bt = train.probe_tensors([ep])
    with torch.no_grad():
        e = model.embed_event(bt["typ"], bt["a"], bt["b"], bt["c"])
        x = torch.cat([model.start.view(1, 1, -1), e], 1)
        h = model.enc(x, mask=torch.triu(torch.ones(T + 1, T + 1, dtype=torch.bool), 1))
        q = model.q_mlp(torch.cat([model.stone(bt["qs"][:, T]), model.potion(bt["qp"][:, T])], -1))   # (1, 48, d) last step
        att = []
        for blk in model.dec:
            o, w = blk.att(blk.ln1(q), h, h, need_weights=True, average_attn_weights=False)
            att.append(w[0].numpy())                                                # (heads, 48, T+1)
            q = q + o
            q = q + blk.ff(blk.ln2(q))
        pr = torch.einsum("bnd,sd->bns", model.out(q), model.stone.weight).softmax(-1)[0].numpy()  # (48, POOL)
    facts, ev_lab = [], ["START (nothing shown)"]
    for kd, s, p in ep["events"]:
        if kd == 0:
            o = orc.outcome(ep["sigma"], ep["pmap"], s, p)
            facts.append((s, p, o, len(ev_lab)))
            ev_lab.append("%s + %s -> %s" % (LET[s], "P%d" % p, LET[o] + ("  (nothing happens)" if o == s else "")))
        else:
            ev_lab.append("reward: %s is level %d" % (LET[s], orc.level(ep["sigma"], s)))
    po = labels[i][T]["outcome"]
    shown = {(a, b): pos for a, b, _, pos in facts}
    kinds = {}
    for q_ in range(48):
        s, p = divmod(q_, 6)
        kinds.setdefault("shown" if (s, p) in shown else ("fixed, not shown" if po[q_].max() == 1 else "open"), []).append(q_)
    head = ["Episode %d: %d events (%d experiments). Stones A-H with their hidden corner; potions P0-P5 with their hidden axis."
            % (i, T, len(facts))]
    head += ["  stones: " + ", ".join(stone_name(ep, s) for s in range(8)),
             "  potions: " + ", ".join(potion_name(ep, p) for p in range(6))]
    txt += head + [""]
    page.append("<h2>Episode %d</h2><p>%s</p>" % (i, "<br>".join(html.escape(l) for l in head[1:])))
    for kind in ("shown", "fixed, not shown", "open"):
        qs_ = kinds.get(kind, [])
        for q_ in rng.permutation(qs_)[:args.per_kind]:
            s, p = divmod(int(q_), 6)
            truth_o = orc.outcome(ep["sigma"], ep["pmap"], s, p)
            top = int(pr[q_].argmax()); top_s = list(ep["st"]).index(top) if top in ep["st"] else -1
            mark = {}
            if kind == "shown":
                mark[shown[(s, p)]] = "same"
            elif kind == "fixed, not shown":
                F = [(a, b, c) for a, b, c, _ in facts]
                found = None
                for k in (1, 2, 3):
                    for sub in itertools.combinations(range(len(F)), k):
                        if fixes([F[j] for j in sub], s, p):
                            found = sub
                            break
                    if found:
                        break
                for j in (found or ()):
                    mark[facts[j][3]] = "needed"
                need = "smallest set: %d experiments" % len(found) if found else "no set of up to 3 experiments (needs more, or rewards)"
            title = "%s + P%d ?  [%s]  true: %s   network: %s (%.2f)%s" % (
                LET[s], p, kind, LET[truth_o], LET[top_s] if top_s >= 0 else "token %d" % top, pr[q_].max(),
                ("   " + need) if kind == "fixed, not shown" else "")
            txt.append("  " + title)
            cols = ["L%dH%d" % (l + 1, hh) for l in range(2) for hh in range(att[0].shape[0])]
            txt.append("    %-44s %s" % ("", " ".join("%5s" % c for c in cols)))
            rows_html = []
            for pos in range(T + 1):
                ws = [att[l][hh, q_, pos] for l in range(2) for hh in range(att[0].shape[0])]
                tag = mark.get(pos, "")
                txt.append("    %-6s %-37s %s" % (tag, ev_lab[pos][:37], " ".join("%5.2f" % w for w in ws)))
                cells = "".join('<td style="background:rgba(37,99,235,%.2f);color:%s">%s</td>'
                                % (min(w, 1) * 0.9, "#fff" if w > 0.5 else "#111", ("%.2f" % w) if w >= 0.05 else "")
                                for w in ws)
                rows_html.append('<tr class="%s"><td class="tag">%s</td><td class="ev">%s</td>%s</tr>'
                                 % (tag, tag, html.escape(ev_lab[pos]), cells))
            txt.append("")
            page.append("<h3>%s</h3><table><tr><th></th><th>event</th>%s</tr>%s</table>"
                        % (html.escape(title), "".join("<th>%s</th>" % c for c in cols), "".join(rows_html)))

css = """body{font-family:system-ui,sans-serif;max-width:1100px;margin:24px auto;color:#111;padding:0 16px}
table{border-collapse:collapse;margin-bottom:20px;font-size:13px}td,th{border:1px solid #ddd;padding:3px 6px}
td.ev{white-space:nowrap}td.tag{font-weight:600;color:#b45309}tr.same td.ev,tr.needed td.ev{font-weight:600}
th{background:#f4f4f5;font-weight:600}h3{font-size:15px;margin-top:28px}p{font-size:13px;color:#444}"""
intro = """<h1>Which events does each question read?</h1><p>20-hour network, last step of each episode. Columns: decoder
layer 1 and 2, heads 0-3. Each column adds up to 1 over START and the events; darker = more weight; numbers shown from 0.05.
The question reads encoder states, so the weight on an event also reaches what that state took from earlier events.
<b>same</b> = the shown experiment itself; <b>needed</b> = in a smallest set of experiments that fixes the answer (exact,
over all worlds).</p>"""
open(args.out + ".html", "w", encoding="utf-8").write(
    "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Attention look</title><style>%s</style></head><body>%s%s</body></html>"
    % (css, intro, "".join(page)))
open(args.out + ".txt", "w", encoding="utf-8").write("\n".join(txt) + "\n")
print("\n".join(txt))
