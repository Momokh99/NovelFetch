# NovelFetch

A terminal and Android novel reader and downloader. It browses, searches, downloads, and translates chapters, and keeps them for offline reading. It ships two frontends on one shared core: a Textual TUI for the terminal and a KivyMD GUI for desktop and Android.

```
     ███╗   ██╗ ██████╗ ██╗   ██╗███████╗██╗     ██████╗ ██╗███╗   ██╗
     ████╗  ██║██╔═══██╗██║   ██║██╔════╝██║     ██╔══██╗██║████╗  ██║
     ██╔██╗ ██║██║   ██║██║   ██║█████╗  ██║     ██████╔╝██║██╔██╗ ██║
     ██║╚██╗██║██║   ██║╚██╗ ██╔╝██╔══╝  ██║     ██╔══██╗██║██║╚██╗██║
     ██║ ╚████║╚██████╔╝ ╚████╔╝ ███████╗███████╗██████╔╝██║██║ ╚████║
     ╚═╝  ╚═══╝ ╚═════╝   ╚═══╝  ╚══════╝╚══════╝╚═════╝ ╚═╝╚═╝  ╚═══╝
     ════════════════════════════════════════════════════════════════════
                          TUI + GUI Novel Reader v2
```

<p align="center">
  <img src="docs/images/tui-main-menu.png" alt="NovelFetch Textual TUI main menu. The active source's ASCII banner sits above Primary actions (Search by name, My Library) and Browse lists (Hot novels, Latest releases, Most popular, Completed novels, Browse by genre)" width="800">
</p>

![menu](https://img.shields.io/badge/built%20with-Textual-blue)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

---

## Features

- **Search**: real-time search with 750ms debounce; paginate with `n`/`p`
- **Browse**: hot, latest, most popular, completed, and dozens of genres per source
- **My Library**: browse locally downloaded novels, resume reading, delete
- **Reader**: next/prev (`n`/`p`), jump to chapter (`j`), download current (`d`)
- **Progress tracking**: auto-saves the last chapter; a check mark marks read chapters
- **Download dialog**: All, Range, or Translated; progress bar with translation warning
- **Translation**: Google Translate (12 languages); Arabic RTL layout with shaped text
- **EPUB export**: generate EPUB files from downloaded chapters
- **Safe delete**: double-press `x` to confirm deletion

Key bindings in the reader:

| Key | Action |
| ----- | -------- |
| `n` / `p` | Next / Prev chapter |
| `j` | Jump to chapter number |
| `d` | Download dialog (All / Range / Translated) |
| `t` | Translate to language |
| `r` | Revert to original text |
| `h` | Go to main menu |
| `q` | Back to chapter list |

---

## Two frontends, one core

- `main.py`: entry-point dispatcher; launches the TUI on desktop and the GUI on Android (`ANDROID_ARGUMENT`).
- `tui/`: **Textual TUI** with `main.py` (app), `main_menu.py`, `browse.py`, `reader.py`, `library.py`, `download.py`, `source_picker.py`, `shared.py`, `utils.py`, and `novelfetch.tcss`.
- `gui/`: **KivyMD GUI** for desktop and Android, with `main.py`, `screens/` (`main_screen`, `home_tab`, `search_tab`, `update`, `history`, `settings_tab`, `novel_list`, `chapter_list`, `reader`, `download_picker`, `download_dialog`, `source_picker`, `topbar`, `theme`, `app_settings`), `kv/` layout files, and `data/` (icon, bundled Arabic font).
- `core/`: shared framework with `progress.py`, `translation.py`, `epub.py`, `downloader.py`, `http_client.py`, `library.py`, `utils.py` (source dispatch), and `paths.py` (data-directory resolution for frozen builds, AppImage, and Android).
- `sources/`: the pluggable `Source` interface (`base.py`) and a `REGISTRY` of scrapers.
- `novels/`: downloaded chapters, per-novel `meta.json` and `cover.*`, `progress.json`, and `tracking.json`.

## Pluggable sources

The `Source` abstraction (`sources/base.py:1`) defines browsing, search, chapter fetching, and cover resolution; implementations are registered in `sources/__init__.py:7`:

| Source | Browse lists | Genres | Notes |
|--------|-------------|--------|-------|
| **NovelFire** | 9 | 55 | Compatibility alias backed by novelphoenix.com (same slugs); old `/book/` URLs are rewritten |
| **NovelPhoenix** | 9 | 55 | Condensed 79-column ASCII banner so it doesn't wrap |
| **RoyalRoad** | 8 (hot, popular, latest, newest, completed, rising stars, ongoing, popular this week) | 13 | Persistent curl_cffi session with challenge retry (httpx fallback on Android); AJAX-free chapter table |
| **ScribbleHub** | 4 (hot, latest, popular, completed) | 25 | Cloudflare-aware; lazy `curl_cffi` with httpx fallback (p4a-safe) |
| **WuxiaSpot** | 7 | 48 | AJAX pagination (`fy.php`); search marked unreliable |

New sources implement the same interface and register a key. No frontend changes are needed.

---

## Installation

### With pip (PyPI)

Requires **Python 3.10+**. Install into a virtual environment: it keeps the
generic top-level modules (`core`, `tui`, `gui`, `sources`) from colliding with
unrelated packages and makes upgrading/removing the app self-contained.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
```

**Terminal app (installed by default):**

```bash
pip install novelfetch
novelfetch          # same as novelfetch-tui
```

`novelfetch` and `novelfetch-tui` are both installed and launch the same
terminal app; use whichever you prefer.

**Desktop GUI (optional KivyMD frontend):**

```bash
pip install "novelfetch[gui]"
novelfetch-gui
```

The quotes around `[gui]` are required in zsh/bash so the shell doesn't try to
glob the extra name.

**Everyday pip commands:**

```bash
pip show novelfetch                      # installed version and location
pip install "novelfetch==2.0.9"          # pin a specific release
pip install --upgrade novelfetch         # upgrade the TUI
pip install --upgrade "novelfetch[gui]"  # upgrade the TUI + GUI deps
pip uninstall novelfetch                 # remove NovelFetch
```

`pip uninstall` only removes the `novelfetch` package; dependencies that other
packages also use stay installed. To track a single unpinned install, `pipx`
works well for the TUI:

```bash
pipx install novelfetch
novelfetch
```

The TUI is the primary frontend, so its dependencies (`textual`, `curl_cffi`) are
installed by default and `pip install novelfetch` works out of the box. The KivyMD
GUI is opt-in because it pulls in Kivy; use the `[gui]` extra for the desktop
frontend, or the APK for Android.

User data (novels, reading progress, settings) lives in `~/.novelfetch`, or
`$NOVELFETCH_DATA_DIR` if you set it. It is kept across upgrades and is not
removed by `pip uninstall`.

**Troubleshooting `novelfetch-gui`:** the GUI is not installed by default.
`novelfetch-gui` prints an install hint when Kivy is missing. Install
`"novelfetch[gui]"`. On Arch Linux with Python 3.14 there is no Kivy wheel, so
install `python-kivy`/`python-pygame` and create the venv with
`--system-site-packages` (see `gui/requirements.txt`).

### From source

```bash
git clone https://github.com/Momokh99/NovelFetch.git
cd NovelFetch
make setup          # creates both environments (TUI + GUI)
make pre-commit-install
```

### Running from source

```bash
make run-tui        # Textual TUI (terminal)
make run-kivy       # KivyMD GUI (desktop)
```

### What `make setup` does

The project uses two separate virtual environments:

| Environment | Purpose | Created by |
|-------------|---------|------------|
| `myenv/` | TUI + code quality tools (Ruff, mypy, Pyright) | `make setup-tui` |
| `android_env/` | KivyMD GUI (desktop + Android) | `make setup-android` |

Dependencies are split across `pyproject.toml` optional groups:
- **Core** (always installed): `httpx`, `beautifulsoup4`, `lxml`, `deep-translator`, `ebooklib`, `textual`, `curl_cffi`
- **GUI** (`pip install "novelfetch[gui]"`): `kivy`, `kivymd`, `arabic-reshaper`, `python-bidi`

---

## How it works

**Architecture:**

The package layout is described once, in [Two frontends, one core](#two-frontends-one-core) above. `main.py` dispatches to either `tui/` or `gui/`, and both sit on `core/` and `sources/`.

The GUI has five tabs in an `MDNavigationBar` (Home, Search, Updates, History, Settings) and a per-novel browse flow. Settings persist to `app_settings.json`; update checks reconcile against `update_results.json`. Downloads run concurrently (`core/downloader.py` caps at 4) with a live progress bar.

---

## Android packaging

`buildozer.spec` builds a debug APK with python-for-android:

- arm64-v8a, API 34 (min 21), NDK 25b
- p4a pinned to `v2026.05.09` (avoids nightly-master breakage with pip ≥ 26)
- CI (`release.yml`) builds and publishes the APK with every tagged release

```bash
make android-debug    # build debug APK
make android-deploy   # deploy to connected device
```

---

## Roadmap

- [x] TUI mode (Textual interface)
- [x] GUI mode (KivyMD desktop + Android)
- [x] Resume from last chapter (progress.json)
- [x] Search with auto-type and pagination
- [x] Translation (Google Translate, 12 languages, RTL support)
- [x] Multi-source architecture (NovelFire, NovelPhoenix, RoyalRoad, ScribbleHub, WuxiaSpot)
- [x] Download dialog (All, Range, Translated)
- [x] Offline reading mode
- [x] Reading history across sessions
- [x] EPUB export
- [x] APK build via Buildozer
- [x] PyPI distribution (TUI by default, GUI via the `[gui]` extra)
- [ ] Better text formatting (italics, line breaks, spacing)
- [ ] Search filters (genre, status, rating)
- [ ] Adding to AUR, blocked because AUR account registration is disabled upstream; packages are ready to push once sign-ups reopen

---

## Development

### Quick start

```bash
# One-time setup
make setup
make pre-commit-install

# Daily development
make run-tui            # Run the TUI app
make run-kivy           # Run the KivyMD GUI app
make lint               # Check code quality
make format             # Auto-format code
```

### Available commands

| Command | Description |
|---------|-------------|
| `make setup` | Create both venvs and install all dependencies |
| `make run-tui` | Run TUI app (myenv) |
| `make run-kivy` | Run KivyMD GUI app (android_env) |
| `make lint` | Run Ruff + mypy + Pyright |
| `make lint-fix` | Auto-fix lint issues |
| `make format` | Auto-format code (ruff format + import sorting) |
| `make format-check` | Check formatting without modifying |
| `make android-debug` | Build debug APK |
| `make android-release` | Build release APK |
| `make android-deploy` | Deploy to connected device |
| `make android-logcat` | Show device logcat |
| `make android-clean` | Clean buildozer build artifacts |
| `make pre-commit-run` | Run pre-commit on all files |
| `make clean` | Remove build artifacts and caches |
| `make bump-release VERSION=x.y.z` | Bump version in pyproject.toml + buildozer.spec |
| `make pkg` | Build the wheel + sdist into `dist/` and check their metadata |
| `make pkg-publish` | Upload `dist/*` to PyPI (manual fallback for the publish workflow) |

See [docs/RELEASING.md](docs/RELEASING.md) for the version bump, tag, and PyPI
publish runbook.

### Development tools

- **Linting**: Ruff, mypy, Pyright, repo checks, and format check all run through `make lint` / `make format-check`; CI runs the same two targets
- **Type Checking**: Mypy + Pyright
- **Pre-commit**: Auto-format on commit

---

## Disclaimer

This tool scrapes publicly available content for personal use only. Novels belong to their authors and translators. Do not redistribute downloaded content. Support the creators if you enjoy their work.