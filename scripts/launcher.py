"""Einstiegspunkt für die gepackte Windows-EXE.

Startet die Streamlit-App aus dem PyInstaller-Bundle. Im Normalbetrieb
(``uv run streamlit run app.py``) wird diese Datei nicht benötigt.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[1]


def main() -> int:
    import streamlit.web.cli as stcli

    root = _bundle_root()
    os.chdir(root)
    app = root / "app.py"
    sys.argv = [
        "streamlit",
        "run",
        str(app),
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
        "--theme.base=light",
    ]
    return int(stcli.main())


if __name__ == "__main__":
    raise SystemExit(main())
