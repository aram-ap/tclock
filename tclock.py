#!/usr/bin/env python3
"""tclock: tty-clock style clock, with an optional countdown to a target time underneath.

usage: tclock [-12|-24] [-f FORMAT] [-b] [-c COLOR|-r] [--bg COLOR] [-e EFFECT] [-s STYLE]
              [-z SIZE] [-a ANCHOR] [-o] [--simple] [--noinput] [--mono] [-T] [TARGET]
       tclock --print | --watch [-12|-24] [-f FORMAT] [-o] [--simple] [-T]
              [-s STYLE [-z SIZE] [-c COLOR|-r] [--bg COLOR] [-e EFFECT]] [TARGET]
  e.g. tclock 11:30am | tclock 17:00 | tclock +90m | tclock -f hh:mm -b
  TARGET  optional; without it, just the clock is shown.
          HH:MM, HH:MM:SS, 11:30am/pm; or relative: +90m, +1h30m, +45s, +2d
          (days count as hours), or -HH:MM:SS / -HH:MM (e.g. -01:30:00)
  -12     12-hour display (AM/PM);  -t is an alias
  -24     24-hour display (default)
  -f      format: hh:mm:ss (default) or hh:mm, for the clock and countdown
          (an hh:mm countdown rounds up to the minute); the f key toggles it
  -b      blink the seconds colon (the only colon in hh:mm) once a second
          (long form: --blink; the b key toggles it)
  -c      digit color: a name (default cyan; -l lists them), #rrggbb, #rgb or
          rgb(r, g, b); shown exactly on 24-bit terminals, else the closest color
  -r      start with a random color (the r key picks another)
  --bg    background color for the whole screen, in the same forms as -c
          (default: the terminal's own); other colors adjust to stay readable;
          the C and R keys step through backgrounds or pick a random one
  -e      color effect: none (default), gradient (the digits fade toward the
          background, top to bottom) or rainbow (moving hues); the e key cycles
          them; smoothest on 24-bit terminals
  -s      digit style (--styles lists them; s and S step through them):
            blocks:  block (default), small, hash, shadow, 3d, smooth, crt
            dots:    dots, led, binary (a binary clock), braille, sextant
            lines:   outline, double, seg, lcd
            other:   flip (split-flap cards), words (a word clock)
            FIGlet:  ascii, mini, slant, ansi, alligator, 3d-ascii (one size)
            shaded:  blocks (soft-edged blocks with a floor shadow; one size)
            text:    plain characters, one row
          sextant needs a font with Unicode 13 block characters, so s and S
          skip it
  -z      size, 1 (default) to 8; shrinks to fit the terminal (+/- keys)
  -a      position: tl tc tr / ml c mr / bl bc br (default c = centered);
          also top-left, top, right, bottom-right, center, etc.
  --simple  no extras: just the clock (and the countdown, if TARGET is given);
            no "until" label, no "? help" hint, no "time's up!"
  --noinput  ignore the keyboard: no keys, no ? help; quit with Ctrl-C
  --mono  fixed-width hour digits, the old behavior; by default hour digits
          are trimmed to their ink, so a leading 1 doesn't leave a blank gap
  --print  print the time (and countdown) as one plain line and exit, for
           status bars and scripts; no terminal needed. With -s, in that style
           instead (with -z, -c, --bg and -e; white unless -c is given, and
           colored only on a terminal)
  --watch  the same, a new line every second (every minute with -f hh:mm)
  -o      show only the countdown, not the clock (needs TARGET;
          long form: --countdown-only)
  -T      draw the countdown as T-HH:MM:SS (long form: --use-t)
  -l      list colors;  -v  version
Keys: ? show all keys, q quit, c cycle color, r random color,
      C / R next / random background, t toggle 12h/24h, T toggle T-,
      o / O show or hide the clock / the countdown,
      f toggle hh:mm:ss / hh:mm, b toggle the blinking seconds colon,
      s / S next / previous digit style, e color effect, +/- bigger/smaller,
      1-9 move like a numpad (7 top-left, 5 center, 3 bottom-right),
      arrow keys move one step.
"""
import colorsys, functools, os, random, re, select, signal, sys, termios, time, tty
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
          "braille", "sextant", "outline", "double", "seg", "lcd", "flip", "words",
          "ascii", "mini", "slant", "ansi", "alligator", "3d-ascii", "blocks", "text"]
# s / S skip sextant: its characters are missing from many fonts (-s sextant still works)
CYCLE = [s for s in STYLES if s != "sextant"]
FIXED = set(FIGLET) | {"text"}  # styles drawn at one size only
MAX_SIZE = 8
EFFECTS = ["none", "gradient", "rainbow"]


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


# characters drawn dim: unlit dots, shadows, the glow, the flip cards' fold
DIM_CHARS = {"dots": "·", "binary": "·", "shadow": "░", "3d": SIDE, "flip": "╌"}
X256 = dict(  # 256-color cube indices; ignore the terminal theme's ANSI palette
    cyan=51, green=46, yellow=226, red=196, magenta=201, blue=33, white=231,
    orange=208, pink=213, purple=135, lime=154, teal=37, aqua=87, gold=220,
    coral=203, salmon=209, sky=117, mint=121, lavender=183, indigo=63,
    brown=130, gray=245, black=240,
)
VERSION = "0.7.2"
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
ARROWS = {"UP": (-1, 0), "DOWN": (1, 0), "LEFT": (0, -1), "RIGHT": (0, 1)}
# text attributes: flags in the low 8 bits, then a has-color bit, then the
# color as 24-bit RGB above it
BOLD, DIM, BLINK, TEXT = 1, 2, 4, 8  # TEXT: interface text, not digits
HAS_FG = 1 << 8


def fg_attr(rgb):
    r, g, b = rgb
    return HAS_FG | ((r << 16 | g << 8 | b) << 9)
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
def blend_until(fg, bg, start, need, quantize):
    """RGB of fg mixed into bg, starting at weight start and moving toward fg
    until the contrast against bg reaches need (or fg itself). With quantize,
    each step is snapped to the 256-color palette first, so the contrast holds
    for the color actually drawn."""
    for i in range(int(start * 20), 21):
        t = i / 20
        c = tuple(round(y + (x - y) * t) for x, y in zip(fg, bg))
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

    def __init__(self):
        self.fd = sys.stdin.fileno()
        self.prev, self.shape = [], None
        self.bg = None  # background RGB, or None for the terminal's own
        self.truecolor = os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")
        self.colors = self._colors()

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
        self.write("\x1b[?1049h\x1b[?25l")  # alternate screen, hide cursor
        self.shape = None  # redraw everything on the next frame

    def stop(self):
        self.write("\x1b[0m\x1b[?25h\x1b[?1049l")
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
        """Ctrl-Z: give the shell a normal terminal, and take it back on resume."""
        self.stop()
        signal.signal(signal.SIGTSTP, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTSTP)
        signal.signal(signal.SIGTSTP, self._suspend)  # runs again after fg
        self.start()

    def size(self):
        w, h = os.get_terminal_size(sys.stdout.fileno())
        return h, w

    def keys(self, timeout):
        """Keys pressed within timeout seconds: characters, or UP/DOWN/LEFT/RIGHT/ESC."""
        try:
            if not select.select([self.fd], [], [], timeout)[0]:
                return []
        except InterruptedError:  # a signal (resize, resume) cut the wait short
            return []
        data = os.read(self.fd, 1024).decode("utf-8", "replace")
        keys, i = [], 0
        while i < len(data):
            m = re.match(r"\x1b[\[O]([0-9;]*)([A-Za-z~])", data[i:])
            if m:  # an escape sequence: keep the arrows, drop the rest
                arrow = {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT"}.get(m[2])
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
        codes = ["0"]
        fg = None
        if attr & HAS_FG:
            v = attr >> 9
            fg = (v >> 16 & 255, v >> 8 & 255, v & 255)
        bg = self.bg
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


def place(grid, lines, anchor):
    """Put lines as one block at a 3x3 grid anchor (row, col).

    Each line is (text, attr) or (text, attr, dim): characters in dim are drawn
    dimmed and without bold (bold and dim cancel out in many terminals).
    """
    h, w = len(grid), len(grid[0])
    bw = max(len(line[0]) for line in lines)
    bh = len(lines)
    ay, ax = anchor
    m = 1  # one column of margin at the sides; top and bottom go to the edge
    x = max(0, (m, (w - bw) // 2, w - bw - m)[ax])
    y = max(0, (0, (h - bh) // 2, h - bh)[ay])
    for i, (t, attr, *dim) in enumerate(lines):
        if y + i >= h: break
        pad = (bw - len(t)) // 2  # center each line within the block
        dim = dim[0] if dim else ""
        dim_attr = (attr & ~BOLD) | DIM
        for j, ch in enumerate(t[: max(0, w - x - pad)]):
            grid[y + i][x + pad + j] = ("█" if ch == SIDE else ch, dim_attr if ch in dim else attr)


HELP = [
    ("q / Esc", "quit"),
    ("c", "cycle color"),
    ("r", "random color"),
    ("C / R", "next / random background"),
    ("t", "toggle 12h / 24h"),
    ("T", "toggle the T- before the countdown"),
    ("o / O", "show / hide the clock / the countdown"),
    ("f", "toggle hh:mm:ss / hh:mm"),
    ("b", "toggle blinking seconds colon"),
    ("s / S", "next / previous digit style"),
    ("e", "color effect: none / gradient / rainbow"),
    ("+ / -", "bigger / smaller"),
    ("1-9", "move, like a numpad:"),
    ("", "7 8 9 = top    left / center / right"),
    ("", "4 5 6 = middle left / center / right"),
    ("", "1 2 3 = bottom left / center / right"),
    ("arrows", "move one step"),
    ("?", "show / hide this help"),
]


ANCHOR_NAMES = {(0, 0): "top-left", (0, 1): "top", (0, 2): "top-right",
                (1, 0): "left", (1, 1): "center", (1, 2): "right",
                (2, 0): "bottom-left", (2, 1): "bottom", (2, 2): "bottom-right"}


def color_name(c):
    return c if isinstance(c, str) else "#%02x%02x%02x" % c


def settings(style, size, shown, color, bg, effect, h12, secs, blink, anchor,
             clock=True, countdown=False, prefix=False):
    """What the keys have set right now, as (name, value) pairs for the help."""
    onoff = lambda b: "on" if b else "off"
    return [("style", style), ("size", f"{shown}" + (f" (of {size})" if shown < size else "")),
            ("color", color_name(color)), ("background", color_name(bg) if bg else "terminal"),
            ("effect", effect), ("format", ("12h " if h12 else "24h ") + ("hh:mm:ss" if secs else "hh:mm")),
            ("blink", onoff(blink)), ("position", ANCHOR_NAMES[anchor]),
            ("clock", onoff(clock)), ("countdown", onoff(countdown) + (" (T-)" if countdown and prefix else ""))]


def help_lines(attr, current=()):
    """The key list, then a bar with the current settings (current: (name,
    value) pairs), wrapped to the width of the key list."""
    kw = max(len(k) for k, _ in HELP)
    rows = [(f"{k:<{kw}}  {d}") for k, d in HELP]
    bw = max(len(r) for r in rows)
    lines = [("tclock keys".ljust(bw), attr | TEXT | BOLD), ("", 0)]
    lines += [(r.ljust(bw), attr | TEXT) for r in rows]
    if current:
        lines += [("─" * bw, attr | TEXT | DIM)]
        bar = [""]
        for name, value in current:
            item = f"{name} {value}"
            if bar[-1] and len(bar[-1]) + 3 + len(item) > bw:
                bar.append("")
            bar[-1] += (" · " if bar[-1] else "") + item
        lines += [(b.ljust(bw), attr | TEXT | DIM) for b in bar]
    return lines


def hint(grid, anchor, attr):
    """The '? help' reminder: bottom-left, or top-left if the clock is at the bottom."""
    row = grid[0] if anchor[0] == 2 else grid[-1]
    for j, ch in enumerate("? help"[: len(grid[0]) - 1]):
        row[j] = (ch, attr | TEXT | DIM)


def effect_colors(grid, effect, bg, t):
    """Recolor the digits in grid (cells with a color that aren't interface
    text) for an effect. gradient: each block of digit rows fades from the digit
    color at the top toward the background at the bottom (to 3:1 contrast at
    most). rainbow: hues sweep across the columns and drift over time."""
    is_digit = lambda a: a & HAS_FG and not a & TEXT
    rgb = lambda a: (a >> 25 & 255, a >> 17 & 255, a >> 9 & 255)
    if effect == "gradient":
        rows = [y for y, row in enumerate(grid) if any(is_digit(a) for _, a in row)]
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
                        fg = rgb(a)
                        to = bg or ((0, 0, 0) if luminance(fg) > 0.18 else (255, 255, 255))
                        c = blend_until(fg, to, weight, min(3.0, contrast(fg, to)), False)
                        row[x] = (ch, (a & 0xFF) | fg_attr(c))
    elif effect == "rainbow":
        for x in range(len(grid[0])):
            hue = round((t / 8 + x / 60) % 1 * 90) / 90  # 90 hues, so the color caches stay small
            c = rainbow(hue, bg or (0, 0, 0))  # no background: assume a dark terminal
            for row in grid:
                ch, a = row[x]
                if is_digit(a):
                    row[x] = (ch, (a & 0xFF) | fg_attr(c))


@functools.lru_cache(maxsize=None)
def rainbow(hue, bg):
    """A bright color of this hue, moved toward white or black until it has 3:1
    contrast with the background bg (if any)."""
    c = tuple(round(v * 255) for v in colorsys.hls_to_rgb(hue, 0.55, 1.0))
    if bg:
        to = text_on(bg)
        for i in range(21):
            m = tuple(round(x + (y - x) * i / 20) for x, y in zip(c, to))
            if contrast(m, bg) >= 3:
                return m
    return c


def fmt_clock(now, h12, secs=True):
    """24h: 08:30:00. 12h: 8:30:00 (no leading zero; AM/PM is drawn separately).
    Without secs: 08:30 / 8:30."""
    hh = str(now.hour % 12 or 12) if h12 else f"{now.hour:02d}"
    return f"{hh}:{now:%M:%S}" if secs else f"{hh}:{now:%M}"


def main(scr, spec, color, h12, anchor, simple=False, prefix=False, style="block", size=1,
         noinput=False, mono=False, secs=True, blink=False, bg=None, only=False, effect="none"):
    scr.bg = bg_rgb(bg) if bg else None
    # c / r pick any color but the background's own
    shown_colors = allowed(bg) if bg else COLORS
    if color is None:  # -r: a random allowed color
        color = random.choice(shown_colors)
    start = datetime.now()
    fixed = start + spec[1] if spec and spec[0] == "rel" else None
    show_help = False
    shown = size  # the size actually drawn, after shrinking to fit
    born = time.monotonic()
    nocount = False  # O hides the countdown (o hides the clock: only)
    while True:
        keys = scr.keys(0.1)  # also paces the loop
        if noinput: keys = []  # ignore every key (read anyway, so none reach the shell); only Ctrl-C quits
        now = datetime.now()
        h, w = scr.size()
        attr = fg_attr(fg_rgb(color, bg))
        build = lambda sz, pre: frame(now, spec, fixed, h12, simple, pre, style, sz, attr, mono, secs, blink, only,
                                      nocount)
        fits = lambda ls: max(len(l[0]) for l in ls) <= w - 2 and len(ls) <= h
        for k in keys:
            if k == "ESC" and show_help: show_help = False
            elif k in ("q", "ESC"): return
            if k == "?": show_help = not show_help
            # c / r work through the named colors (from a custom color, c starts at the first)
            if k == "c":
                after = COLORS[COLORS.index(color) + 1:] if color in COLORS else []
                color = next(c for c in after + COLORS if c in shown_colors)
            if k == "r":
                color = random.choice([c for c in shown_colors if c != color] or shown_colors)
            if k in ("C", "R"):  # background: C steps through none + every color, R picks one
                if k == "C":
                    backs = [None] + COLORS  # from a custom background, C goes to the first color
                    bg = backs[(backs.index(bg) + 1) % len(backs) if bg in backs else 1]
                else:
                    bg = random.choice([c for c in COLORS if c != bg])
                scr.bg, scr.shape = (bg_rgb(bg) if bg else None), None  # every cell changes: redraw all
                shown_colors = allowed(bg) if bg else COLORS
                if bg and same_color(color, bg):  # the digits would vanish into it
                    color = most_readable(bg)
            if k == "t": h12 = not h12
            if k == "T": prefix = not prefix  # T-HH:MM:SS
            # o / O hide the clock / the countdown, but never both: something stays on screen
            if k == "o" and (only or (spec and not nocount)): only = not only
            if k == "O" and spec and (nocount or not only): nocount = not nocount
            if k == "f": secs = not secs
            if k == "b": blink = not blink
            if k in ("s", "S"):  # from sextant (not in the cycle), s and S go on from braille
                i = CYCLE.index(style) if style in CYCLE else CYCLE.index("braille")
                style = CYCLE[(i + (1 if k == "s" else -1)) % len(CYCLE)]
            if k == "e": effect = EFFECTS[(EFFECTS.index(effect) + 1) % len(EFFECTS)]
            # step from the size on screen (which may be smaller than asked for),
            # and only grow if the next size fits, so the size asked for is the one seen
            if k in ("+", "=") and style not in FIXED:  # the FIGlet fonts have one size
                bigger = min(MAX_SIZE, shown + 1)
                size = shown = bigger if fits(build(bigger, prefix)) else shown
            if k in ("-", "_"): size = shown = max(1, shown - 1)
            if k in NUMPAD: anchor = NUMPAD[k]
            if k in ARROWS:
                dy, dx = ARROWS[k]
                anchor = (min(2, max(0, anchor[0] + dy)), min(2, max(0, anchor[1] + dx)))
        hint_on = not (simple or noinput) and time.monotonic() - born < HINT_SECONDS
        attr = fg_attr(fg_rgb(color, bg))  # c / r / C / R may have changed the colors
        grid = [[(" ", 0)] * w for _ in range(h)]
        if show_help:
            current = settings(style, size, shown, color, bg, effect, h12, secs, blink, anchor,
                               not only, bool(spec) and not nocount, prefix)
            place(grid, help_lines(attr, current), (1, 1))
            scr.draw(grid)
            continue
        # the largest size up to the chosen one that fits; then drop the T- prefix
        for shown in range(size, 0, -1):
            lines = build(shown, prefix)
            if fits(lines): break
        else:
            lines = build(1, False)
        place(grid, lines, anchor)
        if effect != "none":
            effect_colors(grid, effect, scr.bg, time.monotonic())
        if hint_on: hint(grid, anchor, attr)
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
        return lines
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
    return lines


def styled_text(lines, color, bg, effect, colored):
    """frame() lines drawn as text for --print with a style: in color through
    the same escape codes as the full screen when colored, else plain."""
    if not colored:  # no color to tell 3d's side faces apart: draw them shaded
        lines = [(t.replace(SIDE, "▓"), *rest) for t, *rest in lines]
    width = max(len(line[0]) for line in lines)
    grid = [[(" ", 0)] * width for _ in lines]
    place(grid, lines, (0, 1))  # centered in a block exactly as wide: no margin
    if not colored:
        return "\n".join("".join(ch for ch, _ in row).rstrip() for row in grid)
    scr = Screen.__new__(Screen)  # only its color codes: no terminal setup
    scr.bg, scr.truecolor = (bg_rgb(bg) if bg else None), os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")
    scr.colors = Screen._colors()
    if effect != "none":
        effect_colors(grid, effect, scr.bg, time.monotonic())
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
                bg=None, effect="none", mono=False):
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
                block = styled_text(lines, color, bg, effect, colored)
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


def color_error(opt, given):
    msg = f"tclock: {opt} takes a color name (see -l), #rrggbb, #rgb or rgb(r, g, b)"
    if not given:  # nothing after it: most likely an unquoted # that the shell took as a comment
        msg += (f"\n  a # starts a comment in most shells, so quote it ({opt} '#d8ded1')"
                f" or leave it off ({opt} d8ded1)")
    return msg


def cli():
    args, color, h12, target, anchor, simple, prefix = sys.argv[1:], "cyan", False, None, "c", False, False
    style, size, noinput, mono = "block", 1, False, False
    style_set = False  # -s given: --print and --watch draw in that style
    secs, blink, bg, only, effect = True, False, None, False, "none"
    output = None  # --print or --watch: plain lines on stdout, no full screen
    picked = False  # True for -c, "random" for -r
    while args:
        a = args.pop(0)
        if a == "-c":
            given = bool(args)
            color, picked = parse_color(args.pop(0)) if args else None, True
            if color is None:
                sys.exit(color_error("-c", given))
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
        elif a == "--noinput": noinput = True
        elif a == "--mono": mono = True
        elif a in ("-b", "--blink"): blink = True
        elif a == "--bg":
            given = bool(args)
            bg = parse_color(args.pop(0)) if args else None
            if bg is None:
                sys.exit(color_error("--bg", given))
        elif a in ("-o", "--countdown-only"): only = True
        elif a in ("--print", "--watch"): output = a
        elif a in ("-e", "--effect"):
            effect = args.pop(0).lower() if args else ""
            if effect not in EFFECTS:
                sys.exit(f"tclock: --effect takes {', '.join(EFFECTS)}")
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
    if style not in STYLES:
        sys.exit(f"tclock: unknown style '{style}' (try: {' '.join(STYLES)})")
    if anchor not in ANCHORS:
        print(__doc__); sys.exit(1)
    if only and not target:
        sys.exit("tclock: --countdown-only needs a TARGET to count down to")
    if bg and not picked and same_color(color, bg):
        # the default cyan on a cyan background: use the color that stands out
        # most. A -c is always used as given, even on its own color.
        color = most_readable(bg)
    spec = parse_target(target) if target else None
    if output:
        if not picked:  # printed in a style, the digits are white unless -c says otherwise
            color = most_readable(bg) if bg and same_color("white", bg) else "white"
        elif picked == "random":
            color = random.choice([c for c in COLORS if not (bg and same_color(c, bg))])
        print_lines(spec, h12, secs, prefix, simple, only, output == "--watch",
                    style if style_set and style != "text" else None, size, color, bg, effect, mono)
        return
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("tclock: needs a terminal")
    try:
        with Screen() as scr:
            main(scr, spec, color, h12, ANCHORS[anchor], simple, prefix, style, size, noinput, mono,
                 secs, blink, bg, only, effect)
    except KeyboardInterrupt:  # Ctrl-C: the only way out with --noinput
        pass


if __name__ == "__main__":
    cli()
