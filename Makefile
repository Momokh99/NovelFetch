# ==============================================================================
# NovelFetch development Makefile
# ==============================================================================

.DEFAULT_GOAL := help
# Override on the command line when the interpreter on PATH is not the one
# carrying Kivy (e.g. `make setup-android PYTHON=/usr/bin/python3.14`).
PYTHON ?= python3
# Tool paths: use the repo's myenv when it exists (local development), else the
# tools installed on PATH (CI runs the same make targets from a plain venv).
TOOLBIN := $(if $(wildcard myenv/bin/ruff),./myenv/bin/,)
RUFF ?= $(TOOLBIN)ruff
MYPY ?= $(TOOLBIN)mypy
PYRIGHT ?= $(TOOLBIN)pyright

.PHONY: help setup setup-tui setup-android lint lint-fix format format-check run-tui run-kivy bump-release pkg pkg-publish

help:  ## Display this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n"} \
		/^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2 } \
		/^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) }' $(MAKEFILE_LIST)

##@ ────────────────────── Environment Setup

setup: setup-tui setup-android  ## Create both development environments
	@echo "✅ Development environments ready: myenv (TUI/tools), android_env (Kivy/tests)"

setup-tui:  ## Create myenv for the TUI and code-quality tools
	$(PYTHON) -m venv myenv
	./myenv/bin/pip install --upgrade pip
	./myenv/bin/pip install -r requirements.txt
	./myenv/bin/pip install ruff mypy pyright pre-commit build twine
	@echo "✅ TUI environment ready. Activate with: source myenv/bin/activate"

setup-android:  ## Create android_env with system Kivy and GUI/UI test tools
	@if /usr/bin/python3 -c 'import kivy' 2>/dev/null; then \
		PYBIN=/usr/bin/python3; \
	elif $(PYTHON) -c 'import kivy' 2>/dev/null; then \
		PYBIN="$(PYTHON)"; \
	else \
		echo "⚠️  no interpreter with kivy is importable; falling back to $(PYTHON)" >&2; \
		PYBIN="$(PYTHON)"; \
	fi; \
	"$$PYBIN" -m venv --system-site-packages android_env; \
	./android_env/bin/pip install --upgrade pip; \
	./android_env/bin/pip install -r gui/requirements.txt; \
	./android_env/bin/pip install watchdog; \
	echo "✅ GUI environment ready. Activate with: source android_env/bin/activate"; \
	echo "   interpreter: $$PYBIN"; \
	./android_env/bin/python -c 'import kivy; print("   Kivy:        ", kivy.__version__); print("   Kivy source: ", kivy.__file__)'

##@ ────────────────────── Linting & Formatting

lint:  ## Run Ruff, repo checks, mypy, and Pyright
	$(RUFF) check .
	$(PYTHON) packaging/check_repo.py
	$(PYTHON) packaging/check_android_deps.py
	$(MYPY) gui/ sources/ --ignore-missing-imports
	$(PYRIGHT)

lint-fix:  ## Auto-fix lint issues
	$(RUFF) check --fix .

format:  ## Format code (ruff format + import sorting)
	$(RUFF) format .
	$(RUFF) check --fix --select I .

format-check:  ## Check formatting without modifying
	$(RUFF) format --check .
	$(RUFF) check --select I . --diff

##@ ────────────────────── Desktop Development

run-tui:  ## Run the Textual TUI app using myenv
	./myenv/bin/python main.py tui

run-kivy:  ## Run the KivyMD GUI app using android_env
	./android_env/bin/python main.py gui

##@ ────────────────────── Android Build

android-debug:  ## Build debug APK
	buildozer android debug

android-release:  ## Build release APK
	buildozer android release

android-deploy:  ## Deploy to connected device
	buildozer android debug deploy run

android-logcat:  ## Show device logcat
	buildozer android logcat

android-clean:  ## Clean buildozer build artifacts
	buildozer android clean

##@ ────────────────────── Code Quality

pre-commit-install:  ## Install pre-commit hooks
	./myenv/bin/pre-commit install

pre-commit-run:  ## Run pre-commit on all files
	./myenv/bin/pre-commit run --all-files

##@ ────────────────────── Releasing

bump-release:  ## Bump version in pyproject.toml and buildozer.spec (usage: make bump-release VERSION=2.1.0)
	./myenv/bin/python packaging/release.py --bump $(VERSION)

# Targets are named pkg*, not build/dist: setuptools creates directories with
# both names, and a target whose name is an existing directory is treated as
# already up to date and silently does nothing.
pkg:  ## Build the wheel + sdist into dist/
	rm -rf dist/
	./myenv/bin/python -m build
	./myenv/bin/python -m twine check dist/*

pkg-publish: pkg  ## Upload dist/* to PyPI (needs TWINE_USERNAME/TWINE_PASSWORD or ~/.pypirc)
	./myenv/bin/python -m twine upload dist/*

##@ ────────────────────── Cleanup

clean:  ## Remove build artifacts and caches
	rm -rf build/ dist/ *.egg-info/
	rm -rf .ruff_cache/ .mypy_cache/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
