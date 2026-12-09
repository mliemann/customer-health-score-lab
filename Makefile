# Optional convenience wrapper; `python scripts/check.py` works everywhere without make.
PY ?= python

.PHONY: check demo hooks
check:
	$(PY) scripts/check.py
demo:
	$(PY) -m healthlab demo
hooks:
	$(PY) tools/install_git_hooks.py
