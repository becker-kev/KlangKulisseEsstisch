"""Load the native Gmsh library even without a system-wide mesa-libGLU.

The Python package ``gmsh`` is a ctypes wrapper around ``libgmsh.so``. This
C++ library is linked against ``libGLU.so.1``. On systems without a system-wide
``mesa-libGLU``, ``import gmsh`` otherwise fails.

Call ``ensure_gmsh_ready()`` *before* the first ``import gmsh``.
"""

from __future__ import annotations

import ctypes
from pathlib import Path

_done = False


def _project_root() -> Path:
    # src/klangkulisse/geometry/gmsh_setup.py -> project root
    return Path(__file__).resolve().parents[3]


def ensure_gmsh_ready() -> None:
    """Preload libGLU from .local-libs if it is not available system-wide."""
    global _done
    if _done:
        return

    try:
        ctypes.CDLL("libGLU.so.1")
    except OSError as exc:
        # RTLD_LOCAL: the local library must not override any global symbols.
        # Only allow files inside the project.
        local = _project_root() / ".local-libs" / "usr" / "lib64" / "libGLU.so.1"
        if not local.is_file():
            raise OSError(
                "libGLU.so.1 is missing both system-wide and at "
                f"{local}. Please install mesa-libGLU or provide the local "
                "library."
            ) from exc
        try:
            ctypes.CDLL(str(local), mode=ctypes.RTLD_LOCAL)
        except OSError as local_exc:
            raise OSError(
                f"libGLU.so.1 could not be loaded from {local} either"
            ) from local_exc

    _done = True
