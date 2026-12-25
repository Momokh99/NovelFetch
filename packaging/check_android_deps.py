#!/usr/bin/env python3
"""Verify buildozer.spec bundles the GUI/TUI runtime dependency closure.

python-for-android only packages the distributions named in ``requirements``;
it does not pull in transitive Python dependencies for the APK. Three
successive Android startup crashes came from relying on that assumption:
materialyoucolor (KivyMD), typing_extensions (beautifulsoup4), and asyncgui
(asynckivy). Each was added after the crash instead of being caught before a
release.

This check walks the declared runtime closure using the checked-in metadata
snapshot in ``packaging/android_runtime_deps.json`` and fails when
buildozer.spec omits any package (or when a declared root is missing from the
snapshot, so new dependencies force a refresh).

Run from anywhere:

    python packaging/check_android_deps.py
    python packaging/check_android_deps.py --refresh  # update snapshot from PyPI
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
BUILDOZER = ROOT / "buildozer.spec"
MANIFEST = ROOT / "packaging" / "android_runtime_deps.json"

# Packages deliberately kept out of the APK:
# - curl_cffi has no p4a recipe; core.http_client falls back to httpx.
# - lxml needs libxml2/libxslt and an old p4a recipe; core.http_client falls
#   back to html.parser.
# - textual belongs to the terminal TUI, which Android does not import.
OMITTED = {
    "curl-cffi": "no p4a recipe; core.http_client falls back to httpx",
    "lxml": "large native recipe; parse_html falls back to html.parser",
    "textual": "terminal TUI only; Android excludes tui/",
}

_PIN_SPLIT = re.compile(r"[\[<>=!~;\s]")


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(spec: str) -> str:
    return _normalize(_PIN_SPLIT.split(spec.strip(), 1)[0])


def _pyproject_roots() -> list[str]:
    text = PYPROJECT.read_text()
    deps_match = re.search(r"^dependencies\s*=\s*\[(.*?)^\]", text, re.M | re.S)
    if not deps_match:
        raise SystemExit("pyproject.toml: no [project] dependencies list found")
    raw = re.findall(r'"([^"]+)"', deps_match.group(1))

    extras_match = re.search(
        r"^\[project\.optional-dependencies\]\s*(.*?)(?=^\[|\Z)",
        text,
        re.M | re.S,
    )
    if extras_match:
        gui_match = re.search(
            r"^gui\s*=\s*\[(.*?)^\]", extras_match.group(1), re.M | re.S
        )
        if gui_match:
            raw.extend(re.findall(r'"([^"]+)"', gui_match.group(1)))
    return sorted({_requirement_name(spec) for spec in raw})


def _buildozer_requirements(spec_path: Path) -> set[str]:
    lines = spec_path.read_text().splitlines()
    for index, line in enumerate(lines):
        if line.startswith("requirements"):
            value = line.split("=", 1)[1]
            cursor = index + 1
            while cursor < len(lines) and lines[cursor].startswith((" ", "\t")):
                value += " " + lines[cursor].strip()
                cursor += 1
            return {
                _requirement_name(item)
                for item in value.split(",")
                if item.strip() and _requirement_name(item) != "python3"
            }
    raise SystemExit(f"{spec_path}: no requirements line found")


def _closure(roots: list[str], manifest: dict[str, list[str]]) -> set[str]:
    missing_metadata: set[str] = set()
    result: set[str] = set()
    queue = list(roots)
    while queue:
        name = queue.pop()
        if name in OMITTED or name in result:
            continue
        result.add(name)
        if name not in manifest:
            missing_metadata.add(name)
            continue
        queue.extend(manifest[name])
    if missing_metadata:
        raise SystemExit(
            "android_runtime_deps.json is missing metadata for: "
            + ", ".join(sorted(missing_metadata))
            + "; run python packaging/check_android_deps.py --refresh"
        )
    return result


def _refresh() -> int:
    """Resolve the current dependency closure from PyPI metadata."""
    try:
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name
    except ImportError:
        print(
            "refresh requires the 'packaging' package (pip install packaging)",
            file=sys.stderr,
        )
        return 1

    env = {
        "python_version": "3.11",
        "python_full_version": "3.11.0",
        "os_name": "posix",
        "sys_platform": "linux",
        "platform_system": "Linux",
        "platform_machine": "aarch64",
        "implementation_name": "cpython",
        "platform_python_implementation": "CPython",
    }
    manifest: dict[str, list[str]] = {}
    queue = [name for name in _pyproject_roots() if name not in OMITTED]
    while queue:
        name = queue.pop(0)
        key = str(canonicalize_name(name))
        if key in manifest or key in OMITTED:
            continue
        url = f"https://pypi.org/pypi/{key}/json"
        with urllib.request.urlopen(url, timeout=20) as response:
            info = json.load(response)["info"]
        deps: list[str] = []
        for raw in info.get("requires_dist") or []:
            req = Requirement(raw)
            if "extra" in str(req.marker or ""):
                continue
            if req.marker is not None and not req.marker.evaluate(env):
                continue
            dep = str(canonicalize_name(req.name))
            deps.append(dep)
            if dep not in manifest and dep not in OMITTED:
                queue.append(dep)
        manifest[key] = sorted(set(deps))
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"wrote {MANIFEST.relative_to(ROOT)} ({len(manifest)} packages)")
    return 0


def _check(spec_path: Path) -> list[str]:
    manifest = json.loads(MANIFEST.read_text())
    roots = [name for name in _pyproject_roots() if name not in OMITTED]
    closure = _closure(roots, manifest)
    listed = _buildozer_requirements(spec_path)
    missing = sorted(closure - listed)
    if not missing:
        return []
    return [
        f"{spec_path}: Android requirements missing runtime dependencies: "
        + ", ".join(missing)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="rewrite packaging/android_runtime_deps.json from PyPI metadata",
    )
    parser.add_argument(
        "--spec",
        type=Path,
        default=BUILDOZER,
        help="buildozer.spec to check (default: repo buildozer.spec)",
    )
    args = parser.parse_args()
    if args.refresh:
        return _refresh()
    errors = _check(args.spec)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
