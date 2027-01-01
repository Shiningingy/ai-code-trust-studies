"""Canvas rendering copied verbatim from qwen_square/run_draw.py (class Canvas, blind-reviewed there), without the
torch/transformers imports, so the Claude API run (run_sonnet.py) draws exactly the same pictures as the Qwen runs.
check_canvas_same.py renders a set of commands with both and asserts the images are identical.
"""
import math
import re

from PIL import Image, ImageDraw, ImageFont

SIZE, MARGIN = 512, 36


class Canvas:
    def __init__(self):
        self.items = []

    def apply(self, lines):
        """Returns the ignored lines with a reason. Tolerant of list markers, commas, parentheses and case (review)."""
        bad = []
        for ln in lines:
            s = re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", ln)
            s = s.replace(",", " ").replace("(", " ").replace(")", " ")
            t = s.split()
            if not t:
                continue
            cmd = t[0].lower()
            nnum = {"dot": 2, "text": 2, "arrow": 4}.get(cmd)
            if cmd == "clear" and len(t) == 1:
                self.items = []
                continue
            if nnum is None or len(t) < nnum + 1:
                bad.append("%s (not a command)" % ln)
                continue
            try:
                v = [float(x) for x in t[1:nnum + 1]]
            except ValueError:
                bad.append("%s (not numbers)" % ln)
                continue
            if not all(math.isfinite(x) for x in v):
                bad.append("%s (not numbers)" % ln)
                continue
            if not all(0 <= x <= 10 for x in v):
                bad.append("%s (outside 0-10)" % ln)
                continue
            self.items.append(tuple([cmd] + v + [" ".join(t[nnum + 1:])]))
        return bad

    def render(self):
        im = Image.new("RGB", (SIZE, SIZE), "white")
        d = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=15)
        small = ImageFont.load_default(size=11)
        sc = (SIZE - 2 * MARGIN) / 10.0

        def xy(x, y):
            return MARGIN + x * sc, SIZE - MARGIN - y * sc
        for k in range(11):                       # axis numbers on the border only; no interior grid (review: a grid
            a, _ = xy(k, 0)                       # invites placing stones on its corners)
            _, b = xy(0, k)
            d.line([(a, SIZE - MARGIN), (a, SIZE - MARGIN + 4)], fill=(150, 150, 150))
            d.line([(MARGIN - 4, b), (MARGIN, b)], fill=(150, 150, 150))
            d.text((a - 3, SIZE - MARGIN + 6), str(k), fill=(150, 150, 150), font=small)
            d.text((MARGIN - 18, b - 6), str(k), fill=(150, 150, 150), font=small)
        d.rectangle([xy(0, 10), xy(10, 0)], outline=(180, 180, 180))

        def label(x, y, s, fill, f):                                    # keep labels inside the image (review)
            w = d.textlength(s, font=f)
            x = min(x, SIZE - 4 - w)
            d.text((max(x, 2), max(y, 2)), s, fill=fill, font=f)
        for it in self.items:
            if it[0] == "arrow":
                (x1, y1), (x2, y2) = xy(it[1], it[2]), xy(it[3], it[4])
                vx, vy = x2 - x1, y2 - y1
                n = max((vx * vx + vy * vy) ** 0.5, 1e-6)
                ux, uy = vx / n, vy / n
                ox, oy = -uy * 4, ux * 4                  # shift to one side of travel: reversed pairs separate (review)
                x1, y1, x2, y2 = x1 + ox, y1 + oy, x2 + ox, y2 + oy
                d.line([(x1, y1), (x2, y2)], fill=(30, 80, 200), width=2)
                hx, hy = x2 - 12 * ux, y2 - 12 * uy
                d.polygon([(x2, y2), (hx - 6 * uy, hy + 6 * ux), (hx + 6 * uy, hy - 6 * ux)], fill=(30, 80, 200))
                label((x1 + x2) / 2 + ox * 3, (y1 + y2) / 2 + oy * 3 - 8, it[5], (30, 80, 200), font)
        for it in self.items:
            if it[0] == "dot":
                x, y = xy(it[1], it[2])
                d.ellipse([x - 5, y - 5, x + 5, y + 5], fill="black")
                label(x + 7, y - 18, it[3], "black", font)
            elif it[0] == "text":
                x, y = xy(it[1], it[2])
                label(x, y - 8, it[3], (120, 40, 40), font)
        return im
