PREFIX ?= $(HOME)/.local
PYTHON ?= python3
SHARE = $(DESTDIR)$(PREFIX)/share
BASH_COMPLETION = $(SHARE)/bash-completion/completions/tclock
ZSH_COMPLETION = $(SHARE)/zsh/site-functions/_tclock
FISH_COMPLETION = $(SHARE)/fish/vendor_completions.d/tclock.fish

install: install-bin install-completions

# the script and the man page
install-bin:
	mkdir -p $(DESTDIR)$(PREFIX)/bin $(SHARE)/man/man1
	install -m755 tclock.py $(DESTDIR)$(PREFIX)/bin/tclock
	install -m644 man/tclock.1 $(SHARE)/man/man1/tclock.1

# tab completion for bash, zsh and fish, made by tclock itself
install-completions:
	mkdir -p $(dir $(BASH_COMPLETION)) $(dir $(ZSH_COMPLETION)) $(dir $(FISH_COMPLETION))
	$(PYTHON) tclock.py --completions bash > $(BASH_COMPLETION)
	$(PYTHON) tclock.py --completions zsh > $(ZSH_COMPLETION)
	$(PYTHON) tclock.py --completions fish > $(FISH_COMPLETION)

uninstall:
	rm -f $(DESTDIR)$(PREFIX)/bin/tclock $(SHARE)/man/man1/tclock.1
	rm -f $(BASH_COMPLETION) $(ZSH_COMPLETION) $(FISH_COMPLETION)

.PHONY: install install-bin install-completions uninstall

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
