#!/usr/bin/env python3
"""tclock: tty-clock style clock, with an optional countdown to a target time underneath.

usage: tclock [-12|-24] [-f FORMAT] [-b] [-c COLOR|-r] [--bg COLOR] [-s STYLE] [-z SIZE]
              [-a ANCHOR] [-o] [--simple] [--noinput] [--mono] [-T] [TARGET]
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
  -c      color name (default cyan); run with -l to list them
  -r      start with a random color (the r key picks another)
  --bg    background color for the whole screen, from the same names as -c
          (default: the terminal's own); other colors adjust to stay readable;
          the C and R keys step through backgrounds or pick a random one
  -s      digit style: block (default), small, hash, shadow, dots,
          led, braille, outline, double, seg, lcd;
          --styles lists them (s and S step through them)
  -z      size, 1 (default) to 8; shrinks to fit the terminal (+/- keys)
  -a      position: tl tc tr / ml c mr / bl bc br (default c = centered);
          also top-left, top, right, bottom-right, center, etc.
  --simple  no extras: just the clock (and the countdown, if TARGET is given);
            no "until" label, no "? help" hint, no "time's up!"
  --noinput  ignore the keyboard: no keys, no ? help; quit with Ctrl-C
  --mono  fixed-width hour digits, the old behavior; by default hour digits
          are trimmed to their ink, so a leading 1 doesn't leave a blank gap
  -o      show only the countdown, not the clock (needs TARGET;
          long form: --countdown-only)
  -T      draw the countdown as T-HH:MM:SS (long form: --use-t)
  -l      list colors;  -v  version
Keys: ? show all keys, q quit, c cycle color, r random color,
      C / R next / random background, t toggle 12h/24h,
      f toggle hh:mm:ss / hh:mm, b toggle the blinking seconds colon,
      s / S next / previous digit style, +/- bigger/smaller,
      1-9 move like a numpad (7 top-left, 5 center, 3 bottom-right),
      arrow keys move one step.
"""
import functools, os, random, re, select, signal, sys, termios, time, tty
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


DIM_CHARS = {"dots": "·", "shadow": "░"}  # characters drawn dim (unlit dots, the shadow)
X256 = dict(  # 256-color cube indices; ignore the terminal theme's ANSI palette
    cyan=51, green=46, yellow=226, red=196, magenta=201, blue=33, white=231,
    orange=208, pink=213, purple=135, lime=154, teal=37, aqua=87, gold=220,
    coral=203, salmon=209, sky=117, mint=121, lavender=183, indigo=63,
    brown=130, gray=245, black=240,
)
VERSION = "0.4.0"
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
# text attributes: flags in the low bits, color (index into COLORS, plus 1) above
BOLD, DIM, BLINK = 1, 2, 4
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


@functools.lru_cache(maxsize=None)
def blend_until(fg, bg, start, need):
    """Palette index for fg mixed into bg, starting at weight start and moving
    toward fg until the contrast against bg reaches need (or fg itself)."""
    f, b = rgb256(fg), rgb256(bg)
    for i in range(int(start * 20), 21):
        t = i / 20
        n = nearest256(tuple(round(y + (x - y) * t) for x, y in zip(f, b)))
        if contrast(rgb256(n), b) >= need:
            return n
    return fg


def fg256(name, bg=None):
    """Palette index for digit color name on background name bg. "black" is a
    gray so it shows on dark terminals; on a light chosen background it can be
    true black."""
    if name == "black" and bg and text_on(BG256[bg]) == 16:
        return 16
    return X256[name]


def readable(bg, need):
    """Colors that stand out at least need:1 against background bg."""
    b = rgb256(BG256[bg])
    return [c for c in COLORS if c != bg and contrast(rgb256(fg256(c, bg)), b) >= need]


def most_readable(bg):
    """The color that stands out most against background bg."""
    b = rgb256(BG256[bg])
    return max((c for c in COLORS if c != bg), key=lambda c: contrast(rgb256(fg256(c, bg)), b))


def text_on(bg):
    """White or black, whichever stands out more against palette index bg."""
    return 231 if contrast((255,) * 3, rgb256(bg)) >= contrast((0,) * 3, rgb256(bg)) else 16


ANSI8 = dict(black=0, red=1, green=2, yellow=3, blue=4, magenta=5, cyan=6, white=7)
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


def _trim(g):
    """Drop the blank columns at a glyph's left and right edges."""
    ink = [c for c in range(len(g[0])) if any(r[c] != " " for r in g)]
    return [r[ink[0]: ink[-1] + 1] for r in g] if ink else g


def render(s, style="block", size=1, mono=False, colon=True):
    """Big-digit rows for s. Unless mono, the hour digits (everything before the
    first ':') are trimmed to their ink, so a 1 doesn't carry blank columns that
    push the clock off its anchor; minutes and seconds keep a fixed width so the
    display doesn't shift every second. colon=False draws the last colon (the
    seconds colon, or the only one in hh:mm) blank, at the same width so
    nothing moves: the "off" half of a blink."""
    glyphs, xscale, gap = font(style, size)
    height = len(glyphs[" "])
    rows = [""] * height
    hours = 0 if mono else max(0, s.find(":"))
    blank = -1 if colon else s.rfind(":")
    for n, ch in enumerate(s):
        g = glyphs.get(ch, glyphs[" "])
        if n < hours:
            g = _trim(g)
        if n == blank:  # dots: unlit dots, not a hole in the matrix
            g = [r.replace("●", "·") if style == "dots" else " " * len(r) for r in g]
        for i in range(height):
            rows[i] += "".join(c * xscale for c in g[i]) + " " * gap
    return [r[: len(r) - gap] for r in rows]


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
        self.bg = None  # background color name, or None for the terminal's own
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

    def sgr(self, attr):
        codes = ["0"]
        fg = COLORS[(attr >> 8) - 1] if attr >> 8 else None
        if self.bg and self.colors >= 256:
            # on a chosen background, pick every text color for contrast against
            # it instead of trusting the terminal's default text color and dim
            bg = BG256[self.bg]
            if attr & DIM and fg:  # shadow, unlit dots: the color faded toward the bg
                n = blend_until(fg256(fg, self.bg), bg, 0.4, 1.6)
            elif attr & DIM:  # labels, hints: muted, but readable
                n = blend_until(text_on(bg), bg, 0.55, 4.5)
            else:  # digits keep their color; plain text gets white or black
                n = fg256(fg, self.bg) if fg else text_on(bg)
            codes.append(f"38;5;{n};48;5;{bg}")
            attr &= ~DIM  # the color already does the dimming
        else:
            if fg:
                codes.append(f"38;5;{X256[fg]}" if self.colors >= 256 else str(30 + ANSI8.get(fg, 7)))
            if self.bg:  # every cell, blank or not, gets the background
                codes.append(str(40 + ANSI8.get(self.bg, 0)))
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
            grid[y + i][x + pad + j] = (ch, dim_attr if ch in dim else attr)


HELP = [
    ("q / Esc", "quit"),
    ("c", "cycle color"),
    ("r", "random color"),
    ("C / R", "next / random background"),
    ("t", "toggle 12h / 24h"),
    ("f", "toggle hh:mm:ss / hh:mm"),
    ("b", "toggle blinking seconds colon"),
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
    lines = [("tclock keys".ljust(bw), attr | BOLD), ("", 0)]
    lines += [(r.ljust(bw), 0) for r in rows]
    return lines


def hint(grid, anchor):
    """The '? help' reminder: bottom-left, or top-left if the clock is at the bottom."""
    row = grid[0] if anchor[0] == 2 else grid[-1]
    for j, ch in enumerate("? help"[: len(grid[0]) - 1]):
        row[j] = (ch, DIM)


def fmt_clock(now, h12, secs=True):
    """24h: 08:30:00. 12h: 8:30:00 (no leading zero; AM/PM is drawn separately).
    Without secs: 08:30 / 8:30."""
    hh = str(now.hour % 12 or 12) if h12 else f"{now.hour:02d}"
    return f"{hh}:{now:%M:%S}" if secs else f"{hh}:{now:%M}"


def main(scr, spec, color, h12, anchor, simple=False, prefix=False, style="block", size=1,
         noinput=False, mono=False, secs=True, blink=False, bg=None, only=False):
    ci = COLORS.index(color)
    scr.bg = bg
    # c / r only pick colors that stand out against the background
    shown_colors = readable(bg, 2.0) if bg else COLORS
    start = datetime.now()
    fixed = start + spec[1] if spec and spec[0] == "rel" else None
    show_help = False
    shown = size  # the size actually drawn, after shrinking to fit
    born = time.monotonic()
    while True:
        keys = scr.keys(0.1)  # also paces the loop
        if noinput: keys = []  # ignore every key (read anyway, so none reach the shell); only Ctrl-C quits
        now = datetime.now()
        h, w = scr.size()
        attr = (ci + 1) << 8
        build = lambda sz, pre: frame(now, spec, fixed, h12, simple, pre, style, sz, attr, mono, secs, blink, only)
        fits = lambda ls: max(len(l[0]) for l in ls) <= w - 2 and len(ls) <= h
        for k in keys:
            if k == "ESC" and show_help: show_help = False
            elif k in ("q", "ESC"): return
            if k == "?": show_help = not show_help
            if k == "c":
                ci = COLORS.index(next(c for c in COLORS[ci + 1:] + COLORS if c in shown_colors))
            if k == "r":
                ci = COLORS.index(random.choice([c for c in RANDOM_POOL if c != COLORS[ci] and c in shown_colors]
                                                or shown_colors))
            if k in ("C", "R"):  # background: C steps through none + every color, R picks one
                if k == "C":
                    backs = [None] + COLORS
                    bg = backs[(backs.index(bg) + 1) % len(backs)]
                else:
                    bg = random.choice([c for c in COLORS if c != bg])
                scr.bg, scr.shape = bg, None  # every cell changes color: redraw it all
                shown_colors = readable(bg, 2.0) if bg else COLORS
                if COLORS[ci] not in shown_colors:  # the digits would fade into it
                    ci = COLORS.index(most_readable(bg))
            if k == "t": h12 = not h12
            if k == "f": secs = not secs
            if k == "b": blink = not blink
            if k == "s": style = STYLES[(STYLES.index(style) + 1) % len(STYLES)]
            if k == "S": style = STYLES[(STYLES.index(style) - 1) % len(STYLES)]
            # step from the size on screen (which may be smaller than asked for),
            # and only grow if the next size fits, so the size asked for is the one seen
            if k in ("+", "="):
                bigger = min(MAX_SIZE, shown + 1)
                size = shown = bigger if fits(build(bigger, prefix)) else shown
            if k in ("-", "_"): size = shown = max(1, shown - 1)
            if k in NUMPAD: anchor = NUMPAD[k]
            if k in ARROWS:
                dy, dx = ARROWS[k]
                anchor = (min(2, max(0, anchor[0] + dy)), min(2, max(0, anchor[1] + dx)))
        hint_on = not (simple or noinput) and time.monotonic() - born < HINT_SECONDS
        attr = (ci + 1) << 8  # c / r may have changed the color
        grid = [[(" ", 0)] * w for _ in range(h)]
        if show_help:
            place(grid, help_lines(attr), (1, 1))
            scr.draw(grid)
            continue
        # the largest size up to the chosen one that fits; then drop the T- prefix
        for shown in range(size, 0, -1):
            lines = build(shown, prefix)
            if fits(lines): break
        else:
            lines = build(1, False)
        place(grid, lines, anchor)
        if hint_on: hint(grid, anchor)
        scr.draw(grid)


def frame(now, spec, fixed, h12, simple, prefix, style, size, attr, mono=False, secs=True,
          blink=False, only=False):
    """The display's lines, as (text, attr[, dim chars]) tuples for place().
    only: just the countdown (and its until line), no clock."""
    dim = DIM_CHARS.get(style, "")
    colon = not blink or now.microsecond < 500_000  # blink the seconds colon: on for the first half second
    big = lambda s: render(s, style, size, mono, colon)
    lines = [] if only else [(r, attr, dim) for r in big(fmt_clock(now, h12, secs))]
    if spec is None:  # plain clock, no countdown
        if h12:  # AM/PM for the current time, right under the clock
            lines.append((now.strftime("%p"), DIM))
        return lines
    target = next_target(spec, now, fixed)
    if spec[0] == "rel" and target <= now:
        target = now
    left = max(0, int((target - now).total_seconds() + 0.999)) if target > now else 0
    hh, rem = divmod(left, 3600)
    mm, ss = divmod(rem, 60)
    until = target.strftime(("%-I:%M" if h12 else "%H:%M") + (":%S" if secs else "") + (" %p" if h12 else ""))
    until = f"until {until}"
    if only:
        pass  # the until line goes under the countdown instead
    elif simple:  # just the two clocks, no labels
        if h12:
            lines.append((now.strftime("%p"), DIM))
        lines.append(("", 0))
    else:
        label = f"{now.strftime('%p')} · {until}" if h12 else until  # AM/PM for now, then the target
        lines += [("", 0), (label, DIM), ("", 0)]
    if not secs:  # whole minutes, rounded up, so 00:00 arrives exactly at the target
        hh, mm = divmod((left + 59) // 60, 60)
    left_s = (f"{hh}" if h12 else f"{hh:02d}") + f":{mm:02d}" + (f":{ss:02d}" if secs else "")
    cd = big("T-" + left_s if prefix else left_s)
    lines += [(r, attr | BOLD, dim) for r in cd]
    if only and not simple:
        lines += [("", 0), (until, DIM)]
    if left == 0 and spec[0] == "rel" and not simple:
        lines += [("", 0), ("time's up!", BOLD | BLINK)]
    return lines


def cli():
    args, color, h12, target, anchor, simple, prefix = sys.argv[1:], "cyan", False, None, "c", False, False
    style, size, noinput, mono = "block", 1, False, False
    secs, blink, bg, only = True, False, None, False
    picked = False  # True for -c, "random" for -r
    while args:
        a = args.pop(0)
        if a == "-c":
            if not args: print(__doc__); sys.exit(1)
            color, picked = args.pop(0), True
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
        elif a == "--mono": mono = True
        elif a in ("-b", "--blink"): blink = True
        elif a == "--bg":
            bg = args.pop(0).lower() if args else ""
            if bg not in COLORS:
                sys.exit(f"tclock: --bg takes a color name (see -l)")
        elif a in ("-o", "--countdown-only"): only = True
        elif a in ("-f", "--format"):
            fmt = args.pop(0).lower() if args else ""
            if fmt not in ("hh:mm:ss", "hh:mm", "hms", "hm"):
                sys.exit("tclock: --format takes hh:mm:ss or hh:mm")
            secs = fmt in ("hh:mm:ss", "hms")
        elif a in ("--use-t", "-T"): prefix = True
        elif a in ("-12", "-t"): h12 = True
        elif a == "-24": h12 = False
        elif a == "-r": color, picked = random.choice(RANDOM_POOL), "random"
        elif a in ("-v", "--version"): print("tclock", VERSION); sys.exit()
        elif a == "-l": print(*COLORS); sys.exit()
        elif a in ("-h", "--help"): print(__doc__); sys.exit()
        else: target = a
    anchor = ANCHOR_ALIASES.get(anchor, anchor)
    if style not in STYLES:
        sys.exit(f"tclock: unknown style '{style}' (try: {' '.join(STYLES)})")
    if color not in COLORS or anchor not in ANCHORS:
        print(__doc__); sys.exit(1)
    if only and not target:
        sys.exit("tclock: --countdown-only needs a TARGET to count down to")
    if bg and color in COLORS:
        good = readable(bg, 2.0)
        if picked == "random":  # -r: a random color that shows on the background
            color = random.choice([c for c in RANDOM_POOL if c in good] or good)
        elif color == bg or (not picked and color not in readable(bg, 3.0)):
            # the default (or the background itself) would be hard to read: use
            # the color that stands out most; an explicit -c is kept otherwise
            color = most_readable(bg)
    spec = parse_target(target) if target else None
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("tclock: needs a terminal")
    try:
        with Screen() as scr:
            main(scr, spec, color, h12, ANCHORS[anchor], simple, prefix, style, size, noinput, mono,
                 secs, blink, bg, only)
    except KeyboardInterrupt:  # Ctrl-C: the only way out with --noinput
        pass


if __name__ == "__main__":
    cli()
