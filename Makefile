.PHONY: build test test-ui check install

build:
	cargo build --release

# Interface tests run in an invisible display (see tests/headless.sh).
test: build
	cargo fmt --check
	cargo test
	$(MAKE) test-ui

test-ui: build
	tests/headless.sh /usr/bin/python3 tests/ui-smoke.py
	tests/headless.sh /usr/bin/python3 tests/settings-smoke.py
	tests/headless.sh /usr/bin/python3 tests/instance-smoke.py
	@if [ -f AT-NVI-Pt.pdf ] && [ -f NT-NVI-Pt.pdf ]; then \
		tests/headless.sh /usr/bin/python3 tests/bible-smoke.py; \
	else echo "bible-smoke: PDFs ausentes, teste ignorado"; fi

check: build
	target/release/rudra-rs --check

install: build
	/usr/bin/python3 install.py
