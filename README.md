# tclock

A [tty-clock](https://github.com/xorg62/tty-clock)-style terminal clock with an
optional countdown underneath. The current time is shown in big block digits,
and if you give it a target time, a second set of digits below counts down to
it. Run it with no arguments for just the clock.

![tclock showing the time 08:30:00 with a 03:00:00 countdown to 11:30:00](docs/demo.svg)

## A look

![tclock's 27 digit styles, each showing 12:34](docs/styles.svg)

27 digit styles, from block and braille to split-flap cards, a word clock
and FIGlet fonts (`-s`, see [Styles](#styles)).

![Six tclock examples: cyan outline digits on a dark terminal, white dots on red, orange shadow digits on navy, black double-line digits on white, yellow lcd digits on purple, and a lavender braille countdown on indigo](docs/colors.svg)

Any color for the digits and the background, kept readable together
(`-c` and `--bg`, see [Colors](#colors)).

![tclock's background effects running: gradient, flow, rainbow, matrix, tubes, stars, fire and dvd](docs/backgrounds.gif)

![tclock's cava background effect: bars of sound behind white digits, and in the rainbow with the synthwave theme](docs/cava.svg)

Nine animated backgrounds, from gradients to falling code and fire, and
[cava](https://github.com/karlstav/cava)'s audio bars dancing to whatever's
playing, with their own colors, gaps, direction and peaks (`-B`, `--cava`, see
[Background effects](#background-effects)).

![tclock's color effects running: gradient and rainbow on the block, 3d and smooth styles](docs/effects.gif)

Color effects on the digits (`-e`, see [Effects](#effects)).

![Every tclock theme](themes/images/all.svg)

45 themes from popular color schemes, like Dracula, Nord, Catppuccin and
Tokyo Night, some with their own style and effects, and ten that put cava's
audio bars behind the clock (`--theme`, see [Themes](#themes)).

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

This installs the script to `$PREFIX/bin`, the man page to
`$PREFIX/share/man/man1`, and tab completion for bash, zsh and fish under
`$PREFIX/share`. Make sure `$PREFIX/bin` is on your `PATH`. `make uninstall`
removes them all. You can also run it in place with `./tclock ...`.

### Tab completion

tclock completes its options in bash, zsh and fish, and the values after them:
themes, styles, colors, effects, positions and so on. The AUR package, the
`.deb` and `make install` set it up for you (bash needs the `bash-completion`
package, which most systems have).

Homebrew installs the completion files too, but your shell has to be told to
look in Homebrew's folders, once for everything you install with it. See
[Homebrew's shell completion guide](https://docs.brew.sh/Shell-Completion);
in short, for zsh put this in `~/.zshrc` before `compinit` runs (before
oh-my-zsh or a similar framework is loaded):

```sh
FPATH="$(brew --prefix)/share/zsh/site-functions:$FPATH"
```

and for fish, in `~/.config/fish/config.fish`:

```fish
set -a fish_complete_path (brew --prefix)/share/fish/vendor_completions.d
```

Homebrew's fish loads them already. For bash, Homebrew's `bash-completion@2`
loads them.

With pip, pipx, Snap or Flatpak, add one line to your shell's config instead:

```sh
eval "$(tclock --completions bash)"    # ~/.bashrc
eval "$(tclock --completions zsh)"     # ~/.zshrc, after compinit
tclock --completions fish | source     # ~/.config/fish/config.fish
```

The script comes from tclock itself, so it always matches the version you
have, new themes and styles included.

## Usage

```
tclock [-12|-24] [-f FORMAT] [-b] [-c COLOR|-r] [--bg COLOR] [-e EFFECT] [-B EFFECT] [-V N]
       [-s STYLE] [-z SIZE] [-a ANCHOR] [--halign H] [--valign V] [-A ALIGN] [-o] [--simple] [--media] [--noinput] [--mono] [-T] [TARGET]
tclock --print | --watch [-12|-24] [-f FORMAT] [-o] [--simple] [-T]
                         [-s STYLE [-z SIZE] [-c COLOR|-r] [--bg COLOR] [-e EFFECT] [-A ALIGN]] [TARGET]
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
| `-24`      | 24-hour display. Without `-12` or `-24`, tclock uses the form your system shows the time in: macOS's 24-hour time setting (else its region), the KDE Plasma clock's 12/24-hour setting, GNOME's clock format, or else your locale's time format (`LC_TIME`; en_US is 12-hour, en_GB 24-hour) |
| `-f FORMAT`, `--format FORMAT` | `hh:mm:ss` (the default) or `hh:mm`, for the clock, the countdown and the `until` line. An `hh:mm` countdown rounds up to the minute, so it reaches `00:00` right at the target |
| `-b`, `--blink` | blink the seconds colon once a second (in `hh:mm`, the only colon), on for the first half of each second |
| `-c COLOR` | digit color: a name (default `cyan`), `#rrggbb`, `#rgb` or `rgb(r, g, b)`. See [Colors](#colors) |
| `-r`       | start with a random color (a later `-c` overrides it) |
| `--bg COLOR` | fill the screen with a background color, in the same forms as `-c`, or `clear` (also `none` or `transparent`) for none: the terminal's own background shows through, also in place of a theme's. See [Backgrounds](#backgrounds) |
| `--theme NAME` | a color theme: the colors of a popular color scheme, and for some a digit style and effects. Any of `-c`, `-r`, `--bg`, `-s`, `-e`, `-B` and `-V` given too replaces that part of it. See [Themes](#themes) |
| `--useterm` | use the terminal's own text color and background, also over a theme's (its style and effects stay). `-c` and `--bg` still apply |
| `-e EFFECT`, `--effect EFFECT` | color effect: `none` (the default), `gradient` or `rainbow`. See [Effects](#effects) |
| `-B EFFECT`, `--bg-effect EFFECT` | background effect: `none` (the default), `gradient`, `flow`, `rainbow`, `matrix`, `tubes`, `stars`, `fire`, `dvd` or `cava` (needs [cava](https://github.com/karlstav/cava) installed). See [Background effects](#background-effects) |
| `-V N`, `--vivid N` | how much color the effects use, from 0 to 100 (default 50). Above 50, the effects may also trade some contrast for color, down to 2:1. See [Background effects](#background-effects) |
| `--cava SETTINGS` | how `-B cava` draws, as settings separated by commas: `bars=N` or `auto` (how many bars; `auto` makes them one column wide), `gap=N` (empty columns between bars, default 1, 0 for none; every bar is the same width, and columns left over are split between the sides), `dir=up`, `down` or `center` (which way they grow), `sens=N` or `auto` (how tall, as a percentage; `auto` lets cava adjust), `smooth=0-100` (default 50), `fx=shade`, `rainbow`, `gradient`, `fire` or `solid` (how they're colored; by default shaded, or the rainbow with `-e rainbow`), `color=COLOR` or `COLOR+COLOR` (the bar color, and a second for the top of a gradient), `peaks=on` (a cap at each bar's recent peak that falls slowly). For example `--cava fx=gradient,color=purple+cyan,peaks=on`. See [Background effects](#background-effects) |
| `--fps N` | the most frames a second tclock draws, 1 or more (default 60, no upper limit; how fast it really goes depends on your terminal and computer). `-B cava` draws at this rate (and asks cava for it); the other effects move 10 times a second, so `--fps` can only slow them down. Keys are handled right away whatever the rate |
| `-o`, `--countdown-only` | show only the countdown (and its `until` line), not the clock. Needs a target |
| `-s STYLE` | digit style, see [Styles](#styles) (default `block`) |
| `-z SIZE`, `--size SIZE` | digit size from 1 (the default) to 8; shrinks to fit the terminal. The FIGlet styles have one size |
| `-a ANCHOR`| screen position, see below (default `c`)       |
| `--offset X[,Y]` | move the display X columns right and Y rows down from its position (negative: left / up), e.g. `--offset -10,2`; it stops at the terminal's edges. Shift+arrow keys nudge it while running |
| `--halign H` | horizontal screen position on its own: `left`, `center` or `right`. Overrides only that half of `-a` |
| `--valign V` | vertical screen position on its own: `top`, `middle` or `bottom`. Overrides only that half of `-a`, so `-a br --valign top` is top-right |
| `-A ALIGN`, `--align ALIGN` | how the lines line up within the display: `left`, `center` (the default) or `right`. The clock, the labels and the countdown then share a left or right edge. Works with `--print -s` too |
| `--simple` | no extras: just the clock, plus the countdown if you give a target. No `until` label, `? help` reminder or "time's up!" |
| `--media` | show the playing track under the clock: a play or pause icon, then `Title · Artist`, and elapsed / total time. On a wide terminal the time sits on the same line. Title and artist stay in a fixed-width window and slide in place when they are too long. A paused player keeps its last track; the lines hide only when no player is open. `m` toggles this while tclock runs. On Linux it reads MPRIS players (Spotify, browsers, VLC and similar); on macOS, Music and Spotify. `--print` and `--watch` ignore it |
| `--nocava` | never run cava, even when it's installed: the `cava-` themes use a gradient background instead, `B` and Ctrl-R skip the cava background, and `-B cava` is an error (`--no-cava` works too) |
| `--noinput` | ignore the keyboard: no keys work and there's no `?` help or reminder. Quit with Ctrl-C. Handy for a clock in a status pane or on a shared screen |
| `--mono`   | give hour digits a fixed width (the old behavior). By default they're trimmed to their ink, so a leading `1` doesn't leave a blank gap that pushes the clock off its anchor |
| `-T`, `--use-t` | draw the countdown as `T-HH:MM:SS` (default is plain `HH:MM:SS`) |
| `--print` | print the time, and the countdown if you give a target, as one plain line and exit: `08:30:00  02:59:12 until 11:30:00`. Works without a terminal, for status bars and scripts. Uses `-12`, `-f`, `-o`, `--simple` and `-T`. With `-s`, it draws the big digits in that style instead, using `-z`, `-c`, `-r`, `--bg` and `-e` too: white unless you give `-c`, and in color only when printing to a terminal (or plain if `NO_COLOR` is set) |
| `--watch` | like `--print`, but a new line every second (every minute with `-f hh:mm`) until Ctrl-C. With `-s`, the digits are redrawn in place on a terminal, and separated by a blank line when piped |
| `-l`       | list color names and exit                       |
| `--styles` | list digit styles and exit                      |
| `--themes` | list themes and exit                            |
| `--completions SHELL` | print the tab completion script for `bash`, `zsh` or `fish` and exit. See [Tab completion](#tab-completion) |
| `-h`       | show help                                       |
| `-v`       | show version                                    |

Keys while running: `?` shows all the keys, with the current choice of each toggle in bold and underlined (`12h` / **24h**), a bar with the current settings and the `tclock` command that starts it just this way (a "? help" reminder shows for the first 5 seconds; in a small terminal the help wraps its long lines, puts the keys in two columns when the terminal is wide enough, and otherwise scrolls with the arrow keys, `j` / `k`, PgUp / PgDn and Home / End, saying how much more there is), `q` (or Esc, or Ctrl-D) quits, `c` cycles colors, `r` picks a random color, Ctrl-Z undoes the last change to the settings and Ctrl-Y redoes it (any change, as far back as 200; handy after a Ctrl-R you liked: Ctrl-R again, then Ctrl-Z to get it back). Because Ctrl-Z is the undo key, it doesn't suspend tclock, except with `--noinput`. Ctrl-R randomizes the look (style, colors, effects and vividness, always with readable digits; the size, position, alignment, format, 12h/24h, `T-` and what's shown stay), `C` steps through background colors (starting with none) and `R` picks a random one, `i` inverts the colors (swaps the digit and background colors; pressed again, it puts them back), `t` toggles 12h/24h, `T` toggles the `T-` before the countdown, `o` and `O` show or hide the clock and the countdown (one of them always stays), `f` toggles `hh:mm:ss`/`hh:mm`, `b` toggles the blinking seconds colon, `m` shows or hides the playing track (`--media`), `s` and `S` step to the next and previous digit style, `e` cycles the color effects, `B` cycles the background effects, `h` and `H` switch to the next and previous theme (its name shows at the bottom for a moment), `{` and `}` make the effects less or more vivid, `+` and `-` make the digits bigger or smaller (`=` and `_` work too), `1`-`9` move the display (laid out like a numpad), the arrow keys move it one step at a time, and Shift with an arrow key nudges it one row or column. Scrolling the mouse wheel does nothing (most terminals would otherwise send it as arrow keys and move the clock); select text with Shift-drag.

To keep a look you've set up with the keys, press `y`: it copies the command for what's on screen (for example `tclock -12 -c pink -B flow -s hash -z 2 -a tr +2h`) to the clipboard, and prints it again when you quit, in case your terminal doesn't allow clipboard access. Only the options that differ from the defaults are included, plus every setting you gave with `--cava` (so they keep applying when you switch themes). `Y` copies it with every setting spelled out instead: a theme's colors, style, effects and cava settings in place of `--theme` (for example `tclock -c '#ff7edb' --bg '#1a1426' -B cava -s double --cava 'fx=gradient,color=#ff7edb+#36f9f6,peaks=on'`), handy as a starting point for your own look.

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
tclock -s text -e rainbow   # the time as plain characters, in moving colors
tclock -B fire -s blocks    # shaded digits over flames
tclock -B dvd               # bounces around the screen like an old DVD player
tclock --media              # the clock, plus the playing track underneath
tclock --print -o 17:00     # one line for a script: 08:29:12 until 17:00:00
tclock --watch -f hh:mm     # a line every minute, for a status bar
tclock --print -s blocks    # the time in big digits, printed once into the scrollback
```

### Anchors

The display can sit at any of nine points on the screen. `-a` takes the short
name or a long alias. While it runs, the number keys jump straight to a spot
(laid out like a numeric keypad), the arrow keys move it one step at a time,
and Shift with an arrow key nudges it one row or column from there (up to the
edge of the terminal; picking an anchor again starts from its own place;
`--offset X,Y` starts it nudged, and `y` copies the nudge that way):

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
- `--media` (or `m`) adds a play or pause icon and `Title · Artist` under the
  clock, with the track's elapsed and total time. On a wide terminal the time
  sits on the same line; on a narrow one it goes underneath. The title is
  drawn in the digit color; the icon, artist and time are dimmer. Title and
  artist share a window of at least 32 columns, or as wide as the clock if
  that is wider, and never wider than the terminal. If they fit, they stay
  still; if not, they hold at the start, then slide left and wrap. Paused or
  stopped players keep showing the last track. The lines go away only when no
  player is open. `--simple` still hides them unless `--media` was given, or
  `m` turns them on.

## Styles

`-s` picks how the digits are drawn. While tclock runs, `s` steps to the next
style and `S` (Shift-s) to the previous one. `--styles` lists them.

In every style, the minutes and seconds keep a fixed width, so a changing
second never moves the rest of the display.

| Style     | Looks like                                                   |
| --------- | ------------------------------------------------------------ |
| `block`   | big full-block digits, 5 rows tall (default)                 |
| `small`   | the same shapes in half blocks, 3 rows tall                  |
| `hash`    | the block shapes drawn with `#`, plain ASCII                 |
| `shadow`  | the block shapes with a dim `░` drop shadow                  |
| `3d`      | the block shapes extruded back and up to the right, with solid, darker top and side faces |
| `smooth`  | the block shapes with their outer corners cut diagonally (`◢◣`) |
| `crt`     | the block shapes in scanlines, like an old monitor           |
| `dots`    | a dot-matrix display: lit `●` dots on a grid of dim `·` ones |
| `led`     | the same dot matrix with only the lit dots                   |
| `binary`  | a binary clock: each digit a column of 4 dots, 8 at the top  |
| `braille` | smoother, finer digits in braille dots, 3 rows tall          |
| `sextant` | the same fine digits in 2x3 block characters, 4 rows tall. Needs a font with Unicode 13's "legacy computing" blocks, so `s` and `S` skip it |
| `outline` | the block shapes traced with rounded box-drawing lines       |
| `double`  | the same outline in double lines (`╔═╗`)                     |
| `seg`     | seven-segment digits from `_` and `\|`, plain ASCII          |
| `lcd`     | seven-segment digits from heavy box-drawing lines            |
| `flip`    | a split-flap display: each digit on a card with a fold across the middle; when a digit changes, its card is caught mid-turn for a moment |
| `words`   | a word clock: "IT'S TWENTY PAST EIGHT", to the nearest five minutes. The countdown stays in digits |
| `scramble` | the block shapes filled with random letters, digits and symbols, new every frame |
| `ascii`   | FIGlet's "standard" font, plain ASCII                        |
| `mini`    | FIGlet's "mini" font, 3 rows tall, plain ASCII               |
| `slant`   | FIGlet's "slant" font, plain ASCII                           |
| `ansi`    | FIGlet's "ANSI Shadow" font, blocks with a box-drawing shadow |
| `alligator` | FIGlet's "alligator" texture (`:+:`, `+#+`), plain ASCII   |
| `3d-ascii` | FIGlet's "3D-ASCII" font, plain ASCII                       |
| `blocks`  | soft-edged digits shaded with `░▒▓█`, with a floor shadow    |
| `text`    | the time as plain characters, one row tall                   |

The six FIGlet styles, `blocks` and `text` are drawn at one size; `+` and `-` don't
change them. For plain text outside the full-screen display (a status bar, a
script), see `--print` and `--watch`, which also print any style with `-s`.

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

3d
     ▓▓▓         ▓▓▓▓▓▓▓   ▓▓▓▓▓▓▓
    ██▓▓   ▓▓▓  ██████▓▓  ██████▓▓
    ██▓▓  ██     ▓▓▓██▓▓   ▓▓▓██▓▓
    ██▓▓   ▓▓▓  ██████    ██████▓▓
    ██▓▓  ██    ██▓▓▓▓▓▓   ▓▓▓██▓▓
    ██          ██████    ██████

smooth
    ██      █████◣  █████◣
    ██  ██      ██      ██
    ██      ◢████◤  ██████
    ██  ██  ██          ██
    ██      ◥█████  █████◤

crt
    ▀▀      ▀▀▀▀▀▀  ▀▀▀▀▀▀
    ▀▀  ▀▀      ▀▀      ▀▀
    ▀▀      ▀▀▀▀▀▀  ▀▀▀▀▀▀
    ▀▀  ▀▀  ▀▀          ▀▀
    ▀▀      ▀▀▀▀▀▀  ▀▀▀▀▀▀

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

binary
    ·     ·  ·
    ·     ·  ·
    ·     ●  ●
    ●     ·  ●

braille
    ⠠⢾⡇  ⣤ ⠾⠛⠛⣷ ⠾⠛⠛⣷
     ⢸⡇    ⣠⡶⠞⠋  ⠶⠶⣏
    ⢠⣼⣧⡄ ⠛ ⣿⣤⣤⣤ ⢶⣤⣤⡿

sextant
    🬞🬻▌  🬭 🬻🬎🬎🬺 🬻🬎🬎🬺
     ▐▌  🬂  🬭🬵🬝  🬭🬭🬝
     ▐▌  🬭 🬻🬆🬀   🬂🬂🬺
    🬦🬻🬺🬓 🬂 █🬹🬹🬹 🬬🬹🬹🬝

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

flip
    ╭──────────╮    ╭──────────╮ ╭──────────╮
    │   ▄██    │    │ ▄██████▄ │ │ ▄██████▄ │
    │  ▀▀██    │ ██ │ ▀▀    ██ │ │ ▀▀    ██ │
    │    ██    │    │   ▄▄▄██▀ │ │   ▄▄▄▄█▀ │
    ├╌╌╌╌╌╌╌╌╌╌┤    ├╌╌╌╌╌╌╌╌╌╌┤ ├╌╌╌╌╌╌╌╌╌╌┤
    │    ██    │    │ ▄██▀▀    │ │   ▀▀▀▀█▄ │
    │    ██    │ ██ │ ██       │ │ ▄▄    ██ │
    │  ██████  │    │ ████████ │ │ ▀██████▀ │
    ╰──────────╯    ╰──────────╯ ╰──────────╯

words
    ▀█▀ ▀█▀ █ █▀▀
     █   █    ▀▀█
    ▀▀▀  ▀    ▀▀▀
    ▀█▀ █   █ █▀▀ █▄ █ ▀█▀ █ █    █▀▀ ▀█▀ █ █ █▀▀
     █  █ █ █ █▀  █ ▀█  █   █  ▀▀ █▀   █  █ █ █▀
     ▀   ▀ ▀  ▀▀▀ ▀  ▀  ▀   ▀     ▀   ▀▀▀  ▀  ▀▀▀
    █▀█ █▀█ █▀▀ ▀█▀     █▀█ █▄ █ █▀▀
    █▀▀ █▀█ ▀▀█  █      █ █ █ ▀█ █▀
    ▀   ▀ ▀ ▀▀▀  ▀      ▀▀▀ ▀  ▀ ▀▀▀

scramble
    2i      )A0`Z]  tQ;-_$
    RX  n!      zZ      C}
    >l      .I$#$t  f"Qx<W
    }$  d=  Y`          g>
    M>      w=[F#V  hs-8q}

ascii
     _       ____     _____
    / |  _  |___ \   |___ /
    | | (_)   __) |    |_ \
    | |  _   / __/    ___) |
    |_| (_) |_____|  |____/

mini
          _    _
    /| o   )   _)
     | o  /_   _)

slant
       ___           ___        _____
      <  /    _     |__ \      |__  /
      / /    (_)    __/ /       /_ <
     / /    _      / __/      ___/ /
    /_/    (_)    /____/     /____/

ansi
     ██╗     ██████╗  ██████╗
    ███║ ██╗ ╚════██╗ ╚════██╗
    ╚██║ ╚═╝  █████╔╝  █████╔╝
     ██║ ██╗ ██╔═══╝   ╚═══██╗
     ██║ ╚═╝ ███████╗ ██████╔╝
     ╚═╝     ╚══════╝ ╚═════╝

alligator
      :::        ::::::::   ::::::::
    :+::+       :+:    :+: :+:    :+:
      +:+   +:+       +:+         +:+
      +#+           +#+       +#++:+
      +#+   +#+   +#+             +#+
      #+#        #+#       #+#    #+#
    #######     ##########  ########

3d-ascii
      _____             _______    ________
     / __  \    ___    /  ___  \  |\_____  \
    |\/_|\  \  |\__\  /__/|_/  /| \|____|\ /_
    \|/ \ \  \ \|__|  |__|//  / /       \|\  \
         \ \  \    ___    /  /_/__     __\_\  \
          \ \__\  |\__\  |\________\  |\_______\
           \|__|  \|__|   \|_______|  \|_______|

blocks
      ░▓█▒       ▒▓███▓░   ░▓███▓▒
    ▒▓███▒  ░░  ▓█▓  ▒██░  ▓▓░ ░██░
    ▒░ ██▒ ░██░      ▓█▓      ▒▓█▒
       ██▒         ▒██▒      ░▒▒█▓░
       ██▒       ▒██▒     ░▒▒   ▓█▓
       ██▒ ░██░ ▓███▓▓▓▓░  ▓█▓▓▓█▓░
       ░░░  ░░  ░░░░░░░░     ░░░░

text
    1:23
```

If your terminal's font draws box-drawing characters with gaps, try `block`,
`small`, `shadow` or `hash`. `hash`, `seg`, `ascii`, `mini`, `slant`,
`alligator` and `3d-ascii` need nothing beyond ASCII.
`braille` and `dots` depend on the font having those characters, and look
best in fonts that draw them at full cell width.

## Colors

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

### Effects

`-e` (or `e` while running) adds a color effect to the digits:

- `gradient`: each block of digits fades from the digit color at the top
  toward the background at the bottom, but never below 3:1 contrast. The fade
  is blended in OKLab, so its steps look even.
- `rainbow`: the hues sweep across the digits and drift slowly. Every hue
  shares one lightness, so none stands out: light and vivid on a dark
  terminal, and on a background whichever of lighter or darker keeps 3:1
  contrast with more color.

Labels and the help keep the plain digit color. Effects look smoothest on a
24-bit color terminal; on 256 colors the shades come in steps.

### Background effects

`-B` (or `B` while running) adds an effect behind or around the clock:

- `gradient`: two tints of the digit color, from corner to corner.
- `flow`: the same two tints in bands that drift slowly across the screen.
- `rainbow`: soft bands of every hue at one lightness, drifting.
- `matrix`: falling streams of characters in the digit color, or with `-e rainbow`
  in the same rainbow as the digits, column by column.
- `tubes`: pipes of random colors that grow across the screen, then start over.
- `stars`: a starfield, flying out from the middle of the screen.
- `fire`: flames along the bottom of the screen.
- `dvd`: the clock bounces around the screen, taking a new color at every edge.
- `cava`: bars of the sound that's playing, rising from the bottom of the
  screen, from [cava](https://github.com/karlstav/cava), the audio visualizer
  (only if it's installed: `B` and Ctrl-R skip it otherwise). The bars are
  shades of the digit color, or with `-e rainbow` the same rainbow as the
  digits. tclock runs cava in the background with its own settings (your cava
  config isn't used), at 60 frames a second (`--fps` changes it), and stops it
  when you switch the effect off or quit. `--cava` sets the number of bars,
  which way they grow (`up`, `down` or from the `center`), their sensitivity
  their smoothing, their colors and peak caps:
  `tclock -B cava --cava dir=center,fx=gradient,color=purple+cyan,peaks=on`.

![tclock's cava background effect: bars of sound behind white digits, and in the rainbow with the synthwave theme](docs/cava.svg)

The gradients are blended in [OKLab](https://bottosson.github.io/posts/oklab/),
so their steps look even and they don't go muddy in the middle. `-V` (or `{`
and `}` while running) sets how much color they use, from 0 (subtle) to 100
(rich); it affects the `-e rainbow` digits too. Up to 50 the digits keep 3:1
contrast; above it, the effects may trade some of it for color, down to 2:1. matrix, tubes
and stars keep clear of the clock. Behind the digits, gradients and fire are
softened wherever the digits would drop below 3:1 contrast, and cava's bars
below 4.5:1. The colored effects
assume a dark terminal unless you give `--bg`, and look best on a 24-bit color
terminal. `--print` and `--watch` ignore `-B`.

### Themes

`--theme NAME` sets the colors of a popular color scheme in one go, and for
some themes a digit style and background or color effects too.
`tclock --themes` lists them, and [themes/README.md](themes/README.md) shows
each one with what it sets.

```sh
tclock --theme dracula
tclock --theme matrix 5pm           # green over falling code, counting down to 5pm
tclock --theme nord -s dots         # nord with dot digits instead of its own style
tclock --theme kanagawa --useterm   # kanagawa's effects in your terminal's colors
tclock --theme cava-neon            # neon digits over cava's audio bars
```

Anything on the command line wins over the theme (`-c`, `-r`, `--bg`, `-s`,
`-e`, `-B`, `-V`), and `--cava` changes only the cava settings it names. `--bg clear` keeps the theme's colors and effects on your
terminal's own background (handy with a transparent terminal), and `--useterm`
keeps the terminal's own text color and background in place of the theme's. Themes never change the size, the format,
the position or alignment, `-T`, or what's shown. The `y` key and the command
in the `?` help name the theme, and then only what differs from it.

While tclock runs, `h` and `H` switch to the next and previous theme, and the
new theme's name shows at the bottom of the screen for a moment (at the top
when the clock sits at the bottom). A switch sets the whole theme: colors,
style and effects, or with `--useterm` only its style and effects. Settings
given with `--cava` stay on top of each theme's own cava settings (start with
`--cava dir=down` and every cava theme's bars hang from the top). Ctrl-Z goes
back to the look before it.

The themes: `dracula`, `nord`, `gruvbox`, `solarized-dark`, `solarized-light`, `catppuccin`, `catppuccin-latte`, `tokyo-night`, `one-dark`, `monokai`, `rose-pine`, `rose-pine-dawn`, `everforest`, `kanagawa`, `gruvbox-light`, `github-dark`, `github-light`, `ayu`, `night-owl`, `palenight`, `oxocarbon`, `nightfox`, `synthwave`, `matrix`, `inferno`, `deep-space`, `amber`, `arcade`, `screensaver`, `vaporwave`, `blueprint`, `paper`, `phosphor`, `lava`, `candy`, `cava-neon`, `cava-ember`, `cava-aurora`, `cava-mono`, `cava-wave`, `cava-ice`, `cava-sunset`, `cava-vapor`, `cava-forest`, `cava-retro`.

The `cava-` themes use `-B cava` with their own `--cava` settings (bar colors,
gaps, direction, peaks). They need cava installed; without it they fall back
to a gradient background, with a note at the bottom of the screen saying so
for a few seconds (`--nocava` leaves the note out). `-B cava` without cava is
an error.

### Backgrounds

`--bg COLOR` fills the whole screen with one of the same colors. The digits
only change color when they would be the background's own color, so any two
different colors work together (white on cyan, cyan on white):

- If you don't give `-c` and the background is cyan (the default digit color),
  the digits use the color that stands out most. A `-c` you give is always used
  as given, even if it matches the background.
- `c` and `r` skip only the background's own color.
- `C` and `R` change the background while tclock runs (`C` includes "none", the
  terminal's own). `i` swaps the digit and background colors; without a
  background, the digits turn black or white, whichever reads better on their
  old color. Pressing `i` again restores the colors from before. If the new background is the digits' own color, they switch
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
`python3 docs/gen_demo.py`, `python3 docs/gen_gallery.py` and
`python3 docs/gen_themes.py` (the theme images and themes/README.md).

`man tclock` after installing, or `man -l man/tclock.1` from the repo.
