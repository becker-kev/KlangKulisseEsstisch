"""Entry point for the packaged Windows executable.

Starts the Streamlit app from the PyInstaller bundle. In normal operation
(``uv run streamlit run app.py``) this file is not needed.

In the executable there are two modes (environment variable ``KLANGKULISSE_MODE``):

* ``app`` (default): start the Streamlit interface.
* ``cli``: run the pipeline as a subprocess (called from ``jobs.py``).

On first launch, the config and meshes are copied from the bundle into a
persistent data folder (``KLANGKULISSE_ROOT``). The results are stored there
as well — the temporary PyInstaller directory is deleted on exit.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from pathlib import Path

MODE_ENV = "KLANGKULISSE_MODE"
ROOT_ENV = "KLANGKULISSE_ROOT"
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
    """Copy config/meshes from the bundle without overwriting existing files."""
    for name in ("config", "data"):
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
    """Find a port that the browser can actually reach."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    bundle = _bundle_root()
    root = _data_root(bundle)
    _prepare_data_root(bundle, root)
    os.environ[ROOT_ENV] = str(root)
    # In the bundle, streamlit is not in site-packages; without this variable,
    # Streamlit thinks it is running in development mode and opens port 3000 (Vite),
    # where no server is listening -> "connection refused".
    os.environ[DEV_MODE_ENV] = "false"

    if os.environ.get(MODE_ENV, "app").lower() == "cli":
        # The executable is called by jobs.py with "run ...". No Streamlit startup.
        from klangkulisse.app.cli import main as cli_main

        return int(cli_main())

    os.chdir(root)

    import streamlit.web.cli as stcli

    app = bundle / "app.py"
    if not app.is_file():
        raise FileNotFoundError(
            f"app.py is missing from the bundle ({app}). The build must embed app.py with --add-data."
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
