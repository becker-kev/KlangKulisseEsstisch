"""Schattierte 3D-Visualisierung der CAD-Koerper mit feinem Netz.

    uv run python scripts/visualize_iges.py

Erzeugt in assets/visualization/:
  *.html  interaktiv (Plotly, drehen/zoommen, mehrere Kamera-Presets)
  *.png   statisch mit Lambert-Schattierung (matplotlib)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from geometry_shapes import (
    BOWL_A,
    CONTACT_X,
    GAP,
    H_TELLER,
    build_loeffel,
    build_teller,
)

from iges_zu_klang.gmsh_compat import ensure_gmsh_ready

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "visualization"
MESH_SIZE = 0.003  # feines Netz fuer Smoothing

COLORS = {
    "teller": (0.78, 0.84, 0.92),
    "loeffel": (0.86, 0.88, 0.91),
    "kontakt": (0.91, 0.30, 0.24),
}


def _surface_mesh(name: str, build) -> tuple[np.ndarray, np.ndarray]:
    ensure_gmsh_ready()
    import gmsh

    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add(name)
    build(gmsh)
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.CharacteristicLengthMax", MESH_SIZE)
    gmsh.model.mesh.generate(3)

    node_ids, coords, _ = gmsh.model.mesh.getNodes()
    index = {int(n): i for i, n in enumerate(node_ids)}
    points = np.asarray(coords, dtype=float).reshape(-1, 3)
    tris: list[list[int]] = []
    types, _, node_tags = gmsh.model.mesh.getElements(2)
    for typ, tags in zip(types, node_tags):
        if typ != 2:
            continue
        for tri in np.asarray(tags, dtype=np.int64).reshape(-1, 3):
            tris.append([index[int(n)] for n in tri])
    gmsh.finalize()
    return points, np.asarray(tris, dtype=np.int64)


def _face_normals(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    p = points[tris]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    return n / np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-15)


def _shaded_faces(
    points: np.ndarray, tris: np.ndarray, color: tuple[float, float, float]
) -> np.ndarray:
    """Geglaettete Lambert-Schattierung (keine Dreieckskanten sichtbar)."""
    normals = _face_normals(points, tris)
    center = points.mean(axis=0)
    centroids = points[tris].mean(axis=1)
    flip = np.sum(normals * (centroids - center), axis=1) < 0
    normals[flip] *= -1

    # Vertex-Normalen durch Mittelung ueber anliegende Dreiecke
    vertex_normals = np.zeros_like(points)
    np.add.at(
        vertex_normals,
        tris.ravel(),
        np.repeat(normals, 3, axis=0),
    )
    vertex_normals /= np.maximum(
        np.linalg.norm(vertex_normals, axis=1)[:, None], 1e-15
    )

    light = np.array([0.35, -0.55, 0.78])
    light /= np.linalg.norm(light)
    vertex_intensity = 0.28 + 0.72 * np.maximum(vertex_normals @ light, 0.0)
    face_intensity = vertex_intensity[tris].mean(axis=1)
    return np.clip(np.asarray(color)[None, :] * face_intensity[:, None], 0, 1)


def _to_html(
    meshes: list[tuple[str, np.ndarray, np.ndarray, str]],
    markers: list[tuple[str, np.ndarray, str]],
    title: str,
    path: Path,
    camera: dict | None = None,
) -> None:
    import plotly.graph_objects as go

    fig = go.Figure()
    for name, pts, tris, color in meshes:
        fig.add_trace(
            go.Mesh3d(
                x=pts[:, 0], y=pts[:, 1], z=pts[:, 2],
                i=tris[:, 0], j=tris[:, 1], k=tris[:, 2],
                color=color, opacity=1.0, name=name, flatshading=False,
                lighting=dict(
                    ambient=0.45, diffuse=0.85, specular=0.7,
                    roughness=0.35, fresnel=0.25,
                ),
                lightposition=dict(x=200, y=100, z=400),
            )
        )
    for label, point, color in markers:
        fig.add_trace(
            go.Scatter3d(
                x=[point[0]], y=[point[1]], z=[point[2]],
                mode="markers+text", marker=dict(size=8, color=color),
                text=[label], textposition="top center", name=label,
            )
        )
    scene = dict(
        xaxis_title="x [m]", yaxis_title="y [m]", zaxis_title="z [m]",
        aspectmode="data",
    )
    if camera:
        scene["camera"] = camera
    fig.update_layout(title=title, scene=scene, width=1100, height=800)
    fig.write_html(str(path), include_plotlyjs="cdn")
    print(f"HTML: {path.name}")


def _to_png(
    meshes: list[tuple[str, np.ndarray, np.ndarray, tuple[float, float, float]]],
    path: Path,
    title: str,
    elev: float,
    azim: float,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    fig = plt.figure(figsize=(9, 7), facecolor="white")
    ax = fig.add_subplot(111, projection="3d")
    for name, pts, tris, color in meshes:
        subset = tris[
            np.linspace(0, len(tris) - 1, min(9000, len(tris)), dtype=int)
        ]
        faces = [[pts[i] for i in tri] for tri in subset]
        colors = _shaded_faces(pts, subset, color)
        collection = Poly3DCollection(
            faces, facecolors=colors, edgecolors="none",
            linewidths=0.0, antialiased=True, shade=False, alpha=1.0
        )
        collection.set_edgecolor("none")
        collection.set_linewidth(0.0)
        ax.add_collection3d(collection)
    all_pts = np.vstack([m[1] for m in meshes])
    lo, hi = all_pts.min(axis=0), all_pts.max(axis=0)
    center = (lo + hi) / 2
    span = (hi - lo).max() / 2 * 1.05
    ax.set_xlim(center[0] - span, center[0] + span)
    ax.set_ylim(center[1] - span, center[1] + span)
    ax.set_zlim(center[2] - span, center[2] + span)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlabel("x [m]")
    ax.set_ylabel("y [m]")
    ax.set_zlabel("z [m]")
    ax.set_title(title, pad=10)
    ax.grid(True, alpha=0.25)
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)
    print(f"PNG:  {path.name}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tp, tt = _surface_mesh("teller_vis", build_teller)
    lp, lt = _surface_mesh("loeffel_vis", build_loeffel)
    print(f"Netze: Teller {len(tt)} Dreiecke, Loeffel {len(lt)} Dreiecke")

    contact = np.array([CONTACT_X, 0.0, H_TELLER / 2])
    tip_local = np.array([BOWL_A, 0.0, 0.0])

    # Einzelansichten (interaktiv)
    _to_html(
        [("Teller", tp, tt, "#c8d6e8")], [("Anschlagpunkt", contact, "#e45756")],
        "Teller — Ø 260 mm, 2 mm, Fussring", OUT / "teller.html",
        camera=dict(eye=dict(x=1.6, y=1.6, z=1.1)),
    )
    _to_html(
        [("Loeffel", lp, lt, "#d9dde2")], [("Laffenspitze", tip_local, "#e45756")],
        "Loeffel — hohle Laffe + verjuengter Stiel", OUT / "loeffel.html",
        camera=dict(eye=dict(x=1.4, y=1.4, z=1.2)),
    )
    _to_html(
        [("Loeffel", lp, lt, "#d9dde2")], [],
        "Loeffel — Draufsicht (Konkavitaet der Laffe sichtbar)",
        OUT / "loeffel_draufsicht.html",
        camera=dict(eye=dict(x=0.01, y=0.01, z=2.2)),
    )

    placed = lp + np.array([
        CONTACT_X - BOWL_A, 0.0, H_TELLER / 2 + GAP + 0.0065
    ])
    for name, camera in (
        ("szenario.html", dict(eye=dict(x=1.6, y=1.6, z=1.2))),
        ("szenario_draufsicht.html", dict(eye=dict(x=0.01, y=0.01, z=2.4))),
    ):
        _to_html(
            [
                ("Teller", tp, tt, "#c8d6e8"),
                ("Loeffel", placed, lt, "#d9dde2"),
            ],
            [("Kontakt", contact, "#e45756")],
            "Szenario — Teller + Loeffel in Anschlagpose",
            OUT / name,
            camera=camera,
        )

    # Statische, schattierte Ansichten
    _to_png([("Teller", tp, tt, COLORS["teller"])], OUT / "teller.png",
            "Teller — 3/4-Ansicht", 30, -55)
    _to_png([("Teller", tp, tt, COLORS["teller"])], OUT / "teller_draufsicht.png",
            "Teller — Draufsicht", 72, -90)
    _to_png([("Loeffel", lp, lt, COLORS["loeffel"])], OUT / "loeffel.png",
            "Loeffel — 3/4-Ansicht", 32, -60)
    _to_png([("Loeffel", lp, lt, COLORS["loeffel"])], OUT / "loeffel_draufsicht.png",
            "Loeffel — Draufsicht", 70, -90)
    _to_png([("Loeffel", lp, lt, COLORS["loeffel"])], OUT / "loeffel_seite.png",
            "Loeffel — Seitenansicht", 8, 0)
    _to_png(
        [("Teller", tp, tt, COLORS["teller"]), ("Loeffel", placed, lt, COLORS["loeffel"])],
        OUT / "szenario.png", "Szenario — Anschlagpose", 34, -55,
    )


if __name__ == "__main__":
    main()
