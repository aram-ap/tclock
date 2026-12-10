#!/usr/bin/env python3
"""tclock: tty-clock style clock, with an optional countdown to a target time underneath.

usage: tclock [-12|-24] [-c COLOR|-r] [-a ANCHOR] [--simple] [-T] [TARGET]     e.g. tclock 11:30am | tclock 17:00 | tclock +90m
  TARGET  optional; without it, just the clock is shown.
          HH:MM, HH:MM:SS, 11:30am/pm; or relative: +90m, +1h30m, +45s, +2d
          (days count as hours), or -HH:MM:SS / -HH:MM (e.g. -01:30:00)
  -12     12-hour display (AM/PM);  -t is an alias
  -24     24-hour display (default)
  -c      color name (default cyan); run with -l to list them
  -r      start with a random color (the r key picks another)
  -a      position: tl tc tr / ml c mr / bl bc br (default c = centered);
          also top-left, top, right, bottom-right, center, etc.
  --simple  no extras: just the clock (and the countdown, if TARGET is given);
            no "until" label, no "? help" hint, no "time's up!"
  -T      draw the countdown as T-HH:MM:SS (long form: --use-t)
  -l      list colors;  -v  version
Keys: ? show all keys, q quit, c cycle color, r random color, t toggle 12h/24h,
      1-9 move like a numpad (7 top-left, 5 center, 3 bottom-right).
"""
import curses, random, re, sys, time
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
X256 = dict(  # 256-color cube indices; ignore the terminal theme's ANSI palette
    cyan=51, green=46, yellow=226, red=196, magenta=201, blue=33, white=231,
    orange=208, pink=213, purple=135, lime=154, teal=37, aqua=87, gold=220,
    coral=203, salmon=209, sky=117, mint=121, lavender=183, indigo=63,
    brown=130, gray=245, black=240,
)
VERSION = "0.1.2"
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
HINT_SECONDS = 5  # the "? help" reminder disappears after this long
XSCALE = 2  # columns per glyph pixel; terminal cells are tall, so widen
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


def render(s):
    rows = [""] * 5
    for ch in s:
        g = DIGITS.get(ch, DIGITS[" "])
        for i in range(5):
            rows[i] += "".join(c * XSCALE for c in g[i]) + "  "
    return [r[:-2] for r in rows]


def place(scr, lines, anchor):
    """Draw (text, attr) lines as one block at a 3x3 grid anchor (row, col)."""
    h, w = scr.getmaxyx()
    bw = max(len(t) for t, _ in lines)
    bh = len(lines)
    ay, ax = anchor
    m = 1  # margin from the terminal edge
    x = max(0, (m, (w - bw) // 2, w - bw - m)[ax])
    y = max(0, (m if h > bh else 0, (h - bh) // 2, h - bh - m)[ay])
    for i, (t, attr) in enumerate(lines):
        if y + i >= h: break
        pad = (bw - len(t)) // 2  # center each line within the block
        try:
            scr.addstr(y + i, x + pad, t[: max(0, w - x - pad)], attr)
        except curses.error:  # writing the bottom-right cell raises; harmless
            pass


HELP = [
    ("q / Esc", "quit"),
    ("c", "cycle color"),
    ("r", "random color"),
    ("t", "toggle 12h / 24h"),
    ("1-9", "move, like a numpad:"),
    ("", "7 8 9 = top    left / center / right"),
    ("", "4 5 6 = middle left / center / right"),
    ("", "1 2 3 = bottom left / center / right"),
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


def main(scr, spec, color, h12, anchor, simple=False, prefix=False):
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
    born = time.monotonic()
    while True:
        k = scr.getch()
        if k == 27 and show_help: show_help = False
        elif k in (ord("q"), 27): return
        if k == ord("?"): show_help = not show_help
        if k == ord("c"): ci = (ci + 1) % len(COLORS)
        if k == ord("r"): ci = COLORS.index(random.choice([c for c in RANDOM_POOL if c != COLORS[ci]]))
        if k == ord("t"): h12 = not h12
        if 0 <= k < 256 and chr(k) in NUMPAD: anchor = NUMPAD[chr(k)]
        now = datetime.now()
        hint_on = not simple and time.monotonic() - born < HINT_SECONDS
        key = (now.second, k, ci, h12, anchor, show_help, hint_on, scr.getmaxyx())
        if key == last and k == -1: continue
        last = key
        attr = curses.color_pair(ci + 1)
        scr.erase()
        if show_help:
            place(scr, help_lines(attr), (1, 1))
            scr.refresh()
            continue
        lines = [(r, attr) for r in render(fmt_clock(now, h12))]
        if spec is None:  # plain clock, no countdown
            if h12:  # AM/PM for the current time, right under the clock
                lines.append((now.strftime("%p"), curses.A_DIM))
            place(scr, lines, anchor)
            if hint_on: hint(scr)
            scr.refresh()
            continue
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
        cd = render("T-" + left_s if prefix else left_s)
        if prefix and len(cd[0]) + 2 > scr.getmaxyx()[1]:  # too narrow for the T- prefix: drop it
            cd = render(left_s)
        lines += [(r, attr | curses.A_BOLD) for r in cd]
        if left == 0 and spec[0] == "rel" and not simple:
            lines += [("", 0), ("time's up!", curses.A_BOLD | curses.A_BLINK)]
        place(scr, lines, anchor)
        if hint_on: hint(scr)
        scr.refresh()


def cli():
    args, color, h12, target, anchor, simple, prefix = sys.argv[1:], "cyan", False, None, "c", False, False
    while args:
        a = args.pop(0)
        if a == "-c":
            if not args: print(__doc__); sys.exit(1)
            color = args.pop(0)
        elif a in ("-a", "--anchor"):
            if not args: print(__doc__); sys.exit(1)
            anchor = args.pop(0).lower()
        elif a == "--simple": simple = True
        elif a in ("--use-t", "-T"): prefix = True
        elif a in ("-12", "-t"): h12 = True
        elif a == "-24": h12 = False
        elif a == "-r": color = random.choice(RANDOM_POOL)
        elif a in ("-v", "--version"): print("tclock", VERSION); sys.exit()
        elif a == "-l": print(*COLORS); sys.exit()
        elif a in ("-h", "--help"): print(__doc__); sys.exit()
        else: target = a
    anchor = ANCHOR_ALIASES.get(anchor, anchor)
    if color not in COLORS or anchor not in ANCHORS:
        print(__doc__); sys.exit(1)
    spec = parse_target(target) if target else None
    curses.wrapper(main, spec, color, h12, ANCHORS[anchor], simple, prefix)


if __name__ == "__main__":
    cli()
