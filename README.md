# tclock

A [tty-clock](https://github.com/xorg62/tty-clock)-style terminal clock with an
optional countdown underneath. The current time is shown in big block digits,
and if you give it a target time, a second set of digits below counts down to
it. Run it with no arguments for just the clock.

![tclock showing the time 08:30:00 with a 03:00:00 countdown to 11:30:00](docs/demo.svg)

## Install

Requires Python 3 (standard library only) on macOS or Linux, and a terminal
with Unicode block characters. 256 colors are recommended.

### Homebrew (macOS, Linux)

```sh
brew install aram-ap/tclock/tclock
```

### Arch Linux / CachyOS (AUR)

> **Work in progress:** the AUR package isn't published yet, because the AUR
> isn't accepting new accounts right now. Until it is, build it by hand (below).

```sh
paru -S tclock        # or: yay -S tclock   (once published)
```

Build it by hand from the [`PKGBUILD`](packaging/arch/PKGBUILD):

```sh
cd packaging/arch && makepkg -si
```

### Ubuntu / Debian

Download the `.deb` from the [latest release](https://github.com/aram-ap/tclock/releases/latest):

```sh
sudo apt install ./tclock_*_all.deb
```

To build it yourself: `make deb` (needs `dpkg-deb`), then install `dist/tclock_*_all.deb`.

### pipx / pip (any distro)

```sh
pipx install tclock-cli
```

The command is still `tclock`. The PyPI name is `tclock-cli` because `tclock`
is taken by an unrelated project. pipx doesn't install the man page, so use
`tclock -h`. To get the development version instead:
`pipx install git+https://github.com/aram-ap/tclock.git`.

### Snap

> **Work in progress:** the snap recipe is in [`snap/`](snap/snapcraft.yaml) but
> hasn't been built or published to the Snap Store yet.

```sh
sudo snap install tclock        # once published
snapcraft                       # build locally (needs snapcraft), then:
sudo snap install --dangerous tclock_*.snap
```

### Flatpak

> **Work in progress:** a manifest is in [`packaging/flatpak/`](packaging/flatpak),
> but it hasn't been built or published, and Flathub is aimed at graphical apps,
> so a submission may not be accepted. Build and install it locally with:

```sh
flatpak-builder --user --install --force-clean build-flatpak packaging/flatpak/io.github.aram_ap.tclock.yml
flatpak run io.github.aram_ap.tclock 11:30am   # arguments are passed to tclock
```

### From source

```sh
git clone https://github.com/aram-ap/tclock.git && cd tclock
make install                          # installs to ~/.local
sudo make install PREFIX=/usr/local   # or system-wide
```

This installs the script to `$PREFIX/bin` and the man page to
`$PREFIX/share/man/man1`. Make sure `$PREFIX/bin` is on your `PATH`.
`make uninstall` removes both. You can also run it in place with `./tclock ...`.

## Usage

```
tclock [-12|-24] [-f FORMAT] [-b] [-c COLOR|-r] [--bg COLOR] [-s STYLE] [-z SIZE]
       [-a ANCHOR] [-o] [--simple] [--noinput] [--mono] [-T] [TARGET]
tclock -l | --styles | -h | -v
```

| Target (optional) | Meaning                                  |
| --------------- | ------------------------------------------ |
| `11:30am`, `5pm`| 12-hour time                               |
| `17:00`, `17:00:30` | 24-hour time                           |
| `+90m`, `+1h30m`, `+45s` | that long from now                |
| `+2d`, `+1d12h`  | days are converted to hours (`+2d` counts down from 48:00:00) |
| `-01:30:00`, `-1:30` | a duration written like the display: `-HH:MM:SS` or `-HH:MM` (`T-01:30:00` works too) |

| Option     | Meaning                                         |
| ---------- | ----------------------------------------------- |
| `-12`      | 12-hour display: no leading zero on the clock or countdown, AM/PM for the current time shown under the clock or on the `until` line (`-t` is an alias) |
| `-24`      | 24-hour display (the default)                   |
| `-f FORMAT`, `--format FORMAT` | `hh:mm:ss` (the default) or `hh:mm`, for the clock, the countdown and the `until` line. An `hh:mm` countdown rounds up to the minute, so it reaches `00:00` right at the target |
| `-b`, `--blink` | blink the seconds colon once a second (in `hh:mm`, the only colon), on for the first half of each second |
| `-c COLOR` | digit color: a name (default `cyan`), `#rrggbb`, `#rgb` or `rgb(r, g, b)`. See [Colors](#colors) |
| `-r`       | start with a random color (a later `-c` overrides it) |
| `--bg COLOR` | fill the screen with a background color, in the same forms as `-c`. See [Backgrounds](#backgrounds) |
| `-o`, `--countdown-only` | show only the countdown (and its `until` line), not the clock. Needs a target |
| `-s STYLE` | digit style, see [Styles](#styles) (default `block`) |
| `-z SIZE`, `--size SIZE` | digit size from 1 (the default) to 8; shrinks to fit the terminal |
| `-a ANCHOR`| screen position, see below (default `c`)       |
| `--simple` | no extras: just the clock, plus the countdown if you give a target. No `until` label, `? help` reminder or "time's up!" |
| `--noinput` | ignore the keyboard: no keys work and there's no `?` help or reminder. Quit with Ctrl-C. Handy for a clock in a status pane or on a shared screen |
| `--mono`   | give hour digits a fixed width (the old behavior). By default they're trimmed to their ink, so a leading `1` doesn't leave a blank gap that pushes the clock off its anchor |
| `-T`, `--use-t` | draw the countdown as `T-HH:MM:SS` (default is plain `HH:MM:SS`) |
| `-l`       | list color names and exit                       |
| `--styles` | list digit styles and exit                      |
| `-h`       | show help                                       |
| `-v`       | show version                                    |

Keys while running: `?` shows all the keys (a "? help" reminder shows for the first 5 seconds), `q` (or Esc) quits, `c` cycles colors, `r` picks a random color, `C` steps through background colors (starting with none) and `R` picks a random one, `t` toggles 12h/24h, `f` toggles `hh:mm:ss`/`hh:mm`, `b` toggles the blinking seconds colon, `s` and `S` step to the next and previous digit style, `+` and `-` make the digits bigger or smaller (`=` and `_` work too), `1`-`9` move the display (laid out like a numpad), and the arrow keys move it one step at a time.

### Examples

```sh
tclock                      # just the clock, no countdown
tclock 11:30am              # at 8:30am the countdown reads 03:00:00
tclock --simple -12         # only the time, 12-hour
tclock --simple 11:30am     # clock and countdown, nothing else
tclock -T 11:30am           # countdown as T-03:00:00 instead of 03:00:00
tclock -a br                # clock in the bottom-right corner
tclock -12 -c orange 17:00  # 12-hour clock, orange, count down to 5pm
tclock +25m                 # pomodoro-style timer
tclock -s lcd 11:30am       # box-drawing seven-segment digits
tclock -z 3 --simple        # big digits, shrunk if the terminal is too small
tclock --noinput -a tr      # unattended clock in a pane: keys ignored, Ctrl-C quits
tclock -f hh:mm -b -s lcd   # bedside-clock look: hours and minutes, blinking colon
tclock -o +25m              # just the timer, no clock
tclock --bg white -s dots   # dark digits on a white screen
tclock +2d                  # two days, shown as 48:00:00
tclock -r --simple -01:30:00  # random color, 1h30m timer
```

### Anchors

The display can sit at any of nine points on the screen. `-a` takes the short
name or a long alias. While it runs, the number keys jump straight to a spot
(laid out like a numeric keypad) and the arrow keys move it one step at a time:

| `-a` name | key | position     | `-a` name | key | position     | `-a` name | key | position     |
| --------- | --- | ------------ | --------- | --- | ------------ | --------- | --- | ------------ |
| `tl`      | 7   | top-left     | `tc`      | 8   | top          | `tr`      | 9   | top-right    |
| `ml`      | 4   | left         | `c`       | 5   | **center**   | `mr`      | 6   | right        |
| `bl`      | 1   | bottom-left  | `bc`      | 2   | bottom       | `br`      | 3   | bottom-right |

Long aliases also work, e.g. `-a top-left`, `-a bottom`, `-a center`.

Top and bottom anchors reach the very top and bottom rows of the terminal. Left
and right anchors keep one column of margin from the side. With a bottom anchor,
the "? help" reminder shows in the top-left corner instead of the bottom-left.

### Behavior

- The countdown is plain `HH:MM:SS`; add `-T` (or `--use-t`) for `T-HH:MM:SS`. In a
  terminal narrower than about 70 columns the `T-` is dropped automatically so
  the digits still fit.
- If an absolute target has already passed today, the countdown aims for the
  same time tomorrow.
- A relative target (`+25m`) stops at `00:00:00` and shows "time's up!".
- The display is centered by default and redraws on resize.
- Hour digits are trimmed to their ink, so the clock lines up with its anchor
  even when the hour starts with a `1` (`--mono` turns this off). Minutes and
  seconds keep a fixed width, so the display doesn't shift every second; it
  can move a little when the hour changes.
- If the chosen size doesn't fit the terminal, tclock draws the largest size
  that does, and goes back up when the window grows. `+` and `-` step from the
  size on screen.

## Styles

![tclock's eleven digit styles, each showing 12:34](docs/styles.svg)

`-s` picks how the digits are drawn. While tclock runs, `s` steps to the next
style and `S` (Shift-s) to the previous one. `--styles` lists them.

| Style     | Looks like                                                   |
| --------- | ------------------------------------------------------------ |
| `block`   | big full-block digits, 5 rows tall (default)                 |
| `small`   | the same shapes in half blocks, 3 rows tall                  |
| `hash`    | the block shapes drawn with `#`, plain ASCII                 |
| `shadow`  | the block shapes with a dim `░` drop shadow                  |
| `dots`    | a dot-matrix display: lit `●` dots on a grid of dim `·` ones |
| `led`     | the same dot matrix with only the lit dots                   |
| `braille` | smoother, finer digits in braille dots, 3 rows tall          |
| `outline` | the block shapes traced with rounded box-drawing lines       |
| `double`  | the same outline in double lines (`╔═╗`)                     |
| `seg`     | seven-segment digits from `_` and `\|`, plain ASCII          |
| `lcd`     | seven-segment digits from heavy box-drawing lines            |

```
small
    ██  ▄▄  ▀▀▀▀██  ▀▀▀▀██
    ██  ▄▄  ██▀▀▀▀  ▀▀▀▀██
    ▀▀      ▀▀▀▀▀▀  ▀▀▀▀▀▀

hash
    ##      ######  ######
    ##  ##      ##      ##
    ##      ######  ######
    ##  ##  ##          ##
    ##      ######  ######

shadow
    ██      ██████  ██████
    ██░ ██   ░░░██░  ░░░██░
    ██░  ░░ ██████░ ██████░
    ██░ ██  ██░░░░░  ░░░██░
    ██░  ░░ ██████  ██████░
     ░░      ░░░░░░  ░░░░░░

dots
· · ●  ·  ● ● ●  ● ● ●
· · ●  ●  · · ●  · · ●
· · ●  ·  ● ● ●  ● ● ●
· · ●  ●  ● · ·  · · ●
· · ●  ·  ● ● ●  ● ● ●

led
    ●     ● ● ●  ● ● ●
    ●  ●      ●      ●
    ●     ● ● ●  ● ● ●
    ●  ●  ●          ●
    ●     ● ● ●  ● ● ●

braille
⠠⢾⡇  ⣤ ⠾⠛⠛⣷ ⠾⠛⠛⣷
 ⢸⡇    ⣠⡶⠞⠋  ⠶⠶⣏
⢠⣼⣧⡄ ⠛ ⣿⣤⣤⣤ ⢶⣤⣤⡿

outline
    ╭─╮     ╭─────╮ ╭─────╮
    │ │ ╭─╮ ╰───╮ │ ╰───╮ │
    │ │ ╰─╯ ╭───╯ │ ╭───╯ │
    │ │ ╭─╮ │ ╭───╯ ╰───╮ │
    │ │ ╰─╯ │ ╰───╮ ╭───╯ │
    ╰─╯     ╰─────╯ ╰─────╯

double
    ╔═╗     ╔═════╗ ╔═════╗
    ║ ║ ╔═╗ ╚═══╗ ║ ╚═══╗ ║
    ║ ║ ╚═╝ ╔═══╝ ║ ╔═══╝ ║
    ║ ║ ╔═╗ ║ ╔═══╝ ╚═══╗ ║
    ║ ║ ╚═╝ ║ ╚═══╗ ╔═══╝ ║
    ╚═╝     ╚═════╝ ╚═════╝

seg
        __   __
   | .  __|  __|
   | . |__   __|

lcd
   ╻   ╺━━┓ ╺━━┓
   ┃ ╏ ┏━━┛  ━━┫
   ╹   ┗━━╸ ╺━━┛
```

If your terminal's font draws box-drawing characters with gaps, try `block`,
`small`, `shadow` or `hash`. `hash` and `seg` need nothing beyond ASCII.
`braille` and `dots` depend on the font having those characters, and look
best in fonts that draw them at full cell width.

## Colors

![Six tclock examples: cyan outline digits on a dark terminal, white shadow digits on teal, orange shadow digits on navy, black double-line digits on white, yellow lcd digits on purple, and a lavender braille countdown on indigo](docs/colors.svg)

23 colors are available: `cyan green yellow red magenta blue white orange pink
purple lime teal aqua gold coral salmon sky mint lavender indigo brown gray
black`.

They use fixed 256-color palette entries, so your terminal theme can't remap
them (ANSI "cyan" is often something else in custom themes). To add one, put a
name and a 256-color index in the `X256` table at the top of the script.

`-c` and `--bg` also take any color as hex or RGB: `#ff8800`, `ff8800`, `#f80`,
`rgb(255, 136, 0)` or `255,136,0`. tclock draws it in the closest form your
terminal supports:

- **24-bit color** (the terminal sets `COLORTERM=truecolor` or `24bit`, as
  iTerm2, kitty, WezTerm, Alacritty and recent GNOME terminals do): exactly.
- **256 colors** (Terminal.app, most others): the nearest palette entry.
- **8 colors**: the nearest basic ANSI color.

The rest of the interface (the `until` line, AM/PM, `? help`, the help screen,
"time's up!") is drawn in the digit color too, the labels in a dimmer shade.

`r` picks a random color from the named ones, black and white included. It
never repeats the current color, and with a background set it never picks the
background's own color. `c` and `r` start from the named colors even when you
gave a hex color.

### Backgrounds

`--bg COLOR` fills the whole screen with one of the same colors. The digits
only change color when they would be the background's own color, so any two
different colors work together (white on cyan, cyan on white):

- If you don't give `-c` and the background is cyan (the default digit color),
  the digits use the color that stands out most. A `-c` you give is always used
  as given, even if it matches the background.
- `c` and `r` skip only the background's own color.
- `C` and `R` change the background while tclock runs (`C` includes "none", the
  terminal's own). If the new background is the digits' own color, they switch
  to the color that stands out most.
- "The same color" means the same named color, or a hex color close enough to
  look identical (`#ff8800` on `orange`).
- The `until` line, AM/PM and the `? help` reminder get a muted shade of the
  digit color that still meets 4.5:1 (or the digits' own contrast, if that is
  lower). The shadow and unlit dots fade the digit color toward the background,
  but never below 1.6:1.
- On a light background, `black` is true black. Without `--bg` it is a gray,
  so it shows on dark terminals.

The contrast handling needs a 256-color or 24-bit terminal. With 8 colors, the
nearest basic ANSI background is used and dim text falls back to the
terminal's dim attribute.

## Documentation

The images in this README are generated from tclock itself:
`python3 docs/gen_demo.py` and `python3 docs/gen_gallery.py`.

`man tclock` after installing, or `man -l man/tclock.1` from the repo.
