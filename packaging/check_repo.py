#!/usr/bin/env python3
"""Repository hygiene checks that Ruff cannot express on its own.

Ruff parses a malformed ``# noqa`` directive as a warning and carries on. If
the suppressed code is not enabled in the current selection (or the warning is
otherwise buried), the directive silently stops suppressing anything. This
script makes malformed directives a hard failure so the same rule runs locally
and in CI.

Run from anywhere:

    python packaging/check_repo.py
"""

from __future__ import annotations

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


def _python_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(ROOT.rglob("*.py")):
        if any(part in _SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        files.append(path)
    return files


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


def main() -> int:
    errors = check_noqa_directives()
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
