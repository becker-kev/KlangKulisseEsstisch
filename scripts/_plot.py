"""Shared mesh plotting helpers for the visualization scripts.

The generated HTML and PNG files are written to ``outputs/visualization``,
which is ignored by Git. Run ``uv run python scripts/visualize_mesh.py`` to
recreate them locally.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

COLORS = {
    "teller": (0.78, 0.84, 0.92),
    "loeffel": (0.86, 0.88, 0.91),
    "kontakt": (0.91, 0.30, 0.24),
}


def _face_normals(points: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    p = points[triangles]
    normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    return normal / np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-15)


def _shaded_faces(
    points: np.ndarray, triangles: np.ndarray, color: tuple[float, float, float]
) -> np.ndarray:
    """Smooth Lambert shading so that triangle edges stay invisible."""
    normals = _face_normals(points, triangles)
    center = points.mean(axis=0)
    centroids = points[triangles].mean(axis=1)
    flip = np.sum(normals * (centroids - center), axis=1) < 0
    normals[flip] *= -1

    # Average vertex normals over the adjacent triangles.
    vertex_normals = np.zeros_like(points)
    np.add.at(vertex_normals, triangles.ravel(), np.repeat(normals, 3, axis=0))
    vertex_normals /= np.maximum(
        np.linalg.norm(vertex_normals, axis=1)[:, None], 1e-15
    )

    light = np.array([0.35, -0.55, 0.78])
    light /= np.linalg.norm(light)
    vertex_intensity = 0.28 + 0.72 * np.maximum(vertex_normals @ light, 0.0)
    face_intensity = vertex_intensity[triangles].mean(axis=1)
    return np.clip(np.asarray(color)[None, :] * face_intensity[:, None], 0, 1)


def to_html(
    meshes: list[tuple[str, np.ndarray, np.ndarray, str]],
    markers: list[tuple[str, np.ndarray, str]],
    title: str,
    path: Path,
    camera: dict | None = None,
) -> None:
    """Write an interactive Plotly scene as a standalone HTML file."""
    import plotly.graph_objects as go

    fig = go.Figure()
    for name, points, triangles, color in meshes:
        fig.add_trace(
            go.Mesh3d(
                x=points[:, 0], y=points[:, 1], z=points[:, 2],
                i=triangles[:, 0], j=triangles[:, 1], k=triangles[:, 2],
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


def to_png(
    meshes: list[tuple[str, np.ndarray, np.ndarray, tuple[float, float, float]]],
    path: Path,
    title: str,
    elev: float,
    azim: float,
) -> None:
    """Write a shaded static view of the meshes as a PNG file."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    fig = plt.figure(figsize=(9, 7), facecolor="white")
    ax = fig.add_subplot(111, projection="3d")
    for name, points, triangles, color in meshes:
        subset = triangles[
            np.linspace(0, len(triangles) - 1, min(9000, len(triangles)), dtype=int)
        ]
        faces = [[points[i] for i in tri] for tri in subset]
        colors = _shaded_faces(points, subset, color)
        collection = Poly3DCollection(
            faces, facecolors=colors, edgecolors="none",
            linewidths=0.0, antialiased=True, shade=False, alpha=1.0,
        )
        collection.set_edgecolor("none")
        collection.set_linewidth(0.0)
        ax.add_collection3d(collection)
    all_points = np.vstack([mesh[1] for mesh in meshes])
    lower, upper = all_points.min(axis=0), all_points.max(axis=0)
    center = (lower + upper) / 2
    span = (upper - lower).max() / 2 * 1.05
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
