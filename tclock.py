#!/usr/bin/env python3
"""tclock: tty-clock style clock, with an optional countdown to a target time underneath.

usage: tclock [-12|-24] [-c COLOR|-r] [-s STYLE] [-z SIZE] [-a ANCHOR] [--simple] [--noinput] [-T] [TARGET]     e.g. tclock 11:30am | tclock 17:00 | tclock +90m
  TARGET  optional; without it, just the clock is shown.
          HH:MM, HH:MM:SS, 11:30am/pm; or relative: +90m, +1h30m, +45s, +2d
          (days count as hours), or -HH:MM:SS / -HH:MM (e.g. -01:30:00)
  -12     12-hour display (AM/PM);  -t is an alias
  -24     24-hour display (default)
  -c      color name (default cyan); run with -l to list them
  -r      start with a random color (the r key picks another)
  -s      digit style: block (default), small, hash, shadow, dots,
          led, braille, outline, double, seg, lcd;
          --styles lists them (s and S step through them)
  -z      size, 1 (default) to 8; shrinks to fit the terminal (+/- keys)
  -a      position: tl tc tr / ml c mr / bl bc br (default c = centered);
          also top-left, top, right, bottom-right, center, etc.
  --simple  no extras: just the clock (and the countdown, if TARGET is given);
            no "until" label, no "? help" hint, no "time's up!"
  --noinput  ignore the keyboard: no keys, no ? help; quit with Ctrl-C
  -T      draw the countdown as T-HH:MM:SS (long form: --use-t)
  -l      list colors;  -v  version
Keys: ? show all keys, q quit, c cycle color, r random color, t toggle 12h/24h,
      s / S next / previous digit style, +/- bigger/smaller,
      1-9 move like a numpad (7 top-left, 5 center, 3 bottom-right),
      arrow keys move one step.
"""
import curses, functools, itertools, random, re, sys, time
from datetime import datetime, timedelta

DIGITS = {
    "0": ["███", "█ █", "█ █", "█ █", "███"],
    "1": ["  █", "  █", "  █", "  █", "  █"],
    "2": ["███", "  █", "███", "█  ", "███"],
    "3": ["███", "  █", "███", "  █", "███"],
    "4": ["█ █", "█ █", "███", "  █", "  █"],
    "5": ["███", "█  ", "███", "  █", "███"],
    "6": ["███", "█  ", "███", "█ █", "███"],
    "7": ["███", "  █", "  █", "  █", "  █"],
    "8": ["███", "█ █", "███", "█ █", "███"],
    "9": ["███", "█ █", "███", "  █", "███"],
    ":": [" ", "█", " ", "█", " "],
    "T": ["███", " █ ", " █ ", " █ ", " █ "],
    "-": ["  ", "  ", "██", "  ", "  "],
    " ": ["   "] * 5,
}


def _half(bitmap):
    """Squash a 5-row bitmap into 3 rows of half blocks (two pixel rows per cell)."""
    pick = {("█", "█"): "█", ("█", " "): "▀", (" ", "█"): "▄", (" ", " "): " "}
    out = {}
    for ch, rows in bitmap.items():
        if len(rows) % 2:
            rows = rows + [" " * len(rows[0])]
        out[ch] = ["".join(pick[a, b] for a, b in zip(rows[i], rows[i + 1]))
                   for i in range(0, len(rows), 2)]
    return out


def _lineset(chars):
    """Map (up, down, left, right) edge flags to box-drawing characters.

    chars lists: vertical, horizontal, the four corners (down-right, down-left,
    up-right, up-left), the four tees (no left, no right, no up, no down), the
    cross, then the four line ends (up, down, left, right).
    """
    keys = [(1, 1, 0, 0), (0, 0, 1, 1),
            (0, 1, 0, 1), (0, 1, 1, 0), (1, 0, 0, 1), (1, 0, 1, 0),
            (1, 1, 0, 1), (1, 1, 1, 0), (0, 1, 1, 1), (1, 0, 1, 1),
            (1, 1, 1, 1), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)]
    return {(0, 0, 0, 0): " ", **dict(zip(keys, chars))}


ROUNDED = _lineset("│─╭╮╰╯├┤┬┴┼╵╷╴╶")
DOUBLE = _lineset("║═╔╗╚╝╠╣╦╩╬║║══")


def _outline(bitmap, lines=ROUNDED, seg=1):
    """Trace the edges of a block bitmap with box-drawing lines.

    Each output row is a row of pixel corners; a corner's character joins the
    edges (between a filled and an empty pixel) that meet at it.
    """
    out = {}
    for ch, rows in bitmap.items():
        h, w = len(rows), len(rows[0])
        on = lambda y, x: 0 <= y < h and 0 <= x < w and rows[y][x] != " "
        glyph = []
        for y in range(h + 1):
            row = ""
            for x in range(w + 1):
                up = on(y - 1, x - 1) != on(y - 1, x)
                down = on(y, x - 1) != on(y, x)
                left = on(y - 1, x - 1) != on(y, x - 1)
                right = on(y - 1, x) != on(y, x)
                row += lines[up, down, left, right]
                if x < w:
                    row += (lines[0, 0, 1, 1] if right else " ") * seg
            glyph.append(row)
        out[ch] = glyph
    return out


def _shadow(bitmap, fill="█", shade="░", xscale=2):
    """Block bitmap with a drop shadow one row down and one column to the right.

    The bitmap is widened first, so the shadow is offset by a single cell
    rather than a whole (two-column) pixel.
    """
    out = {}
    for ch, rows in bitmap.items():
        rows = ["".join(c * xscale for c in r) for r in rows]
        h, w = len(rows), len(rows[0])
        on = lambda y, x: 0 <= y < h and 0 <= x < w and rows[y][x] != " "
        out[ch] = ["".join(fill if on(y, x) else shade if on(y - 1, x - 1) else " "
                           for x in range(w + 1)) for y in range(h + 1)]
    return out


def _dots(bitmap, lit="●", unlit="·"):
    """Dot-matrix display: every pixel is a dot, lit or not, one column apart."""
    return {ch: [" ".join(lit if c != " " else unlit for c in r) for r in rows]
            for ch, rows in bitmap.items()}


def _braille(bitmap):
    """Pack a fine pixel bitmap into braille cells, 2 pixels wide by 4 tall."""
    bits = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))  # [row][col]
    out = {}
    for ch, rows in bitmap.items():
        h, w = len(rows), len(rows[0])
        on = lambda y, x: y < h and x < w and rows[y][x] != "."
        glyph = []
        for y in range(0, h, 4):
            row = ""
            for x in range(0, w, 2):
                n = sum(bits[dy][dx] for dy in range(4) for dx in range(2) if on(y + dy, x + dx))
                row += chr(0x2800 + n) if n else " "  # blank braille renders oddly in some fonts
            glyph.append(row)
        out[ch] = glyph
    return out


# 8x12 pixel digits for braille (4 cells wide, 3 rows tall); '#' is on
FINE = {
    "0": [".######.", "########", "##....##", "##....##", "##....##", "##....##",
          "##....##", "##....##", "##....##", "##....##", "########", ".######."],
    "1": ["...##...", "..###...", ".####...", "...##...", "...##...", "...##...",
          "...##...", "...##...", "...##...", "...##...", ".######.", ".######."],
    "2": [".######.", "########", "##....##", "......##", ".....###", "..#####.",
          ".####...", "###.....", "##......", "##......", "########", "########"],
    "3": [".######.", "########", "##....##", "......##", "......##", "..#####.",
          "..#####.", "......##", "......##", "##....##", "########", ".######."],
    "4": ["##....##", "##....##", "##....##", "##....##", "##....##", "##....##",
          "########", "########", "......##", "......##", "......##", "......##"],
    "5": ["########", "########", "##......", "##......", "#######.", "########",
          "......##", "......##", "......##", "##....##", "########", ".######."],
    "6": [".######.", "########", "##......", "##......", "#######.", "########",
          "##....##", "##....##", "##....##", "##....##", "########", ".######."],
    "7": ["########", "########", "......##", "......##", ".....##.", "....##..",
          "...##...", "...##...", "...##...", "...##...", "...##...", "...##..."],
    "8": [".######.", "########", "##....##", "##....##", "##....##", ".######.",
          ".######.", "##....##", "##....##", "##....##", "########", ".######."],
    "9": [".######.", "########", "##....##", "##....##", "##....##", "##....##",
          "########", ".#######", "......##", "......##", "########", ".######."],
    ":": ["..", "..", "##", "##", "..", "..", "..", "..", "##", "##", "..", ".."],
    "T": ["########", "########"] + ["...##..."] * 10,
    "-": ["......"] * 5 + ["######"] * 2 + ["......"] * 5,
    " ": ["........"] * 12,
}


def _stretch(glyphs, n):
    """Widen 3-column line-art glyphs by repeating the middle column n times."""
    keep = {":", "T"}  # these have a vertical stroke in the middle column
    return {ch: rows if ch in keep else [r[0] + r[1] * n + r[2:] for r in rows]
            for ch, rows in glyphs.items()}


def _scale(bitmap, n):
    """Enlarge a pixel bitmap n times in both directions."""
    return {ch: ["".join(c * n for c in r) for r in rows for _ in range(n)]
            for ch, rows in bitmap.items()}


def _grow(glyphs, n, cont):
    """Make 3-row line-art glyphs taller: insert n copies of a continuation row
    after the top and the middle row. cont(row above, row below) builds it."""
    return {ch: [rows[0], *[cont(rows[0], rows[1])] * n, rows[1],
                 *[cont(rows[1], rows[2])] * n, rows[2]]
            for ch, rows in glyphs.items()}


SEG_RAW = {  # seven-segment, plain ASCII
    "0": [" _ ", "| |", "|_|"], "1": ["   ", "  |", "  |"],
    "2": [" _ ", " _|", "|_ "], "3": [" _ ", " _|", " _|"],
    "4": ["   ", "|_|", "  |"], "5": [" _ ", "|_ ", " _|"],
    "6": [" _ ", "|_ ", "|_|"], "7": [" _ ", "  |", "  |"],
    "8": [" _ ", "|_|", "|_|"], "9": [" _ ", "|_|", " _|"],
    ":": [" ", ".", "."], "T": ["___", " | ", " | "],
    "-": ["   ", " _ ", "   "], " ": ["   "] * 3,
}
LCD_RAW = {  # seven-segment, heavy box-drawing lines
    "0": ["┏━┓", "┃ ┃", "┗━┛"], "1": ["  ╻", "  ┃", "  ╹"],
    "2": ["╺━┓", "┏━┛", "┗━╸"], "3": ["╺━┓", " ━┫", "╺━┛"],
    "4": ["╻ ╻", "┗━┫", "  ╹"], "5": ["┏━╸", "┗━┓", "╺━┛"],
    "6": ["┏━╸", "┣━┓", "┗━┛"], "7": ["╺━┓", "  ┃", "  ╹"],
    "8": ["┏━┓", "┣━┫", "┗━┛"], "9": ["┏━┓", "┗━┫", "╺━┛"],
    ":": [" ", "╏", " "], "T": ["╺┳╸", " ┃ ", " ╹ "],
    "-": ["   ", "╺━╸", "   "], " ": ["   "] * 3,
}
# seg: a segment's verticals continue upward, minus its "_" bars and colon dots
_SEG_CONT = lambda above, below: below.replace("_", " ").replace(".", " ")
# lcd: continue every line that leaves the row above going down
_LCD_CONT = lambda above, below: "".join("┃" if c in "┏┓┃┣┫╻┳" else " " for c in above)
STYLES = ["block", "small", "hash", "shadow", "dots", "led",
          "braille", "outline", "double", "seg", "lcd"]
MAX_SIZE = 8


@functools.lru_cache(maxsize=None)
def font(style, size=1):
    """(glyphs, columns per glyph pixel, columns between glyphs) for a style.

    Pixel styles enlarge their bitmap before drawing, so outlines, shadows and
    dots stay one cell thin; terminal cells are tall, so pixels are 2 wide.
    """
    big = _scale(DIGITS, size)
    if style == "block": return big, 2, 2 * size
    if style == "small": return _half(big), 2, 2 * size
    if style == "hash": return {c: [r.replace("█", "#") for r in g] for c, g in big.items()}, 2, 2 * size
    if style == "shadow": return _shadow(big), 1, 2 * size - 1
    if style == "dots": return _dots(big), 1, 2
    if style == "led": return _dots(big, unlit=" "), 1, 2
    if style == "braille": return _braille(_scale(FINE, size)), 1, size
    if style == "outline": return _outline(big), 1, size
    if style == "double": return _outline(big, DOUBLE), 1, size
    if style == "seg": return _grow(_stretch(SEG_RAW, 2 * size), 2 * (size - 1), _SEG_CONT), 1, size
    if style == "lcd": return _grow(_stretch(LCD_RAW, 2 * size), 2 * (size - 1), _LCD_CONT), 1, size
    raise KeyError(style)


DIM = {"dots": "·", "shadow": "░"}  # characters drawn dim (unlit dots, the shadow)
X256 = dict(  # 256-color cube indices; ignore the terminal theme's ANSI palette
    cyan=51, green=46, yellow=226, red=196, magenta=201, blue=33, white=231,
    orange=208, pink=213, purple=135, lime=154, teal=37, aqua=87, gold=220,
    coral=203, salmon=209, sky=117, mint=121, lavender=183, indigo=63,
    brown=130, gray=245, black=240,
)
VERSION = "0.1.3"
# anchor = (row, col) on a 3x3 grid; 0=top/left, 1=middle, 2=bottom/right
ANCHORS = {
    "tl": (0, 0), "tc": (0, 1), "tr": (0, 2),
    "ml": (1, 0), "c": (1, 1), "mr": (1, 2),
    "bl": (2, 0), "bc": (2, 1), "br": (2, 2),
}
ANCHOR_ALIASES = {
    "top-left": "tl", "top": "tc", "top-center": "tc", "top-right": "tr",
    "left": "ml", "middle-left": "ml", "center": "c", "middle": "c",
    "right": "mr", "middle-right": "mr",
    "bottom-left": "bl", "bottom": "bc", "bottom-center": "bc", "bottom-right": "br",
}
NUMPAD = {  # keys 1-9 pick an anchor, laid out like a numeric keypad
    "7": (0, 0), "8": (0, 1), "9": (0, 2),
    "4": (1, 0), "5": (1, 1), "6": (1, 2),
    "1": (2, 0), "2": (2, 1), "3": (2, 2),
}
ARROWS = {  # arrow keys step the anchor one cell across the 3x3 grid
    curses.KEY_UP: (-1, 0), curses.KEY_DOWN: (1, 0),
    curses.KEY_LEFT: (0, -1), curses.KEY_RIGHT: (0, 1),
}
HINT_SECONDS = 5  # the "? help" reminder disappears after this long
COLORS = list(X256)
# "r" / -r pick from these; "black" is left out because it vanishes on dark backgrounds
RANDOM_POOL = [c for c in COLORS if c != "black"]


def parse_target(s):
    s = s.strip().lower()
    # +1d12h30m15s: a duration from now (days are folded into hours when shown)
    m = re.fullmatch(r"\+(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", s)
    if m and any(m.groups()):
        d, h, mi, se = (int(x or 0) for x in m.groups())
        return ("rel", timedelta(days=d, hours=h, minutes=mi, seconds=se), s)
    # -HH:MM:SS or -HH:MM (optionally t-HH:MM:SS): a duration written like the display
    m = re.fullmatch(r"t?-(\d+):(\d{2})(?::(\d{2}))?", s)
    if m:
        h, mi, se = int(m[1]), int(m[2]), int(m[3] or 0)
        return ("rel", timedelta(hours=h, minutes=mi, seconds=se), s)
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        sys.exit(f"tclock: can't parse target '{s}'")
    h, mi, se, ap = int(m[1]), int(m[2] or 0), int(m[3] or 0), m[4]
    if ap == "pm" and h < 12: h += 12
    if ap == "am" and h == 12: h = 0
    return ("abs", (h, mi, se), s)


def next_target(spec, now, fixed):
    if spec[0] == "rel":
        return fixed
    h, mi, se = spec[1]
    t = now.replace(hour=h, minute=mi, second=se, microsecond=0)
    return t if t > now else t + timedelta(days=1)


def render(s, style="block", size=1):
    glyphs, xscale, gap = font(style, size)
    height = len(glyphs[" "])
    rows = [""] * height
    for ch in s:
        g = glyphs.get(ch, glyphs[" "])
        for i in range(height):
            rows[i] += "".join(c * xscale for c in g[i]) + " " * gap
    return [r[: len(r) - gap] for r in rows]


def place(scr, lines, anchor):
    """Draw lines as one block at a 3x3 grid anchor (row, col).

    Each line is (text, attr) or (text, attr, dim): characters in dim are drawn
    dimmed and without bold (bold and dim cancel out in many terminals).
    """
    h, w = scr.getmaxyx()
    bw = max(len(line[0]) for line in lines)
    bh = len(lines)
    ay, ax = anchor
    m = 1  # margin from the terminal edge
    x = max(0, (m, (w - bw) // 2, w - bw - m)[ax])
    y = max(0, (m if h > bh else 0, (h - bh) // 2, h - bh - m)[ay])
    for i, (t, attr, *dim) in enumerate(lines):
        if y + i >= h: break
        pad = (bw - len(t)) // 2  # center each line within the block
        dim = dim[0] if dim else ""
        dim_attr = (attr & ~curses.A_BOLD) | curses.A_DIM
        col = x + pad
        for is_dim, run in itertools.groupby(t[: max(0, w - x - pad)], lambda c: c in dim):
            run = "".join(run)
            try:
                scr.addstr(y + i, col, run, dim_attr if is_dim else attr)
            except curses.error:  # writing the bottom-right cell raises; harmless
                pass
            col += len(run)


HELP = [
    ("q / Esc", "quit"),
    ("c", "cycle color"),
    ("r", "random color"),
    ("t", "toggle 12h / 24h"),
    ("s / S", "next / previous digit style"),
    ("+ / -", "bigger / smaller"),
    ("1-9", "move, like a numpad:"),
    ("", "7 8 9 = top    left / center / right"),
    ("", "4 5 6 = middle left / center / right"),
    ("", "1 2 3 = bottom left / center / right"),
    ("arrows", "move one step"),
    ("?", "show / hide this help"),
]


def help_lines(attr):
    kw = max(len(k) for k, _ in HELP)
    rows = [(f"{k:<{kw}}  {d}") for k, d in HELP]
    bw = max(len(r) for r in rows)
    lines = [("tclock keys".ljust(bw), attr | curses.A_BOLD), ("", 0)]
    lines += [(r.ljust(bw), 0) for r in rows]
    return lines


def hint(scr):
    h, w = scr.getmaxyx()
    try:
        scr.addstr(h - 1, 0, "? help"[: w - 1], curses.A_DIM)
    except curses.error:
        pass


def fmt_clock(now, h12):
    """24h: 08:30:00. 12h: 8:30:00 (no leading zero; AM/PM is drawn separately)."""
    if h12:
        return f"{now.hour % 12 or 12}:{now:%M:%S}"
    return now.strftime("%H:%M:%S")


def main(scr, spec, color, h12, anchor, simple=False, prefix=False, style="block", size=1,
         noinput=False):
    curses.curs_set(0)
    curses.use_default_colors()
    ci = COLORS.index(color)
    for i, n in enumerate(COLORS):
        c = X256[n] if curses.COLORS >= 256 else getattr(curses, "COLOR_" + n.upper(), curses.COLOR_WHITE)
        curses.init_pair(i + 1, c, -1)
    scr.timeout(100)
    start = datetime.now()
    fixed = start + spec[1] if spec and spec[0] == "rel" else None
    last = None
    show_help = False
    shown = size  # the size actually drawn, after shrinking to fit
    born = time.monotonic()
    while True:
        k = scr.getch()  # also paces the loop (100 ms timeout)
        if noinput: k = -1  # ignore every key; only Ctrl-C quits
        if k == 27 and show_help: show_help = False
        elif k in (ord("q"), 27): return
        if k == ord("?"): show_help = not show_help
        if k == ord("c"): ci = (ci + 1) % len(COLORS)
        if k == ord("r"): ci = COLORS.index(random.choice([c for c in RANDOM_POOL if c != COLORS[ci]]))
        if k == ord("t"): h12 = not h12
        if k == ord("s"): style = STYLES[(STYLES.index(style) + 1) % len(STYLES)]
        if k == ord("S"): style = STYLES[(STYLES.index(style) - 1) % len(STYLES)]
        # step from the size on screen, which may be smaller than asked for
        if k in (ord("+"), ord("=")): size = min(MAX_SIZE, shown + 1)
        if k in (ord("-"), ord("_")): size = max(1, shown - 1)
        if 0 <= k < 256 and chr(k) in NUMPAD: anchor = NUMPAD[chr(k)]
        if k in ARROWS:
            dy, dx = ARROWS[k]
            anchor = (min(2, max(0, anchor[0] + dy)), min(2, max(0, anchor[1] + dx)))
        now = datetime.now()
        hint_on = not (simple or noinput) and time.monotonic() - born < HINT_SECONDS
        key = (now.second, k, ci, h12, anchor, style, size, show_help, hint_on, scr.getmaxyx())
        if key == last and k == -1: continue
        last = key
        attr = curses.color_pair(ci + 1)
        scr.erase()
        if show_help:
            place(scr, help_lines(attr), (1, 1))
            scr.refresh()
            continue
        build = lambda sz, pre: frame(now, spec, fixed, h12, simple, pre, style, sz, attr)
        h, w = scr.getmaxyx()
        fits = lambda ls: max(len(l[0]) for l in ls) <= w - 2 and len(ls) <= h
        # the largest size up to the chosen one that fits; then drop the T- prefix
        for shown in range(size, 0, -1):
            lines = build(shown, prefix)
            if fits(lines): break
        else:
            lines = build(1, False)
        place(scr, lines, anchor)
        if hint_on: hint(scr)
        scr.refresh()


def frame(now, spec, fixed, h12, simple, prefix, style, size, attr):
    """The display's lines, as (text, attr[, dim chars]) tuples for place()."""
    dim = DIM.get(style, "")
    lines = [(r, attr, dim) for r in render(fmt_clock(now, h12), style, size)]
    if spec is None:  # plain clock, no countdown
        if h12:  # AM/PM for the current time, right under the clock
            lines.append((now.strftime("%p"), curses.A_DIM))
        return lines
    target = next_target(spec, now, fixed)
    if spec[0] == "rel" and target <= now:
        target = now
    left = max(0, int((target - now).total_seconds() + 0.999)) if target > now else 0
    hh, rem = divmod(left, 3600)
    mm, ss = divmod(rem, 60)
    until = f"until {target.strftime('%-I:%M:%S %p' if h12 else '%H:%M:%S')}"
    if simple:  # just the two clocks, no labels
        if h12:
            lines.append((now.strftime("%p"), curses.A_DIM))
        lines.append(("", 0))
    else:
        label = f"{now.strftime('%p')} · {until}" if h12 else until  # AM/PM for now, then the target
        lines += [("", 0), (label, curses.A_DIM), ("", 0)]
    left_s = f"{hh}:{mm:02d}:{ss:02d}" if h12 else f"{hh:02d}:{mm:02d}:{ss:02d}"
    cd = render("T-" + left_s if prefix else left_s, style, size)
    lines += [(r, attr | curses.A_BOLD, dim) for r in cd]
    if left == 0 and spec[0] == "rel" and not simple:
        lines += [("", 0), ("time's up!", curses.A_BOLD | curses.A_BLINK)]
    return lines


def cli():
    args, color, h12, target, anchor, simple, prefix = sys.argv[1:], "cyan", False, None, "c", False, False
    style, size, noinput = "block", 1, False
    while args:
        a = args.pop(0)
        if a == "-c":
            if not args: print(__doc__); sys.exit(1)
            color = args.pop(0)
        elif a in ("-a", "--anchor"):
            if not args: print(__doc__); sys.exit(1)
            anchor = args.pop(0).lower()
        elif a in ("-s", "--style"):
            if not args: print(__doc__); sys.exit(1)
            style = args.pop(0).lower()
        elif a == "--styles": print(*STYLES); sys.exit()
        elif a in ("-z", "--size"):
            if not args or not args[0].isdigit() or not 1 <= int(args[0]) <= MAX_SIZE:
                sys.exit(f"tclock: --size takes a number from 1 to {MAX_SIZE}")
            size = int(args.pop(0))
        elif a == "--simple": simple = True
        elif a == "--noinput": noinput = True
        elif a in ("--use-t", "-T"): prefix = True
        elif a in ("-12", "-t"): h12 = True
        elif a == "-24": h12 = False
        elif a == "-r": color = random.choice(RANDOM_POOL)
        elif a in ("-v", "--version"): print("tclock", VERSION); sys.exit()
        elif a == "-l": print(*COLORS); sys.exit()
        elif a in ("-h", "--help"): print(__doc__); sys.exit()
        else: target = a
    anchor = ANCHOR_ALIASES.get(anchor, anchor)
    if style not in STYLES:
        sys.exit(f"tclock: unknown style '{style}' (try: {' '.join(STYLES)})")
    if color not in COLORS or anchor not in ANCHORS:
        print(__doc__); sys.exit(1)
    spec = parse_target(target) if target else None
    try:
        curses.wrapper(main, spec, color, h12, ANCHORS[anchor], simple, prefix, style, size, noinput)
    except KeyboardInterrupt:  # Ctrl-C: the only way out with --noinput
        pass


if __name__ == "__main__":
    cli()
