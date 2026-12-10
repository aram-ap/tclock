# tclock

A [tty-clock](https://github.com/xorg62/tty-clock)-style terminal clock with an
optional countdown underneath. The current time is shown in big block digits,
and if you give it a target time, a second set of digits below counts down to
it. Run it with no arguments for just the clock.

```
██████  ██████      ██████  ██████      ██████  ██████
██  ██  ██  ██  ██      ██  ██  ██  ██  ██  ██  ██  ██
██  ██  ██████      ██████  ██  ██      ██  ██  ██  ██
██  ██  ██  ██  ██      ██  ██  ██  ██  ██  ██  ██  ██
██████  ██████      ██████  ██████      ██████  ██████

        until 11:30:00

██████  ██████      ██████  ██████      ██████  ██████
██  ██      ██  ██  ██  ██  ██  ██  ██  ██  ██  ██  ██
██  ██  ██████      ██  ██  ██  ██      ██  ██  ██  ██
██  ██      ██  ██  ██  ██  ██  ██  ██  ██  ██  ██  ██
██████  ██████      ██████  ██████      ██████  ██████
```

## Install

Requires Python 3 (standard library only, uses `curses`) and a terminal with
Unicode block characters. 256 colors are recommended.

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

> **Work in progress:** not yet published to PyPI. Install from GitHub meanwhile.

```sh
pipx install tclock-cli                                # once published
pipx install git+https://github.com/aram-ap/tclock.git   # works today
```

The command is still `tclock`. The PyPI name is `tclock-cli` because `tclock`
is taken by an unrelated project. pipx doesn't install the man page, so use
`tclock -h`.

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
tclock [-12|-24] [-c COLOR] [-a ANCHOR] [TARGET]
tclock -l | -h | -v
```

| Target (optional) | Meaning                                  |
| --------------- | ------------------------------------------ |
| `11:30am`, `5pm`| 12-hour time                               |
| `17:00`, `17:00:30` | 24-hour time                           |
| `+90m`, `+1h30m`, `+45s` | that long from now                |

| Option     | Meaning                                         |
| ---------- | ----------------------------------------------- |
| `-12`      | 12-hour display with AM/PM (`-t` is an alias)   |
| `-24`      | 24-hour display (the default)                   |
| `-c COLOR` | color name (default `cyan`)                     |
| `-a ANCHOR`| screen position, see below (default `c`)       |
| `-l`       | list color names and exit                       |
| `-h`       | show help                                       |
| `-v`       | show version                                    |

Keys while running: `q` (or Esc) quits, `c` cycles colors, `t` toggles 12h/24h, and `1`-`9` move the display (laid out like a numpad).

### Examples

```sh
tclock                      # just the clock, no countdown
tclock 11:30am              # at 8:30am the countdown reads 03:00:00
tclock -a br                # clock in the bottom-right corner
tclock -12 -c orange 17:00  # 12-hour clock, orange, count down to 5pm
tclock +25m                 # pomodoro-style timer
```

### Anchors

The display can sit at any of nine points on the screen. `-a` takes the short
name or a long alias, and the number keys move it while it runs (laid out like
a numeric keypad):

| `-a` name | key | position     | `-a` name | key | position     | `-a` name | key | position     |
| --------- | --- | ------------ | --------- | --- | ------------ | --------- | --- | ------------ |
| `tl`      | 7   | top-left     | `tc`      | 8   | top          | `tr`      | 9   | top-right    |
| `ml`      | 4   | left         | `c`       | 5   | **center**   | `mr`      | 6   | right        |
| `bl`      | 1   | bottom-left  | `bc`      | 2   | bottom       | `br`      | 3   | bottom-right |

Long aliases also work, e.g. `-a top-left`, `-a bottom`, `-a center`.

### Behavior

- If an absolute target has already passed today, the countdown aims for the
  same time tomorrow.
- A relative target (`+25m`) stops at `00:00:00` and shows "time's up!".
- The display is centered by default and redraws on resize.

## Colors

23 colors are available: `cyan green yellow red magenta blue white orange pink
purple lime teal aqua gold coral salmon sky mint lavender indigo brown gray
black`.

They use fixed 256-color palette entries, so your terminal theme can't remap
them (ANSI "cyan" is often something else in custom themes). On terminals with
fewer than 256 colors, tclock falls back to the basic ANSI colors. To add one,
put a name and a 256-color index in the `X256` table at the top of the script.

## Documentation

`man tclock` after installing, or `man -l man/tclock.1` from the repo.
