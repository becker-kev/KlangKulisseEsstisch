"""Erzeugt die einzigen beiden Input-Dateien: zwei Gmsh-Meshs.

    uv run python scripts/create_mesh.py

    assets/mesh/teller.msh
    assets/mesh/loeffel.msh

Beide Dateien enthalten:
  - Volumenelemente (C3D10, ElementOrder 2)
  - Physical Groups: SOLID_*, FIX_*, ACOUSTIC_*
Dies sind exakt die Dateien, die spaeter gerechnet und visualisiert werden.
"""

from __future__ import annotations

import sys
from pathlib import Path

from geometry_shapes import (
    FUSS_HOEHE_REAL,
    H_TELLER,
    H_TELLER_REAL,
    HANDLE_X1,
    R_TELLER,
    build_loeffel,
    build_teller,
    build_teller_real,
)

from iges_zu_klang.gmsh_compat import ensure_gmsh_ready

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "mesh"


def _write_mesh(
    name: str, build, mesh_size: float, fix_faces_fn, output_name: str | None = None
) -> Path:
    ensure_gmsh_ready()
    import gmsh

    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add(name)
    build(gmsh)
    gmsh.model.occ.synchronize()

    volumes = gmsh.model.getEntities(3)
    if len(volumes) != 1:
        raise RuntimeError(f"{name}: genau ein Volumen erwartet, gefunden {len(volumes)}")
    vol_tag = volumes[0][1]
    faces = gmsh.model.getBoundary([(3, vol_tag)], oriented=False)

    fix_tags = [f[1] for f in faces if fix_faces_fn(gmsh, f)]
    if not fix_tags:
        raise RuntimeError(f"{name}: keine Fixierungsflaeche gefunden")

    prefix = name.upper()
    gmsh.model.addPhysicalGroup(3, [vol_tag], name=f"SOLID_{prefix}")
    gmsh.model.addPhysicalGroup(2, fix_tags, name=f"FIX_{prefix}")
    gmsh.model.addPhysicalGroup(2, [f[1] for f in faces], name=f"ACOUSTIC_{prefix}")

    gmsh.option.setNumber("Mesh.CharacteristicLengthMax", mesh_size)
    gmsh.option.setNumber("Mesh.ElementOrder", 2)
    gmsh.option.setNumber("Mesh.HighOrderOptimize", 1)
    gmsh.model.mesh.generate(3)

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{output_name or name}.msh"
    gmsh.write(str(path))
    gmsh.finalize()
    return path


def _teller_fix(gmsh, face) -> bool:
    bb = gmsh.model.getBoundingBox(*face)
    radial = max(bb[3] - bb[0], bb[4] - bb[1])
    z_span = bb[5] - bb[2]
    return radial > 1.5 * R_TELLER and z_span > H_TELLER * 0.5


def _teller_real_fix(gmsh, face) -> bool:
    """Nur die Unterseite des Fussrings wird federnd gelagert."""
    bb = gmsh.model.getBoundingBox(*face)
    z_bottom = -H_TELLER_REAL / 2.0 - FUSS_HOEHE_REAL
    return bb[5] <= z_bottom + 1e-5 and (bb[3] - bb[0]) > 0.10


def _loeffel_fix(gmsh, face) -> bool:
    bb = gmsh.model.getBoundingBox(*face)
    return (bb[3] - bb[0]) < 1e-5 and abs(bb[0] - HANDLE_X1) < 1e-5


def main() -> None:
    if "--real-teller" in sys.argv:
        path = _write_mesh(
            "teller", build_teller_real, 0.006, _teller_real_fix, "teller_real"
        )
        print(f"teller_real: {path} ({path.stat().st_size / 1024:.0f} KiB)")
        return
    for name, build, size, fix_fn in (
        ("teller", build_teller, 0.010, _teller_fix),
        ("loeffel", build_loeffel, 0.004, _loeffel_fix),
    ):
        path = _write_mesh(name, build, size, fix_fn)
        print(f"{name}: {path} ({path.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
