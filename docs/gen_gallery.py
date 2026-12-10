#!/usr/bin/env python3
"""Generate docs/styles.svg, docs/colors.svg, docs/cava.svg, docs/backgrounds.gif and docs/effects.gif for the README.

Every character is drawn as shapes (rectangles, circles, lines), not as text in
a font, so the images look the same in every browser: many fonts lack the block,
box-drawing, braille and shade characters, or draw them with gaps. Colors come
from tclock's own contrast functions, so the dim labels, shadows and unlit dots
are the shades tclock really draws on a 24-bit terminal.
"""
import os, sys, unicodedata
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tclock as T

CW, CH = 8, 16                       # cell size in px
TERM_BG, TERM_FG = (17, 24, 32), (208, 208, 208)  # a dark terminal, for tiles without --bg
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
DIRS = {"UP": "u", "DOWN": "d", "LEFT": "l", "RIGHT": "r", "VERTICAL": "ud", "HORIZONTAL": "lr"}


STROKES = {}   # (color, width, crisp) -> path segments, drawn as one <path> each
CIRCLES = {}   # color -> [(cx, cy, r)], drawn in one <g> each


def num(v):
    """A coordinate, without needless decimals."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def stroke(f, weight, seg, crisp=True):
    STROKES.setdefault((f, weight, crisp), []).append(seg)
    return ""


def dot(f, cx, cy, r):
    CIRCLES.setdefault(f, []).append((cx, cy, r))
    return ""


def flush():
    """The strokes and dots collected so far, as a few grouped elements."""
    out = [f'<path d="{"".join(segs)}" fill="none" stroke="{f}" stroke-width="{w}"'
           + (' stroke-linecap="square" shape-rendering="crispEdges"' if crisp else "") + "/>"
           for (f, w, crisp), segs in STROKES.items()]
    out += [f'<g fill="{f}">' + "".join(f'<circle cx="{num(x)}" cy="{num(y)}" r="{num(r)}"/>' for x, y, r in ds) + "</g>"
            for f, ds in CIRCLES.items()]
    STROKES.clear(); CIRCLES.clear()
    return "".join(out)


def hexc(c):
    return "#%02x%02x%02x" % c


def blend(a, b, t):
    return tuple(round(y + (x - y) * t) for x, y in zip(a, b))


def cell(ch, x, y, color):
    """SVG for one character cell at pixel (x, y)."""
    f, o = hexc(color), ord(ch)
    cx, cy = x + CW / 2, y + CH / 2
    if ch == " ":
        return ""
    if ch == "█":
        return f'<rect x="{x}" y="{y}" width="{CW}" height="{CH}" fill="{f}"/>'
    if ch in "▀▄":
        return f'<rect x="{x}" y="{y + (0 if ch == "▀" else CH / 2)}" width="{CW}" height="{CH / 2}" fill="{f}"/>'
    if ch == "░":  # light shade: a sparse grid of pixels, like a terminal draws it
        return "".join(f'<rect x="{x + i}" y="{y + j + (i // 2) % 2 * 2}" width="1" height="1" fill="{f}"/>'
                       for i in range(0, CW, 2) for j in range(0, CH, 4))
    if ch in "◢◣◤◥":  # diagonal half cells: a triangle without one corner
        tl, tr, bl, br = (x, y), (x + CW, y), (x, y + CH), (x + CW, y + CH)
        pts = {"◢": (tr, br, bl), "◣": (tl, br, bl), "◤": (tl, tr, bl), "◥": (tl, tr, br)}[ch]
        return f'<polygon points="{" ".join(f"{num(a)},{num(b)}" for a, b in pts)}" fill="{f}"/>'
    if 0x1FB00 <= o <= 0x1FB3B or ch in "▌▐":  # sextants: 2x3 blocks
        n = {"▌": 21, "▐": 42}.get(ch) or o - 0x1FB00 + 1
        n += (n >= 21 and ch not in "▌▐") + (n >= 41 and ch not in "▌▐")
        return "".join(f'<rect x="{num(x + CW / 2 * (b % 2))}" y="{num(y + CH / 3 * (b // 2))}" '
                       f'width="{num(CW / 2)}" height="{num(CH / 3)}" fill="{f}"/>' for b in range(6) if n >> b & 1)
    if ch == "●":
        return dot(f, cx, cy, CW * 0.36)
    if ch == "·":
        return dot(f, cx, cy, CW * 0.13)
    if 0x2800 <= o <= 0x28FF:  # braille: dots on a 2x4 grid
        bits = ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3))
        for b, (c, r) in enumerate(bits):
            if o - 0x2800 >> b & 1:
                dot(f, x + CW * (0.3 + 0.4 * c), y + CH * (0.125 + 0.25 * r), CW * 0.13)
        return ""
    if 0x2500 <= o <= 0x257F:
        return box(unicodedata.name(ch), x, y, cx, cy, f)
    return (f'<text x="{cx}" y="{y + CH * 0.8}" fill="{f}" font-family="{FONT}" font-size="{CH * 0.95}" '
            f'font-weight="bold" text-anchor="middle">{ch.replace("&", "&amp;").replace("<", "&lt;")}</text>')


def box(name, x, y, cx, cy, f):
    """Box-drawing characters, worked out from their Unicode names."""
    words = name.split()[2:]  # drop "BOX DRAWINGS"
    weight = {"LIGHT": 1.4, "HEAVY": 2.6, "DOUBLE": 1.2}[words[0]]
    dirs = "".join(DIRS.get(w, "") for w in words[1:])
    edge = {"u": (cx, y), "d": (cx, y + CH), "l": (x, cy), "r": (x + CW, cy)}
    line = lambda a, b: stroke(f, weight, f"M{num(a[0])} {num(a[1])}L{num(b[0])} {num(b[1])}")
    if "DASH" in words and "VERTICAL" in words:  # the lcd colon
        return line((cx, y + CH * 0.22), (cx, y + CH * 0.42)) + line((cx, y + CH * 0.58), (cx, y + CH * 0.78))
    if "DASH" in words:  # the flip cards' fold
        return line((x + CW * 0.15, cy), (x + CW * 0.4, cy)) + line((x + CW * 0.6, cy), (x + CW * 0.85, cy))
    if "ARC" in words:  # rounded corner
        a, b = (edge[d] for d in dirs)
        return stroke(f, weight, f"M{num(a[0])} {num(a[1])}Q{num(cx)} {num(cy)} {num(b[0])} {num(b[1])}", False)
    if words[0] == "DOUBLE":  # two parallel lines, offset g to each side
        g, out = 1.6, []
        if dirs in ("ud", "lr"):  # straight: two full-length lines
            for s in (-g, g):
                out.append(line((cx + s, y), (cx + s, y + CH)) if dirs == "ud" else line((x, cy + s), (x + CW, cy + s)))
            return "".join(out)
        # corner: h = +1 if it opens right, v = +1 if it opens down; each pair of
        # lines starts where its partner line crosses, so the corner closes neatly
        h, v = (1 if "r" in dirs else -1), (1 if "d" in dirs else -1)
        for s in (-g, g):
            out.append(line((cx + s, cy + s * h * v), (cx + s, edge["d" if v > 0 else "u"][1])))
            out.append(line((cx + s * h * v, cy + s), (edge["r" if h > 0 else "l"][0], cy + s)))
        return "".join(out)
    return "".join(line((cx, cy), edge[d]) for d in dirs)


def colors_for(fg, bg):
    """(digits, dim digit parts, labels) as tclock draws them on a 24-bit terminal."""
    if bg is None:  # no --bg: the terminal's own background; dim is a fainter shade
        return fg, blend(fg, TERM_BG, 0.45), blend(fg, TERM_BG, 0.6)
    return (fg, T.blend_until(fg, bg, 0.4, 1.6, False),
            T.blend_until(fg, bg, 0.6, min(4.5, T.contrast(fg, bg)) - 0.01, False))


PATTERNS = {}  # shade color -> <pattern> definition


def shade_fill(color, dense=False):
    pid = ("medium" if dense else "shade") + hexc(color)[1:]
    f, n = hexc(color), 2 if dense else 4
    PATTERNS[pid] = (f'<pattern id="{pid}" width="{n}" height="{n}" patternUnits="userSpaceOnUse">'
                     f'<rect width="1" height="1" fill="{f}"/><rect x="{n // 2}" y="{n // 2}" width="1" height="1" '
                     f'fill="{f}"/></pattern>')
    return f"url(#{pid})"


def block(lines, x0, y0, width, fg, bg):
    """SVG for tclock frame lines, each centered in width cells. Runs of block or
    shade cells in one color become a single rectangle."""
    digit, dim, label = colors_for(fg, bg)
    out = []
    for i, (text, attr, *dimchars) in enumerate(lines):
        dimchars = dimchars[0] if dimchars else ""
        pad = (width - len(text)) // 2
        color = lambda ch: (label if attr & T.DIM else digit) if attr & T.TEXT else (dim if ch in dimchars else digit)
        j, y = 0, y0 + i * CH
        while j < len(text):
            ch, x = text[j], x0 + (pad + j) * CW
            if ch == T.SIDE:
                ch = "█"  # 3d's side faces: solid, in the dim color
            if ch in "█▀▄░▒▓":
                n = 1
                while j + n < len(text) and text[j + n] == text[j] and color(text[j + n]) == color(text[j]):
                    n += 1
                top, h = (y + CH / 2, CH / 2) if ch == "▄" else (y, CH / 2 if ch == "▀" else CH)
                fill = shade_fill(color(text[j]), ch == "▒") if ch in "░▒" else hexc(color(text[j]))
                extra = ' fill-opacity="0.75"' if ch == "▓" else ""  # dark shade: the color at three quarters
                out.append(f'<rect x="{x}" y="{top}" width="{n * CW}" height="{h}" fill="{fill}"{extra}/>')
                j += n
            else:
                out.append(cell(ch, x, y, color(ch)))
                j += 1
    return "".join(out) + flush()


def svg(w, h, body, label):
    defs = "<defs>" + "".join(PATTERNS.values()) + "</defs>\n" if PATTERNS else ""
    PATTERNS.clear()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{label}">\n{defs}{body}\n</svg>\n')


def caption(text, x, y, color=(154, 165, 177), size=13):
    return (f'<text x="{x}" y="{y}" fill="{hexc(color)}" font-family="{FONT}" font-size="{size}" '
            f'text-anchor="middle">{text}</text>')


def styles_svg():
    """Every style showing 12:34, two columns, name under each."""
    import random
    random.seed("styles")  # scramble's characters: the same picture every time
    names, cols, gap = T.STYLES, 3, 3
    lines_for = lambda n: ([r for line in T.word_time(datetime(2026, 1, 1, 12, 34)) for r in T.render(line, n, 1, True)]
                           if n == "words" else [T.scramble(r) for r in T.render("12:34", n)])
    tiles = [(n, [(r, T.fg_attr((0, 255, 255)), T.DIM_CHARS.get(n, "")) for r in lines_for(n)]) for n in names]
    tw = max(len(l[0][0]) for _, l in tiles) + 6
    th = max(len(l) for _, l in tiles) + gap
    rows = -(-len(tiles) // cols)
    W, H = cols * tw * CW, rows * th * CH + CH
    body = [f'<rect width="100%" height="100%" rx="8" fill="{hexc(TERM_BG)}"/>']
    for k, (name, lines) in enumerate(tiles):
        col, row = k % cols, k // cols
        x0, y0 = col * tw * CW, (row * th + 1) * CH + (th - gap - len(lines)) * CH // 2
        body.append(block(lines, x0, y0, tw, (0, 255, 255), None))
        body.append(caption(f"-s {name}", x0 + tw * CW / 2, (row * th + th) * CH - 2))
    return svg(W, H, "\n".join(body), f"tclock's {len(names)} digit styles, each showing 12:34")


def colors_svg():
    """Example color and background combinations, with the command under each."""
    now = datetime(2026, 12, 10, 8, 30, 0)
    spec = T.parse_target("11:30am")
    ex = [  # (command shown, style, size, fg, bg, countdown only, hh:mm)
        ("tclock -s outline", "outline", 1, (0, 255, 255), None, False, False),
        ("-c white --bg red -s dots", "dots", 1, (255, 255, 255), T.bg_rgb("red"), False, False),
        ("-c '#ff8800' --bg '#102040' -s shadow", "shadow", 1, (255, 136, 0), (16, 32, 64), False, False),
        ("--bg white -c black -s double", "double", 1, (0, 0, 0), (255, 255, 255), False, False),
        ("-c yellow --bg purple -s lcd -z 2 -f hh:mm", "lcd", 2, T.fg_rgb("yellow"), T.bg_rgb("purple"), False, True),
        ("-c lavender --bg indigo -s braille -z 2 -o", "braille", 2, T.fg_rgb("lavender"), T.bg_rgb("indigo"), True, False),
    ]
    tiles = []
    for cmd, style, size, fg, bg, only, hm in ex:
        lines = T.frame(now, spec, None, False, False, False, style, size, T.fg_attr(fg), secs=not hm, only=only)
        tiles.append((cmd, fg, bg, lines))
    cols = 2
    tw = max(max(len(l[0]) for l in ls) for *_, ls in tiles) + 6
    th = max(len(ls) for *_, ls in tiles) + 4
    rows = -(-len(tiles) // cols)
    W, H = cols * tw * CW + (cols + 1) * CW, rows * th * CH + (rows + 1) * CW
    body = [f'<rect width="100%" height="100%" rx="8" fill="#0b0f14"/>']
    for k, (cmd, fg, bg, lines) in enumerate(tiles):
        col, row = k % cols, k // cols
        x, y = CW + col * (tw * CW + CW), CW + row * (th * CH + CW)
        body.append(f'<rect x="{x}" y="{y}" width="{tw * CW}" height="{th * CH}" rx="6" fill="{hexc(bg or TERM_BG)}"/>')
        y0 = y + (th - 2 - len(lines)) * CH // 2
        body.append(block(lines, x, y0, tw, fg, bg))
        cap = colors_for(fg, bg)[2] if bg else (154, 165, 177)  # like tclock's dim labels
        body.append(caption(cmd, x + tw * CW / 2, y + th * CH - 10, cap))
    return svg(W, H, "\n".join(body), "tclock color examples: digit colors, backgrounds and styles")


def grid_svg(grid, x0, y0, fg, base):
    """SVG for a tclock screen grid: each cell's background (runs of one color as
    one rectangle), then its character in its own color."""
    out, rgb = [], lambda v: (v >> 16 & 255, v >> 8 & 255, v & 255)
    _, _, label = colors_for(fg, None)
    for y, row in enumerate(grid):
        x = 0
        while x < len(row):
            a = row[x][1]
            if not a & T.HAS_BG:
                x += 1
                continue
            n = 1
            while x + n < len(row) and row[x + n][1] >> 34 == a >> 34 and row[x + n][1] & T.HAS_BG:
                n += 1
            out.append(f'<rect x="{x0 + x * CW}" y="{y0 + y * CH}" width="{n * CW}" height="{CH}" fill="{hexc(rgb(a >> 34))}" shape-rendering="crispEdges"/>')
            x += n
        for x, (ch, a) in enumerate(row):
            if ch != " ":
                c = rgb(a >> 9) if a & T.HAS_FG and not a & T.TEXT else label if a & T.TEXT else TERM_FG
                if a & T.DIM and not a & T.TEXT:
                    c = blend(c, base, 0.5)
                out.append(cell(ch, x0 + x * CW, y0 + y * CH, c))
    return "".join(out) + flush()


def backgrounds_frames(frames=60, warm=40, every=1):
    """Every background effect (-B) running side by side: one SVG per 0.1 s
    step of tclock's own animation, after warm steps to get each one going (the
    rain falling, the tubes growing). The clock ticks along, and the dvd tile
    bounces and changes color at the edges as tclock does."""
    import random
    random.seed("backgrounds")  # the same animation every time
    start, base = datetime(2026, 12, 10, 12, 34, 56), (0, 0, 0)
    h, w, cols, step = 21, 84, 2, T.Backdrop.STEP  # roomy screens: the clock a small part of each
    white = T.fg_rgb("white")
    dvd_colors = [white, (0, 255, 255), (255, 135, 0), (175, 95, 255), (135, 255, 0), (255, 95, 175)]
    fxs = [fx for fx in T.BG_EFFECTS[1:] if fx != "cava"]  # cava needs sound playing: docs/cava.svg
    tiles = {fx: T.Backdrop(fx) for fx in fxs}
    fg_of = {fx: white for fx in fxs}  # tclock -c white -B ...
    rows = -(-len(fxs) // cols)
    tw, th = w * CW, h * CH + CH * 3
    W, H = cols * tw + (cols + 1) * CW, rows * th + (rows + 1) * CW
    for n in range(warm + frames):
        t = n * step
        now = start + timedelta(seconds=t)
        body = [f'<rect width="100%" height="100%" rx="8" fill="#0b0f14"/>']
        for k, fx in enumerate(fxs):
            fg = fg_of[fx]
            lines = T.frame(now, None, None, False, False, False, "small", 1, T.fg_attr(fg))
            bh, bw = len(lines), max(len(l[0]) for l in lines)
            b = tiles[fx]
            r = b.advance(t, h, w, (*T.block_at(h, w, bh, bw, (1, 1)), bh, bw))
            if b.bounced:  # dvd: a new color at every edge
                fg_of[fx] = dvd_colors[(dvd_colors.index(fg) + 1) % len(dvd_colors)]
            if n < warm:
                continue
            grid = [[(" ", 0)] * w for _ in range(h)]
            T.place(grid, lines, (1, 1), r[:2])
            if fx != "dvd":
                b.paint(grid, r, t, fg, base)
            x, y = CW + k % cols * (tw + CW), CW + k // cols * (th + CW)
            body.append(f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="6" fill="{hexc(base)}"/>')
            body.append(grid_svg(grid, x, y + CH // 2, fg, base))
            body.append(caption(f"-B {fx}", x + tw / 2, y + th - 14, size=22))  # still readable drawn small
        if n >= warm and (n - warm) % every == 0:
            yield svg(W, H, "\n".join(body), "tclock's background effects: " + ", ".join(fxs))


def cava_svg():
    """-B cava, with made-up bar heights (a spectrum with two peaks) in place of
    cava's: the same picture every time, without sound playing. White digits,
    then the rainbow on synthwave's colors."""
    import math, random
    random.seed("cava")
    spectrum = lambda n: [min(1, 0.55 * math.exp(-((i - n * 0.25) / (n * 0.12)) ** 2)
                              + 0.35 * math.exp(-((i - n * 0.7) / (n * 0.1)) ** 2) + 0.08 + 0.1 * random.random())
                          for i in range(n)]
    real, T.CAVA.get = T.CAVA.get, spectrum
    h, w, cols = 21, 84, 2
    tiles = [("-B cava -c white", (255, 255, 255), (0, 0, 0), "none"),
             ("-B cava -e rainbow --theme synthwave", T.parse_color("#ff7edb"), T.parse_color("#262335"), "rainbow")]
    tw, th = w * CW, h * CH + CH * 3
    W, H = cols * tw + (cols + 1) * CW, th + 2 * CW
    body = ['<rect width="100%" height="100%" rx="8" fill="#0b0f14"/>']
    try:
        for k, (cap, fg, base, effect) in enumerate(tiles):
            lines = T.frame(datetime(2026, 12, 10, 15, 23, 5), None, None, False, False, False, "block", 1, T.fg_attr(fg))
            bh, bw = len(lines), max(len(l[0]) for l in lines)
            rect = (*T.block_at(h, w, bh, bw, (1, 1)), bh, bw)
            grid = [[(" ", 0)] * w for _ in range(h)]
            T.place(grid, lines, (1, 1), rect[:2])
            if effect != "none":
                T.effect_colors(grid, effect, base, 0.0)
            T.Backdrop("cava").paint(grid, rect, 0.0, fg, base, T.VIVID, effect)
            x, y = CW + k * (tw + CW), CW
            body.append(f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="6" fill="{hexc(base)}"/>')
            body.append(grid_svg(grid, x, y + CH // 2, fg, base))
            body.append(caption(cap, x + tw / 2, y + th - 14, size=16))
    finally:
        T.CAVA.get = real
    return svg(W, H, "\n".join(body), "tclock's cava background effect: bars of the sound playing, behind the clock")


def encode_gif(path, frames, fps, zoom):
    """A looping GIF from SVG frames: each drawn with rsvg-convert at zoom, then
    one GIF by ffmpeg, with a palette made for these frames."""
    import shutil, subprocess, tempfile
    for tool in ("rsvg-convert", "ffmpeg"):
        if not shutil.which(tool):
            sys.exit(f"gen_gallery: {os.path.basename(path)} needs {tool}")
    with tempfile.TemporaryDirectory() as tmp:
        for n, frame in enumerate(frames):
            src = os.path.join(tmp, f"{n:03d}.svg")
            open(src, "w").write(frame)
            subprocess.run(["rsvg-convert", "-z", str(zoom), src, "-o", os.path.join(tmp, f"{n:03d}.png")], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", os.path.join(tmp, "%03d.png"),
                        "-vf", "split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];"
                        "[b][p]paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", path], check=True)


def backgrounds_gif(path, frames=60, every=2, zoom=0.625):
    """docs/backgrounds.gif from backgrounds_frames(). Every other 0.1 s step is
    kept (5 frames a second), and the frames are drawn at 62.5%, whole pixels
    per cell (5 x 10) so the gradients show no seams. The gradients change a
    little everywhere in every frame, so each frame costs nearly a whole
    picture: fewer, smaller frames keep the file small."""
    encode_gif(path, backgrounds_frames(frames, every=every), round(1 / T.Backdrop.STEP / every), zoom)


def effects_frames(fps=5, seconds=8):
    """The color effects (-e) on a few styles and backgrounds, one SVG per
    frame. The rainbow drifts through every hue in 8 seconds, so 8 seconds of
    frames loop without a jump."""
    start = datetime(2026, 12, 10, 12, 34, 56)
    h, w, cols = 13, 80, 2
    tiles = [  # (caption, style, digit color, background, effect)
        ("-e gradient", "block", (0, 255, 255), None, "gradient"),
        ("-e rainbow", "block", (0, 255, 255), None, "rainbow"),
        ("-e gradient -s 3d -c orange", "3d", T.fg_rgb("orange"), None, "gradient"),
        ("-e rainbow -s smooth --bg white", "smooth", (0, 255, 255), (255, 255, 255), "rainbow"),
    ]
    rows = -(-len(tiles) // cols)
    tw, th = w * CW, h * CH + CH * 3
    W, H = cols * tw + (cols + 1) * CW, rows * th + (rows + 1) * CW
    for n in range(fps * seconds):
        t = n / fps
        now = start + timedelta(seconds=int(t))
        body = [f'<rect width="100%" height="100%" rx="8" fill="#0b0f14"/>']
        for k, (cap, style, fg, bg, effect) in enumerate(tiles):
            base = bg or (0, 0, 0)
            lines = T.frame(now, None, None, False, False, False, style, 1, T.fg_attr(fg))
            grid = [[(" ", 0)] * w for _ in range(h)]
            T.place(grid, lines, (1, 1))
            T.effect_colors(grid, effect, bg, t)
            x, y = CW + k % cols * (tw + CW), CW + k // cols * (th + CW)
            body.append(f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="6" fill="{hexc(base)}"/>')
            body.append(grid_svg(grid, x, y + CH // 2, fg, base))
            cap_color = (90, 98, 108) if bg and T.text_on(bg) == (0, 0, 0) else (154, 165, 177)  # gray on either
            body.append(caption(cap, x + tw / 2, y + th - 14, cap_color, size=22))
        yield svg(W, H, "\n".join(body), "tclock's color effects: gradient and rainbow, on several styles")


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    for name, make in (("styles.svg", styles_svg), ("colors.svg", colors_svg), ("cava.svg", cava_svg)):
        path = os.path.join(here, name)
        open(path, "w").write(make())
        print("wrote", path)
    path = os.path.join(here, "backgrounds.gif")
    backgrounds_gif(path)
    print("wrote", path)
    path = os.path.join(here, "effects.gif")
    encode_gif(path, effects_frames(), 5, 0.625)
    print("wrote", path)
