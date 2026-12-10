# tclock

A tty-clock style terminal clock with a countdown to a target time underneath.

    tclock 11:30am      # at 8:30am, countdown shows 03:00:00
    tclock +25m
    tclock -t -c orange 17:00

Requires Python 3 (curses). Install with `make install` (default `PREFIX=~/.local`), then `man tclock`.
