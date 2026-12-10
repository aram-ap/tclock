# tclock

A [tty-clock](https://github.com/xorg62/tty-clock)-style terminal clock with a
countdown underneath. The current time is shown in big block digits, and below
it a second set of digits counts down to a time you choose.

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

```sh
paru -S tclock        # or: yay -S tclock
```

Or build it by hand from the [`PKGBUILD`](packaging/arch/PKGBUILD):

```sh
cd packaging/arch && makepkg -si
```

### Ubuntu / Debian

Download the `.deb` from the [latest release](https://github.com/aram-ap/tclock/releases/latest):

```sh
sudo apt install ./tclock_*_all.deb
```

To build it yourself: `make deb` (needs `dpkg-deb`), then install `dist/tclock_*_all.deb`.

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
tclock [-t] [-c COLOR] TARGET
tclock -l | -h | -v
```

| Target          | Meaning                                    |
| --------------- | ------------------------------------------ |
| `11:30am`, `5pm`| 12-hour time                               |
| `17:00`, `17:00:30` | 24-hour time                           |
| `+90m`, `+1h30m`, `+45s` | that long from now                |

| Option     | Meaning                                         |
| ---------- | ----------------------------------------------- |
| `-t`       | show the current time in 12-hour format         |
| `-c COLOR` | color name (default `cyan`)                     |
| `-l`       | list color names and exit                       |
| `-h`       | show help                                       |
| `-v`       | show version                                    |

Keys while running: `q` (or Esc) quits, `c` cycles colors.

### Examples

```sh
tclock 11:30am              # at 8:30am the countdown reads 03:00:00
tclock -t -c orange 17:00   # 12-hour clock, orange, count down to 5pm
tclock +25m                 # pomodoro-style timer
```

### Behavior

- If an absolute target has already passed today, the countdown aims for the
  same time tomorrow.
- A relative target (`+25m`) stops at `00:00:00` and shows "time's up!".
- The display is centered and redraws on resize.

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
