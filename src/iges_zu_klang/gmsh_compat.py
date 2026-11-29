"""Lade die native Gmsh-Bibliothek auch ohne systemweites mesa-libGLU.

Das Python-Paket ``gmsh`` ist ein ctypes-Wrapper um ``libgmsh.so``. Diese
C++-Bibliothek ist gegen ``libGLU.so.1`` gelinkt. Auf Systemen ohne
systemweites ``mesa-libGLU`` schlaegt ``import gmsh`` sonst fehl.

Aufruf: ``ensure_gmsh_ready()`` *vor* dem ersten ``import gmsh``.
"""

from __future__ import annotations

import ctypes
from pathlib import Path

_done = False


def _project_root() -> Path:
    # src/iges_zu_klang/gmsh_compat.py -> Projektwurzel
    return Path(__file__).resolve().parents[2]


def ensure_gmsh_ready() -> None:
    """Vorladen von libGLU aus .local-libs, falls nicht systemweit vorhanden."""
    global _done
    if _done:
        return

    try:
        ctypes.CDLL("libGLU.so.1")
    except OSError as exc:
        # RTLD_LOCAL: die lokale Bibliothek darf keine globalen Symbole
        # ueberschreiben. Nur Dateien innerhalb des Projekts zulassen.
        local = _project_root() / ".local-libs" / "usr" / "lib64" / "libGLU.so.1"
        if not local.is_file():
            raise OSError(
                "libGLU.so.1 fehlt systemweit und unter "
                f"{local}. Bitte mesa-libGLU installieren oder die lokale "
                "Bibliothek bereitstellen."
            ) from exc
        try:
            ctypes.CDLL(str(local), mode=ctypes.RTLD_LOCAL)
        except OSError as local_exc:
            raise OSError(
                f"libGLU.so.1 konnte auch aus {local} nicht geladen werden"
            ) from local_exc

    _done = True
