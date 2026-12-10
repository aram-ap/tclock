#!/usr/bin/env python3
"""Generate docs/demo.svg: the README sample drawn as rectangles, so it looks
the same in every browser (the block glyph is missing from many fonts)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tclock

CW, CH, PAD = 10, 20, 2            # cell width/height (px), padding (cells)
FG, DIM, BG = "#00ffff", "#9aa5b1", "#111820"

now, left, until = "08:30:00", "03:00:00", "until 11:30:00"
clock, count = tclock.render(now), tclock.render(left)
cols = max(len(clock[0]), len(count[0]), len(until))
rows = 5 + 1 + 1 + 1 + 5
W, H = (cols + 2 * PAD) * CW, (rows + 2 * PAD) * CH
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
       f'role="img" aria-label="tclock showing 08:30:00 with a countdown of 03:00:00 until 11:30:00">',
       f'<rect width="100%" height="100%" rx="8" fill="{BG}"/>',
       f'<g fill="{FG}" shape-rendering="crispEdges">']

def blocks(lines, row0):
    off = (cols - len(lines[0])) // 2  # center each block
    for dy, line in enumerate(lines):
        x = 0
        while x < len(line):
            if line[x] == "█":
                n = 1
                while x + n < len(line) and line[x + n] == "█":
                    n += 1
                out.append(f'<rect x="{(PAD + off + x) * CW}" y="{(PAD + row0 + dy) * CH}" width="{n * CW}" height="{CH}"/>')
                x += n
            else:
                x += 1

blocks(clock, 0)
blocks(count, 5 + 3)
out.append("</g>")
out.append(f'<text x="{W // 2}" y="{(PAD + 6) * CH + 15}" text-anchor="middle" fill="{DIM}" '
           f'font-family="ui-monospace,Menlo,Consolas,monospace" font-size="16">{until}</text>')
out.append("</svg>")
path = os.path.join(os.path.dirname(__file__), "demo.svg")
open(path, "w").write("\n".join(out) + "\n")
print("wrote", path)
