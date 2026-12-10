PREFIX ?= $(HOME)/.local

install:
	install -Dm755 tclock $(DESTDIR)$(PREFIX)/bin/tclock
	install -Dm644 man/tclock.1 $(DESTDIR)$(PREFIX)/share/man/man1/tclock.1

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/tclock $(DESTDIR)$(PREFIX)/share/man/man1/tclock.1

.PHONY: install uninstall
