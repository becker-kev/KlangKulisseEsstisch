"""Visualisierung der beiden Mesh-Dateien (die auch gerechnet werden).

    uv run python scripts/visualize_mesh.py

Erzeugt assets/mesh_visualization/*.html und *.png direkt aus
assets/mesh/teller.msh und assets/mesh/loeffel.msh.
"""

from __future__ import annotations

import numpy as np
from visualize_iges import COLORS, _to_html, _to_png

from iges_zu_klang.config import ROOT, load_config
from iges_zu_klang.mesh_input import _resolve, load_gmsh_mesh

OUT = ROOT / "assets" / "mesh_visualization"


def main() -> None:
    cfg = load_config()
    OUT.mkdir(parents=True, exist_ok=True)

    data = {}
    for name, key in (("teller", "teller"), ("loeffel", "loeffel")):
        path = _resolve(cfg["geometry"]["mesh"][key])
        mesh = load_gmsh_mesh(path)
        data[name] = (mesh["points"], mesh["triangles"])
        print(f"{name}: {len(mesh['triangles'])} Dreiecke aus {path.name}")

    tp, tt = data["teller"]
    lp, lt = data["loeffel"]
    plate = cfg["geometry"]["plate"]
    contact = np.array(
        [
            float(plate["contact_radius_m"]),
            0.0,
            float(plate["thickness_m"]) / 2.0,
        ]
    )

    _to_html(
        [("Teller (Mesh)", tp, tt, "#c8d6e8")],
        [("Anschlagpunkt", contact, "#e45756")],
        "Teller — Gmsh-Mesh (gerechnet)", OUT / "teller.html",
        camera=dict(eye=dict(x=1.6, y=1.6, z=1.1)),
    )
    _to_html(
        [("Loeffel (Mesh)", lp, lt, "#d9dde2")], [],
        "Loeffel — Gmsh-Mesh (gerechnet)", OUT / "loeffel.html",
        camera=dict(eye=dict(x=1.4, y=1.4, z=1.2)),
    )
    _to_html(
        [("Loeffel (Mesh)", lp, lt, "#d9dde2")], [],
        "Loeffel — Draufsicht", OUT / "loeffel_draufsicht.html",
        camera=dict(eye=dict(x=0.01, y=0.01, z=2.2)),
    )

    place = np.array(cfg["geometry"]["placement"]["loeffel_translation_m"], dtype=float)
    placed = lp + place
    for filename, camera in (
        ("szenario.html", dict(eye=dict(x=1.6, y=1.6, z=1.2))),
        ("szenario_draufsicht.html", dict(eye=dict(x=0.01, y=0.01, z=2.4))),
    ):
        _to_html(
            [
                ("Teller (Mesh)", tp, tt, "#c8d6e8"),
                ("Loeffel (Mesh)", placed, lt, "#d9dde2"),
            ],
            [("Kontakt", contact, "#e45756")],
            "Szenario — beide Mesh-Dateien in Anschlagpose",
            OUT / filename,
            camera=camera,
        )

    _to_png([("Teller", tp, tt, COLORS["teller"])], OUT / "teller.png",
            "Teller — Mesh", 30, -55)
    _to_png([("Loeffel", lp, lt, COLORS["loeffel"])], OUT / "loeffel.png",
            "Loeffel — Mesh", 32, -60)
    _to_png([("Loeffel", lp, lt, COLORS["loeffel"])], OUT / "loeffel_draufsicht.png",
            "Loeffel — Mesh, Draufsicht", 70, -90)
    _to_png(
        [
            ("Teller", tp, tt, COLORS["teller"]),
            ("Loeffel", placed, lt, COLORS["loeffel"]),
        ],
        OUT / "szenario.png", "Szenario — Mesh-Input", 34, -55,
    )


if __name__ == "__main__":
    main()
