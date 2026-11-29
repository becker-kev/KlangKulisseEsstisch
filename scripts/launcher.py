"""Einstiegspunkt für die gepackte Windows-EXE.

Startet die Streamlit-App aus dem PyInstaller-Bundle. Im Normalbetrieb
(``uv run streamlit run app.py``) wird diese Datei nicht benötigt.

In der EXE gibt es zwei Modi (Umgebungsvariable ``KLANGKULISSE_MODE``):

* ``app`` (Default): Streamlit-Oberfläche starten.
* ``cli``: Die Pipeline als Subprozess ausführen (von ``jobs.py`` aufgerufen).

Config und Netze werden beim ersten Start aus dem Bundle in einen
dauerhaften Datenordner kopiert (``IGES_ZU_KLANG_ROOT``). Dort liegen auch
die Ergebnisse — das temporäre PyInstaller-Verzeichnis wird beim Beenden
gelöscht.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from pathlib import Path

MODE_ENV = "KLANGKULISSE_MODE"
ROOT_ENV = "IGES_ZU_KLANG_ROOT"
DEV_MODE_ENV = "STREAMLIT_GLOBAL_DEVELOPMENT_MODE"
DATA_DIR_NAME = "KlangKulisseEsstisch"


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _bundle_root() -> Path:
    if _frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[1]


def _data_root(bundle: Path) -> Path:
    env = os.environ.get(ROOT_ENV)
    if env:
        return Path(env).expanduser().resolve()
    if not _frozen():
        return bundle
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home()
    root = base / DATA_DIR_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def _prepare_data_root(bundle: Path, root: Path) -> None:
    """Config/Netze aus dem Bundle kopieren, ohne bestehende Dateien zu überschreiben."""
    for name in ("config", "assets"):
        src = bundle / name
        dst = root / name
        if not src.is_dir() or src.resolve() == dst.resolve():
            continue
        dst.mkdir(parents=True, exist_ok=True)
        for path in src.rglob("*"):
            if not path.is_file():
                continue
            target = dst / path.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copy2(path, target)


def _free_port() -> int:
    """Port suchen, auf den der Browser wirklich zugreifen kann."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    bundle = _bundle_root()
    root = _data_root(bundle)
    _prepare_data_root(bundle, root)
    os.environ[ROOT_ENV] = str(root)
    # Im Bundle liegt streamlit nicht in site-packages; ohne diese Variable
    # denkt Streamlit, es laufe im Dev-Modus und oeffnet Port 3000 (Vite),
    # wo kein Server lauscht -> "Verbindung verweigert".
    os.environ[DEV_MODE_ENV] = "false"

    if os.environ.get(MODE_ENV, "app").lower() == "cli":
        # Die EXE wird von jobs.py mit "run ..." aufgerufen. Kein Streamlit-Start.
        from iges_zu_klang.cli import main as cli_main

        return int(cli_main())

    os.chdir(root)

    import streamlit.web.cli as stcli

    app = bundle / "app.py"
    if not app.is_file():
        raise FileNotFoundError(
            f"app.py fehlt im Bundle ({app}). Der Build muss app.py mit --add-data einbetten."
        )
    port = _free_port()
    sys.argv = [
        "streamlit",
        "run",
        str(app),
        "--server.headless=false",
        f"--server.port={port}",
        f"--browser.serverPort={port}",
        "--global.developmentMode=false",
        "--browser.gatherUsageStats=false",
        "--theme.base=light",
    ]
    return int(stcli.main())


if __name__ == "__main__":
    raise SystemExit(main())
