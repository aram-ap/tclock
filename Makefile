PREFIX ?= $(HOME)/.local

install:
	mkdir -p $(DESTDIR)$(PREFIX)/bin $(DESTDIR)$(PREFIX)/share/man/man1
	install -m755 tclock.py $(DESTDIR)$(PREFIX)/bin/tclock
	install -m644 man/tclock.1 $(DESTDIR)$(PREFIX)/share/man/man1/tclock.1

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/tclock $(DESTDIR)$(PREFIX)/share/man/man1/tclock.1

.PHONY: install uninstall

# Build a .deb into dist/ (needs dpkg-deb). Version is read from the script.
VERSION := $(shell sed -n 's/^VERSION = "\(.*\)"/\1/p' tclock.py)
deb:
	rm -rf build/deb
	$(MAKE) install DESTDIR=build/deb PREFIX=/usr
	install -Dm644 LICENSE build/deb/usr/share/doc/tclock/copyright
	gzip -9n build/deb/usr/share/man/man1/tclock.1
	mkdir -p build/deb/DEBIAN dist
	sed 's/@VERSION@/$(VERSION)/' packaging/debian/control > build/deb/DEBIAN/control
	dpkg-deb --root-owner-group --build build/deb dist/tclock_$(VERSION)_all.deb

clean:
	rm -rf build dist

.PHONY: deb clean
