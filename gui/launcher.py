"""Console entry point for the KivyMD GUI.

Kept separate from ``gui.main`` so the optional Kivy/KivyMD dependencies can be
checked *before* importing a module that imports Kivy at module scope. A bare
install then gets an install hint instead of a ``ModuleNotFoundError`` traceback.
"""

import importlib.util

_INSTALL_HINT = """\
NovelFetch GUI needs the optional Kivy/KivyMD dependencies.
Install them with:
    pip install "novelfetch[gui]"

On Arch Linux with Python 3.14 there is no Kivy wheel. Use the system build:
    sudo pacman -S python-kivy python-pygame
    python3.14 -m venv --system-site-packages .venv
"""


def main() -> None:
    missing = [
        name for name in ("kivy", "kivymd") if importlib.util.find_spec(name) is None
    ]
    if missing:
        print(_INSTALL_HINT, end="")
        raise SystemExit(1)

    from gui.main import main as gui_main

    gui_main()
