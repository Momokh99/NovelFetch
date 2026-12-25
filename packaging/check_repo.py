#!/usr/bin/env python3
"""Repository hygiene checks that Ruff and the type checkers cannot express.

Run from anywhere:

    python packaging/check_repo.py

Checks:

* Malformed ``# noqa`` directives. Ruff parses them as warnings and carries
  on; if the suppressed code is not enabled in the current selection (or the
  warning is buried), the directive silently stops suppressing anything.
* Stale references in live docs, workflows, and agent instructions:
  ``make <target>`` targets that no longer exist, package extras that are not
  declared in ``pyproject.toml``, references to the retired test suite, and
  pyright execution environments whose root directory is gone.
* Direct ``curl_cffi`` imports outside ``core/http_client.py``. Sources that
  import it themselves duplicate the Cloudflare-aware session, retry, and
  fallback logic instead of sharing ``BrowserSession`` / ``fetch_text``.
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SKIP_DIRS = {
    ".git",
    ".buildozer",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "android_env",
    "build",
    "dist",
    "myenv",
    "p4a-recipes",
}

_NOQA_DIRECTIVE = re.compile(r"#\s*noqa:[\t ]*(?P<rest>.*)$")
_VALID_NOQA = re.compile(
    r"(?P<codes>[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*)(?P<after>.*)$"
)

_LIVE_TEXT_GLOBS = (
    "README.md",
    "docs/RELEASING.md",
    ".github/workflows/*.yml",
    ".opencode/commands/*.md",
    ".opencode/agent/*.md",
)

_RETIRED_TEST_GLOBS = (
    "README.md",
    "docs/RELEASING.md",
    ".github/workflows/*.yml",
    ".opencode/commands/*.md",
    ".opencode/agent/*.md",
    ".pre-commit-config.yaml",
    "pyrightconfig.json",
)

_MAKE_REF = re.compile(r"\bmake\s+([A-Za-z][A-Za-z0-9_-]*)")
_MAKE_LINE_REF = re.compile(r"^\s*(?:run:\s*)?\$?\s*make\s+([A-Za-z][A-Za-z0-9_-]*)")
_EXTRA_REF = re.compile(r"(?:\bnovelfetch|\.)\[([A-Za-z0-9_-]+)\]")
_RETIRED_TEST_PATTERNS = (
    re.compile(r"\btests/"),
    re.compile(r"\bpytest\b"),
    re.compile(r"\bmake\s+test(?:-[A-Za-z0-9_-]+)?\b"),
)
_PYRIGHT_ROOT = re.compile(r'"root"\s*:\s*"([^"]+)"')
_CURL_CFFI_OWNER = Path("core/http_client.py")


def _python_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(ROOT.rglob("*.py")):
        if any(part in _SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        files.append(path)
    return files


def _live_files(globs: tuple[str, ...]) -> list[Path]:
    files: set[Path] = set()
    for pattern in globs:
        files.update(ROOT.glob(pattern))
    return sorted(p for p in files if p.is_file())


def check_noqa_directives() -> list[str]:
    """Reject ``# noqa: CODE; prose``-style malformed directives."""
    errors: list[str] = []
    for path in _python_files():
        source = path.read_text(errors="replace")
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type != tokenize.COMMENT:
                continue
            match = _NOQA_DIRECTIVE.search(token.string)
            if not match:
                continue
            rest = match.group("rest")
            valid = _VALID_NOQA.match(rest)
            # Ruff accepts prose after whitespace (e.g. ``F401  (reason)``),
            # but a punctuation mark glued to the code (``F401;`` or
            # ``F401:``) makes the whole directive invalid.
            if valid is None or valid.group("after").startswith((";", ":", ",", "-")):
                rel = path.relative_to(ROOT)
                errors.append(
                    f"{rel}:{token.start[0]}: malformed '# noqa' directive; "
                    "put a space or a comma before any explanatory note"
                )
    return errors


def check_transport_centralization() -> list[str]:
    """Only core/http_client.py may import curl_cffi directly."""
    errors: list[str] = []
    for path in _python_files():
        rel = path.relative_to(ROOT)
        if rel == _CURL_CFFI_OWNER:
            continue
        try:
            tree = ast.parse(path.read_text(errors="replace"), filename=str(rel))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            if any(m == "curl_cffi" or m.startswith("curl_cffi.") for m in modules):
                errors.append(
                    f"{rel}:{node.lineno}: imports curl_cffi directly; use "
                    "core.http_client.BrowserSession/fetch_text instead"
                )
    return errors


def _makefile_surface() -> tuple[set[str], list[str]]:
    targets: set[str] = set()
    phony: list[str] = []
    for line in (ROOT / "Makefile").read_text().splitlines():
        if not line or line.startswith(("\t", "#")):
            continue
        if line.startswith(".PHONY:"):
            phony.extend(line.split(":", 1)[1].split())
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+(?:\s+[A-Za-z0-9_.-]+)*):(?!=)", line)
        if match:
            targets.update(match.group(1).split())
    return targets, phony


def _declared_extras() -> set[str]:
    extras: set[str] = set()
    in_optional = False
    for line in (ROOT / "pyproject.toml").read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_optional = stripped == "[project.optional-dependencies]"
            continue
        if not in_optional:
            continue
        match = re.match(r"^([A-Za-z0-9_-]+)\s*=", line)
        if match:
            extras.add(match.group(1))
    return extras


def _make_refs(text: str) -> list[tuple[int, str]]:
    """Yield ``(line, target)`` from shell-looking ``make`` references only.

    Plain-English prose such as "make pip reject it" is not a command; live
    command references are either a line/run value starting with ``make`` or
    inline code inside backticks.
    """
    refs: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        match = _MAKE_LINE_REF.match(line)
        if match:
            refs.append((lineno, match.group(1)))
        for code in re.findall(r"`([^`]+)`", line):
            for match in _MAKE_REF.finditer(code):
                refs.append((lineno, match.group(1)))
    return refs


def check_stale_references() -> list[str]:
    """Check live docs/workflows/config against the repo's current surface."""
    errors: list[str] = []
    targets, phony = _makefile_surface()
    for target in phony:
        if target not in targets:
            errors.append(f"Makefile: .PHONY entry {target!r} has no rule")

    live_files = _live_files(_LIVE_TEXT_GLOBS) + [ROOT / "Makefile"]
    for path in live_files:
        rel = path.relative_to(ROOT)
        text = path.read_text(errors="replace")
        for lineno, target in _make_refs(text):
            if target not in targets:
                errors.append(
                    f"{rel}:{lineno}: references missing make target {target!r}"
                )

    extras = _declared_extras()
    for path in _live_files(_LIVE_TEXT_GLOBS):
        rel = path.relative_to(ROOT)
        text = path.read_text(errors="replace")
        for match in _EXTRA_REF.finditer(text):
            extra = match.group(1)
            if extra not in extras:
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{rel}:{line}: references undeclared extra {extra!r}")

    for path in _live_files(_RETIRED_TEST_GLOBS):
        rel = path.relative_to(ROOT)
        text = path.read_text(errors="replace")
        for pattern in _RETIRED_TEST_PATTERNS:
            match = pattern.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                errors.append(
                    f"{rel}:{line}: references the retired test suite "
                    f"({match.group(0)!r}); see ADR 0003"
                )

    pyright = ROOT / "pyrightconfig.json"
    if pyright.is_file():
        text = pyright.read_text(errors="replace")
        for match in _PYRIGHT_ROOT.finditer(text):
            root = match.group(1)
            if not (ROOT / root).exists():
                line = text.count("\n", 0, match.start()) + 1
                errors.append(
                    f"pyrightconfig.json:{line}: execution root {root!r} does not exist"
                )

    return errors


def main() -> int:
    errors = (
        check_noqa_directives()
        + check_transport_centralization()
        + check_stale_references()
    )
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
