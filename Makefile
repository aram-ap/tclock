PREFIX ?= $(HOME)/.local

install:
	mkdir -p $(DESTDIR)$(PREFIX)/bin $(DESTDIR)$(PREFIX)/share/man/man1
	install -m755 tclock $(DESTDIR)$(PREFIX)/bin/tclock
	install -m644 man/tclock.1 $(DESTDIR)$(PREFIX)/share/man/man1/tclock.1

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/tclock $(DESTDIR)$(PREFIX)/share/man/man1/tclock.1

.PHONY: install uninstall
