PYTHON ?= python3
TOOL := bin/ociduet

.PHONY: lint test integration check offline-reader compare

lint:
	$(PYTHON) -m py_compile $(TOOL) tests/*.py
	$(PYTHON) $(TOOL) --version
	$(PYTHON) $(TOOL) --help >/dev/null

test:
	$(PYTHON) -m unittest discover -s tests -v

integration:
	$(PYTHON) tests/integration.py

offline-reader:
	$(PYTHON) tests/offline.py

compare:
	$(PYTHON) tests/compare_skopeo.py

check: lint test integration
