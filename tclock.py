#!/usr/bin/env python3
"""tclock: tty-clock style clock, with an optional countdown to a target time underneath.

usage: tclock [-12|-24] [-c COLOR] [TARGET]     e.g. tclock 11:30am | tclock 17:00 | tclock +90m
  TARGET  optional; without it, just the clock is shown.
          HH:MM, HH:MM:SS, 11:30am/pm, or +90m / +1h30m / +45s (relative)
  -12     12-hour display (AM/PM);  -t is an alias
  -24     24-hour display (default)
  -c      color name (default cyan); run with -l to list them
  -l      list colors;  -v  version
Keys: q quit, c cycle color, t toggle 12h/24h.
"""
import curses, re, sys, time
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
    " ": ["   "] * 5,
}
X256 = dict(  # 256-color cube indices; ignore the terminal theme's ANSI palette
    cyan=51, green=46, yellow=226, red=196, magenta=201, blue=33, white=231,
    orange=208, pink=213, purple=135, lime=154, teal=37, aqua=87, gold=220,
    coral=203, salmon=209, sky=117, mint=121, lavender=183, indigo=63,
    brown=130, gray=245, black=240,
)
VERSION = "0.1.1"
XSCALE = 2  # columns per glyph pixel; terminal cells are tall, so widen
COLORS = list(X256)


def parse_target(s):
    s = s.strip().lower()
    m = re.fullmatch(r"\+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", s)
    if m and any(m.groups()):
        h, mi, se = (int(x or 0) for x in m.groups())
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
    return rows


def draw(scr, rows, y, attr):
    h, w = scr.getmaxyx()
    for i, r in enumerate(rows):
        x = (w - len(r)) // 2
        if 0 <= y + i < h and x >= 0:
            scr.addstr(y + i, x, r, attr)


def center(scr, y, text, attr=0):
    h, w = scr.getmaxyx()
    if 0 <= y < h:
        scr.addstr(y, max(0, (w - len(text)) // 2), text[: w - 1], attr)


def main(scr, spec, color, h12):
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
    while True:
        k = scr.getch()
        if k in (ord("q"), 27): return
        if k == ord("c"): ci = (ci + 1) % len(COLORS)
        if k == ord("t"): h12 = not h12
        now = datetime.now()
        key = (now.second, k, ci, h12, scr.getmaxyx())
        if key == last and k == -1: continue
        last = key
        attr = curses.color_pair(ci + 1)
        scr.erase()
        h, w = scr.getmaxyx()
        clock = now.strftime("%I:%M:%S" if h12 else "%H:%M:%S")
        if spec is None:  # plain clock, no countdown
            y = max(0, (h - 6 if h12 else h - 5) // 2)
            draw(scr, render(clock), y, attr)
            if h12:
                center(scr, y + 6, now.strftime("%p"), curses.A_DIM)
            scr.refresh()
            continue
        target = next_target(spec, now, fixed)
        if spec[0] == "rel" and target <= now:
            target = now
        left = max(0, int((target - now).total_seconds() + 0.999)) if target > now else 0
        hh, rem = divmod(left, 3600)
        mm, ss = divmod(rem, 60)
        total = 5 + 2 + 1 + 5
        y = max(0, (h - total) // 2)
        draw(scr, render(clock), y, attr)
        until = f"until {target.strftime('%-I:%M:%S %p' if h12 else '%H:%M:%S')}"
        center(scr, y + 6, f"{now.strftime('%p')} · {until}" if h12 else until, curses.A_DIM)
        draw(scr, render(f"{hh:02d}:{mm:02d}:{ss:02d}"), y + 8, attr | curses.A_BOLD)
        if left == 0 and spec[0] == "rel":
            center(scr, y + 14, "time's up!", curses.A_BOLD | curses.A_BLINK)
        scr.refresh()


def cli():
    args, color, h12, target = sys.argv[1:], "cyan", False, None
    while args:
        a = args.pop(0)
        if a == "-c":
            if not args: print(__doc__); sys.exit(1)
            color = args.pop(0)
        elif a in ("-12", "-t"): h12 = True
        elif a == "-24": h12 = False
        elif a in ("-v", "--version"): print("tclock", VERSION); sys.exit()
        elif a == "-l": print(*COLORS); sys.exit()
        elif a in ("-h", "--help"): print(__doc__); sys.exit()
        else: target = a
    if color not in COLORS:
        print(__doc__); sys.exit(1)
    curses.wrapper(main, parse_target(target) if target else None, color, h12)


if __name__ == "__main__":
    cli()
