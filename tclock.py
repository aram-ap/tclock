#!/usr/bin/env python3
"""tclock: tty-clock style clock, with an optional countdown to a target time.

usage: tclock [options] [TARGET]
       tclock --print | --watch [options] [TARGET]

TARGET  11:30am, 17:00, +90m, +1h30m, +2d, -01:30:00 (none: just the clock)

  -12, -24            12- or 24-hour display (default: as the system shows
                      the time; -t = -12)
  -f, --format F      hh:mm:ss (default) or hh:mm
  -b, --blink         blink the seconds colon
  -c COLOR            digit color: a name (-l lists them), #rrggbb or rgb(r,g,b)
  -r                  random digit color
  --bg COLOR          background color, or clear (the terminal's own)
  --theme T           a color theme, some with a style and effects (--themes
                      lists them); other options override its settings
  --useterm           the terminal's own text color and background (over a
                      theme's; -c and --bg still apply)
  -e, --effect E      color effect: gradient, rainbow
  -B, --bg-effect E   background effect: gradient, flow, rainbow, matrix,
                      tubes, stars, fire, dvd, cava (needs cava)
  -V, --vivid N       how much color the effects use, 0-100 (default 50)
  --cava SETTINGS     -B cava's bars, e.g. bars=40,dir=center,fx=gradient,
                      color=purple+cyan,peaks=on (man tclock: CAVA)
  --fps N             most frames a second (default 60, for -B cava;
                      the other effects move 10 times a second)
  -s, --style S       digit style (--styles lists them)
  -z, --size N        size, 1-8
  -a, --anchor A      position: tl tc tr ml c mr bl bc br (default c)
  --offset X[,Y]      move the display X columns right, Y rows down (negative:
                      left / up) from its position; Shift+arrows nudge it
  --halign H          horizontal position: left, center, right
  --valign V          vertical position: top, middle, bottom
  -A, --align A       line up the lines: left, center, right
  -o                  countdown only (long form: --countdown-only)
  -T, --use-t         countdown as T-HH:MM:SS
  --simple            no labels or hints
  --media             show the playing track under the clock (m toggles it)
  --noinput           ignore the keyboard (quit with Ctrl-C)
  --nocava            never run cava (cava themes use a gradient instead)
  --mono              fixed-width hour digits
  --print             print once and exit (big digits with -s)
  --watch             print every second until Ctrl-C
  -l, --styles        list colors / list styles (--themes: list themes)
  --completions SH    print tab completion for bash, zsh or fish (see the README)
  -h, -v              help / version

Keys: press ? while running (y copies the command for what's on screen,
Ctrl-R randomizes the look, Ctrl-Z / Ctrl-Y undo and redo).
More: man tclock, or the README.
"""
import base64, colorsys, functools, json, math, os, random, re, select, shlex, signal, sys, termios, time, tty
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


def _sextant(bitmap):
    """Pack a fine pixel bitmap into sextant cells (Unicode 13's 2x3 blocks)."""
    def cell(n):
        if n in (0, 63, 21, 42): return {0: " ", 63: "█", 21: "▌", 42: "▐"}[n]
        return chr(0x1FB00 + n - 1 - (n > 21) - (n > 42))  # the block skips ▌ and ▐
    out = {}
    for ch, rows in bitmap.items():
        h, w = len(rows), len(rows[0])
        on = lambda y, x: y < h and x < w and rows[y][x] == "#"
        out[ch] = ["".join(cell(sum(1 << (2 * dy + dx) for dy in range(3) for dx in range(2) if on(y + dy, x + dx)))
                           for x in range(0, w, 2)) for y in range(0, h, 3)]
    return out


def _smooth(bitmap):
    """Block digits, widened, with their outer corners cut by diagonal half cells."""
    out = {}
    for ch, rows in bitmap.items():
        rows = ["".join(c * 2 for c in r) for r in rows]
        h, w = len(rows), len(rows[0])
        on = lambda y, x: 0 <= y < h and 0 <= x < w and rows[y][x] != " "

        def cell(y, x):
            if not on(y, x): return " "
            # a corner is cut only where the stroke runs on in both directions,
            # so colon dots, the bar of a -, and the top of a 1 stay square
            u, d, l, r = on(y - 1, x), on(y + 1, x), on(y, x - 1), on(y, x + 1)
            wide_r, wide_l = on(y, x + 2), on(y, x - 2)
            return ("◢" if not u and not l and d and wide_r else "◣" if not u and not r and d and wide_l else
                    "◥" if not d and not l and u and wide_r else "◤" if not d and not r and u and wide_l else "█")
        out[ch] = ["".join(cell(y, x) for x in range(w)) for y in range(h)]
    return out


SIDE = "\x02"  # in a glyph: a solid block drawn dim (3d's side faces); place() draws it as █


def _extrude(bitmap, depth=1):
    """Block digits extruded back and up to the right, like 3D lettering: the
    front face solid, the top and side faces it sweeps out solid but dim. Each
    step back is 1 row up and 2 columns right (cells are about twice as tall
    as wide, so that's 45 degrees)."""
    out = {}
    for ch, rows in bitmap.items():
        rows = ["".join(c * 2 for c in r) for r in rows]
        h, w = len(rows), len(rows[0])
        glyph = [[" "] * (w + 2 * depth) for _ in range(h + depth)]
        for y in range(h):
            for x in range(w):
                if rows[y][x] != " ":
                    for t in range(1, 2 * depth + 1):
                        glyph[y + depth - (t + 1) // 2][x + t] = SIDE
        for y in range(h):
            for x in range(w):
                if rows[y][x] != " ":
                    glyph[y + depth][x] = "█"  # the front face covers the sides
        out[ch] = ["".join(r) for r in glyph]
    return out


def _flip(size):
    """Split-flap cards: each digit (the fine font, in half blocks) in a rounded
    card, cut across the middle by a dashed line. The colon stands alone."""
    half = _half({c: ["".join("█" if p == "#" else " " for p in r) for r in rows]
                  for c, rows in _scale(FINE, size).items()})
    out = {}
    for ch, rows in half.items():
        w, mid = len(rows[0]), len(rows) // 2
        if ch in ": ":
            blank = " " * w
            out[ch] = [blank, *rows[:mid], blank, *rows[mid:], blank]
            continue
        p = " " * size
        out[ch] = ["╭" + "─" * (w + 2 * size) + "╮",
                   *[f"│{p}{r}{p}│" for r in rows[:mid]],
                   "├" + "╌" * (w + 2 * size) + "┤",
                   *[f"│{p}{r}{p}│" for r in rows[mid:]],
                   "╰" + "─" * (w + 2 * size) + "╯"]
    return out


# binary-coded decimal: each digit a column of 4 bits, 8 at the top
BINARY = {**{str(d): ["█" if d >> (3 - r) & 1 else " " for r in range(4)] for d in range(10)},
          ":": [" "] * 4, " ": [" "] * 4, "T": ["███", " █ ", " █ ", " █ "], "-": ["  ", "██", "  ", "  "]}

# 3x5 letters for the word clock (with DIGITS for the countdown)
LETTERS = {
    "A": ["███", "█ █", "███", "█ █", "█ █"], "C": ["███", "█  ", "█  ", "█  ", "███"],
    "E": ["███", "█  ", "██ ", "█  ", "███"], "F": ["███", "█  ", "██ ", "█  ", "█  "],
    "G": ["███", "█  ", "█ █", "█ █", "███"], "H": ["█ █", "█ █", "███", "█ █", "█ █"],
    "I": ["███", " █ ", " █ ", " █ ", "███"], "K": ["█ █", "█ █", "██ ", "█ █", "█ █"],
    "L": ["█  ", "█  ", "█  ", "█  ", "███"], "N": ["█  █", "██ █", "█ ██", "█  █", "█  █"],
    "O": ["███", "█ █", "█ █", "█ █", "███"], "P": ["███", "█ █", "███", "█  ", "█  "],
    "Q": ["███", "█ █", "█ █", "███", "  █"], "R": ["██ ", "█ █", "██ ", "█ █", "█ █"],
    "S": ["███", "█  ", "███", "  █", "███"], "U": ["█ █", "█ █", "█ █", "█ █", "███"],
    "V": ["█ █", "█ █", "█ █", "█ █", " █ "], "W": ["█   █", "█   █", "█ █ █", "█ █ █", " █ █ "],
    "X": ["█ █", "█ █", " █ ", "█ █", "█ █"], "Y": ["█ █", "█ █", " █ ", " █ ", " █ "],
    "'": ["█", "█", " ", " ", " "],
}
HOURS = "TWELVE ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN".split()
PAST = ["", "FIVE", "TEN", "QUARTER", "TWENTY", "TWENTY-FIVE", "HALF"]


def word_time(now, width=11):
    """The time in words, to the nearest five minutes, wrapped to lines of at
    most width characters: IT'S / TWENTY PAST / EIGHT."""
    five = round((now.minute * 60 + now.second) / 300)  # 0-12
    hour = now.hour + (five > 6)
    name = HOURS[hour % 12]
    words = (["IT'S", name, "O'CLOCK"] if five % 12 == 0 else
             ["IT'S", PAST[five], "PAST", name] if five <= 6 else ["IT'S", PAST[12 - five], "TO", name])
    lines = [words[0]]
    for w in words[1:]:
        if len(lines[-1]) + 1 + len(w) <= width:
            lines[-1] += " " + w
        else:
            lines.append(w)
    return lines


def _pad(glyphs):
    """Make every row of each glyph as wide as the glyph's widest row."""
    out = {}
    for ch, rows in glyphs.items():
        w = max(len(r) for r in rows)
        out[ch] = [r.ljust(w) for r in rows]
    assert len({len(g) for g in out.values()}) == 1, "every glyph needs the same height"
    return out


def _texture(bitmap, tex, alt=None):
    """Fill an 'X' bitmap with a per-row character texture (alligator). The
    texture starts over at each stroke, so every stem reads the same (:+:);
    alt[row][i] replaces the i-th (mod 6) character of a stroke on that row."""
    def row(y, r):
        out, i = "", 0
        for c in r:
            i = i + 1 if c == "X" else 0
            out += (alt.get(y, {}).get((i - 1) % 6) or tex[y][(i - 1) % len(tex[y])]) if c == "X" else " "
        return out
    return {ch: [row(y, r) for y, r in enumerate(rows)] for ch, rows in bitmap.items()}


# FIGlet-style fonts, drawn as they are at every size. 0-3 and the colon of
# ansi, mini, slant and 3d-ascii follow the samples they were made from; the
# other characters are drawn to match.
ASCII = _pad({  # FIGlet's "standard"
    "0": ["  ___  ", r" / _ \ ", r"| | | |", r"| |_| |", r" \___/ "],
    "1": [" _ ", "/ |", "| |", "| |", "|_|"],
    "2": [" ____  ", r"|___ \ ", "  __) |", " / __/ ", "|_____|"],
    "3": [" _____ ", "|___ / ", r"  |_ \ ", " ___) |", "|____/ "],
    "4": [" _  _   ", "| || |  ", "| || |_ ", "|__   _|", "   |_|  "],
    "5": [" ____  ", "| ___| ", r"|___ \ ", " ___) |", "|____/ "],
    "6": ["  __   ", " / /_  ", r"| '_ \ ", "| (_) |", r" \___/ "],
    "7": [" _____ ", "|___  |", "   / / ", "  / /  ", " /_/   "],
    "8": ["  ___  ", " ( _ ) ", r" / _ \ ", "| (_) |", r" \___/ "],
    "9": ["  ___  ", r" / _ \ ", "| (_) |", r" \__, |", "   /_/ "],
    ":": ["   ", " _ ", "(_)", " _ ", "(_)"],
    "T": [" _____ ", "|_   _|", "  | |  ", "  | |  ", "  |_|  "],
    "-": ["       ", "       ", " _____ ", "|_____|", "       "],
    " ": ["   "] * 5,
})
ANSI = _pad({  # FIGlet's "ANSI Shadow"
    "0": [" ██████╗ ", "██╔═████╗", "██║██╔██║", "████╔╝██║", "╚██████╔╝", " ╚═════╝ "],
    "1": [" ██╗", "███║", "╚██║", " ██║", " ██║", " ╚═╝"],
    "2": ["██████╗ ", "╚════██╗", " █████╔╝", "██╔═══╝ ", "███████╗", "╚══════╝"],
    "3": ["██████╗ ", "╚════██╗", " █████╔╝", " ╚═══██╗", "██████╔╝", "╚═════╝ "],
    "4": ["██╗  ██╗", "██║  ██║", "███████║", "╚════██║", "     ██║", "     ╚═╝"],
    "5": ["███████╗", "██╔════╝", "███████╗", "╚════██║", "███████║", "╚══════╝"],
    "6": [" ██████╗ ", "██╔════╝ ", "███████╗ ", "██╔═══██╗", "╚██████╔╝", " ╚═════╝ "],
    "7": ["███████╗", "╚════██║", "    ██╔╝", "   ██╔╝ ", "   ██║  ", "   ╚═╝  "],
    "8": [" █████╗ ", "██╔══██╗", "╚█████╔╝", "██╔══██╗", "╚█████╔╝", " ╚════╝ "],
    "9": [" █████╗ ", "██╔══██╗", "╚██████║", " ╚═══██║", " █████╔╝", " ╚════╝ "],
    ":": ["   ", "██╗", "╚═╝", "██╗", "╚═╝", "   "],
    "T": ["████████╗", "╚══██╔══╝", "   ██║   ", "   ██║   ", "   ██║   ", "   ╚═╝   "],
    "-": ["      ", "      ", "█████╗", "╚════╝", "      ", "      "],
    " ": ["   "] * 6,
})
MINI = _pad({  # FIGlet's "mini"
    "0": [" _ ", r"/ \ ".rstrip(), r"\_/"], "1": ["  ", "/|", " |"],
    "2": ["_ ", " )", "/_"], "3": ["_ ", "_)", "_)"],
    "4": ["    ", "|_|_", "  | "], "5": [" _ ", "|_ ", " _)"],
    "6": [" _ ", "|_ ", "|_)"], "7": ["__", " /", "/ "],
    "8": [" _ ", "(_)", "(_)"], "9": [" _ ", "(_|", "  |"],
    ":": [" ", "o", "o"], "T": ["___", " | ", " | "], "-": ["  ", "__", "  "], " ": ["  "] * 3,
})
SLANT = _pad({  # FIGlet's "slant"
    "0": ["   ____ ", r"  / __ \ ".rstrip(), " / / / /", "/ /_/ / ", r"\____/  "],
    "1": ["   ___", "  <  /", "  / / ", " / /  ", "/_/   "],
    "2": ["   ___ ", r"  |__ \ ".rstrip(), "  __/ /", " / __/ ", "/____/ "],
    "3": ["   _____", "  |__  /", "   /_ < ", " ___/ / ", "/____/  "],
    "4": ["   __ __", "  / // /", " / // /_", "/__  __/", "  /_/   "],
    "5": ["    ______", "   / ____/", r"  /___ \  ", " ____/ /  ", "/_____/   "],
    "6": ["   _____", "  / ___/", r" / __ \ ", "/ /_/ / ", r"\____/  "],
    "7": [" _____", "/__  /", "  / / ", " / /  ", "/_/   "],
    "8": ["   ____ ", "  ( __ )", " / __  |", "/ /_/ / ", r"\____/  "],
    "9": ["   ____ ", r"  / __ \ ".rstrip(), " / /_/ /", r" \__, / ", "/____/  "],
    ":": ["     ", "   _ ", "  (_)", " _   ", "(_)  "],
    "T": ["  ______", " /_  __/", "  / /   ", " / /    ", "/_/     "],
    "-": ["        ", "        ", " ______ ", "/_____/ ", "        "],
    " ": ["    "] * 5,
})
THREED = _pad({  # FIGlet's "3D-ASCII"
    "0": [" ________    ", r"|\   __  \   ", r"\ \  \|\  \  ", r" \ \  \\\  \ ", r"  \ \  \\\  \ ".rstrip(),
          r"   \ \_______\ ".rstrip(), r"    \|_______|"],
    "1": ["  _____     ", r" / __  \    ", r"|\/_|\  \   ", r"\|/ \ \  \  ", r"     \ \  \ ",
          r"      \ \__\ ".rstrip(), r"       \|__|"],
    "2": ["  _______    ", r" /  ___  \   ", r"/__/|_/  /|  ", r"|__|//  / /  ", r"    /  /_/__ ",
          r"   |\________\ ".rstrip(), r"    \|_______|"],
    "3": [" ________    ", r"|\_____  \   ", r"\|____|\ /_  ", r"      \|\  \ ", r"     __\_\  \ ".rstrip(),
          r"    |\_______\ ".rstrip(), r"    \|_______|"],
    "4": [" ___   ___    ", r"|\  \ |\  \   ", r"\ \  \\_\  \  ", r" \ \______  \ ", r"  \|_____|\  \ ".rstrip(),
          r"         \ \__\ ".rstrip(), r"          \|__|"],
    "5": [" ________    ", r"|\   ____\   ", r"\ \  \___|_  ", r" \ \_____  \ ", r"  \|____|\  \ ".rstrip(),
          r"    |\_______\ ".rstrip(), r"    \|_______|"],
    "6": [" ________    ", r"|\   ____\   ", r"\ \  \___|_  ", r" \ \  ___  \ ", r"  \ \  \_\  \ ".rstrip(),
          r"   \ \_______\ ".rstrip(), r"    \|_______|"],
    "7": [" ________    ", r"|\_____  \   ", r"\|___/  /|   ", r"    /  / /   ", "   /  / /    ",
          "  /__/ /     ", "  |__|/      "],
    "8": [" ________    ", r"|\   __  \   ", r"\ \  \_\  \  ", r" \ \   __  \ ", r"  \ \  \_\  \ ".rstrip(),
          r"   \ \_______\ ".rstrip(), r"    \|_______|"],
    "9": [" ________    ", r"|\   __  \   ", r"\ \  \_\  \  ", r" \|____|\  \ ", r"     __\_\  \ ".rstrip(),
          r"    |\_______\ ".rstrip(), r"    \|_______|"],
    ":": ["        ", " ___    ", r"|\__\   ", r"\|__|   ", "    ___ ", r"   |\__\ ".rstrip(), r"   \|__|"],
    "T": [" _________   ", r"|\___   ___\ ", r"\|___ \  \_| ", r"     \ \  \  ", r"      \ \  \ ",
          r"       \ \__\ ".rstrip(), r"        \|__|"],
    "-": ["         ", "         ", " _______ ", r"|\______\ ".rstrip(), r"\|______|", "         ", "         "],
    " ": ["    "] * 7,
})
ALLIGATOR = _texture(_pad({  # FIGlet's "alligator" texture on new digit shapes
    "0": [" XXXXXXXX ", "XXX    XXX", "XXX    XXX", "XXX    XXX", "XXX    XXX", "XXX    XXX", " XXXXXXXX "],
    "1": ["  XXX  ", "XXXXX  ", "  XXX  ", "  XXX  ", "  XXX  ", "  XXX  ", "XXXXXXX"],
    "2": [" XXXXXXXX ", "XXX    XXX", "      XXX ", "    XXX   ", "  XXX     ", " XXX      ", "XXXXXXXXXX"],
    "3": [" XXXXXXXX ", "XXX    XXX", "       XXX", "   XXXXXX ", "       XXX", "XXX    XXX", " XXXXXXXX "],
    "4": ["   XXX    ", "  XXX     ", " XXX XXX  ", "XXX  XXX  ", "XXXXXXXXXX", "     XXX  ", "     XXX  "],
    "5": ["XXXXXXXXXX", "XXX       ", "XXX       ", "XXXXXXXXX ", "       XXX", "XXX    XXX", " XXXXXXXX "],
    "6": [" XXXXXXXX ", "XXX    XXX", "XXX       ", "XXXXXXXXX ", "XXX    XXX", "XXX    XXX", " XXXXXXXX "],
    "7": ["XXXXXXXXXX", "XXX    XXX", "      XXX ", "     XXX  ", "    XXX   ", "   XXX    ", "   XXX    "],
    "8": [" XXXXXXXX ", "XXX    XXX", "XXX    XXX", " XXXXXXXX ", "XXX    XXX", "XXX    XXX", " XXXXXXXX "],
    "9": [" XXXXXXXX ", "XXX    XXX", "XXX    XXX", " XXXXXXXXX", "       XXX", "XXX    XXX", " XXXXXXXX "],
    ":": ["   ", "   ", "XXX", "   ", "XXX", "   ", "   "],
    "T": ["XXXXXXXXXXX", "    XXX    ", "    XXX    ", "    XXX    ", "    XXX    ", "    XXX    ", "    XXX    "],
    "-": ["       ", "       ", "       ", "XXXXXXX", "       ", "       ", "       "],
    " ": ["   "] * 7,
}), [":::", ":+:", "+:+", "+#+", "+#+", "#+#", "###"], {3: {4: ":"}})
BLOCKS = _pad({  # shaded blocks: 1, 2, 3, 5 and the colon follow the sample; the rest match
    "0": [" ░▓███▓░ ", "▒█▓░ ░▓█▒", "▓█▒   ▒█▓", "▓█▒   ▒█▓", "▒█▓   ▓█▒", " ▓█▓▓▓█▓ ", "  ░░░░░  "],
    "1": ["     ░▓█▒", "   ▒▓███▒", "   ▒░ ██▒", "      ██▒", "      ██▒", "      ██▒", "      ░░░"],
    "2": [" ▒▓███▓░ ", "▓█▓  ▒██░", "     ▓█▓ ", "   ▒██▒  ", " ▒██▒    ", "▓███▓▓▓▓░", "░░░░░░░░ "],
    "3": [" ░▓███▓▒ ", " ▓▓░ ░██░", "    ▒▓█▒ ", "   ░▒▒█▓░", "░▒▒   ▓█▓", " ▓█▓▓▓█▓░", "   ░░░░  "],
    "4": ["   ░▓██▒ ", "  ▒█▓██▒ ", " ▓█░ ██▒ ", "▓█▒  ██▒ ", "▓▓▓▓▓██▓░", "     ██▒ ", "     ░░░ "],
    "5": [" ░▓▓▓▓▓▓░", " ▒█▓░░░░ ", " ██▓▓▓▓▒ ", " ▒▒░ ░▓█▓", "░▒▒   ▓█▓", " ▓█▓▒▓█▓░", "  ░░░░░  "],
    "6": [" ░▓███▓▒ ", "▒█▓░  ░░ ", "▓█▓▓▓▓▒  ", "▓█▓░ ░▓█▓", "▒█▓   ▓█▓", " ▓█▓▒▓█▓░", "  ░░░░░  "],
    "7": ["▓▓▓▓▓▓██▓", "░░░░░▓█▓ ", "    ▒██░ ", "   ░██▒  ", "   ▓█▓   ", "  ▒██░   ", "  ░░░    "],
    "8": [" ░▓███▓░ ", "▒█▓░ ░▓█▒", " ▓█▓▒▓█▓ ", "▒█▓░ ░▓█▒", "▓█▒   ▒█▓", " ▓█▓▓▓█▓░", "  ░░░░░  "],
    "9": [" ░▓███▓░ ", "▓█▓   ▓█▓", "▒█▓░ ░▓█▓", " ░▓▓▓▓██▒", "     ░▓█▓", " ▓█▓▓▓█▓░", "  ░░░░░  "],
    ":": ["    ", " ░░ ", "░██░", "    ", "    ", "░██░", " ░░ "],
    "T": ["▓███████▓", "░░░▓█▓░░░", "   ██▒   ", "   ██▒   ", "   ██▒   ", "   ██▒   ", "   ░░░   "],
    "-": ["      ", "      ", "      ", "▒▓▓▓▓▒", "░░░░░░", "      ", "      "],
    " ": ["    "] * 7,
})
TEXT_FONT = {c: [c] for c in "0123456789:T- "}  # plain characters, one row
FIGLET = {"ascii": ASCII, "ansi": ANSI, "mini": MINI, "slant": SLANT, "alligator": ALLIGATOR, "3d-ascii": THREED,
          "blocks": BLOCKS}


SMUSH_CLASSES = ["|", "/\\", "[]", "{}", "()", "<>"]


def _smush(l, r):
    """FIGlet's smushing rules: the one character two touching glyphs share
    (equal characters; _ under a line; the stronger of two line classes;
    opposite brackets; / then \\), or None if they don't merge."""
    if l == r: return l
    lines = "|/\\[]{}()<>"
    if l == "_" and r in lines: return r
    if r == "_" and l in lines: return l
    cl = next((i for i, c in enumerate(SMUSH_CLASSES) if l in c), None)
    cr = next((i for i, c in enumerate(SMUSH_CLASSES) if r in c), None)
    if cl is not None and cr is not None and cl != cr: return l if cl > cr else r
    return {"[]": "|", "][": "|", "{}": "|", "}{": "|", "()": "|", ")(": "|",
            "/\\": "|"}.get(l + r)  # (FIGlet's \\/ -> Y and >< -> X would put letters in digits)


def _overlap(left, right):
    """How far FIGlet would slide right into left: until they touch, plus one
    column where the touching characters smush."""
    best = len(right[0])
    for a, b in zip(left, right):
        la, rb = a.rstrip(" "), b.lstrip(" ")
        n = (len(a) - len(la)) + (len(b) - len(rb))
        if la and rb and _smush(la[-1], rb[0]): n += 1
        best = min(best, n)
    return best


SMUSHED = {"3d-ascii"}  # FIGlet fonts whose slanted glyphs interlock, as FIGlet sets them
# how far short of a full FIGlet smush to stop: 1 = just touching, 2 = one blank
# column where the glyphs come closest, which keeps the digits easy to tell apart
SMUSH_SPACE = 2


@functools.lru_cache(maxsize=4096)
def _smush_text(s, style, blank=-1):
    """s in a FIGlet font, each glyph slid left into the line as FIGlet slides
    it (until it touches, then one more column where the touching characters
    smush), less SMUSH_SPACE columns. Glyph number blank (a blinking colon) is
    left out afterwards without moving anything: each cell remembers which
    glyphs drew it."""
    glyphs = FIGLET[style]
    rows = [[] for _ in glyphs[" "]]  # each cell: {glyph number: character}
    for n, ch in enumerate(s):
        g = glyphs.get(ch, glyphs[" "])
        k = max(0, _overlap(["".join(_cell(c) for c in r) for r in rows], g) - SMUSH_SPACE) if n else 0
        for row, line in zip(rows, g):
            start = len(row) - min(k, len(row))
            for j, c in enumerate(line):
                if start + j == len(row):
                    row.append({})
                if c != " ":
                    row[start + j][n] = c
    return ["".join(_cell(c, blank) for c in r) for r in rows]


def _cell(drawn, blank=-1):
    """The character for a cell drawn by these glyphs (in order), less glyph blank."""
    out = " "
    for n, c in sorted(drawn.items()):
        if n != blank:
            out = c if out == " " else _smush(out, c) or out
    return out


def _smush_line(s, style, blank=-1):
    """_smush_text, padded on the right to the widest the last field (the
    seconds, or the minutes in hh:mm) can make it, so a changing second never
    moves anything to its left or the line's place on screen."""
    rows = _smush_text(s, style, blank)
    if len(s) >= 3 and s[-3] == ":" and s[-2:].isdigit():
        w = max(len(_smush_text(f"{s[:-2]}{v:02d}", style)[0]) for v in range(60))
        rows = [r.ljust(w) for r in rows]
    return rows


def _even(glyphs):
    """Center every digit in the width of the widest, so a changing minute or
    second never moves the rest of the display (hours are trimmed again)."""
    w = max(len(glyphs[d][0]) for d in "0123456789")
    pad = lambda r: " " * ((w - len(r)) // 2) + r + " " * (w - len(r) - (w - len(r)) // 2)
    return {ch: [pad(r) for r in rows] if ch.isdigit() else rows for ch, rows in glyphs.items()}


def _kern(glyphs, space=1):
    """Columns between glyphs (negative: overlap) that bring the closest pair of
    digits to space blank columns apart, the same for every pair so the clock
    doesn't shift as the digits change."""
    lead = lambda r: len(r) - len(r.lstrip(" "))
    trail = lambda r: len(r) - len(r.rstrip(" "))
    chars = [c for c in glyphs if c != " "]
    return space - min(trail(a) + lead(b) for x in chars for y in chars
                   for a, b in zip(glyphs[x], glyphs[y]))
STYLES = ["block", "small", "hash", "shadow", "3d", "smooth", "crt", "dots", "led", "binary",
          "braille", "sextant", "outline", "double", "seg", "lcd", "flip", "words", "scramble",
          "ascii", "mini", "slant", "ansi", "alligator", "3d-ascii", "blocks", "text"]
# s / S skip sextant: its characters are missing from many fonts (-s sextant still works)
CYCLE = [s for s in STYLES if s != "sextant"]
FIXED = set(FIGLET) | {"text"}  # styles drawn at one size only
MAX_SIZE = 8
EFFECTS = ["none", "gradient", "rainbow"]
BG_EFFECTS = ["none", "gradient", "flow", "rainbow", "matrix", "tubes", "stars", "fire", "dvd", "cava"]
CAVA_DEFAULTS = {"bars": "auto", "gap": 1, "dir": "up", "sens": "auto", "smooth": 50,  # --cava
                 "fx": "auto", "color": None, "peaks": "off"}
CAVA_DIRS = ("up", "down", "center")
# the bars' colors: auto is shade, or rainbow with -e rainbow
CAVA_FX = ("auto", "shade", "rainbow", "gradient", "fire", "solid")


def parse_cava(text, base=CAVA_DEFAULTS):
    """--cava's settings (bars=40,dir=center,sens=150,smooth=30) over base (the
    defaults, or a theme's), or an error message (a str)."""
    out = dict(base)
    for part in filter(None, (p.strip() for p in text.lower().split(","))):
        key, _, value = part.partition("=")
        key, value = key.strip(), value.strip()
        if key == "bars" and (value == "auto" or value.isdigit() and int(value) >= 2):
            out["bars"] = value if value == "auto" else int(value)
        elif key == "gap" and value.isdigit():
            out["gap"] = int(value)
        elif key in ("dir", "direction") and value in CAVA_DIRS:
            out["dir"] = value
        elif key in ("sens", "sensitivity") and (value == "auto" or value.isdigit() and int(value) >= 1):
            out["sens"] = value if value == "auto" else int(value)
        elif key == "smooth" and value.isdigit() and int(value) <= 100:
            out["smooth"] = int(value)
        elif key in ("fx", "effect") and value in CAVA_FX:
            out["fx"] = value
        elif key in ("color", "colors") and value in ("auto", "none"):
            out["color"] = None
        elif key in ("color", "colors") and value and all(parse_color(c) for c in value.split("+")[:2]) \
                and value.count("+") <= 1:
            out["color"] = value
        elif key == "peaks" and value in ("on", "off", "yes", "no", "1", "0"):
            out["peaks"] = "on" if value in ("on", "yes", "1") else "off"
        else:
            return (f"tclock: --cava: can't use '{part}'. It takes, separated by commas: bars=N or auto, gap=N, "
                    f"dir={' / '.join(CAVA_DIRS)}, sens=N (percent) or auto, smooth=0-100, "
                    f"fx={' / '.join(CAVA_FX[1:])}, color=COLOR or COLOR+COLOR, peaks=on / off "
                    "(man tclock: CAVA)")
    return out


CAVA_KEYS = {"direction": "dir", "sensitivity": "sens", "effect": "fx", "colors": "color"}  # long names


def cava_keys(text):
    """The settings --cava's text names (by their short names)."""
    keys = (p.partition("=")[0].strip().lower() for p in text.split(","))
    return {CAVA_KEYS.get(k, k) for k in keys if k}


def cava_text(settings, base=CAVA_DEFAULTS, always=()):
    """--cava's value for settings: what differs from base (the defaults, or a
    theme's), and the settings in always (those given with --cava) even when
    they don't."""
    return ",".join(f"{k}={'auto' if settings.get(k) is None else settings[k]}" for k in CAVA_DEFAULTS
                    if k in always or settings.get(k, CAVA_DEFAULTS[k]) != base.get(k, CAVA_DEFAULTS[k]))


FPS = 60  # --fps: the most frames a second drawn (cava's bars use them all); no upper limit
STEP_FPS = 10  # the other effects move on every 0.1 s: drawing them faster changes nothing
VIVID = 50  # -V / { }: how much color the effects use, 0-100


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
    if style == "3d": return _extrude(big, size), 1, max(2, size)
    if style == "smooth": return _smooth(big), 1, 2 * size
    if style == "scramble": return {c: [r.replace("█", NOISE) for r in g] for c, g in big.items()}, 2, 2 * size
    if style == "crt": return {c: [r.replace("█", "▀") for r in g] for c, g in big.items()}, 2, 2 * size
    if style == "binary":
        g = _dots(_scale(BINARY, size))
        return {**g, ":": [" " * len(g[":"][0])] * len(g[":"]), " ": [" " * len(g[" "][0])] * len(g[" "])}, 1, 2
    if style == "sextant": return _sextant(_scale(FINE, size)), 1, size
    if style == "flip": return _flip(size), 1, 1
    if style == "words": return _half(_scale({**DIGITS, **LETTERS}, size)), 1, size
    if style == "text": return TEXT_FONT, 1, 0
    if style == "ansi":  # digits set tight, as FIGlet does, but a space each side of the colon
        g = _even(ANSI)
        return {**g, ":": [f" {r} " for r in g[":"]]}, 1, _kern(ANSI, 0)
    if style in SMUSHED: return FIGLET[style], 1, 0  # drawn by _smush_line, not glyph by glyph
    if style in FIGLET: return _even(FIGLET[style]), 1, _kern(FIGLET[style])
    raise KeyError(style)


NOISE = "\x03"  # scramble's pixels: a fresh random character in each cell, every frame
NOISE_CHARS = "".join(chr(c) for c in range(33, 127))  # printable ASCII, no space


def scramble(text):
    """The text with every NOISE cell replaced by a random printable character."""
    return "".join(random.choice(NOISE_CHARS) if ch == NOISE else ch for ch in text) if NOISE in text else text


# characters drawn dim: unlit dots, shadows, the glow, the flip cards' fold
DIM_CHARS = {"dots": "·", "binary": "·", "shadow": "░", "3d": SIDE, "flip": "╌"}
X256 = dict(  # 256-color cube indices; ignore the terminal theme's ANSI palette
    cyan=51, green=46, yellow=226, red=196, magenta=201, blue=33, white=231,
    orange=208, pink=213, purple=135, lime=154, teal=37, aqua=87, gold=220,
    coral=203, salmon=209, sky=117, mint=121, lavender=183, indigo=63,
    brown=130, gray=245, black=240,
)
VERSION = "0.10.9"
# anchor = (row, col) on a 3x3 grid; 0=top/left, 1=middle, 2=bottom/right
ANCHORS = {
    "tl": (0, 0), "tc": (0, 1), "tr": (0, 2),
    "ml": (1, 0), "c": (1, 1), "mr": (1, 2),
    "bl": (2, 0), "bc": (2, 1), "br": (2, 2),
}
ALIGNS = ["left", "center", "right"]
HALIGN = {"left": 0, "l": 0, "center": 1, "c": 1, "middle": 1, "m": 1, "right": 2, "r": 2}
VALIGN = {"top": 0, "t": 0, "middle": 1, "m": 1, "center": 1, "c": 1, "bottom": 2, "b": 2}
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
ARROWS = {"UP": (-1, 0), "DOWN": (1, 0), "LEFT": (0, -1), "RIGHT": (0, 1)}
NUDGES = {"S-" + k: v for k, v in ARROWS.items()}  # Shift-arrows: move the clock one row or column
HELP_SCROLL = ("UP", "DOWN", "k", "j", "PGUP", "PGDN", "HOME", "END")  # keys that scroll the open help
# text attributes: flags in the low 8 bits, then a has-color bit, then the
# color as 24-bit RGB above it
BOLD, DIM, BLINK, TEXT, UNDER = 1, 2, 4, 8, 16  # TEXT: interface text, not digits; UNDER: underlined
HAS_FG = 1 << 8


FG_BITS = HAS_FG | 0xFFFFFF << 9
# a cell's own background (the background effects), above the foreground
HAS_BG = 1 << 33
BG_BITS = HAS_BG | 0xFFFFFF << 34


def fg_attr(rgb):
    r, g, b = rgb
    return HAS_FG | ((r << 16 | g << 8 | b) << 9)


def bg_attr(rgb):
    r, g, b = rgb
    return HAS_BG | ((r << 16 | g << 8 | b) << 34)


def mix(a, b, t):
    """RGB a moved a fraction t of the way to b."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _lin(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _srgb(v):
    v = min(1.0, max(0.0, v))
    return round(255 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))


@functools.lru_cache(maxsize=4096)
def oklab(c):
    """sRGB (0-255) to OKLab (L, a, b), where equal steps look equal."""
    r, g, b = (_lin(v) for v in c)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def from_oklab(lab):
    """OKLab back to sRGB (0-255), clipped to what the screen can show."""
    L, a, b = lab
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (_srgb(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
            _srgb(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
            _srgb(-0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s))


def mix_ok(a, b, t):
    """RGB a moved a fraction t of the way to b, through OKLab, so the steps
    look even and a blend doesn't go muddy or gray in the middle."""
    return from_oklab(tuple(x + (y - x) * t for x, y in zip(oklab(a), oklab(b))))


def oklch(L, C, h):
    """sRGB of an OKLCH color (lightness 0-1, chroma, hue in turns)."""
    return from_oklab((L, C * math.cos(2 * math.pi * h), C * math.sin(2 * math.pi * h)))
# backgrounds use the same palette, except black: true black (16) behind the
# digits, where the foreground "black" is a gray so it shows on dark terminals
BG256 = {**X256, "black": 16}


def rgb256(n):
    """RGB of a 256-color palette index (16-255; 0-15 depend on the theme)."""
    if n >= 232:
        v = 8 + 10 * (n - 232)
        return (v, v, v)
    n -= 16
    lv = (0, 95, 135, 175, 215, 255)
    return (lv[n // 36], lv[n // 6 % 6], lv[n % 6])


def luminance(c):
    f = lambda v: v / 3294 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4
    r, g, b = (f(v) for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@functools.lru_cache(maxsize=None)
def nearest256(c):
    return min(range(16, 256), key=lambda n: sum((x - y) ** 2 for x, y in zip(rgb256(n), c)))


# basic ANSI colors, approximately (themes vary), for terminals without 256
ANSI8_RGB = [(0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0),
             (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229)]


def nearest8(c):
    return min(range(8), key=lambda n: sum((x - y) ** 2 for x, y in zip(ANSI8_RGB[n], c)))


def parse_color(s):
    """A color name, or an (r, g, b) tuple from #rrggbb, #rgb, rgb(r, g, b) or
    r,g,b; None if s is none of these."""
    s = s.strip().lower()
    if s in COLORS:
        return s
    m = re.fullmatch(r"#?([0-9a-f]{6})", s) or re.fullmatch(r"#([0-9a-f]{3})", s)
    if m:
        h = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
        return tuple(int(h[k: k + 2], 16) for k in (0, 2, 4))
    m = re.fullmatch(r"(?:rgb\()?\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)?", s)
    if m and all(int(v) <= 255 for v in m.groups()):
        return tuple(int(v) for v in m.groups())
    return None


def bg_rgb(bg):
    """RGB of a background: a name or an (r, g, b) tuple."""
    return bg if isinstance(bg, tuple) else rgb256(BG256[bg])


def fg_rgb(col, bg=None):
    """RGB of a digit color (name or tuple) on background bg. "black" is a gray
    so it shows on dark terminals; on a light chosen background it is true black."""
    if isinstance(col, tuple):
        return col
    if col == "black" and bg and text_on(bg_rgb(bg)) == (0, 0, 0):
        return (0, 0, 0)
    return rgb256(X256[col])


@functools.lru_cache(maxsize=None)
def blend_until(fg, bg, start, need, quantize, blend=None):
    """RGB of fg mixed into bg, starting at weight start and moving toward fg
    until the contrast against bg reaches need (or fg itself). With quantize,
    each step is snapped to the 256-color palette first, so the contrast holds
    for the color actually drawn."""
    for i in range(int(start * 20), 21):
        t = i / 20
        c = blend(bg, fg, t) if blend else tuple(round(y + (x - y) * t) for x, y in zip(fg, bg))
        if quantize:
            c = rgb256(nearest256(c))
        if contrast(c, bg) >= need:
            return c
    return fg


def same_color(col, bg):
    """Whether digit color col is (nearly) the background color bg, by how close
    they look (a weighted RGB distance), not by brightness: white on cyan or
    blue on purple are different colors and fine; #ff8800 on orange is not."""
    a, b = (c if isinstance(c, tuple) else rgb256(BG256[c]) for c in (col, bg))
    r = (a[0] + b[0]) / 2
    d = ((2 + r / 256) * (a[0] - b[0]) ** 2 + 4 * (a[1] - b[1]) ** 2
         + (2 + (255 - r) / 256) * (a[2] - b[2]) ** 2) ** 0.5
    return d < 40  # the closest two named colors are 80 apart


def allowed(bg):
    """Named colors c, r and -r may pick on background bg: all but its own."""
    return [c for c in COLORS if not same_color(c, bg)]


def most_readable(bg):
    """The named color that stands out most against background bg."""
    b = bg_rgb(bg)
    return max((c for c in COLORS if c != bg), key=lambda c: contrast(fg_rgb(c, bg), b))


def text_on(b):
    """White or black, whichever stands out more against RGB b."""
    return (255,) * 3 if contrast((255,) * 3, b) >= contrast((0,) * 3, b) else (0,) * 3


HINT_SECONDS = 5  # the "? help" reminder disappears after this long
COLORS = list(X256)
CLEAR = ("clear", "none", "transparent")  # --bg words for no background color

# --theme: a digit color and background from a popular color scheme, and for some
# a style and effects too. Any option given on the command line wins over the
# theme's. Themes never set the size, format, position, alignment or countdown.
THEMES = {
    "dracula":          dict(color="#bd93f9", bg="#282a36"),
    "nord":             dict(color="#88c0d0", bg="#2e3440", style="smooth", bgfx="gradient"),
    "gruvbox":          dict(color="#fe8019", bg="#282828", effect="gradient"),
    "solarized-dark":   dict(color="#268bd2", bg="#002b36"),
    "solarized-light":  dict(color="#268bd2", bg="#fdf6e3"),
    "catppuccin":       dict(color="#cba6f7", bg="#1e1e2e", effect="rainbow", vivid=30),
    "catppuccin-latte": dict(color="#8839ef", bg="#eff1f5", effect="rainbow", vivid=30),
    "tokyo-night":      dict(color="#7aa2f7", bg="#1a1b26"),
    "one-dark":         dict(color="#61afef", bg="#282c34"),
    "monokai":          dict(color="#f92672", bg="#272822", style="outline"),
    "rose-pine":        dict(color="#ebbcba", bg="#191724", effect="gradient"),
    "rose-pine-dawn":   dict(color="#907aa9", bg="#faf4ed"),
    "everforest":       dict(color="#a7c080", bg="#2d353b", style="smooth"),
    "kanagawa":         dict(color="#7e9cd8", bg="#1f1f28", bgfx="flow"),
    "gruvbox-light":    dict(color="#af3a03", bg="#fbf1c7", effect="gradient"),
    "github-dark":      dict(color="#58a6ff", bg="#0d1117"),
    "github-light":     dict(color="#0969da", bg="#ffffff"),
    "ayu":              dict(color="#ffcc66", bg="#1f2430"),
    "night-owl":        dict(color="#82aaff", bg="#011627"),
    "palenight":        dict(color="#c792ea", bg="#292d3e"),
    "oxocarbon":        dict(color="#ff7eb6", bg="#161616"),
    "nightfox":         dict(color="#63cdcf", bg="#192330"),
    "synthwave":        dict(color="#ff7edb", bg="#262335", style="double", bgfx="gradient"),
    "matrix":           dict(color="#00ff41", bg="#0d0208", bgfx="matrix"),
    "inferno":          dict(color="#ffb000", bg="#140700", effect="gradient", bgfx="fire"),
    "deep-space":       dict(color="#dfe6ff", bg="#05070f", style="outline", bgfx="stars"),
    "amber":            dict(color="#ffb000", bg="#1a1000", style="crt"),
    "arcade":           dict(color="#00e5ff", bg="#120024", style="seg", bgfx="tubes"),
    "screensaver":      dict(color="white", bg="black", style="lcd", bgfx="dvd"),
    "vaporwave":        dict(color="#ff71ce", bg="#1a1033", style="shadow", effect="rainbow", bgfx="gradient"),
    "blueprint":        dict(color="#f0f6ff", bg="#10427a", style="outline"),
    "paper":            dict(color="#2b2b2b", bg="#f4efe6", style="smooth"),
    "phosphor":         dict(color="#33ff66", bg="#031a0a", style="crt"),
    "lava":             dict(color="#ff5a1f", bg="#1a0500", bgfx="flow"),
    "candy":            dict(color="#ff9ad5", bg="#2a1f3d", style="smooth", effect="rainbow", vivid=30),
    # cava's bars behind the clock (with the cava settings too; without cava installed, a gradient)
    "cava-neon":        dict(color="#ff7edb", bg="#1a1426", style="double", bgfx="cava",
                             cava="fx=gradient,color=#ff7edb+#36f9f6,peaks=on"),
    "cava-ember":       dict(color="#ffb000", bg="#140700", effect="gradient", bgfx="cava",
                             cava="fx=fire,gap=0,smooth=70"),
    "cava-aurora":      dict(color="#a3f7bf", bg="#0b1320", style="smooth", bgfx="cava",
                             cava="dir=center,fx=gradient,color=#5af78e+#57c7ff,smooth=60"),
    "cava-mono":        dict(color="white", bg="black", style="lcd", bgfx="cava",
                             cava="fx=solid,color=#4a4a4a,gap=2,peaks=on"),
    "cava-wave":        dict(color="#ffd59e", bg="#03263a", style="smooth", bgfx="cava",
                             cava="fx=gradient,color=#0e7c86+#c8fff4,gap=0,smooth=80,peaks=on"),
    "cava-ice":         dict(color="#eaf6ff", bg="#06121f", style="outline", bgfx="cava",
                             cava="dir=down,fx=gradient,color=#f2faff+#3d7fd1,peaks=on"),    "cava-sunset":      dict(color="#ffd1a6", bg="#1d0f2a", bgfx="cava",
                             cava="fx=gradient,color=#ff8a3d+#e0459b,smooth=70"),
    "cava-vapor":       dict(color="#ff71ce", bg="#1a1033", style="shadow", bgfx="cava",
                             cava="fx=rainbow,peaks=on"),
    "cava-forest":      dict(color="#e3f2c1", bg="#0f1a12", style="smooth", bgfx="cava",
                             cava="dir=center,fx=gradient,color=#3f6b2a+#a8e063,smooth=60"),
    "cava-retro":       dict(color="#39ff6a", bg="#000000", style="crt", bgfx="cava",
                             cava="bars=16,gap=2,fx=gradient,color=#2bd65a+#ff3b30,peaks=on"),
}
THEME_ALIASES = {"tokyonight": "tokyo-night", "onedark": "one-dark", "rosepine": "rose-pine",
                 "rosepine-dawn": "rose-pine-dawn", "catppuccin-mocha": "catppuccin",
                 "gruvbox-dark": "gruvbox", "solarized": "solarized-dark",
                 "synthwave-84": "synthwave", "synthwave84": "synthwave", "ayu-mirage": "ayu",
                 "nightowl": "night-owl", "material-palenight": "palenight"}


def find_theme(name):
    """The theme's name for name, as typed (any case, spaces or underscores for
    dashes, Rosé or Rose), or None."""
    n = re.sub(r"[\s_]+", "-", name.strip().lower()).replace("é", "e").replace("'", "")
    n = THEME_ALIASES.get(n, n)
    return n if n in THEMES else None


def theme_look(name):
    """A theme's settings with their defaults filled in: color, bg (parsed),
    style, effect, bgfx, vivid and cava (--cava's settings). A cava theme
    without cava installed gets the gradient background."""
    th = THEMES[name]
    bgfx = th.get("bgfx", "none")
    if bgfx == "cava" and not Cava.installed():
        bgfx = "gradient"
    return dict(color=parse_color(th["color"]), bg=parse_color(th["bg"]), style=th.get("style", "block"),
                effect=th.get("effect", "none"), bgfx=bgfx, vivid=th.get("vivid", VIVID),
                cava=parse_cava(th.get("cava", "")))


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


def _trim(g):
    """Drop the blank columns at a glyph's left and right edges."""
    ink = [c for c in range(len(g[0])) if any(r[c] != " " for r in g)]
    return [r[ink[0]: ink[-1] + 1] for r in g] if ink else g


def render(s, style="block", size=1, mono=False, colon=True, prev=None):
    """Big-digit rows for s. Unless mono, the hour digits (everything before the
    first ':') are trimmed to their ink, so a 1 doesn't carry blank columns that
    push the clock off its anchor; minutes and seconds keep a fixed width so the
    display doesn't shift every second. colon=False draws the last colon (the
    seconds colon, or the only one in hh:mm) blank, at the same width so
    nothing moves: the "off" half of a blink.
    prev: for flip, the string shown a moment ago; cards whose digit changed
    show the new digit's top half over the old one's bottom half, mid-turn.
    A negative gap overlaps neighboring glyphs (the FIGlet fonts' kerning)."""
    glyphs, xscale, gap = font(style, size)
    height = len(glyphs[" "])
    rows = [""] * height
    if style in SMUSHED:
        return _smush_line(s, style, -1 if colon else s.rfind(":"))
    hours = 0 if mono else max(0, s.find(":"))
    blank = -1 if colon else s.rfind(":")
    for n, ch in enumerate(s):
        g = glyphs.get(ch, glyphs[" "])
        if prev and n < len(prev) and prev[n] != ch:
            old = glyphs.get(prev[n], glyphs[" "])
            if len(old[0]) == len(g[0]):
                g = g[: height // 2 + 1] + old[height // 2 + 1:]
        if n < hours:
            g = _trim(g)
        if n == blank:  # dots: unlit dots, not a hole in the matrix
            g = [r.replace("●", "·") if style == "dots" else " " * len(r) for r in g]
        for i in range(height):
            cells = "".join(c * xscale for c in g[i])
            if n == 0:
                rows[i] = cells
            elif gap >= 0:
                rows[i] += " " * gap + cells
            else:  # overlap: where both have ink, the earlier glyph wins
                k = min(-gap, len(rows[i]), len(cells))
                head, tail = rows[i][: len(rows[i]) - k], rows[i][len(rows[i]) - k:]
                rows[i] = head + "".join(a if a != " " else b for a, b in zip(tail, cells)) + cells[k:]
    return rows


class Screen:
    """The terminal, driven directly with escape codes.

    tclock used to draw through curses, but the ncurses that Python links on
    macOS garbles multi-byte characters when it redraws part of the screen
    (showing ? and stray letters). Instead, each frame is drawn into a grid and
    every row that changed is rewritten whole, from the first column.
    """

    def __init__(self, interactive=False):
        self.fd = sys.stdin.fileno()
        self.prev, self.shape = [], None
        self.bg = None  # background RGB, or None for the terminal's own
        self.truecolor = os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")
        self.colors = self._colors()
        self.codes = {}  # sgr() results
        self.interactive = interactive  # keys are read: Ctrl-Z and Ctrl-Y are keys, not suspend; the wheel is ignored

    @staticmethod
    def _colors():
        try:
            import curses  # only to read the terminfo color count
            curses.setupterm()
            return curses.tigetnum("colors")
        except Exception:
            return 256

    def write(self, s):
        sys.stdout.buffer.write(s.encode("utf-8"))
        sys.stdout.buffer.flush()

    def start(self):
        tty.setcbreak(self.fd)  # keys arrive one at a time, unechoed; Ctrl-C still works
        if self.interactive:  # Ctrl-Z undoes and Ctrl-Y redoes: turn off the suspend keys
            attrs = termios.tcgetattr(self.fd)
            off = os.fpathconf(self.fd, "PC_VDISABLE")
            for name in ("VSUSP", "VDSUSP"):  # VDSUSP (Ctrl-Y) exists on BSD and macOS only
                if hasattr(termios, name):
                    attrs[6][getattr(termios, name)] = bytes([off & 0xFF])
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        self.write("\x1b[?1049h\x1b[?25l")  # alternate screen, hide cursor
        if self.interactive:
            # report the mouse (in SGR form): otherwise most terminals turn the
            # wheel into arrow keys on this screen, and scrolling moves the clock.
            # The reports are read and dropped; Shift-drag still selects text
            self.write("\x1b[?1000h\x1b[?1006h")
        self.shape = None  # redraw everything on the next frame

    def stop(self):
        self.write("\x1b[?1006l\x1b[?1000l\x1b[0m\x1b[?25h\x1b[?1049l")
        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)

    def __enter__(self):
        self.saved = termios.tcgetattr(self.fd)
        self.start()
        signal.signal(signal.SIGTSTP, self._suspend)
        return self

    def __exit__(self, *exc):
        signal.signal(signal.SIGTSTP, signal.SIG_DFL)
        self.stop()

    def _suspend(self, *_):
        """Suspended (Ctrl-Z with --noinput, or a SIGTSTP from elsewhere): give the
        shell a normal terminal, and take it back on resume."""
        self.stop()
        signal.signal(signal.SIGTSTP, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTSTP)
        signal.signal(signal.SIGTSTP, self._suspend)  # runs again after fg
        self.start()

    def size(self):
        w, h = os.get_terminal_size(sys.stdout.fileno())
        return h, w

    def keys(self, timeout):
        """Keys pressed within timeout seconds: characters, or UP/DOWN/LEFT/RIGHT
        (S-UP and so on with Shift), PGUP/PGDN/HOME/END or ESC."""
        try:
            if not select.select([self.fd], [], [], timeout)[0]:
                return []
        except InterruptedError:  # a signal (resize, resume) cut the wait short
            return []
        data = os.read(self.fd, 1024).decode("utf-8", "replace")
        keys, i = [], 0
        while i < len(data):
            if data.startswith("\x1b[M", i):  # a mouse report in the old form: 3 bytes follow
                i += 6
                continue
            m = re.match(r"\x1b[\[O](<?[0-9;]*)([A-Za-z~])", data[i:])
            if m:  # an escape sequence (or an SGR mouse report): keep the arrows, drop the rest
                arrow = {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT", "H": "HOME", "F": "END"}.get(m[2])
                if m[2] == "~":  # PgUp, PgDn, Home and End as most terminals send them
                    arrow = {"5": "PGUP", "6": "PGDN", "1": "HOME", "7": "HOME", "4": "END", "8": "END"}.get(m[1].split(";")[0])
                elif arrow in ARROWS and m[1].split(";")[-1:] == ["2"]:  # Shift: ESC [ 1 ; 2 A
                    arrow = "S-" + arrow
                if arrow: keys.append(arrow)
                i += m.end()
            else:
                keys.append("ESC" if data[i] == "\x1b" else data[i])
                i += 1
        return keys

    def color_code(self, rgb, layer):
        """SGR parameters for rgb as a foreground (38) or background (48), in the
        closest form the terminal supports: exact, 256-color, or basic ANSI."""
        if self.truecolor:
            return f"{layer};2;{rgb[0]};{rgb[1]};{rgb[2]}"
        if self.colors >= 256:
            return f"{layer};5;{nearest256(rgb)}"
        return str(layer - 8 + nearest8(rgb))  # 30-37 / 40-47

    def sgr(self, attr):
        key = (attr, self.bg)
        if key not in self.codes:
            if len(self.codes) > 20000: self.codes.clear()
            self.codes[key] = self._sgr(attr)
        return self.codes[key]

    def _sgr(self, attr):
        codes = ["0"]
        fg = None
        if attr & HAS_FG:
            v = attr >> 9
            fg = (v >> 16 & 255, v >> 8 & 255, v & 255)
        bg = self.bg
        if attr & HAS_BG:  # a background effect's color for this cell
            v = attr >> 34
            bg = (v >> 16 & 255, v >> 8 & 255, v & 255)
        if bg and (self.colors >= 256 or self.truecolor):
            # on a chosen background, pick every text color for contrast against
            # it instead of trusting the terminal's default text color and dim
            q = not self.truecolor  # check contrast on the palette color actually drawn
            if attr & DIM and fg and attr & TEXT:
                # muted labels in the digit color: as readable as 4.5:1, or as the
                # digits themselves if those are fainter
                need = min(4.5, contrast(fg, bg)) - 0.01
                fg = blend_until(fg, bg, 0.6, need, q)
            elif attr & DIM and fg:  # shadow, unlit dots: the color faded toward the bg
                fg = blend_until(fg, bg, 0.4, 1.6, q)
            elif attr & DIM:  # labels, hints: muted, but readable
                fg = blend_until(text_on(bg), bg, 0.55, 4.5, q)
            elif not fg:  # plain text: white or black
                fg = text_on(bg)
            codes += [self.color_code(fg, 38), self.color_code(bg, 48)]
            attr &= ~DIM  # the color already does the dimming
        else:
            if fg: codes.append(self.color_code(fg, 38))
            if bg: codes.append(self.color_code(bg, 48))  # every cell gets the background
        if attr & BOLD: codes.append("1")
        if attr & DIM: codes.append("2")
        if attr & BLINK: codes.append("5")
        if attr & UNDER: codes.append("4")
        return f"\x1b[{';'.join(codes)}m"

    def draw(self, grid):
        """Rewrite every row of grid (rows of (char, attr) cells) that changed."""
        out = []
        if self.shape != (len(grid), len(grid[0])):  # first frame, or resized
            self.shape, self.prev = (len(grid), len(grid[0])), []
            out.append(self.sgr(0) + "\x1b[2J")  # clears to the background color
        rows = []
        for y, row in enumerate(grid):
            while row and row[-1] == (" ", 0):  # trailing blanks are left to \x1b[K
                row = row[:-1]
            rows.append(row)
            if y < len(self.prev) and self.prev[y] == row:
                continue
            text, cur = [], None
            for ch, attr in row:
                if attr != cur:
                    text.append(self.sgr(attr))
                    cur = attr
                text.append(ch)
            out.append(f"\x1b[{y + 1};1H{''.join(text)}{self.sgr(0)}\x1b[K")
        self.prev = rows
        if out:  # synchronized update, so a frame never shows half-drawn
            self.write("\x1b[?2026h" + "".join(out) + "\x1b[?2026l")


def block_at(h, w, bh, bw, anchor):
    """Top-left corner of a bh x bw block at a 3x3 anchor (row, col) on an h x w screen."""
    ay, ax = anchor
    m = 1  # one column of margin at the sides; top and bottom go to the edge
    return max(0, (0, (h - bh) // 2, h - bh)[ay]), max(0, (m, (w - bw) // 2, w - bw - m)[ax])


def place(grid, lines, anchor, at=None, align="center"):
    """Put lines as one block at a 3x3 grid anchor (row, col), or with its
    top-left corner at (y, x); return the block's (y, x, height, width).
    align: how the lines line up within the block (left, center or right).

    Each line is (text, attr) or (text, attr, dim): characters in dim are drawn
    dimmed and without bold (bold and dim cancel out in many terminals).
    A fourth item, if present, is (start, length) spans drawn in the line's
    color, not dimmed.
    """
    h, w = len(grid), len(grid[0])
    bw = max(len(line[0]) for line in lines)
    bh = len(lines)
    y, x = at or block_at(h, w, bh, bw, anchor)
    for i, (t, attr, *rest) in enumerate(lines):
        if y + i >= h: break
        pad = {"left": 0, "right": bw - len(t)}.get(align, (bw - len(t)) // 2)
        dim = rest[0] if rest else ""
        plain = rest[1] if len(rest) > 1 else ()
        dim_attr = (attr & ~BOLD) | DIM
        plain_attr = attr & ~DIM
        plain_at = {j for start, n in plain for j in range(start, start + n)}
        for j, ch in enumerate(t[: max(0, w - x - pad)]):
            a = plain_attr if j in plain_at else (dim_attr if ch in dim else attr)
            grid[y + i][x + pad + j] = ("█" if ch == SIDE else ch, a)
    return y, x, bh, bw


HELP = [
    ("q / Esc / ^D", "quit"),
    ("c", "cycle color"),
    ("r", "random color"),
    ("Ctrl-R", "randomize the look"),
    ("Ctrl-Z / Y", "undo / redo a change"),
    ("C / R", "next / random background"),
    ("i", "swap the digit and background colors: on / off"),
    ("t", "toggle 12h / 24h"),
    ("T", "T- before the countdown: on / off"),
    ("o / O", "clock: on / off · countdown: on / off"),
    ("f", "toggle hh:mm:ss / hh:mm"),
    ("b", "blinking seconds colon: on / off"),
    ("m", "now playing: on / off"),
    ("s / S", "next / previous digit style"),
    ("e", "color effect: none / gradient / rainbow"),
    ("B", "next background effect"),
    ("h / H", "next / previous theme"),
    ("{ / }", "less / more vivid effects"),
    ("+ / -", "bigger / smaller"),
    ("1-9", "move, like a numpad:"),
    ("", "7 8 9 = top    left / center / right"),
    ("", "4 5 6 = middle left / center / right"),
    ("", "1 2 3 = bottom left / center / right"),
    ("arrows", "move one step"),
    ("Shift-arrows", "nudge one row / column"),
    ("y / Y", "copy the command for this display (Y: full configuration)"),
    ("?", "show / hide this help"),
]


ANCHOR_NAMES = {(0, 0): "top-left", (0, 1): "top", (0, 2): "top-right",
                (1, 0): "left", (1, 1): "center", (1, 2): "right",
                (2, 0): "bottom-left", (2, 1): "bottom", (2, 2): "bottom-right"}


def color_name(c):
    return c if isinstance(c, str) else "#%02x%02x%02x" % c


def settings(style, size, shown, color, bg, effect, h12, secs, blink, anchor,
             clock=True, countdown=False, prefix=False, bgfx="none", align="center", vivid=VIVID, theme=None,
             media=False):
    """What the keys have set right now, as (name, value) pairs for the help."""
    onoff = lambda b: "on" if b else "off"
    return [("theme", theme or "none"), ("style", style), ("size", f"{shown}" + (f" (of {size})" if shown < size else "")),
            ("color", color_name(color)), ("background", color_name(bg) if bg else "clear"),
            ("effect", effect), ("bg effect", bgfx), ("vivid", vivid), ("format", ("12h " if h12 else "24h ") + ("hh:mm:ss" if secs else "hh:mm")),
            ("blink", onoff(blink)), ("position", ANCHOR_NAMES[anchor]), ("align", align),
            ("clock", onoff(clock)), ("countdown", onoff(countdown) + (" (T-)" if countdown and prefix else "")),
            ("now playing", onoff(media))]


def command_line(target=None, h12=False, secs=True, blink=False, color="cyan", bg=None, effect="none",
                 bgfx="none", vivid=VIVID, style="block", size=1, anchor=(1, 1), align="center",
                 only=False, nocount=False, prefix=False, simple=False, mono=False, theme=None, useterm=False,
                 fps=FPS, nudge=(0, 0), full=False, cava_given="", media=False):
    """The tclock command that starts with the display as it is now: only the
    options that differ from the defaults (or from the theme's, when started
    with one), quoted for the shell. useterm: the terminal's text color, for a
    start with --useterm. full: every setting spelled out, without --theme or
    --useterm (Y)."""
    if full:
        theme, useterm = None, False
    opts = []
    add = lambda cond, *words: opts.extend(words) if cond else None
    d = dict(color="cyan", bg=None, style="block", effect="none", bgfx="none", vivid=VIVID, cava=CAVA_DEFAULTS)
    if theme:
        d = theme_look(theme)
        add(True, "--theme", theme)
    if useterm:
        d["color"], d["bg"] = useterm, None
        add(True, "--useterm")
    add(h12 != system_12h(), "-12" if h12 else "-24")  # the system's own form needs neither
    add(not secs, "-f", "hh:mm")
    add(blink, "-b")
    add(color != d["color"], "-c", color_name(color))
    add(bg != d["bg"], "--bg", color_name(bg) if bg else "clear")
    add(effect != d["effect"], "-e", effect)
    add(bgfx != d["bgfx"], "-B", bgfx)
    add(vivid != d["vivid"], "-V", str(vivid))
    add(style != d["style"], "-s", style)
    add(size != 1 and style not in FIXED, "-z", str(size))
    add(anchor != (1, 1), "-a", next(k for k, v in ANCHORS.items() if v == anchor))
    add(nudge != (0, 0), "--offset", f"{nudge[1]},{nudge[0]}")
    add(align != "center", "-A", align)
    counting = bool(target) and not nocount  # O hid the countdown: the same as no target
    add(only and counting, "-o")
    add(prefix and counting, "-T")
    add(simple, "--simple")
    add(media, "--media")
    add(mono, "--mono")
    add(Cava.disabled, "--nocava")
    add(fps != FPS, "--fps", str(fps))
    cava = cava_text(CAVA.settings, d["cava"], cava_keys(cava_given))  # what --cava gave stays in
    add(bool(cava), "--cava", cava)
    add(counting, target or "")
    return " ".join(["tclock"] + [shlex.quote(o) for o in opts])


def wrap_words(text, width):
    """text broken into lines of at most width characters, at spaces."""
    lines = [""]
    for word in text.split(" "):
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append("")
        lines[-1] += (" " if lines[-1] else "") + word
    return lines


def _wrap_spans(text, width):
    """text broken at spaces into lines of at most width characters, as (start,
    end) positions in text, so a word's place on screen can be found again."""
    out, cur = [], None
    for m in re.finditer(r"\S+", text):
        if cur is None:
            cur = [m.start(), m.end()]
        elif m.end() - cur[0] <= width:
            cur[1] = m.end()
        else:
            out.append(tuple(cur))
            cur = [m.start(), m.end()]
    return out + [tuple(cur)] if cur else [(0, 0)]


def _help_layout(attr, current, command, marks, width, cols):
    """The help as lines of text in cols columns of keys (1 or 2), each at most
    width characters (the whole block, both columns), and the cells to draw
    bold and underlined: [(line, x, length)]."""
    gap = 4
    cw = width if cols == 1 else (width - gap) // 2
    kw = max(len(k) for k, _ in HELP)
    dw = max(8, cw - kw - 2)
    groups = []  # HELP entries, the rows under "1-9" kept with it: [[(text, i, start)]]
    for i, (k, d) in enumerate(HELP):
        spans = _wrap_spans(d, dw) if k else [(0, len(d))]  # the numpad rows are a diagram: not wrapped
        rows = [(f"{k if n == 0 else '':<{kw}}  {d[s:e]}", i, s) for n, (s, e) in enumerate(spans)]
        if k or not groups:
            groups.append(rows)
        else:
            groups[-1] += rows
    columns = [[r for g in groups for r in g]]
    if cols == 2:  # split between groups, as evenly as they allow
        total, best = sum(map(len, groups)), None
        for n in range(1, len(groups)):
            left = sum(len(g) for g in groups[:n])
            if best is None or max(left, total - left) < best[0]:
                best = (max(left, total - left), n)
        columns = [[r for g in groups[:best[1]] for r in g], [r for g in groups[best[1]:] for r in g]]
    bw = width if cols == 2 else min(width, max(len(r[0]) for r in columns[0]))
    lines = [("tclock keys".ljust(bw), attr | TEXT | BOLD), ("", 0)]
    cells = []
    for y in range(max(map(len, columns))):
        text = ""
        for c, col in enumerate(columns):
            x0 = c * (cw + gap)
            text = text.ljust(x0)
            if y < len(col):
                row, i, s = col[y]
                text += row
                desc = HELP[i][1]
                spans = [(m.group().rstrip(":"), m.start()) for m in re.finditer(r"[^\s/·]+", desc)]
                for word, nth in marks.get(i, ()):
                    at = [p for w, p in spans if w == word]
                    if nth < len(at) and s <= at[nth] < s + len(row) - kw - 2:
                        cells.append((len(lines), x0 + kw + 2 + at[nth] - s, len(word)))
        lines.append((text.ljust(bw), attr | TEXT))
    if current:
        lines.append(("─" * bw, attr | TEXT | DIM))
        bar = [""]
        for name, value in current:
            item = f"{name} {value}"
            if bar[-1] and len(bar[-1]) + 3 + len(item) > bw:
                bar.append("")
            bar[-1] += (" · " if bar[-1] else "") + item
        lines += [(b.ljust(bw), attr | TEXT | DIM) for b in bar]
    if command:
        lines += [("", 0)] + [(c.ljust(bw), attr | TEXT) for c in wrap_words(command, bw)]
        lines.append(("(y copies it)".ljust(bw), attr | TEXT | DIM))
    return lines, cells


def help_view(attr, h, w, current=(), command="", marks=None, scroll=0):
    """The help for an h x w screen: the key list, a bar with the current
    settings and the command that starts tclock this way. When it doesn't fit,
    long lines wrap; a wide, short screen gets the keys in two columns; and if it
    still doesn't fit, it scrolls, under a title that stays put and above a line
    saying how much more there is. Returns (lines, cells to mark bold and
    underlined as (line, x, length), the most it can scroll)."""
    marks = marks or {}
    width = max(20, w - 2)
    natural = max(len(f"{k:<{max(len(k) for k, _ in HELP)}}  {d}") for k, d in HELP)
    one = _help_layout(attr, current, command, marks, min(natural, width), 1)
    if len(one[0]) <= h:
        return one[0], one[1], 0
    best = one
    if (width - 4) // 2 >= natural:  # two columns, only if nothing in them has to wrap
        two = _help_layout(attr, current, command, marks, 2 * natural + 4, 2)
        if len(two[0]) <= h:
            return two[0], two[1], 0
        best = min(one, two, key=lambda lay: len(lay[0]))
    lines, cells = best
    view = max(1, h - 2)  # the title above, the "more" line below
    body = lines[1:]
    most = max(0, len(body) - view)
    scroll = min(max(scroll, 0), most)
    shown = body[scroll: scroll + view]
    bw = len(lines[0][0])
    above, below = scroll, len(body) - scroll - len(shown)
    counts = " · ".join(filter(None, (f"↑ {above} more" if above else "", f"↓ {below} more" if below else "")))
    for more in (f"{counts} · arrows / PgUp / PgDn scroll · ? or Esc closes",  # the longest that fits
                 f"{counts} · arrows scroll · Esc closes", f"{counts} · Esc closes",
                 " ".join(filter(None, (f"↑{above}" if above else "", f"↓{below}" if below else "", "Esc")))):
        if len(more) <= bw:
            break
    out = [lines[0]] + shown + [(more[:bw].ljust(bw), attr | TEXT | DIM)]
    cells = [(y - scroll, x, n) for y, x, n in cells if 1 <= y - scroll <= len(shown)]
    return out, cells, most


def help_marks(inverted, h12, prefix, clock, counting, secs, blink, effect, anchor, media=False):
    """The options now in effect in the help's descriptions, to draw bold and
    underlined: HELP row -> [(word, which occurrence of it in the row)]."""
    onoff = lambda on, k=0: ("on" if on else "off", k)
    marks = {"i": [onoff(inverted)], "t": [("12h" if h12 else "24h", 0)], "T": [onoff(prefix)],
             "o / O": [onoff(clock), onoff(counting, 1)], "f": [("hh:mm:ss" if secs else "hh:mm", 0)],
             "b": [onoff(blink)], "m": [onoff(media)], "e": [(effect, 0)]}
    rows = {i: marks[k] for i, (k, _) in enumerate(HELP) if k in marks}
    first = next(i for i, (k, _) in enumerate(HELP) if k == "1-9") + 1  # the numpad rows below 1-9
    rows[first + anchor[0]] = [(("top", "middle", "bottom")[anchor[0]], 0),
                               (("left", "center", "right")[anchor[1]], 0)]
    return rows


def mark_cells(grid, top, left, cells):
    """Make the cells from help_view bold and underlined, for the help placed
    with its top-left corner at (top, left)."""
    for y, x, n in cells:
        for j in range(n):
            if 0 <= top + y < len(grid) and 0 <= left + x + j < len(grid[0]):
                ch, a = grid[top + y][left + x + j]
                grid[top + y][left + x + j] = (ch, a | BOLD | UNDER)


NO_CAVA = "cava isn't installed: a gradient in place of its bars"  # a cava theme without cava


def cava_missing(theme):
    """Whether theme draws cava's bars but cava isn't installed (and wasn't
    turned off with --nocava): it gets a gradient, with a warning."""
    return THEMES.get(theme, {}).get("bgfx") == "cava" and not Cava.disabled and not Cava.installed()


def hint(grid, anchor, attr, text="? help"):
    """The '? help' reminder (or another short note): bottom-left, or top-left
    if the clock is at the bottom."""
    row = grid[0] if anchor[0] == 2 else grid[-1]
    for j, ch in enumerate(text[: len(grid[0]) - 1]):
        row[j] = (ch, attr | TEXT | DIM)


def rainbow_hue(t, x):
    """The rainbow's hue (in turns) at screen column x and time t: it sweeps across
    the columns and drifts over time. 90 hues, so the color caches stay small."""
    return round((t / 8 + x / 60) % 1 * 90) / 90


@functools.lru_cache(maxsize=8192)
def fade_fg(fg, bg, weight):
    """The foreground bits of a digit color faded toward the background by weight
    (gradient effect); cached, as every frame repeats the same few colors."""
    to = bg or ((0, 0, 0) if luminance(fg) > 0.18 else (255, 255, 255))
    return fg_attr(blend_until(fg, to, weight, min(3.0, contrast(fg, to)), False, mix_ok))


def effect_colors(grid, effect, bg, t, vivid=VIVID):
    """Recolor the digits in grid (cells with a color that aren't interface
    text) for an effect. gradient: each block of digit rows fades from the digit
    color at the top toward the background at the bottom (to 3:1 contrast at
    most). rainbow: hues sweep across the columns and drift over time."""
    is_digit = lambda a: a & HAS_FG and not a & TEXT
    rgb = lambda a: (a >> 25 & 255, a >> 17 & 255, a >> 9 & 255)
    if effect == "gradient":
        blank = (" ", 0)  # count() runs in C: most rows are all blank
        rows = [y for y, row in enumerate(grid) if row.count(blank) != len(row) and any(is_digit(a) for _, a in row)]
        runs = []
        for y in rows:  # the clock and the countdown fade separately
            if runs and y == runs[-1][-1] + 1: runs[-1].append(y)
            else: runs.append([y])
        for run in runs:
            for i, y in enumerate(run):
                weight = round(1 - 0.65 * i / max(1, len(run) - 1), 2)
                row = grid[y]
                for x, (ch, a) in enumerate(row):
                    if is_digit(a):
                        row[x] = (ch, (a & ~FG_BITS) | fade_fg(rgb(a), bg, weight))
    elif effect == "rainbow":
        for x in range(len(grid[0])):
            hue = rainbow_hue(t, x)
            c = rainbow(hue, bg or (0, 0, 0), vivid)  # no background: assume a dark terminal
            for row in grid:
                ch, a = row[x]
                if is_digit(a):
                    row[x] = (ch, (a & ~FG_BITS) | fg_attr(c))


def contrast_floor(vivid):
    """The contrast the effects keep the digits at: 3:1 up to vivid 50, then
    less, down to 2:1 at 100, trading readability for color."""
    return 3.0 if vivid <= 50 else 3.0 - (vivid - 50) / 50


def _chroma(c):
    _, a, b = oklab(c)
    return (a * a + b * b) ** 0.5


@functools.lru_cache(maxsize=None)
def rainbow_style(bg, vivid=VIVID):
    """(lightness, chroma) in OKLCH for every hue of the digit rainbow on
    background bg: one lightness for all hues, so none stands out, at which
    every hue keeps contrast_floor(vivid) with bg.

    On a dark background the colors go light, and at least as light as a vivid
    rainbow wants (not just as light as the floor needs, which looked dim). On
    lighter backgrounds both a lighter and a darker lightness are tried, and the
    one whose colors keep more chroma wins."""
    need, C = contrast_floor(vivid), 0.12 + 0.08 * vivid / 100
    ok = lambda L: all(contrast(oklch(L, C, h / 90), bg) >= need for h in range(90))
    light = next((L / 100 for L in range(45, 101) if ok(L / 100)), None)
    dark = next((L / 100 for L in range(80, -1, -1) if ok(L / 100)), None)
    if text_on(bg) != (0, 0, 0):  # a dark background
        return max(light if light is not None else 1.0, 0.70 + 0.08 * vivid / 100), C
    vividness = lambda L: sum(_chroma(oklch(L, C, h / 90)) for h in range(0, 90, 6))
    best = max((L for L in (light, dark) if L is not None), key=vividness, default=0.0)
    return best, C


@functools.lru_cache(maxsize=None)
def rainbow(hue, bg, vivid=VIVID):
    """A vivid color of this hue (in turns) for the digit rainbow on background bg."""
    L, C = rainbow_style(bg, vivid)
    return oklch(L, C, hue)


MATRIX_CHARS = "ｦｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789:=*+<>"
DY, DX = (-1, 0, 1, 0), (0, 1, 0, -1)  # up, right, down, left
TUBE = {frozenset(s): ch for s, ch in (((0, 2), "┃"), ((1, 3), "━"), ((2, 1), "┏"), ((2, 3), "┓"),
                                       ((0, 1), "┗"), ((0, 3), "┛"))}
FIRE = [(0, (0, 0, 0)), (6, (70, 8, 4)), (14, (190, 35, 10)), (22, (235, 110, 20)),
        (30, (250, 195, 55)), (36, (255, 250, 215))]  # heat level -> color


@functools.lru_cache(maxsize=None)
def fire_color(level, base):
    """The fire at heat level (1-36), faded into the background at the cool end."""
    for (a, ca), (b, cb) in zip(FIRE, FIRE[1:]):
        if level <= b:
            c = mix(ca, cb, (level - a) / (b - a))
            break
    return mix(base, c, min(1, level / 8))


@functools.lru_cache(maxsize=64)
def backdrop_palette(kind, fg, base, vivid=VIVID, n=48):
    """The shades of a gradient, flow or rainbow background (n steps, so
    neighboring cells share colors and the output stays small), for digits in
    fg on the plain background base.

    All the shades are eased toward base by one shared amount, the least that
    keeps the digits at 3:1 on every one of them, or, for digits that read worse
    than that on base already, at 85% of their contrast there (insisting on all
    of it would ease every shade into base, and the effect would vanish). Easing each shade on its own would cut hard edges between shades
    that needed it and shades that didn't; easing only the cells behind
    characters would leave patches around them."""
    s = vivid / 100
    if kind == "rainbow":
        # every hue at one lightness (so no band stands out), near the
        # background's own, but lifted off black and kept off white so it shows
        L = min(max(oklab(base)[0], 0.28 + 0.17 * s), 0.92 - 0.1 * s)
        colors = [oklch(L, 0.04 + 0.12 * s, i / n) for i in range(n)]
    else:
        # tints of the digit color; white, gray or black digits have no hue to
        # tint with (the gradient would be all gray), so they get blue to teal
        tint = fg if _chroma(fg) >= 0.03 else oklch(0.72, 0.13, 0.55)
        a, b = mix_ok(base, tint, 0.2 + 0.4 * s), mix_ok(base, hue_of(tint, 0.15), 0.18 + 0.34 * s)
        colors = [mix_ok(a, b, i / (n - 1)) for i in range(n)]
    need = min(contrast_floor(vivid), 0.85 * contrast(fg, base)) - 0.005
    for i in range(21):
        eased = [mix_ok(c, base, i / 20) for c in colors]
        if all(contrast(fg, c) >= need for c in eased):
            return eased
    return [base] * n


def hue_of(fg, shift=0.0, light=0.5):
    """The hue of fg (turned by shift) at full saturation and this lightness."""
    h, _, s = colorsys.rgb_to_hls(*(v / 255 for v in fg))
    return tuple(round(v * 255) for v in colorsys.hls_to_rgb((h + shift) % 1, light, 1.0 if s > 0.1 else 0.0))


class Cava:
    """cava (the audio visualizer) running in the background for -B cava, with
    its own config: raw output, one line of bar heights per frame. A thread
    keeps the latest frame; tclock draws it. Started when the effect is drawn,
    stopped when it's switched off and when tclock exits."""

    def __init__(self):
        self.proc, self.bars, self.levels, self.conf = None, 0, [], None
        self.fps, self.started_fps = FPS, None  # frames a second asked of cava (--fps), and those it runs at
        self.settings = dict(CAVA_DEFAULTS)  # --cava

    disabled = False  # --nocava: as if cava weren't installed

    @staticmethod
    def installed():
        import shutil
        return not Cava.disabled and shutil.which("cava") is not None

    @staticmethod
    def input_conf():
        """cava's [input] section: the user's own (method, source) from their cava
        config, else portaudio on macOS (cava's default there is an output device
        it can't capture from)."""
        keys, sect = {}, ""
        for path in (os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "cava", "config"),
                     os.path.expanduser("~/.cava/config")):
            try:
                with open(path) as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("["):
                            sect = line.strip("[]").lower()
                        elif sect == "input" and "=" in line and line[0] not in "#;":
                            k, v = (x.strip() for x in line.split("=", 1))
                            if k in ("method", "source", "sample_rate", "sample_bits", "channels", "autoconnect"):
                                keys[k] = v
                break
            except OSError:
                continue
        if "method" not in keys and sys.platform == "darwin":
            keys["method"] = "portaudio"
        return "[input]\n" + "".join(f"{k} = {v}\n" for k, v in keys.items()) if keys else ""

    def get(self, bars):
        """The latest bar heights (0 to 1), starting cava (or restarting it for a
        new number of bars) if needed. Empty until cava sends its first frame."""
        if self.proc is None or bars != self.bars or self.fps != self.started_fps or self.proc.poll() is not None:
            if self.proc is not None and self.proc.poll() is not None and bars == self.bars and self.fps == self.started_fps:
                return self.levels  # cava quit (no audio input?): don't start it again every frame
            self.start(bars)
        return self.levels

    def start(self, bars):
        import subprocess, tempfile, threading
        self.stop()
        self.bars, self.levels, self.started_fps = bars, [], self.fps
        fd, self.conf = tempfile.mkstemp(prefix="tclock-cava-", suffix=".conf")
        with os.fdopen(fd, "w") as f:
            sens = self.settings["sens"]
            f.write(f"[general]\nbars = {bars}\nframerate = {self.fps}\n"
                    + ("autosens = 1\n" if sens == "auto" else f"autosens = 0\nsensitivity = {sens}\n")
                    + self.input_conf() + f"[smoothing]\nnoise_reduction = {self.settings['smooth']}\n"
                    "[output]\nmethod = raw\nraw_target = /dev/stdout\ndata_format = ascii\n"
                    "ascii_max_range = 1000\nbar_delimiter = 59\nframe_delimiter = 10\nchannels = mono\n")
        try:
            self.proc = subprocess.Popen(["cava", "-p", self.conf], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            self.proc = None
            return
        proc = self.proc

        conf = self.conf

        def read():
            nonlocal conf
            for line in proc.stdout:
                try:
                    levels = [int(v) / 1000 for v in line.decode("ascii", "replace").strip().rstrip(";").split(";") if v]
                except ValueError:
                    continue
                if conf:  # cava has read its config by its first frame: nothing to leave behind, even if killed
                    try:
                        os.unlink(conf)
                    except OSError:
                        pass
                    conf = None
                if proc is self.proc:
                    self.levels = levels
        threading.Thread(target=read, daemon=True).start()

    def stop(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=1)
                except Exception:
                    self.proc.kill()
            self.proc = None
        if self.conf:
            try:
                os.unlink(self.conf)
            except OSError:
                pass
            self.conf = None
        self.levels = []


CAVA = Cava()

MEDIA_PLAY, MEDIA_PAUSE = "▶", "⏸"  # media-control icons: pause while playing, play while paused
MEDIA_SEP = " · "  # between title and artist
MEDIA_TITLE_MIN = 32  # title window, unless the clock is wider or the terminal narrower
MEDIA_GAP = "   "  # between the end of a scrolling title and its start again
MEDIA_MARQUEE = 0.25  # seconds per column: about 4 steps a second
MEDIA_HOLD = 1.0  # seconds the start of a long title stays still before it slides
MEDIA_POLL = 1.0
MPRIS_PATH = "/org/mpris/MediaPlayer2"
MPRIS_PLAYER = "org.mpris.MediaPlayer2.Player"
MPRIS_RANK = {"Playing": 0, "Paused": 1, "Stopped": 2}


def _media_cmd(*cmd, timeout=0.5):
    """A media query's stdout, stripped, or "" if the command is missing or fails."""
    import subprocess
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def fmt_media_time(seconds):
    """m:ss, or h:mm:ss from an hour on. None is --:--."""
    if seconds is None:
        return "--:--"
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def track_label(title, artist):
    """Title · Artist, or whichever is present, or Unknown."""
    title, artist = (title or "").strip(), (artist or "").strip()
    if title and artist:
        return f"{title}{MEDIA_SEP}{artist}"
    return title or artist or "Unknown"


def marquee(text, width, t):
    """text in a window of width columns: still if it fits, else held at the
    start, then sliding left and wrapping with a short gap."""
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    loop = text + MEDIA_GAP
    cycle = MEDIA_HOLD + len(loop) * MEDIA_MARQUEE
    u = t % cycle
    i = 0 if u < MEDIA_HOLD else int((u - MEDIA_HOLD) / MEDIA_MARQUEE) % len(loop)
    return (loop + loop)[i:i + width]


def media_times(snap):
    """Elapsed / total time for the current track."""
    pos, length = snap.get("position"), snap.get("length")
    if pos is None and length is None:
        return "--:--"
    if length is None:
        return fmt_media_time(pos)
    if pos is None:
        return f"--:-- / {fmt_media_time(length)}"
    return f"{fmt_media_time(pos)} / {fmt_media_time(length)}"


def media_caption(snap, clock_w, term_w, t):
    """The track line: icon, then title · artist in a window of at most the
    clock width (at least 32 columns). Text that does not fit slides in that
    window. Returns (text, plain start, plain length)."""
    title = (snap.get("title") or "").strip()
    artist = (snap.get("artist") or "").strip()
    if not title:
        title, artist = artist or "Unknown", ""
    label = track_label(title, artist)
    icon = MEDIA_PAUSE if snap.get("status") == "Playing" else MEDIA_PLAY
    head = f"{icon} "
    room = max(1, term_w - 2 - len(head))
    budget = max(1, min(max(MEDIA_TITLE_MIN, clock_w - len(head)), room))
    shown = label if len(label) <= budget else marquee(label, budget, t)
    # still: title in the plain color. sliding: the whole window, so the
    # moving text stays readable.
    plain = len(title) if len(label) <= budget else len(shown)
    return head + shown, len(head), plain


def media_block(snap, clock_w, term_w, attr, t):
    """The media lines under the clock, or [] when no player is open.
    Time sits on the same line when the terminal is wide enough."""
    if not snap:
        return []
    caption, start, n = media_caption(snap, clock_w, term_w, t)
    times = media_times(snap)
    dim = attr | TEXT | DIM
    one = f"{caption}  {times}"
    if len(one) <= term_w - 2:
        return [("", 0), (one, dim, "", ((start, n),))]
    return [("", 0), (caption, dim, "", ((start, n),)), (times, dim)]


def _us_seconds(v):
    """MPRIS microseconds as seconds, or None."""
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n / 1_000_000 if n >= 0 else None


def _meta_field(meta, key):
    """A Metadata value: busctl --json wraps each as {type, data}."""
    v = meta.get(key) if isinstance(meta, dict) else None
    if isinstance(v, dict) and "data" in v:
        return v["data"]
    return v


def _artist_text(v):
    if isinstance(v, (list, tuple)):
        return ", ".join(str(a).strip() for a in v if str(a).strip())
    return str(v).strip() if v else ""


def _busctl_json(*args):
    out = _media_cmd("busctl", "--user", "--json=short", *args)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def _mpris_names():
    """Session-bus names of MPRIS players."""
    data = _busctl_json("list", "--no-legend")
    if isinstance(data, list):
        return [d["name"] for d in data if isinstance(d, dict)
                and str(d.get("name", "")).startswith("org.mpris.MediaPlayer2.")]
    out = _media_cmd("busctl", "--user", "list", "--no-legend")
    if out:
        names = []
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].startswith("org.mpris.MediaPlayer2."):
                names.append(parts[0])
        if names or "org.mpris" not in out:
            return names
    out = _media_cmd("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                     "--object-path", "/org/freedesktop/DBus", "--method",
                     "org.freedesktop.DBus.ListNames")
    if not out:
        out = _media_cmd("dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.DBus",
                         "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames")
    return re.findall(r"org\.mpris\.MediaPlayer2\.[A-Za-z0-9_.:-]+", out)


def _mpris_prop(name, prop):
    """One Player property, as a Python value, or None."""
    data = _busctl_json("get-property", name, MPRIS_PATH, MPRIS_PLAYER, prop)
    if isinstance(data, dict) and "data" in data:
        return data["data"]
    out = _media_cmd("busctl", "--user", "get-property", name, MPRIS_PATH, MPRIS_PLAYER, prop)
    if out:
        if prop == "PlaybackStatus":
            m = re.search(r'"([^"]*)"', out)
            return m.group(1) if m else None
        if prop == "Position":
            m = re.search(r"-?\d+", out)
            return int(m.group()) if m else None
        if prop == "Metadata":
            return out  # parsed below
    out = _media_cmd("gdbus", "call", "--session", "--dest", name, "--object-path", MPRIS_PATH,
                     "--method", "org.freedesktop.DBus.Properties.Get", MPRIS_PLAYER, prop)
    if not out:
        out = _media_cmd("dbus-send", "--session", "--print-reply", f"--dest={name}", MPRIS_PATH,
                         "org.freedesktop.DBus.Properties.Get",
                         f"string:{MPRIS_PLAYER}", f"string:{prop}")
    if not out:
        return None
    if prop == "PlaybackStatus":
        m = re.search(r"Playing|Paused|Stopped", out)
        return m.group() if m else None
    if prop == "Position":
        m = re.search(r"-?\d+", out)
        return int(m.group()) if m else None
    return out


def _mpris_meta(raw):
    """title, artist, length from Metadata as json, busctl text, or a gdbus dump."""
    title = artist = ""
    length = None
    if isinstance(raw, dict):
        title = str(_meta_field(raw, "xesam:title") or "")
        artist = _artist_text(_meta_field(raw, "xesam:artist"))
        length = _us_seconds(_meta_field(raw, "mpris:length"))
        return title, artist, length
    text = raw or ""
    m = re.search(r'xesam:title["\s:]+(?:<)?"([^"]*)"', text) or re.search(
        r'"xesam:title"\s+s\s+"((?:\\.|[^"\\])*)"', text)
    if m:
        title = m.group(1).encode("utf-8").decode("unicode_escape") if "\\" in m.group(1) else m.group(1)
    m = re.search(r'xesam:artist["\s:]+(?:<)?\[(.*?)\]', text, re.S) or re.search(
        r'"xesam:artist"\s+as\s+\d+\s+"((?:\\.|[^"\\])*)"', text)
    if m:
        artist = ", ".join(re.findall(r'"((?:\\.|[^"\\])*)"', m.group(0 if m.lastindex is None else 1) if m.lastindex else m.group(0)))
        if not artist:
            artist = m.group(1)
    m = re.search(r'mpris:length["\s:]+(?:<[^0-9]*)?(\d+)', text) or re.search(
        r'"mpris:length"\s+[tx]\s+(\d+)', text)
    if m:
        length = _us_seconds(m.group(1))
    return title, artist, length


def _mpris_players():
    """Open MPRIS players as snapshot dicts (without interpolated position)."""
    found = []
    for name in _mpris_names():
        status = _mpris_prop(name, "PlaybackStatus") or "Stopped"
        title, artist, length = _mpris_meta(_mpris_prop(name, "Metadata"))
        pos = _us_seconds(_mpris_prop(name, "Position"))
        found.append({"id": name, "status": status, "title": title, "artist": artist,
                      "length": length, "position": pos, "at": time.monotonic()})
    return found


def _macos_app(app):
    """One Music or Spotify snapshot, or None if that app isn't running."""
    if _media_cmd("osascript", "-e", f'application "{app}" is running') != "true":
        return None
    # Music duration is seconds; Spotify's is milliseconds. Position is seconds in both.
    script = f'''
tell application "{app}"
  try
    set s to player state as string
    set t to name of current track
    set a to artist of current track
    set d to duration of current track
    set p to player position
    return s & tab & t & tab & a & tab & d & tab & p
  on error
    return ""
  end try
end tell
'''
    out = _media_cmd("osascript", "-e", script, timeout=1)
    if not out:
        return None
    parts = out.split("\t")
    if len(parts) < 5:
        return None
    status = {"playing": "Playing", "paused": "Paused", "stopped": "Stopped"}.get(parts[0].lower(), parts[0])
    try:
        length = float(parts[3])
        if app == "Spotify":
            length /= 1000
    except ValueError:
        length = None
    try:
        pos = float(parts[4])
    except ValueError:
        pos = None
    return {"id": app, "status": status, "title": parts[1], "artist": parts[2],
            "length": length, "position": pos, "at": time.monotonic()}


def _macos_players():
    return [p for p in (_macos_app("Music"), _macos_app("Spotify")) if p]


def _pick_player(players, current):
    """Prefer Playing, then Paused, then Stopped. Keep the current player if it
    is still open and nothing better is available."""
    if not players:
        return None
    best = min(MPRIS_RANK.get(p["status"], 3) for p in players)
    if current:
        cur = next((p for p in players if p["id"] == current), None)
        if cur and MPRIS_RANK.get(cur["status"], 3) <= best:
            return cur
    return next(p for p in players if MPRIS_RANK.get(p["status"], 3) == best)


class Media:
    """The playing track for --media / m: MPRIS on Linux, Music and Spotify on
    macOS. A thread polls about once a second; tclock draws the latest snapshot.
    Started when the toggle is on, stopped when it's switched off."""

    def __init__(self):
        self.snap, self.player, self.thread, self.halt = None, None, None, True

    def start(self):
        import threading
        if self.thread is not None and self.thread.is_alive():
            return
        self.halt = False
        self._refresh()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.halt = True
        self.thread = None
        self.snap, self.player = None, None

    def now(self):
        """The latest snapshot, with position advanced while the track is playing.
        None when no player is open."""
        snap = self.snap
        if not snap:
            return None
        pos = snap["position"]
        if snap["status"] == "Playing" and pos is not None:
            pos = pos + (time.monotonic() - snap["at"])
            if snap["length"] is not None:
                pos = min(pos, snap["length"])
        return {**snap, "position": pos}

    def _loop(self):
        while not self.halt:
            time.sleep(MEDIA_POLL)
            if not self.halt:
                self._refresh()

    def _refresh(self):
        players = _macos_players() if sys.platform == "darwin" else _mpris_players()
        pick = _pick_player(players, self.player)
        if pick is None:
            self.snap, self.player = None, None
            return
        self.player, self.snap = pick["id"], pick


MEDIA = Media()
BARS = " ▁▂▃▄▅▆▇█"  # a bar's top, in eighths of a cell


BAR_STEPS = 63  # a bar's colors from bottom to top: fine enough that no bands show


@functools.lru_cache(maxsize=65536)
def bar_color(fx, ink, top, base, step):
    """A cava bar's color at height step (0 at the bottom to BAR_STEPS at the
    top of the room it has): ink, and top for a second color (--cava
    color=A+B), drawn as fx (shade, rainbow, gradient, fire or solid; rainbow's
    ink is already the hue for its column)."""
    f = step / BAR_STEPS
    if fx == "fire":
        return fire_color(10 + 26 * f, base)
    if fx == "solid":
        return ink
    if fx == "gradient":  # the full colors, bottom to top (with one color, toward a nearby hue)
        return mix_ok(ink, top or hue_of(ink, 0.25), f)
    return mix_ok(base, mix_ok(ink, top, f) if top else ink, 0.35 + 0.65 * f)  # shade and rainbow: dim at the bottom


@functools.lru_cache(maxsize=None)
def readable_behind(fg, c, base):
    """Color c eased toward base until digits in fg read at 4.5:1 on it (or as
    well as they do on base), for a bar behind the clock."""
    need = min(4.5, contrast(fg, base))
    for i in range(21):
        e = mix_ok(c, base, i / 20)
        if contrast(fg, e) >= need:
            return e
    return base


class Backdrop:
    """A background effect (-B, the B key), behind or around the clock. The
    animated ones keep their own state and move on in steps of STEP seconds,
    however fast the screen redraws.

    gradient: two tints of the digit color across the screen, corner to corner.
    flow: the same tints in bands that drift across the screen.
    rainbow: soft bands of every hue, drifting.
    matrix: falling streams of characters in the digit color.
    tubes: pipes of random colors that grow across the screen, then start over.
    stars: a starfield, flying out from the middle.
    fire: flames along the bottom of the screen.
    dvd: no background; the clock bounces around the screen instead, taking a
    new color at every edge.
    cava: bars of the sound playing, from cava (if it's installed), rising from
    the bottom of the screen behind the clock."""
    STEP = 0.1

    def __init__(self, kind="none"):
        self.kind, self.shape, self.last, self.bounced = kind, None, None, False
        self.pos, self.vel = None, [0.5, 1.0]
        self.peaks, self.peak_t = [], None  # cava's peak caps

    def _reset(self, h, w):
        self.shape = (h, w)
        self.drops, self.chars, self.tubes, self.heads, self.stars, self.heat = {}, None, {}, [], [], None
        self.peaks, self.peak_t = [], None  # cava's peak caps

    def advance(self, t, h, w, rect):
        """Move the effect on to time t (rect: the clock's y, x, height, width,
        which dvd may move; the rect actually used is returned)."""
        if (h, w) != self.shape:
            self._reset(h, w)
        if self.last is None or t - self.last > 1:  # first frame, or back from the help: no catching up
            self.last = t
        steps = int((t - self.last) / self.STEP)
        self.last += steps * self.STEP
        self.bounced = False
        if self.kind == "dvd":
            return self._dvd(steps, h, w, rect)
        step = getattr(self, "_" + self.kind, None)
        for _ in range(steps if step else 0):
            step(h, w, rect)
        return rect

    def _dvd(self, steps, h, w, rect):
        _, _, bh, bw = rect
        top, left = max(0, h - bh), max(0, w - bw)
        if self.pos is None:  # start where the clock was
            self.pos = [float(rect[0]), float(rect[1])]
        for _ in range(steps):
            for i, limit in ((0, top), (1, left)):
                self.pos[i] += self.vel[i]
                if not 0 <= self.pos[i] <= limit:
                    self.pos[i] = min(max(self.pos[i], 0), limit)
                    self.vel[i] = -self.vel[i]
                    self.bounced = True
        self.pos = [min(max(self.pos[0], 0), top), min(max(self.pos[1], 0), left)]  # after a resize
        return int(self.pos[0]), int(self.pos[1]), bh, bw

    @staticmethod
    def _near(rect, y, x):
        """Whether (y, x) is on the clock or right next to it."""
        ry, rx, bh, bw = rect
        return ry - 1 <= y <= ry + bh and rx - 2 <= x < rx + bw + 2

    def _matrix(self, h, w, rect):
        if self.chars is None:  # start with the rain already falling
            self.chars = [[random.choice(MATRIX_CHARS) for _ in range(w)] for _ in range(h)]
            for x in range(0, w, 2):
                if random.random() < 0.5:
                    self.drops[x] = [random.uniform(0, h * 1.5), random.uniform(0.4, 1.2), random.randint(4, max(5, h * 2 // 3))]
        for _ in range(w * h // 60 + 1):  # a few characters change in place
            self.chars[random.randrange(h)][random.randrange(w)] = random.choice(MATRIX_CHARS)
        for x in range(0, w, 2):  # every other column, as in the film
            d = self.drops.get(x)
            if d is None:
                if random.random() < 0.03:
                    self.drops[x] = [0.0, random.uniform(0.4, 1.2), random.randint(4, max(5, h * 2 // 3))]
            else:
                d[0] += d[1]
                if d[0] - d[2] > h:
                    del self.drops[x]

    def _tubes(self, h, w, rect):
        free = lambda y, x: not self._near(rect, y, x)
        while len(self.heads) < 2:
            for _ in range(50):
                y, x = random.randrange(h), random.randrange(w)
                if free(y, x): break
            else:
                return  # the clock fills the screen
            self.heads.append([y, x, random.randrange(4), rainbow(round(random.random() * 90) / 90, (0, 0, 0))])
        for head in list(self.heads):
            for _ in range(2):
                y, x, d, color = head
                turns = [(d + 1) % 4, (d + 3) % 4]
                random.shuffle(turns)
                tries = (turns + [d]) if random.random() < 0.15 else [d] + turns
                for nd in tries:
                    ny, nx = (y + DY[nd]) % h, (x + DX[nd]) % w
                    if free(ny, nx): break
                else:
                    self.heads.remove(head)  # boxed in: start a new one elsewhere
                    break
                self.tubes[(y, x)] = (TUBE[frozenset(((d + 2) % 4, nd))], color)
                head[:3] = ny, nx, nd
                self.tubes[(ny, nx)] = (TUBE[frozenset((nd, (nd + 2) % 4))], color)
        if len(self.tubes) > h * w * 0.3:  # the screen is full of tubes: start over
            self.tubes.clear()
            self.heads.clear()

    def _stars(self, h, w, rect):
        want = max(8, w * h // 30)
        while len(self.stars) < want:
            self.stars.append([random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0.1, 1)])
        for s in self.stars:
            s[2] -= 0.025
            y, x = self._star_at(s, h, w)
            if s[2] <= 0.03 or not (0 <= y < h and 0 <= x < w):
                s[:] = random.uniform(-1, 1), random.uniform(-1, 1), 1.0

    @staticmethod
    def _star_at(s, h, w):
        return int(h / 2 + s[1] / s[2] * h * 0.25), int(w / 2 + s[0] / s[2] * w * 0.25)

    def _fire(self, h, w, rect):
        # two pixels a cell (drawn as ▀), and the white-hot source row just below the screen
        fh = 2 * max(4, h * 2 // 5) + 1
        if self.heat is None or len(self.heat) != fh:
            self.heat = [[0] * w for _ in range(fh - 1)] + [[36] * w]
        decay = max(1, round(110 / fh))  # the flames reach most of the way up
        heat, bits = self.heat, random.getrandbits
        for y in range(fh - 1):
            src, row = heat[y + 1], heat[y]
            for x in range(w):
                r = bits(2)
                row[min(w - 1, max(0, x - r + 1))] = max(0, src[x] - (r & 1) * decay)

    def paint(self, grid, rect, t, fg, base, vivid=VIVID, effect="none"):
        """Draw the effect into grid around (or behind) the clock at rect.
        effect: the digits' color effect; with rainbow, the matrix rain takes the
        same hues as the digits, column by column."""
        k, h, w = self.kind, len(grid), len(grid[0])
        def put(y, x, c):  # a background color for this cell
            ch, a = grid[y][x]
            grid[y][x] = (ch, (a & ~BG_BITS) | bg_attr(c))
        def draw(y, x, ch, c):  # a character in an empty cell away from the clock
            if 0 <= y < h and 0 <= x < w and grid[y][x][0] == " " and not self._near(rect, y, x):
                grid[y][x] = (ch, fg_attr(c))
        if k in ("gradient", "flow", "rainbow"):
            n = len(colors := backdrop_palette(k, fg, base, vivid))
            if k == "rainbow":
                at = lambda y, x: int((x / w * 0.8 + y / h * 0.4 - t / 15) % 1 * n) % n  # % 1 can give 1.0
            elif k == "gradient":
                at = lambda y, x: round((x / w * 0.6 + y / h * 0.4) * (n - 1))
            else:
                at = lambda y, x: round(abs(((x / w * 0.7 + y / h * 0.5 - t / 12) % 1) * 2 - 1) * (n - 1))
            for y in range(h):
                for x in range(w):
                    put(y, x, colors[at(y, x)])
        elif k == "fire" and self.heat:
            rows = len(self.heat) // 2
            for i in range(rows):
                y = h - rows + i
                if not 0 <= y < h:
                    continue
                for x, (up, down) in enumerate(zip(self.heat[2 * i][:w], self.heat[2 * i + 1][:w])):
                    if not (up or down):
                        continue
                    ch, a = grid[y][x]
                    if ch != " ":  # the clock: one color behind it
                        put(y, x, fire_color(max(up, down), base))  # (not eased: the flames move on anyway)
                    elif up:  # upper pixel in the character, lower one behind it
                        grid[y][x] = ("▀", fg_attr(fire_color(up, base)) | bg_attr(fire_color(down, base)))
                    else:  # only the lower pixel: leave the terminal's own background above it
                        grid[y][x] = ("▄", fg_attr(fire_color(down, base)))
        elif k == "matrix" and self.chars:
            for x, (head, _, length) in self.drops.items():
                ink = rainbow(rainbow_hue(t, x), base, vivid) if effect == "rainbow" else fg
                for i in range(length):
                    y = int(head) - i
                    if 0 <= y < h and x < w:
                        level = round((1 - i / length) * 7) / 7
                        c = mix(ink, (255, 255, 255), 0.6) if i == 0 else mix(base, ink, 0.2 + 0.8 * level)
                        draw(y, x, self.chars[y][x], c)
        elif k == "tubes":
            for (y, x), (ch, c) in self.tubes.items():
                draw(y, x, ch, c)
        elif k == "cava":
            want, gap = CAVA.settings["bars"], CAVA.settings["gap"]
            # auto: bars one column wide, gap columns apart
            fit = max(1, (w + gap) // (1 + gap))  # the most bars, one column wide, gap columns apart
            n = max(1, min(fit, 400, want if want != "auto" else fit))
            # every bar the same width, centered: the columns left over make equal margins
            unit = (w + gap) // n  # a bar and the gap after it (the last bar has none)
            wide = unit - gap
            margin = (w - (n * unit - gap)) // 2
            levels = CAVA.get(n)
            if not levels:
                return
            way = CAVA.settings["dir"]
            room = max(1, h // 2) if way == "center" else max(1, h - 1)  # rows a bar can fill
            mid = h // 2
            fx = CAVA.settings["fx"]
            if fx == "auto":
                fx = "rainbow" if effect == "rainbow" else "shade"
            inks = [fg_rgb(parse_color(c), None) for c in (CAVA.settings["color"] or "").split("+") if c]
            ink1, top = (inks[0] if inks else fg), (inks[1] if len(inks) > 1 else None)
            peaks = CAVA.settings["peaks"] == "on"
            if peaks:  # each bar's peak: [height (0-1), held until]; it falls once the hold is over
                if len(self.peaks) != len(levels):
                    self.peaks = [[0.0, 0.0] for _ in levels]
                dt = min(0.2, t - self.peak_t) if self.peak_t else 0
                self.peak_t = t
                for pk, v in zip(self.peaks, levels):
                    if v >= pk[0]:
                        pk[:] = [min(1, v), t + 0.6]
                    elif t > pk[1]:
                        pk[0] = max(v, pk[0] - 0.7 * dt)
            tone_cache = {}  # (ink, row) -> the colors of a bar's cell, shared by every column
            for x in range(w):
                bar, col = divmod(x - margin, unit)
                if x < margin or bar >= min(n, len(levels)) or col >= wide:  # a margin or a gap
                    continue
                eighths = round(min(levels[bar], 1) * room * 8)
                ink = rainbow(rainbow_hue(t, x), base, vivid) if fx == "rainbow" else ink1
                for row in range(-(-eighths // 8)):
                    part = min(8, eighths - row * 8)
                    tones = tone_cache.get((ink, row))
                    if tones is None:  # the cell's color, and its two halves' (from the bar's foot)
                        tones = tone_cache[ink, row] = tuple(
                            bar_color(fx, ink, top, base, min(BAR_STEPS, round((row + f) / room * BAR_STEPS)))
                            for f in (0.5, 0.25, 0.75))
                    c, near_end, far_end = tones
                    # (y, the bar's tip at this row): rising (eighth blocks from the bottom) or hanging
                    # (only half and eighth blocks exist from the top: the tip rounds to one of them)
                    hang = BARS[part] if part == 8 else "▀" if part >= 3 else "▔"
                    spots = {"up": [(h - 1 - row, BARS[part], True)], "down": [(row, hang, False)],
                             "center": [(mid - 1 - row, BARS[part], True), (mid + row, hang, False)]}[way]
                    for y, tip, rising in spots:
                        if not 0 <= y < h:
                            continue
                        ch, a = grid[y][x]
                        if a & TEXT:  # the labels and hints stay as they are
                            continue
                        if ch != " " or self._near(rect, y, x):  # on and around the clock: behind it, eased so it reads
                            if part == 8:
                                put(y, x, readable_behind(rgb_of(a) if a & HAS_FG else fg, c, base))
                        elif part == 8 and near_end != far_end:  # a whole cell: ▀ in one color over the other
                            upper, lower = (far_end, near_end) if rising else (near_end, far_end)
                            grid[y][x] = ("▀", fg_attr(upper) | bg_attr(lower))
                        else:
                            grid[y][x] = (tip, fg_attr(c))
                if peaks:  # a thin cap where the bar last peaked, in the bar's top color, a little lighter
                    r = int(self.peaks[bar][0] * room)
                    if r >= -(-eighths // 8) and self.peaks[bar][0] > 0.02:  # above the bar's top row
                        c = mix_ok(bar_color(fx, ink, top, base, BAR_STEPS), text_on(base), 0.25)
                        for y, cap in {"up": [(h - 1 - r, "▁")], "down": [(r, "▔")],
                                       "center": [(mid - 1 - r, "▁"), (mid + r, "▔")]}[way]:
                            if 0 <= y < h and grid[y][x][0] == " " and not grid[y][x][1] & TEXT \
                                    and not self._near(rect, y, x):
                                grid[y][x] = (cap, fg_attr(c))
        elif k == "stars":
            light = text_on(base)
            for s in self.stars:
                y, x = self._star_at(s, h, w)
                z = s[2]
                draw(y, x, "." if z > 0.7 else "+" if z > 0.35 else "*", mix(base, light, round((1.1 - z) * 4) / 4))


def rgb_of(attr):
    """The foreground RGB of a cell's attr."""
    v = attr >> 9
    return (v >> 16 & 255, v >> 8 & 255, v & 255)


def fmt_clock(now, h12, secs=True):
    """24h: 08:30:00. 12h: 8:30:00 (no leading zero; AM/PM is drawn separately).
    Without secs: 08:30 / 8:30."""
    hh = str(now.hour % 12 or 12) if h12 else f"{now.hour:02d}"
    return f"{hh}:{now:%M:%S}" if secs else f"{hh}:{now:%M}"


def main(scr, spec, color, h12, anchor, simple=False, prefix=False, style="block", size=1,
         noinput=False, mono=False, secs=True, blink=False, bg=None, only=False, effect="none",
         bgfx="none", align="center", vivid=VIVID, target=None, theme=None, useterm=False, fps=FPS,
         offset=(0, 0), cava_given="", notice=("", 0), media=False):
    """Run the clock until q. Returns the command copied with y, if any, to be
    printed once the screen is back to normal."""
    scr.bg = bg_rgb(bg) if bg else None
    # c / r pick any color but the background's own
    shown_colors = allowed(bg) if bg else COLORS
    if color is None:  # -r: a random allowed color
        color = random.choice(shown_colors)
    start = datetime.now()
    fixed = start + spec[1] if spec and spec[0] == "rel" else None
    show_help = False
    help_scroll, help_most = 0, 0  # how far the help is scrolled, and how far it can be (in a small terminal)
    shown = size  # the size actually drawn, after shrinking to fit
    born = time.monotonic()
    nocount = False  # O hides the countdown (o hides the clock: only)
    media_on = media  # --media / m: the Playing lines under the clock
    backdrop = Backdrop(bgfx)
    own_color = color  # dvd recolors the clock at every bounce; this is the color to go back to
    copied = None  # y: the command copied; notice: a note (about it) until a time
    # Ctrl-Z / Ctrl-Y: the settings before each change, and the ones undone
    look = lambda: (own_color if bgfx == "dvd" else color, bg, style, size, effect, bgfx, vivid, anchor,
                    align, h12, secs, blink, prefix, only, nocount, inverted, theme, nudge,
                    tuple(CAVA.settings.items()), media_on)
    undo, redo, last = [], [], None
    nudge = shown_nudge = offset  # --offset and Shift-arrows: rows and columns from the anchor's place (and as drawn, on screen)
    inverted = None  # after i: ((color, bg) before, (color, bg) after), so a second i restores exactly
    next_frame = time.monotonic()
    while True:
        # the wait for keys paces the loop: a frame every 0.1 s, or every 1/60 s for
        # cava's bars, counting the time the last frame took to draw
        pace = 1 / (fps if bgfx == "cava" else min(fps, STEP_FPS))
        keys = scr.keys(max(0.0, min(next_frame, time.monotonic() + pace) - time.monotonic()))
        now_t = time.monotonic()
        if now_t >= next_frame:  # a key can wake the loop early: the frames keep their own time
            next_frame = max(next_frame + pace, now_t)
        if noinput: keys = []  # ignore every key (read anyway, so none reach the shell); only Ctrl-C quits
        now = datetime.now()
        h, w = scr.size()
        attr = fg_attr(fg_rgb(color, bg))
        def build(sz, pre):
            lines = frame(now, spec, fixed, h12, simple, pre, style, sz, attr, mono, secs, blink, only,
                          nocount)
            if media_on:  # --media or m; --simple alone leaves this off
                MEDIA.start()
                clock_w = max((len(l[0]) for l in lines), default=0)
                lines = lines + media_block(MEDIA.now(), clock_w, w, attr, time.monotonic())
            else:
                MEDIA.stop()
            return lines
        fits = lambda ls: max(len(l[0]) for l in ls) <= w - 2 and len(ls) <= h
        for k in keys:
            if last is None: last = look()
            if k in ("\x1a", "\x19"):  # Ctrl-Z: back to the settings before; Ctrl-Y: forward again
                src, dst = (undo, redo) if k == "\x1a" else (redo, undo)
                if src:
                    dst.append(look())
                    (color, bg, style, size, effect, new_fx, vivid, anchor, align, h12, secs, blink,
                     prefix, only, nocount, inverted, theme, nudge, cava, media_on) = src.pop()
                    CAVA.settings = dict(cava)
                    shown, own_color = size, color
                    if new_fx != bgfx: backdrop = Backdrop(new_fx)
                    bgfx = new_fx
                    scr.bg, scr.shape = (bg_rgb(bg) if bg else None), None
                    shown_colors = allowed(bg) if bg else COLORS
                    last = look()
                notice = (("undo" if k == "\x1a" else "redo") if src else
                          ("nothing to undo" if k == "\x1a" else "nothing to redo"), time.monotonic() + 1.5)
                continue
            if k == "ESC" and show_help: show_help = False
            elif k in ("q", "ESC", "\x04"): return copied  # \x04: Ctrl-D
            if k == "?": show_help, help_scroll = not show_help, 0
            if show_help and k in HELP_SCROLL:  # while the help is open, these scroll it instead
                page = max(1, h - 3)
                step = {"UP": -1, "k": -1, "DOWN": 1, "j": 1, "PGUP": -page, "PGDN": page,
                        "HOME": -help_most - 1, "END": help_most + 1}[k]
                help_scroll = min(max(0, help_scroll + step), help_most)
                continue
            if k in ("y", "Y"):  # copy the command for this display (OSC 52: the terminal's clipboard);
                # Y: with the theme's settings spelled out in place of --theme
                copied = command_line(target, h12, secs, blink, own_color if bgfx == "dvd" else color, bg,
                                      effect, bgfx, vivid, style, size, anchor, align, only, nocount,
                                      prefix, simple, mono, theme, useterm, fps, shown_nudge, full=k == "Y",
                                      cava_given=cava_given, media=media_on)
                scr.write("\x1b]52;c;" + base64.b64encode(copied.encode()).decode() + "\x07")
                notice = ("copied: " + copied, time.monotonic() + 3)
            # c / r work through the named colors (from a custom color, c starts at the first)
            if k == "c":
                after = COLORS[COLORS.index(color) + 1:] if color in COLORS else []
                color = next(c for c in after + COLORS if c in shown_colors)
            if k == "r":
                color = random.choice([c for c in shown_colors if c != color] or shown_colors)
            if k == "\x12":  # Ctrl-R: a random look (size, position, alignment, format, 12h, T- and o/O stay)
                bg = random.choice([None] * 12 + COLORS)  # no background about a third of the time
                back = bg_rgb(bg) if bg else (0, 0, 0)  # no background: assume a dark terminal
                color = random.choice([c for c in COLORS if contrast(fg_rgb(c, bg), back) >= 3]
                                      or (allowed(bg) if bg else COLORS))  # readable on it
                style = random.choice(CYCLE)
                effect = random.choice(EFFECTS)
                bgfx = random.choice([b for b in BG_EFFECTS if b != "cava" or Cava.installed()])
                vivid = random.choice(range(20, 101, 10))
                backdrop, own_color, inverted = Backdrop(bgfx), color, None
            if k == "i":  # invert: the digit color and the background trade places
                if inverted and inverted[1] == (color, bg):  # nothing changed since: exactly as before
                    (color, bg), inverted = inverted[0], None
                else:
                    before = (color, bg)
                    # without a background, the digits take black or white, whichever reads on it
                    color, bg = bg or ("black" if text_on(bg_rgb(color)) == (0, 0, 0) else "white"), color
                    inverted = (before, (color, bg))
                own_color = color
            if k in ("C", "R", "i", "\x12"):  # background: C steps through none + every color, R picks one
                if k == "C":
                    backs = [None] + COLORS  # from a custom background, C goes to the first color
                    bg = backs[(backs.index(bg) + 1) % len(backs) if bg in backs else 1]
                elif k == "R":
                    bg = random.choice([c for c in COLORS if c != bg])
                scr.bg, scr.shape = (bg_rgb(bg) if bg else None), None  # every cell changes: redraw all
                shown_colors = allowed(bg) if bg else COLORS
                if bg and same_color(color, bg):  # the digits would vanish into it
                    color = most_readable(bg)
                if bg and same_color(own_color, bg):
                    own_color = most_readable(bg)
            if k in ("c", "r"):  # a color picked by hand is the one to keep
                own_color = color
            if k == "t": h12 = not h12
            if k == "T": prefix = not prefix  # T-HH:MM:SS
            # o / O hide the clock / the countdown, but never both: something stays on screen
            if k == "o" and (only or (spec and not nocount)): only = not only
            if k == "O" and spec and (nocount or not only): nocount = not nocount
            if k == "f": secs = not secs
            if k == "b": blink = not blink
            if k == "m": media_on = not media_on
            if k in ("s", "S"):  # from sextant (not in the cycle), s and S go on from braille
                i = CYCLE.index(style) if style in CYCLE else CYCLE.index("braille")
                style = CYCLE[(i + (1 if k == "s" else -1)) % len(CYCLE)]
            if k == "e": effect = EFFECTS[(EFFECTS.index(effect) + 1) % len(EFFECTS)]
            if k in ("{", "}"): vivid = min(100, max(0, vivid + (10 if k == "}" else -10)))
            if k == "B":
                if bgfx == "dvd":
                    color = own_color
                bgfx = BG_EFFECTS[(BG_EFFECTS.index(bgfx) + 1) % len(BG_EFFECTS)]
                if bgfx == "cava" and not Cava.installed():  # skipped without cava
                    bgfx = BG_EFFECTS[(BG_EFFECTS.index(bgfx) + 1) % len(BG_EFFECTS)]
                backdrop, scr.shape = Backdrop(bgfx), None  # the whole screen changes: redraw all
            if k in ("h", "H"):  # the next or previous theme, all of it (with --useterm, its style and effects)
                names = list(THEMES)
                i = names.index(theme) if theme in names else (-1 if k == "h" else 0)
                theme = names[(i + (1 if k == "h" else -1)) % len(names)]
                th = theme_look(theme)
                if not useterm:
                    color, bg = th["color"], th["bg"]
                style, effect, bgfx, vivid = th["style"], th["effect"], th["bgfx"], th["vivid"]
                CAVA.settings = parse_cava(cava_given, th["cava"])  # --cava's settings win over the theme's
                backdrop, own_color, inverted = Backdrop(bgfx), color, None
                scr.bg, scr.shape = (bg_rgb(bg) if bg else None), None  # every cell changes: redraw all
                shown_colors = allowed(bg) if bg else COLORS
                notice = (f"theme: {theme}  ({names.index(theme) + 1}/{len(names)}, h / H for more)"
                          + (f"  ({NO_CAVA})" if cava_missing(theme) and bgfx != "cava" else ""),
                          time.monotonic() + (5 if cava_missing(theme) else 2.5))
            # step from the size on screen (which may be smaller than asked for),
            # and only grow if the next size fits, so the size asked for is the one seen
            if k in ("+", "=") and style not in FIXED:  # the FIGlet fonts have one size
                bigger = min(MAX_SIZE, shown + 1)
                size = shown = bigger if fits(build(bigger, prefix)) else shown
            if k in ("-", "_"): size = shown = max(1, shown - 1)
            if k in NUMPAD: anchor, nudge = NUMPAD[k], (0, 0)
            if k in ARROWS:
                dy, dx = ARROWS[k]
                anchor, nudge = (min(2, max(0, anchor[0] + dy)), min(2, max(0, anchor[1] + dx))), (0, 0)
            if k in NUDGES:
                dy, dx = NUDGES[k]
                nudge = (shown_nudge[0] + dy, shown_nudge[1] + dx)  # at an edge, it stops there
            now_look = look()
            if now_look != last:  # a change: it can be undone, and what was undone is gone
                undo.append(last)
                del undo[:-200]
                redo.clear()
                last = now_look
        hint_on = not (simple or noinput) and time.monotonic() - born < HINT_SECONDS
        attr = fg_attr(fg_rgb(color, bg))  # c / r / C / R may have changed the colors
        grid = [[(" ", 0)] * w for _ in range(h)]
        if show_help:
            current = settings(style, size, shown, color, bg, effect, h12, secs, blink, anchor,
                               not only, bool(spec) and not nocount, prefix, bgfx, align, vivid, theme,
                               media_on)
            command = command_line(target, h12, secs, blink, own_color if bgfx == "dvd" else color, bg,
                                   effect, bgfx, vivid, style, size, anchor, align, only, nocount,
                                   prefix, simple, mono, theme, useterm, fps, shown_nudge,
                                   cava_given=cava_given, media=media_on)
            marks = help_marks(inverted is not None, h12, prefix, not only, bool(spec) and not nocount,
                               secs, blink, effect, anchor, media_on)
            view, cells, help_most = help_view(attr, h, w, current, command, marks, help_scroll)
            help_scroll = min(help_scroll, help_most)
            top, left, _, _ = place(grid, view, (1, 1))
            mark_cells(grid, top, left, cells)
            if time.monotonic() < notice[1]: hint(grid, (0, 0), attr, notice[0])
            scr.draw(grid)
            continue
        # the largest size up to the chosen one that fits; then drop the T- prefix
        for shown in range(size, 0, -1):
            lines = build(shown, prefix)
            if fits(lines): break
        else:
            lines = build(1, False)
        bh, bw = len(lines), max(len(l[0]) for l in lines)
        by, bx = block_at(h, w, bh, bw, anchor)
        y0, x0 = min(max(0, h - bh), max(0, by + nudge[0])), min(max(0, w - bw), max(0, bx + nudge[1]))
        shown_nudge = (y0 - by, x0 - bx)
        rect = backdrop.advance(time.monotonic(), h, w, (y0, x0, bh, bw))
        if backdrop.bounced:  # dvd: a new color at every edge (from the next frame)
            color = random.choice([c for c in shown_colors if c != color] or shown_colors)
        place(grid, lines, anchor, rect[:2], align)
        if effect != "none":
            effect_colors(grid, effect, scr.bg, time.monotonic(), vivid)
        if time.monotonic() < notice[1]: hint(grid, anchor, attr, notice[0])
        elif hint_on: hint(grid, anchor, attr)
        if bgfx != "cava":
            CAVA.stop()  # no-op unless it was running
        if not media_on:
            MEDIA.stop()
        if bgfx not in ("none", "dvd"):
            backdrop.paint(grid, rect, time.monotonic(), fg_rgb(color, bg), scr.bg or (0, 0, 0), vivid, effect)
        scr.draw(grid)


def countdown(now, spec, fixed, h12, secs):
    """(seconds left, "until 11:30:00" label) for a target."""
    target = next_target(spec, now, fixed)
    if spec[0] == "rel" and target <= now:
        target = now
    left = max(0, int((target - now).total_seconds() + 0.999)) if target > now else 0
    until = target.strftime(("%-I:%M" if h12 else "%H:%M") + (":%S" if secs else "") + (" %p" if h12 else ""))
    return left, f"until {until}"


def fmt_left(left, h12, secs, prefix):
    """The countdown as text: 02:59:12, 2:59:12 in 12-hour mode, T-02:59:12 with
    prefix. hh:mm rounds up, so 00:00 arrives exactly at the target."""
    hh, rem = divmod(left, 3600)
    mm, ss = divmod(rem, 60)
    if not secs:
        hh, mm = divmod((left + 59) // 60, 60)
    s = (f"{hh}" if h12 else f"{hh:02d}") + f":{mm:02d}" + (f":{ss:02d}" if secs else "")
    return "T-" + s if prefix else s


def text_line(now, spec, fixed, h12=False, secs=True, prefix=False, simple=False, only=False):
    """One plain line for --print: the clock, then the countdown and its target,
    e.g. "08:30:00  02:59:12 until 11:30:00"."""
    clock = fmt_clock(now, h12, secs) + (now.strftime(" %p") if h12 else "")
    if spec is None:
        return clock
    left, until = countdown(now, spec, fixed, h12, secs)
    parts = [] if only else [clock]
    parts.append(fmt_left(left, h12, secs, prefix) + ("" if simple else f" {until}"))
    if left == 0 and spec[0] == "rel" and not simple:
        parts.append("time's up!")
    return "  ".join(parts)


def frame(now, spec, fixed, h12, simple, prefix, style, size, attr, mono=False, secs=True,
          blink=False, only=False, nocount=False, still=False):
    """The display's lines, as (text, attr[, dim chars]) tuples for place().
    only: just the countdown (and its until line), no clock.
    nocount: just the clock, as if there were no target.
    still: no mid-turn flip cards (for --print, which draws one moment)."""
    if nocount:
        spec = None
    dim = DIM_CHARS.get(style, "")
    digits = attr
    colon = not blink or now.microsecond < 500_000  # blink the seconds colon: on for the first half second
    # flip: for the first quarter second, changed cards are caught mid-turn
    turning = style == "flip" and now.microsecond < 250_000 and not still
    big = lambda s, before=None: render(s, style, size, mono, colon, before if turning else None)
    if only:
        lines = []
    elif style == "words":  # a word clock: the time in words, the countdown in digits
        lines = [(r, attr, dim) for line in word_time(now) for r in render(line, style, size, True)]
    else:
        lines = [(r, digits, dim) for r in big(fmt_clock(now, h12, secs), fmt_clock(now - timedelta(seconds=1), h12, secs))]
    if spec is None:  # plain clock, no countdown
        if h12:  # AM/PM for the current time, right under the clock
            lines.append((now.strftime("%p"), attr | TEXT | DIM))
        return scrambled(lines, style)
    left, until = countdown(now, spec, fixed, h12, secs)
    if only:
        pass  # the until line goes under the countdown instead
    elif simple:  # just the two clocks, no labels
        if h12:
            lines.append((now.strftime("%p"), attr | TEXT | DIM))
        lines.append(("", 0))
    else:
        label = f"{now.strftime('%p')} · {until}" if h12 else until  # AM/PM for now, then the target
        lines += [("", 0), (label, attr | TEXT | DIM), ("", 0)]
    count = lambda left: fmt_left(left, h12, secs, prefix)
    cd = big(count(left), count(left + 1) if left else None)
    lines += [(r, digits | BOLD, dim) for r in cd]
    if only and not simple:
        lines += [("", 0), (until, attr | TEXT | DIM)]
    if left == 0 and spec[0] == "rel" and not simple:
        lines += [("", 0), ("time's up!", attr | TEXT | BOLD | BLINK)]
    return scrambled(lines, style)


def scrambled(lines, style):
    return [(scramble(text), *rest) for text, *rest in lines] if style == "scramble" else lines


def styled_text(lines, color, bg, effect, colored, align="center", vivid=VIVID):
    """frame() lines drawn as text for --print with a style: in color through
    the same escape codes as the full screen when colored, else plain."""
    if not colored:  # no color to tell 3d's side faces apart: draw them shaded
        lines = [(t.replace(SIDE, "▓"), *rest) for t, *rest in lines]
    width = max(len(line[0]) for line in lines)
    grid = [[(" ", 0)] * width for _ in lines]
    place(grid, lines, (0, 1), align=align)  # in a block exactly as wide: no margin
    if not colored:
        return "\n".join("".join(ch for ch, _ in row).rstrip() for row in grid)
    scr = Screen.__new__(Screen)  # only its color codes: no terminal setup
    scr.codes = {}
    scr.bg, scr.truecolor = (bg_rgb(bg) if bg else None), os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")
    scr.colors = Screen._colors()
    if effect != "none":
        effect_colors(grid, effect, scr.bg, time.monotonic(), vivid)
    out = []
    for row in grid:
        if not scr.bg:  # no background to fill: trailing blanks can go
            while row and row[-1][0] == " ": row = row[:-1]
        s, last = "", None
        for ch, a in row:
            if a != last:
                s, last = s + scr.sgr(a), a
            s += ch
        out.append(s + "\x1b[0m")
    return "\n".join(out)


def print_lines(spec, h12, secs, prefix, simple, only, watch, style=None, size=1, color="cyan",
                bg=None, effect="none", mono=False, align="center", vivid=VIVID):
    """--print: the time once and exit. --watch: again every second (every minute
    with hh:mm), right after the time changes, until Ctrl-C. Plain, it is one
    line; with a style, the big digits, redrawn in place on a terminal and
    separated by a blank line when piped."""
    now = datetime.now()
    # from the whole second, so the countdown ticks with the clock: one line, one step
    fixed = now.replace(microsecond=0) + spec[1] if spec and spec[0] == "rel" else None
    tty = sys.stdout.isatty()
    colored = tty and "NO_COLOR" not in os.environ
    attr = fg_attr(fg_rgb(color, bg)) if colored else 0
    drawn = 0  # rows of the last block drawn, to move back over on a terminal
    try:
        while True:
            if style is None:
                print(text_line(now, spec, fixed, h12, secs, prefix, simple, only), flush=True)
            else:
                lines = frame(now, spec, fixed, h12, simple, prefix, style, size, attr, mono, secs,
                              only=only, still=True)
                block = styled_text(lines, color, bg, effect, colored, align, vivid)
                if drawn and tty:
                    sys.stdout.write(f"\x1b[{drawn}F\x1b[J")  # back to the block's top, clear below
                elif drawn:
                    sys.stdout.write("\n")
                print(block, flush=True)
                drawn = block.count("\n") + 1
            if not watch:
                return
            step = 1 if secs else 60 - now.second
            time.sleep(step - now.microsecond / 1e6 + 0.005)
            now = datetime.now()
    except KeyboardInterrupt:
        pass
    except BrokenPipeError:  # the reader went away (tclock --watch | head)
        sys.stderr.close()


def terminal_fg():
    """The terminal's own text color as (r, g, b), asked with OSC 10, or None if
    it doesn't say. A device-attributes query (which every terminal answers)
    goes right after, so there's no waiting on terminals that ignore OSC 10,
    and no reply is left over to be read as keys."""
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return None
    saved, data = termios.tcgetattr(fd), b""
    try:
        tty.setcbreak(fd)
        os.write(fd, b"\x1b]10;?\x1b\\\x1b[c")
        end = time.monotonic() + 1
        while not re.search(rb"\x1b\[\?[0-9;]*c", data) and time.monotonic() < end:
            if not select.select([fd], [], [], end - time.monotonic())[0]:
                break
            data += os.read(fd, 256)
    except OSError:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
        os.close(fd)
    m = re.search(rb"\]10;rgb:([0-9a-f]+)/([0-9a-f]+)/([0-9a-f]+)", data, re.I)
    if not m:
        return None
    return tuple(round(int(x, 16) * 255 / (16 ** len(x) - 1)) for x in m.groups())


# where the time is usually written in 12-hour form, for a locale that isn't installed
TWELVE_HOUR_COUNTRIES = {"US", "CA", "AU", "NZ", "IN", "PH", "PK", "BD", "EG", "SA", "MY", "CO", "SV", "HN", "NI"}


def _locale_12h(name=""):
    """Whether locale name's time format (the environment's LC_TIME for "")
    is 12-hour, or None if that locale isn't there."""
    import locale
    saved = locale.setlocale(locale.LC_TIME)
    try:
        locale.setlocale(locale.LC_TIME, name)
        fmt = locale.nl_langinfo(locale.T_FMT)
    except (locale.Error, AttributeError):
        # not installed: go by the country in its name (en_US.UTF-8 -> US)
        if not name:
            name = next((os.environ[v] for v in ("LC_ALL", "LC_TIME", "LANG") if os.environ.get(v)), "")
        m = re.match(r"[a-z]{2,3}_([A-Z]{2})", name)
        return (m[1] in TWELVE_HOUR_COUNTRIES and m[0] != "fr_CA") if m else None  # Quebec: 24-hour
    finally:
        locale.setlocale(locale.LC_TIME, saved)  # strftime's %p and the rest stay as they were
    return any(code in fmt for code in ("%I", "%l", "%r"))


def _run(*cmd):
    """A command's output, stripped, or "" if it isn't there or fails."""
    import subprocess
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=1).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


@functools.lru_cache(maxsize=None)
def system_12h():
    """Whether the system shows the time in 12-hour form, the default for -12 /
    -24: macOS's 24-hour switch (else its region), KDE Plasma's clock widget,
    GNOME's clock format, else the locale's time format (LC_TIME)."""
    if sys.platform == "darwin":
        # the system's own date formatter: the "j" template is the hour the user's settings call for
        fmt = _run("osascript", "-l", "JavaScript", "-e", 'ObjC.import("Foundation"); ObjC.unwrap($.NSDateFormatter.'
                   'dateFormatFromTemplateOptionsLocale("j", 0, $.NSLocale.currentLocale))')
        if fmt:
            return any(c in fmt for c in "hK")
        if _run("defaults", "read", "-g", "AppleICUForce24HourTime") == "1":
            return False
        if _run("defaults", "read", "-g", "AppleICUForce12HourTime") == "1":
            return True
        region = _run("defaults", "read", "-g", "AppleLocale").split("@")[0]
        if region:
            found = _locale_12h(region + ".UTF-8")
            if found is not None:
                return found
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "KDE" in desktop:  # the clock widget: use24hFormat=0 is 12-hour, 2 is 24-hour, 1 (or none) the locale's
        try:
            path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                                "plasma-org.kde.plasma.desktop-appletsrc")
            m = re.search(r"^use24hFormat=([02])\s*$", open(path, encoding="utf-8", errors="replace").read(), re.M)
            if m:
                return m[1] == "0"
        except OSError:
            pass
    if "GNOME" in desktop or "UNITY" in desktop:
        fmt = _run("gsettings", "get", "org.gnome.desktop.interface", "clock-format").strip("'")
        if fmt in ("12h", "24h"):
            return fmt == "12h"
    return bool(_locale_12h())


def completion_options():
    """Every option, for the shell completions: (names, description, the values
    it takes or None, or "" for a value that can't be listed)."""
    return [
        (["-12", "-t"], "12-hour display", None), (["-24"], "24-hour display", None),
        (["-f", "--format"], "hh:mm:ss or hh:mm", ["hh:mm:ss", "hh:mm", "hms", "hm"]),
        (["-b", "--blink"], "blink the seconds colon", None),
        (["-c"], "digit color", COLORS), (["-r"], "random digit color", None),
        (["--bg"], "background color", ["clear"] + COLORS),
        (["--theme"], "a color theme", list(THEMES)), (["--themes"], "list themes", None),
        (["--useterm"], "the terminal's own colors", None),
        (["-e", "--effect"], "color effect", EFFECTS), (["-B", "--bg-effect"], "background effect", BG_EFFECTS),
        (["-V", "--vivid"], "how much color the effects use, 0-100", [str(n) for n in range(0, 101, 10)]),
        (["-s", "--style"], "digit style", STYLES), (["--styles"], "list styles", None),
        (["-z", "--size"], "size", [str(n) for n in range(1, MAX_SIZE + 1)]),
        (["-a", "--anchor"], "position", list(ANCHORS) + list(ANCHOR_ALIASES)),
        (["--halign"], "horizontal position", ["left", "center", "right"]),
        (["--valign"], "vertical position", ["top", "middle", "bottom"]),
        (["-A", "--align"], "line up the lines", ALIGNS),
        (["-o", "--countdown-only"], "countdown only", None), (["-T", "--use-t"], "countdown as T-HH:MM:SS", None),
        (["--simple"], "no labels or hints", None), (["--media"], "show the playing track", None),
        (["--noinput"], "ignore the keyboard", None),
        (["--nocava", "--no-cava"], "never run cava", None),
        (["--mono"], "fixed-width hour digits", None),
        (["--cava"], "cava's bars: bars=, gap=, dir=, sens=, smooth=, fx=, color=, peaks=",
         ["bars=auto", "gap=0", "gap=1", "gap=2", "dir=up", "dir=down", "dir=center", "sens=auto", "smooth=50"]
         + [f"fx={f}" for f in CAVA_FX[1:]] + ["color=", "peaks=on"]),
        (["--offset"], "columns right[,rows down] from the anchor", None),
        (["--fps"], "most frames a second", ["10", "30", "60", "120", "144", "240"]),
        (["--print"], "print once and exit", None), (["--watch"], "print every second", None),
        (["--completions"], "print a shell completion script", ["bash", "zsh", "fish"]),
        (["-l"], "list colors", None), (["-h", "--help"], "help", None), (["-v", "--version"], "version", None),
    ]


def completions(shell):
    """The completion script for shell (bash, zsh or fish), made from tclock's
    own lists, so it always matches this version."""
    opts = completion_options()
    if shell == "bash":
        cases = "".join(f'        {"|".join(names)}) COMPREPLY=($(compgen -W "{" ".join(values)}" -- "$cur")); return ;;\n'
                        for names, _, values in opts if values)
        words = " ".join(n for names, _, _ in opts for n in names)
        return f"""# bash completion for tclock (tclock --completions bash)
_tclock() {{
    local cur=${{COMP_WORDS[COMP_CWORD]}} prev=${{COMP_WORDS[COMP_CWORD-1]}}
    case $prev in
{cases}    esac
    [[ $cur == -* ]] && COMPREPLY=($(compgen -W "{words}" -- "$cur"))
}}
complete -F _tclock tclock
"""
    if shell == "zsh":
        esc = lambda s: s.replace("'", "'\\''").replace("[", "\\[").replace("]", "\\]").replace(":", "\\:")
        specs = []
        for names, desc, values in opts:
            arg = "" if values is None else f":{names[-1].lstrip('-')}:({' '.join(esc(v) for v in values)})"
            for n in names:
                specs.append(f"    '{n}[{esc(desc)}]{arg}'")
        return ("#compdef tclock\n# zsh completion for tclock (tclock --completions zsh)\n_tclock() {\n"
                "  _arguments \\\n" + " \\\n".join(specs) + " \\\n    '*:target:'\n}\n"
                "# from a site-functions file zsh calls this as _tclock; from eval, register it\n"
                'if [[ $zsh_eval_context[-1] == loadautofunc ]]; then _tclock "$@"; else compdef _tclock tclock; fi\n')
    if shell == "fish":
        out = ["# fish completion for tclock (tclock --completions fish)", "complete -c tclock -f"]
        for names, desc, values in opts:
            flags = " ".join(f"-l {n[2:]}" if n.startswith("--") else f"-s {n[1:]}" if len(n) == 2 else f"-o {n[1:]}"
                             for n in names)
            take = f" -xa '{' '.join(values)}'" if values else ""
            out.append(f"complete -c tclock {flags} -d '{desc.replace(chr(39), chr(92) + chr(39))}'{take}")
        return "\n".join(out) + "\n"
    return None


def color_error(opt, given):
    msg = f"tclock: {opt} takes a color name (see -l), #rrggbb, #rgb or rgb(r, g, b)"
    if not given:  # nothing after it: most likely an unquoted # that the shell took as a comment
        msg += (f"\n  a # starts a comment in most shells, so quote it ({opt} '#d8ded1')"
                f" or leave it off ({opt} d8ded1)")
    return msg


def cli():
    args, color, h12, target, anchor, simple, prefix = sys.argv[1:], "cyan", None, None, "c", False, False
    style, size, noinput, mono = "block", 1, False, False
    style_set = False  # -s given: --print and --watch draw in that style
    align, halign, valign, vivid = "center", None, None, VIVID  # -A; --halign / --valign override one axis of -a
    secs, blink, bg, only, effect, bgfx = True, False, None, False, "none", "none"
    output = None  # --print or --watch: plain lines on stdout, no full screen
    picked = False  # True for -c, "random" for -r, "theme" for a --theme's color
    theme, given = None, set()  # --theme, and which of its settings the command line gave too
    useterm = False  # --useterm: the terminal's own text color and background
    fps = FPS  # --fps: the most frames a second
    cava_given = ""  # --cava's settings, as given
    offset = (0, 0)  # --offset X,Y: (rows, columns) from the anchor's place
    media = False  # --media: Playing lines under the clock
    while args:
        a = args.pop(0)
        given.add({"-r": "color", "-c": "color", "--bg": "bg", "-s": "style", "--style": "style", "-e": "effect",
                   "--effect": "effect", "-B": "bgfx", "--bg-effect": "bgfx", "-V": "vivid", "--vivid": "vivid",
                   "--cava": "cava"}.get(a))
        if a == "--theme":
            theme = find_theme(args.pop(0)) if args else None
            if not theme:
                sys.exit("tclock: --theme takes one of: " + " ".join(THEMES))
        elif a == "--themes": print(*THEMES); sys.exit()
        elif a == "--completions":
            script = completions(args.pop(0).lower()) if args else None
            if not script:
                sys.exit("tclock: --completions takes bash, zsh or fish")
            sys.stdout.write(script); sys.exit()
        elif a == "--useterm": useterm = True
        elif a == "--cava":
            text = args.pop(0) if args else ""
            cava = parse_cava(text) if text else "tclock: --cava takes settings, e.g. bars=40,dir=center"
            if isinstance(cava, str):
                sys.exit(cava)
            cava_given += "," + text  # over the theme's, if there is one (below)
            CAVA.settings = parse_cava(cava_given)
        elif a == "--offset":
            m = re.fullmatch(r"\s*([+-]?\d+)\s*(?:,\s*([+-]?\d+)\s*)?", args.pop(0) if args else "")
            if not m:
                sys.exit("tclock: --offset takes columns right, and rows down after a comma "
                         "(negative: left / up), e.g. --offset 4 or --offset -10,2")
            offset = (int(m[2] or 0), int(m[1]))
        elif a == "--fps":
            if not args or not args[0].isdigit() or int(args[0]) < 1:
                sys.exit("tclock: --fps takes a number of frames a second, 1 or more")
            fps = int(args.pop(0))
        elif a == "-c":
            had = bool(args)
            color, picked = parse_color(args.pop(0)) if args else None, True
            if color is None:
                sys.exit(color_error("-c", had))
        elif a in ("-V", "--vivid"):
            if not args or not args[0].isdigit() or not 0 <= int(args[0]) <= 100:
                sys.exit("tclock: --vivid takes a number from 0 to 100")
            vivid = int(args.pop(0))
        elif a in ("-A", "--align"):
            align = args.pop(0).lower() if args else ""
            align = {"l": "left", "c": "center", "r": "right", "middle": "center"}.get(align, align)
            if align not in ALIGNS:
                sys.exit("tclock: --align takes left, center or right")
        elif a in ("--halign", "--valign"):
            v = args.pop(0).lower() if args else ""
            table = HALIGN if a == "--halign" else VALIGN
            if v not in table:
                sys.exit(f"tclock: {a} takes " + ("left, center or right" if a == "--halign" else "top, middle or bottom"))
            if a == "--halign": halign = table[v]
            else: valign = table[v]
        elif a in ("-a", "--anchor"):
            if not args: print(__doc__); sys.exit(1)
            anchor = args.pop(0).lower()
        elif a in ("-s", "--style"):
            if not args: print(__doc__); sys.exit(1)
            style, style_set = args.pop(0).lower(), True
        elif a == "--styles": print(*STYLES); sys.exit()
        elif a in ("-z", "--size"):
            if not args or not args[0].isdigit() or not 1 <= int(args[0]) <= MAX_SIZE:
                sys.exit(f"tclock: --size takes a number from 1 to {MAX_SIZE}")
            size = int(args.pop(0))
        elif a == "--simple": simple = True
        elif a == "--media": media = True
        elif a == "--noinput": noinput = True
        elif a in ("--nocava", "--no-cava"): Cava.disabled = True
        elif a == "--mono": mono = True
        elif a in ("-b", "--blink"): blink = True
        elif a == "--bg":
            had = bool(args)
            v = args.pop(0) if args else ""
            if v.strip().lower() in CLEAR:  # the terminal's own background (also over a theme's)
                bg = None
            else:
                bg = parse_color(v) if v else None
                if bg is None:
                    sys.exit(color_error("--bg", had) + "\n  or clear, for the terminal's own background")
        elif a in ("-o", "--countdown-only"): only = True
        elif a in ("--print", "--watch"): output = a
        elif a in ("-e", "--effect"):
            effect = args.pop(0).lower() if args else ""
            if effect not in EFFECTS:
                sys.exit(f"tclock: --effect takes {', '.join(EFFECTS)}")
        elif a in ("-B", "--bg-effect"):
            bgfx = args.pop(0).lower() if args else ""
            if bgfx not in BG_EFFECTS:
                sys.exit(f"tclock: --bg-effect takes {', '.join(BG_EFFECTS)}")
        elif a in ("-f", "--format"):
            fmt = args.pop(0).lower() if args else ""
            if fmt not in ("hh:mm:ss", "hh:mm", "hms", "hm"):
                sys.exit("tclock: --format takes hh:mm:ss or hh:mm")
            secs = fmt in ("hh:mm:ss", "hms")
        elif a in ("--use-t", "-T"): prefix = True
        elif a in ("-12", "-t"): h12 = True
        elif a == "-24": h12 = False
        elif a == "-r": color, picked = None, "random"  # picked in main, from the allowed colors
        elif a in ("-v", "--version"): print("tclock", VERSION); sys.exit()
        elif a == "-l": print(*COLORS); sys.exit()
        elif a in ("-h", "--help"): print(__doc__); sys.exit()
        else: target = a
    anchor = ANCHOR_ALIASES.get(anchor, anchor)
    CAVA.fps = fps
    if h12 is None:  # no -12 or -24: as the system shows the time
        h12 = system_12h()
    if bgfx == "cava" and not Cava.installed():  # (after all the options: --nocava may come after -B)
        sys.exit("tclock: -B cava can't be used with --nocava" if Cava.disabled else
                 "tclock: -B cava needs cava, the audio visualizer, installed (it isn't on your PATH)")
    if theme:  # the theme fills in what the command line didn't give
        look = theme_look(theme)
        if "color" not in given: color, picked = look["color"], "theme"
        if "bg" not in given: bg = look["bg"]
        if "style" not in given and "style" in THEMES[theme]: style, style_set = look["style"], True
        if "effect" not in given: effect = look["effect"]
        if "bgfx" not in given: bgfx = look["bgfx"]
        if "vivid" not in given: vivid = look["vivid"]
        CAVA.settings = parse_cava(cava_given, look["cava"])  # --cava changes only what it names
    if useterm:  # the terminal's colors, over the defaults and the theme's; -c and --bg still win
        if "bg" not in given: bg = None
        if "color" not in given:
            useterm = terminal_fg() or (color if picked == "theme" else "white")
            color, picked = useterm, "theme"
        else:
            useterm = False  # nothing of the terminal's left to name in the command line
    if style not in STYLES:
        sys.exit(f"tclock: unknown style '{style}' (try: {' '.join(STYLES)})")
    if anchor not in ANCHORS:
        print(__doc__); sys.exit(1)
    row, col = ANCHORS[anchor]
    position = (row if valign is None else valign, col if halign is None else halign)
    if only and not target:
        sys.exit("tclock: --countdown-only needs a TARGET to count down to")
    if bg and picked in (False, "theme") and same_color(color, bg):
        # the default cyan on a cyan background (or a theme's color on a --bg of
        # its own color): use the color that stands out most. A -c is always used
        # as given, even on its own color.
        color = most_readable(bg)
    spec = parse_target(target) if target else None
    if output:
        if not picked:  # printed in a style, the digits are white unless -c says otherwise
            color = most_readable(bg) if bg and same_color("white", bg) else "white"
        elif picked == "random":
            color = random.choice([c for c in COLORS if not (bg and same_color(c, bg))])
        print_lines(spec, h12, secs, prefix, simple, only, output == "--watch",
                    style if style_set and style != "text" else None, size, color, bg, effect, mono, align, vivid)
        return
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("tclock: needs a terminal")
    try:
        with Screen(interactive=not noinput) as scr:  # with --noinput, Ctrl-Z still suspends
            copied = main(scr, spec, color, h12, position, simple, prefix, style, size, noinput, mono,
                          secs, blink, bg, only, effect, bgfx, align, vivid, target, theme, useterm, fps,
                          offset, cava_given,
                          (NO_CAVA + " (install cava, or --nocava to hide this)", time.monotonic() + 6)
                          if theme and cava_missing(theme) and bgfx != "cava" else ("", 0), media)
        if copied:  # y: also in the scrollback, for terminals without clipboard access
            print(copied)
    except KeyboardInterrupt:  # Ctrl-C: the only way out with --noinput
        pass
    finally:
        CAVA.stop()
        MEDIA.stop()


if __name__ == "__main__":
    cli()
