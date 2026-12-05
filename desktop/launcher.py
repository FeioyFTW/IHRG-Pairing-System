"""Starts IHRG Swiss Manager as a desktop app.

The PyInstaller build (ihrg-swiss-manager.spec) runs this file. To try the desktop mode without
building, from the repository root:

    python desktop/launcher.py

Everything else (data folder, port, opening the window, closing) is in app/main.py: run_desktop().
"""
import os
import sys
from pathlib import Path


def main() -> None:
    if not getattr(sys, "frozen", False):
        # Running from source: make `app` importable and switch app.main to desktop mode
        # (it reads this before choosing the data folder, so set it before the import).
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        os.environ.setdefault("IHRG_DESKTOP", "1")
    from app.main import run_desktop
    run_desktop()


if __name__ == "__main__":
    main()
