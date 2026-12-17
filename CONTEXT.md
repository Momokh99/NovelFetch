# Domain context: NovelFetch

> This file records the shared vocabulary and decisions for the NovelFetch codebase.
> The `/domain-modeling` skill updates it when a term or decision is resolved.
> Do not treat it as complete.

## What this is

NovelFetch is a novel reader with a pluggable source system: browse, search, download,
and read chapters. The app ships two frontends sharing one framework: a terminal
(Textual) TUI and a KivyMD GUI (desktop + Android).

## Vocabulary

Terms in use, to keep skills' output consistent with how the project actually talks:

- **novel**: a work on the shelf, identified by a slug.
- **source**: a pluggable scraper or registry entry that serves novels and chapters.
- **library**: locally tracked and downloaded novels, browsable and resumable.
- **chapter**: an individual installment of a novel.
- **progress**: the last-read position per novel; used for read/unread state and resume.
- **tracked**: a novel marked to monitor for updates and downloads.
- **translation**: converting chapter text to another language (Google Translate, 12 languages; Arabic RTL).
- **EPUB export**: generating EPUB files from downloaded chapters for offline reading on e-readers.
- **TUI app**: the terminal (Textual) frontend in `tui/`.
- **GUI app**: the KivyMD frontend in `gui/`, for desktop and Android.
- **core**: the shared framework in `core/` (progress, translation, EPUB, source dispatch).

## Decisions

Recorded under [`docs/adr/`](docs/adr/README.md). Add an ADR when a meaningful,
non-obvious decision is made rather than burying it in prose here.

- The repo ships **without an automated test suite**. Scraper and UI correctness
  is verified against the live app and live sites, not fixtures. See ADR 0003.
