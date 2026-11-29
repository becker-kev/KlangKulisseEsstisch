"""Interaktive Szene: lokale Koerper, Transformationen und Kontaktauflösung.

Jeder Koerper liegt in seinem eigenen lokalen Frame. Die Szene stellt den
Teller auf die z=0-Ebene und platziert den Löffel so, dass seine Oberfläche
den gewünschten Kontaktpunkt auf der *echten* Teller-Oberfläche berührt.
Die Rechnung bleibt dabei im Teller-lokalen Physik-Frame; der Ground-Offset
wird erst für die Visualisierung draufgelegt.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import meshio as mio
import numpy as np
import plotly.graph_objects as go
from scipy.spatial import cKDTree

from .contact import pulse_duration_for_radius
from .mesh_input import _euler_matrix, _resolve


@dataclass
class Surface:
    """Dreiecksnetz eines Koerpers im lokalen Frame."""

    name: str
    vertices: np.ndarray
    triangles: np.ndarray
    normals: np.ndarray


@dataclass
class SceneParams:
    ground_mode: str = "Fussring"  # Fussring | Mitte | Oberseite
    contact_surface: str = "Oberseite"  # Oberseite | Rand | Automatisch
    contact_radius_m: float = 0.0
    contact_angle_deg: float = 0.0
    spoon_rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    gap_m: float = 0.0005
    max_radius_fraction: float = 1.0  # Rand ist jetzt elastisch gelagert, nicht eingespannt


def load_scene_surfaces(cfg: dict[str, Any]) -> dict[str, Surface]:
    """Laedt beide akustischen Oberflaechen aus den .msh-Dateien (lokal).

    Bewusst ueber meshio und nicht ueber ``load_gmsh_mesh``: Gmsh ruft in
    ``gmsh.initialize()`` ``signal.signal()`` auf, was in Streamlit-Skript-
    Threads (und allgemeinen Worker-Threads) eine ValueError ausloest.
    meshio ist reines Python und damit thread-sicher.
    """
    surfaces: dict[str, Surface] = {}
    for name, key in (("teller", "teller"), ("loeffel", "loeffel")):
        path = _resolve(cfg["geometry"]["mesh"][key])
        mesh = mio.read(str(path))
        # Prefix kommt vom Koerper, nicht vom Dateinamen: der realistische
        # Teller heisst teller_real.msh, nutzt aber weiterhin ACOUSTIC_TELLER.
        group = f"ACOUSTIC_{name.upper()}"
        if group not in mesh.cell_sets_dict:
            raise RuntimeError(
                f"{path.name}: Physical Group {group!r} fehlt "
                f"(vorhanden: {', '.join(sorted(mesh.cell_sets_dict))})"
            )
        if "triangle6" not in mesh.cell_sets_dict[group]:
            raise RuntimeError(
                f"{path.name}: Gruppe {group!r} enthaelt keine triangle6-Zellen"
            )
        cells = mesh.cell_sets_dict[group]["triangle6"]
        # Erste drei Knoten der quadratischen Dreiecke = Eckknoten.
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
    """Naechster Punkt auf einem Dreiecksnetz + Index des Dreiecks.

    Der Kandidat wird aus vier Projektionen bestimmt: die drei Kanten und die
    Ebene des Dreiecks (nur falls der Fusspunkt innerhalb des Dreiecks liegt).
    Das ist robuster als eine Folge von baryzentrischen Regionstests und
    behandelt auch entartete Dreiecke ohne Division durch null.
    """
    p = np.asarray(point, dtype=float).reshape(3)
    if len(s.triangles) == 0:
        raise ValueError(f"Netz {s.name!r} enthaelt keine Dreiecke")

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

    # Baryzentrische Koordinaten des projizierten Punktes pruefen.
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
    """Linienkoordinaten aller Dreieckskanten (NaN trennt die Dreiecke)."""
    rows = np.arange(len(triangles)) * 5
    coords = [np.full(len(triangles) * 5, np.nan) for _ in range(3)]
    for offset, column in enumerate((0, 1, 2, 0)):
        nodes = vertices[triangles[:, column]]
        for axis in range(3):
            coords[axis][rows + offset] = nodes[:, axis]
    return coords[0], coords[1], coords[2]


class Scene:
    """Baut die transformierte Szene und loest den Kontaktpunkt auf."""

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
        self.plate_contact: np.ndarray | None = None          # global (inkl. Ground)
        self.plate_contact_local: np.ndarray | None = None    # Physik-Frame (Teller-lokal)
        self.spoon_contact_local: np.ndarray | None = None    # Loeffel-lokal
        self.spoon_contact_global: np.ndarray | None = None   # global (inkl. Ground)
        self.spoon_translation_m: np.ndarray | None = None    # Loeffel-Placement translation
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
        return np.zeros(3)  # Mitte: lokale Plattenmitte bleibt bei z=0

    def resolve(self) -> None:
        p = self.params
        rotation = _euler_matrix(p.spoon_rotation_deg)
        ground = self._ground_offset()

        # --- Zielpunkt auf der echten Teller-Oberflaeche ---
        radius = float(self.cfg["geometry"]["plate"]["radius_m"])
        requested_r = float(p.contact_radius_m)
        r = requested_r
        self.warning = None
        if r > p.max_radius_fraction * radius:
            r = p.max_radius_fraction * radius
            self.warning = (
                f"Anschlagradius auf {r:.4f} m begrenzt: weiter aussen liegt "
                "keine Tellerfläche mehr."
            )
        self.contact_radius_effective_m = r
        query = np.array(
            [
                r * np.cos(np.radians(p.contact_angle_deg)),
                r * np.sin(np.radians(p.contact_angle_deg)),
                0.0,
            ]
        )

        # Flächenauswahl: Oberseite, Randseite oder automatisch.
        centroids = self.plate.vertices[self.plate.triangles].mean(axis=1)
        radial = np.linalg.norm(centroids[:, :2], axis=1)
        surface_mode = p.contact_surface
        if surface_mode == "Automatisch":
            # Nahe am Aussenrand liegt der naechste Punkt meist auf der
            # Randseite; ab 92 % des Radius automatisch dorthin wechseln.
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

        # --- Kontaktpunkt auf der Laffenoberflaeche (lokal) ---
        # Der physicalische Anschlag ist der tiefste Punkt des Löffels nach
        # Rotation (bei geneigter Laffe ggf. eine Kante/Griffstelle). Dessen
        # lokale Koordinaten werden so verschoben, dass er auf dem Zielpunkt
        # landet. Ein reiner "naechster Punkt zum Ziel" waere bei der hohlen
        # Laffe oft die Innenschale und damit physikalisch falsch.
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

        # --- Kollisions-Check (Naeherung ueber Mesh-Knoten) ---
        if self.spoon_vertices_global is not None:
            tree = cKDTree(self.plate_vertices_global)
            distance, _ = tree.query(self.spoon_vertices_global)
            self.min_distance = float(distance.min())
            if self.min_distance < p.gap_m * 0.5:
                collision = (
                    "Der Löffel kommt dem Teller sehr nah bzw. schneidet ihn "
                    f"(kleinster Knotenabstand {self.min_distance * 1e3:.2f} mm)."
                )
                self.warning = f"{self.warning} {collision}" if self.warning else collision

    def physics_geom(self, cfg: dict[str, Any]) -> dict[str, Any]:
        """Geom-Dict fuer pipeline.run(), ohne Visualisierungs-Ground-Offset.

        Die Akustik rechnet weiterhin im Teller-lokalen Frame. Der Loeffel
        wird genau so platziert, wie ihn der Kontaktfinder bestimmt hat; der
        Ground-Offset ist nur fuer die 3D-Ansicht relevant.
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
        """3D-Ansicht der Koerper.

        Standardmaessig deckend und weich schattiert: frueher liess
        ``opacity=0.85`` die Unterseite durchscheinen (dunkle Flecken, sichtbarer
        Fussring). Mit ``wireframe=True`` werden stattdessen nur die
        Dreieckskanten als Linien gezeichnet, ohne gefuellte Flaechen.

        ``camera`` wird nur beim ersten Aufbau gesetzt. Die App uebergibt ihn
        nur einmal und nutzt danach einen stabilen Chart-Key, damit die vom
        Nutzer gedrehte Kamera bei Parameteraenderungen erhalten bleibt.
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
            (self.plate_vertices_global, self.plate, "#7fa8d6", "#4f7fb8", "Teller"),
            (self.spoon_vertices_global, self.spoon, "#c6cad1", "#8f959e", "Löffel"),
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
        # z=0-Ebene als zurueckhaltende Referenz (nur in der Flachenansicht).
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
                    name="Kontaktpunkt",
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
            # Plotly behaelt damit gedrehte Kamera/Zoom bei Figure-Updates.
            uirevision="scene",
            margin=dict(l=0, r=0, t=40, b=0),
            legend=dict(orientation="h"),
            height=480,
        )
        return fig


def modal_excitation(
    cfg: dict[str, Any], geom: dict[str, Any]
) -> dict[str, list[tuple[float, float]]]:
    """Pro Modus: (Frequenz, Kraftprojektion w_m) am aktuellen Kontaktpunkt.

    Nutzt die schnelle Naeherung ueber den naechsten FEM-Knoten; fuer die
    eigentliche Akustik bleibt die lineare 3D-Interpolation in ``modal.py``.
    """
    from .modal import force_weight, load_modal_modes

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
