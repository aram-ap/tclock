#!/usr/bin/env python3
"""Generate docs/demo.svg, the README's opening sample: the clock with a
countdown, drawn by tclock itself as shapes (see gen_gallery.py), so it looks
the same in every browser."""
import os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_gallery as G
T = G.T

CW, CH, PAD = G.CW, G.CH, 2  # padding in cells
FG = (0, 255, 255)           # tclock's default cyan

now = datetime(2026, 12, 10, 8, 30, 0)
lines = T.frame(now, T.parse_target("11:30am"), None, False, False, False, "block", 1, T.fg_attr(FG))
cols = max(len(l[0]) for l in lines) + 2 * PAD
W, H = cols * CW, (len(lines) + 2 * PAD) * CH
body = [f'<rect width="100%" height="100%" rx="8" fill="{G.hexc(G.TERM_BG)}"/>',
        G.block(lines, 0, PAD * CH, cols, FG, None)]
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo.svg")
open(path, "w").write(G.svg(W, H, "\n".join(body),
                            "tclock showing 08:30:00 with a countdown of 03:00:00 until 11:30:00"))
print("wrote", path)
