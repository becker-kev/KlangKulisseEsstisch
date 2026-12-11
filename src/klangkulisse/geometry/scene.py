"""Interactive scene: local bodies, transformations, and contact resolution.

Each body lies in its own local frame. The scene places the plate on the z=0 plane
and positions the spoon so that its surface touches the desired contact point on
the *actual* plate surface. The computation stays in the plate-local physics
frame; the ground offset is applied only for visualization.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import meshio as mio
import numpy as np
import plotly.graph_objects as go
from scipy.spatial import cKDTree

from ..contact.contact import pulse_duration_for_radius
from .mesh_input import _euler_matrix, _resolve


@dataclass
class Surface:
    """Triangular mesh of a body in the local frame."""

    name: str
    vertices: np.ndarray
    triangles: np.ndarray
    normals: np.ndarray


@dataclass
class SceneParams:
    ground_mode: str = "Fussring"  # "Fussring" | "Mitte" | "Oberseite"
    contact_surface: str = "Oberseite"  # "Oberseite" | "Rand" | "Automatisch"
    contact_radius_m: float = 0.0
    contact_angle_deg: float = 0.0
    spoon_rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    gap_m: float = 0.0005
    max_radius_fraction: float = 1.0  # the rim is now elastically supported, not clamped


def load_scene_surfaces(cfg: dict[str, Any]) -> dict[str, Surface]:
    """Load both acoustic surfaces from the .msh files (local).

    Deliberately via meshio rather than ``load_gmsh_mesh``: Gmsh calls
    ``signal.signal()`` in ``gmsh.initialize()``, which raises a ValueError in
    Streamlit script threads (and general worker threads). meshio is pure Python
    and therefore thread-safe.
    """
    surfaces: dict[str, Surface] = {}
    for name, key in (("teller", "teller"), ("loeffel", "loeffel")):
        path = _resolve(cfg["geometry"]["mesh"][key])
        mesh = mio.read(str(path))
        # The prefix comes from the body, not the filename: the realistic
        # plate is named teller_real.msh but still uses ACOUSTIC_TELLER.
        group = f"ACOUSTIC_{name.upper()}"
        if group not in mesh.cell_sets_dict:
            raise RuntimeError(
                f"{path.name}: Physical Group {group!r} missing "
                f"(available: {', '.join(sorted(mesh.cell_sets_dict))})"
            )
        if "triangle6" not in mesh.cell_sets_dict[group]:
            raise RuntimeError(
                f"{path.name}: group {group!r} contains no triangle6 cells"
            )
        cells = mesh.cell_sets_dict[group]["triangle6"]
        # First three nodes of the quadratic triangles = corner nodes.
        raw_triangles = np.asarray(mesh.cells_dict["triangle6"], dtype=np.int64)[cells][:, :3]
        used = np.unique(raw_triangles)
        remap = {int(old): new for new, old in enumerate(used)}
        vertices = np.asarray(mesh.points[used], dtype=float)
        triangles = np.array(
            [[remap[int(n)] for n in tri] for tri in raw_triangles], dtype=np.int64
        )
        p = vertices[triangles]
        cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        area = 0.5 * np.linalg.norm(cross, axis=1)
        normals = cross / np.maximum(2.0 * area[:, None], 1e-30)
        surfaces[name] = Surface(name, vertices, triangles, normals)
    return surfaces


def _closest_on_triangles(point: np.ndarray, s: Surface) -> tuple[np.ndarray, int]:
    """Closest point on a triangular mesh + index of the triangle.

    The candidate is determined from four projections: the three edges and the
    plane of the triangle (only if the foot point lies inside the triangle).
    This is more robust than a sequence of barycentric region tests and also
    handles degenerate triangles without division by zero.
    """
    p = np.asarray(point, dtype=float).reshape(3)
    if len(s.triangles) == 0:
        raise ValueError(f"Mesh {s.name!r} contains no triangles")

    a = s.vertices[s.triangles[:, 0]]
    b = s.vertices[s.triangles[:, 1]]
    c = s.vertices[s.triangles[:, 2]]

    def closest_on_segment(start: np.ndarray, end: np.ndarray) -> np.ndarray:
        direction = end - start
        length_sq = np.einsum("ij,ij->i", direction, direction)
        t = np.divide(
            np.einsum("ij,ij->i", p - start, direction),
            length_sq,
            out=np.zeros_like(length_sq),
            where=length_sq > 1e-30,
        )
        return start + np.clip(t, 0.0, 1.0)[:, None] * direction

    edge_ab = closest_on_segment(a, b)
    edge_bc = closest_on_segment(b, c)
    edge_ca = closest_on_segment(c, a)

    normal = np.cross(b - a, c - a)
    normal_sq = np.einsum("ij,ij->i", normal, normal)
    plane_distance = np.einsum("ij,ij->i", p - a, normal)
    plane_point = p - np.divide(
        plane_distance,
        normal_sq,
        out=np.zeros_like(normal_sq),
        where=normal_sq > 1e-30,
    )[:, None] * normal

    # Check the barycentric coordinates of the projected point.
    v0, v1, v2 = b - a, c - a, plane_point - a
    d00 = np.einsum("ij,ij->i", v0, v0)
    d01 = np.einsum("ij,ij->i", v0, v1)
    d11 = np.einsum("ij,ij->i", v1, v1)
    d20 = np.einsum("ij,ij->i", v2, v0)
    d21 = np.einsum("ij,ij->i", v2, v1)
    denom = d00 * d11 - d01 * d01
    v = np.divide(
        d11 * d20 - d01 * d21,
        denom,
        out=np.full_like(denom, -1.0),
        where=np.abs(denom) > 1e-30,
    )
    w = np.divide(
        d00 * d21 - d01 * d20,
        denom,
        out=np.full_like(denom, -1.0),
        where=np.abs(denom) > 1e-30,
    )
    inside = (np.abs(denom) > 1e-30) & (v >= 0.0) & (w >= 0.0) & (v + w <= 1.0)

    candidates = np.stack([edge_ab, edge_bc, edge_ca, plane_point], axis=1)
    distances = np.linalg.norm(candidates - p, axis=2)
    distances[:, 3] = np.where(inside, distances[:, 3], np.inf)

    tri_idx, candidate_idx = np.unravel_index(
        int(np.argmin(distances)), distances.shape
    )
    return candidates[tri_idx, candidate_idx], int(tri_idx)


def _wireframe_xyz(
    vertices: np.ndarray, triangles: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Line coordinates of all triangle edges (NaN separates the triangles)."""
    rows = np.arange(len(triangles)) * 5
    coords = [np.full(len(triangles) * 5, np.nan) for _ in range(3)]
    for offset, column in enumerate((0, 1, 2, 0)):
        nodes = vertices[triangles[:, column]]
        for axis in range(3):
            coords[axis][rows + offset] = nodes[:, axis]
    return coords[0], coords[1], coords[2]


class Scene:
    """Build the transformed scene and resolve the contact point."""

    def __init__(
        self,
        cfg: dict[str, Any],
        surfaces: dict[str, Surface],
        params: SceneParams | None = None,
    ) -> None:
        self.cfg = cfg
        self.plate = surfaces["teller"]
        self.spoon = surfaces["loeffel"]
        self.params = params or SceneParams()
        self.warning: str | None = None
        self.contact_radius_effective_m: float = 0.0
        self.plate_contact: np.ndarray | None = None          # global (incl. ground)
        self.plate_contact_local: np.ndarray | None = None    # physics frame (plate-local)
        self.spoon_contact_local: np.ndarray | None = None    # spoon-local
        self.spoon_contact_global: np.ndarray | None = None   # global (incl. ground)
        self.spoon_translation_m: np.ndarray | None = None    # spoon placement translation
        self.spoon_rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.plate_vertices_global: np.ndarray | None = None
        self.spoon_vertices_global: np.ndarray | None = None
        self.min_distance: float | None = None

    def _ground_offset(self) -> np.ndarray:
        z = self.plate.vertices[:, 2]
        zmin, zmax = float(z.min()), float(z.max())
        mode = self.params.ground_mode
        if mode == "Fussring":
            return np.array([0.0, 0.0, -zmin])
        if mode == "Oberseite":
            return np.array([0.0, 0.0, -zmax])
        return np.zeros(3)  # center: the local plate center stays at z=0

    def resolve(self) -> None:
        p = self.params
        rotation = _euler_matrix(p.spoon_rotation_deg)
        ground = self._ground_offset()

        # --- Target point on the actual plate surface ---
        radius = float(self.cfg["geometry"]["plate"]["radius_m"])
        requested_r = float(p.contact_radius_m)
        r = requested_r
        self.warning = None
        if r > p.max_radius_fraction * radius:
            r = p.max_radius_fraction * radius
            self.warning = (
                f"Contact radius limited to {r:.4f} m: further out there is "
                "no plate surface left."
            )
        self.contact_radius_effective_m = r
        query = np.array(
            [
                r * np.cos(np.radians(p.contact_angle_deg)),
                r * np.sin(np.radians(p.contact_angle_deg)),
                0.0,
            ]
        )

        # Surface selection: top, rim side, or automatic.
        centroids = self.plate.vertices[self.plate.triangles].mean(axis=1)
        radial = np.linalg.norm(centroids[:, :2], axis=1)
        surface_mode = p.contact_surface
        if surface_mode == "Automatisch":
            # Near the outer rim the closest point is usually on the
            # rim side; switch to it automatically from 92% of the radius.
            surface_mode = (
                "Rand"
                if requested_r > 0.92 * p.max_radius_fraction * radius
                else "Oberseite"
            )
        if surface_mode == "Rand":
            mask = (np.abs(self.plate.normals[:, 2]) < 0.3) & (radial > 0.85 * radius)
        else:
            mask = self.plate.normals[:, 2] > 0.05
        if not mask.any():
            mask = np.ones(len(self.plate.triangles), dtype=bool)
        candidate = Surface(
            self.plate.name,
            self.plate.vertices,
            self.plate.triangles[mask],
            self.plate.normals[mask],
        )
        contact_plate, tri_idx = _closest_on_triangles(query, candidate)
        normal = candidate.normals[tri_idx]
        if np.dot(normal, contact_plate) < 0:
            normal = -normal
        target = contact_plate + p.gap_m * normal

        # --- Contact point on the spoon surface (local) ---
        # The physical contact point is the deepest point of the spoon after
        # rotation (for an inclined bowl, this may be an edge or handle location).
        # Its local coordinates are shifted so that it lands on the target point.
        # A pure "closest point to the target" would often pick the inner shell
        # of the hollow bowl and would therefore be physically wrong.
        rotated = self.spoon.vertices @ rotation.T
        deepest = int(np.argmin(rotated[:, 2]))
        contact_spoon_local = self.spoon.vertices[deepest]
        spoon_translation = target - rotated[deepest]

        self.plate_contact = contact_plate + ground
        self.plate_contact_local = contact_plate
        self.spoon_contact_local = contact_spoon_local
        self.spoon_contact_global = target + ground
        self.spoon_translation_m = spoon_translation
        self.spoon_rotation_deg = p.spoon_rotation_deg
        self.plate_vertices_global = self.plate.vertices + ground
        self.spoon_vertices_global = (
            self.spoon.vertices @ rotation.T + spoon_translation + ground
        )

        # --- Collision check (approximation via mesh nodes) ---
        if self.spoon_vertices_global is not None:
            tree = cKDTree(self.plate_vertices_global)
            distance, _ = tree.query(self.spoon_vertices_global)
            self.min_distance = float(distance.min())
            if self.min_distance < p.gap_m * 0.5:
                collision = (
                    "The spoon comes very close to the plate or even intersects it "
                    f"(smallest node distance {self.min_distance * 1e3:.2f} mm)."
                )
                self.warning = f"{self.warning} {collision}" if self.warning else collision

    def physics_geom(self, cfg: dict[str, Any]) -> dict[str, Any]:
        """Geom dict for pipeline.run(), without the visualization ground offset.

        The acoustics still compute in the plate-local frame. The spoon is placed
        exactly as determined by the contact finder; the ground offset matters
        only for the 3D view.
        """
        if self.plate_contact_local is None:
            self.resolve()
        plate = cfg["geometry"]["plate"]
        return {
            "radius_m": float(plate["radius_m"]),
            "thickness_m": float(plate["thickness_m"]),
            "contact_point_m": self.plate_contact_local.tolist(),
            "contact_points_m": {
                "teller": self.plate_contact_local.tolist(),
                "messer": self.spoon_contact_local.tolist(),
            },
            "placement": {
                "loeffel_translation_m": self.spoon_translation_m.tolist(),
                "loeffel_rotation_deg": list(self.spoon_rotation_deg),
            },
            "knife": dict(cfg["geometry"].get("messer", {})),
            "contact_radius_m": self.contact_radius_effective_m,
            "pulse_duration_s": pulse_duration_for_radius(
                float(cfg["contact"]["pulse_duration_s"]),
                float(plate["radius_m"]),
                self.contact_radius_effective_m,
            ),
        }

    def figure(
        self, *, wireframe: bool = False, camera: dict[str, Any] | None = None
    ) -> go.Figure:
        """3D view of the bodies.

        By default opaque and smoothly shaded: previously ``opacity=0.85`` let
        the underside show through (dark spots, a visible foot ring). With
        ``wireframe=True`` only the triangle edges are drawn as lines, without
        filled surfaces.

        ``camera`` is set only during the first build. The app passes it once
        and then uses a stable chart key so that the user-rotated camera is
        preserved when parameters change.
        """
        if self.plate_vertices_global is None:
            self.resolve()
        fig = go.Figure()
        lighting = dict(
            ambient=0.85,
            diffuse=0.7,
            specular=0.25,
            roughness=0.55,
            fresnel=0.05,
        )
        bodies = (
            (self.plate_vertices_global, self.plate, "#7fa8d6", "#4f7fb8", "Plate"),
            (self.spoon_vertices_global, self.spoon, "#c6cad1", "#8f959e", "Spoon"),
        )
        for vertices, surface, color, line_color, name in bodies:
            if wireframe:
                x, y, z = _wireframe_xyz(vertices, surface.triangles)
                fig.add_trace(
                    go.Scatter3d(
                        x=x,
                        y=y,
                        z=z,
                        mode="lines",
                        line=dict(color=line_color, width=1),
                        name=name,
                        hoverinfo="skip",
                    )
                )
            else:
                fig.add_trace(
                    go.Mesh3d(
                        x=vertices[:, 0],
                        y=vertices[:, 1],
                        z=vertices[:, 2],
                        i=surface.triangles[:, 0],
                        j=surface.triangles[:, 1],
                        k=surface.triangles[:, 2],
                        color=color,
                        opacity=1.0,
                        flatshading=False,
                        lighting=lighting,
                        name=name,
                        hoverinfo="name",
                    )
                )
        # z=0 plane as a background reference (only in the surface view).
        if not wireframe:
            extent = max(
                float(np.abs(self.plate_vertices_global[:, 0]).max()),
                float(np.abs(self.plate_vertices_global[:, 1]).max()),
                0.15,
            )
            fig.add_trace(
                go.Surface(
                    x=[-extent, extent],
                    y=[-extent, extent],
                    z=[[0.0, 0.0], [0.0, 0.0]],
                    colorscale=[[0.0, "#e9e9e9"], [1.0, "#e9e9e9"]],
                    showscale=False,
                    opacity=0.12,
                    name="z = 0",
                    hoverinfo="skip",
                )
            )
        if self.plate_contact is not None:
            fig.add_trace(
                go.Scatter3d(
                    x=[self.plate_contact[0]],
                    y=[self.plate_contact[1]],
                    z=[self.plate_contact[2]],
                    mode="markers",
                    marker=dict(size=6, color="#e45756"),
                    name="Contact point",
                )
            )
        scene = dict(
            xaxis=dict(
                title="x [m]", showgrid=False, zeroline=False, showbackground=False
            ),
            yaxis=dict(
                title="y [m]", showgrid=False, zeroline=False, showbackground=False
            ),
            zaxis=dict(
                title="z [m]", showgrid=False, zeroline=False, showbackground=False
            ),
            aspectmode="data",
        )
        if camera is not None:
            scene["camera"] = camera
        fig.update_layout(
            scene=scene,
            # Plotly thus preserves the rotated camera/zoom on figure updates.
            uirevision="scene",
            margin=dict(l=0, r=0, t=40, b=0),
            legend=dict(orientation="h"),
            height=480,
        )
        return fig


def modal_excitation(
    cfg: dict[str, Any], geom: dict[str, Any]
) -> dict[str, list[tuple[float, float]]]:
    """Per mode: (frequency, force projection w_m) at the current contact point.

    Uses the fast approximation via the nearest FEM node; the actual acoustics
    still use the linear 3D interpolation in ``modal.py``.
    """
    from ..fem.modal import force_weight, load_modal_modes

    result: dict[str, list[tuple[float, float]]] = {}
    for body in ("teller", "messer"):
        modes = load_modal_modes(cfg, body)
        point = np.asarray(geom["contact_points_m"][body], dtype=float)
        result[body] = [
            (
                float(mode["frequency_hz"]),
                float(force_weight(mode, point, geom, nearest=True)),
            )
            for mode in modes
        ]
    return result
