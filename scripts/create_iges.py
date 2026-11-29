"""Erzeugt die beiden CAD-Eingangsdateien als IGES und STEP.

    uv run python scripts/create_iges.py

Ergebnis:
    assets/iges/teller.igs / loeffel.igs   (CAD-Flaechen)
    assets/cad/teller.step / loeffel.step  (Volumen, fuer Gmsh/CalculiX)
"""

from __future__ import annotations

from pathlib import Path

from geometry_shapes import build_loeffel, build_teller

from iges_zu_klang.gmsh_compat import ensure_gmsh_ready

ROOT = Path(__file__).resolve().parents[1]
OUT_IGES = ROOT / "assets" / "iges"
OUT_STEP = ROOT / "assets" / "cad"


def _export(name: str, build) -> Path:
    ensure_gmsh_ready()
    import gmsh

    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add(name)
    build(gmsh)
    gmsh.model.occ.synchronize()

    OUT_IGES.mkdir(parents=True, exist_ok=True)
    iges = OUT_IGES / f"{name}.igs"
    gmsh.write(str(iges))

    OUT_STEP.mkdir(parents=True, exist_ok=True)
    step = OUT_STEP / f"{name}.step"
    gmsh.write(str(step))
    gmsh.finalize()
    return iges


def main() -> None:
    for name, build in (("teller", build_teller), ("loeffel", build_loeffel)):
        path = _export(name, build)
        print(f"{name}: {path} ({path.stat().st_size} Byte)")


if __name__ == "__main__":
    main()
