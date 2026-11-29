"""Mesh-only Input: liest die beiden Gmsh-Meshs und liefert alles Weitere.

Die Dateien in assets/mesh/ sind die einzigen Geometrie-Inputs. Aus ihnen
werden exakt die akustischen Flaechennetze erzeugt, die auch BEM und
Visualisierung verwenden. Die Modalanalyse nutzt denselben Mesh via
scikit-fem (AP-05/06).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import meshio as mio
import numpy as np

from .config import output_path, project_root


def _resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else project_root() / p


def _triangle_data(
    points: np.ndarray, tris: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    p = points[tris]
    centroid = p.mean(axis=1)
    cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    normals = cross / np.maximum(2.0 * areas[:, None], 1e-30)
    return centroid, areas, normals


def _signed_volume(points: np.ndarray, tris: np.ndarray) -> float:
    p = points[tris]
    return float(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6.0)


def _euler_matrix(rotation_deg: list[float] | tuple[float, ...]) -> np.ndarray:
    rx, ry, rz = np.radians(np.asarray(rotation_deg, dtype=float))
    cx, sx = np.cos(rx), np.sin(rx)
    cy, sy = np.cos(ry), np.sin(ry)
    cz, sz = np.cos(rz), np.sin(rz)
    rx_m = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=float)
    ry_m = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=float)
    rz_m = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=float)
    return rz_m @ ry_m @ rx_m


def apply_placement(points: np.ndarray, placement: dict[str, Any] | None) -> np.ndarray:
    """Starre Transformation des Loeffels in das Teller-Weltframe."""
    if not placement:
        return np.asarray(points, dtype=float)
    rotation = placement.get("loeffel_rotation_deg", [0.0, 0.0, 0.0])
    translation = placement.get("loeffel_translation_m", [0.0, 0.0, 0.0])
    matrix = _euler_matrix(rotation)
    return np.asarray(points, dtype=float) @ matrix.T + np.asarray(translation, dtype=float)


def world_to_local(point: np.ndarray, placement: dict[str, Any] | None) -> np.ndarray:
    """Inverse der Loeffel-Placement-Transformation."""
    if not placement:
        return np.asarray(point, dtype=float)
    rotation = placement.get("loeffel_rotation_deg", [0.0, 0.0, 0.0])
    translation = placement.get("loeffel_translation_m", [0.0, 0.0, 0.0])
    matrix = _euler_matrix(rotation)
    return matrix.T @ (np.asarray(point, dtype=float) - np.asarray(translation, dtype=float))


def _tet_faces(tet: np.ndarray) -> tuple[tuple[int, int, int], ...]:
    a, b, c, d = (int(x) for x in tet)
    return ((a, b, c), (a, d, b), (b, d, c), (c, d, a))


def _orient_from_tets(
    points: np.ndarray, tris: np.ndarray, volume_elements: np.ndarray
) -> tuple[np.ndarray, int, int]:
    """Orientiert Grenzflaechen-Dreiecke konsistent nach aussen.

    Fuer jedes Dreieck wird die zugehoerige Tetraeder-Flaeche gesucht. Der
    Gegenknoten des Tetraeders liegt im Inneren; zeigt die Dreiecksnormale
    zu ihm, wird das Dreieck umgedreht. Das funktioniert auch fuer konkave
    Koerper (Laffe) und Innenringe (Tellerfuss), wo Zentroid-Heuristiken
    versagen.
    """
    if volume_elements.size == 0:
        return tris, 0, len(tris)

    face_map: dict[tuple[int, int, int], tuple[tuple[int, int, int], int]] = {}
    for tet in volume_elements:
        for face, opposite in zip(_tet_faces(tet), (tet[3], tet[2], tet[0], tet[1])):
            key = tuple(sorted(face))
            # Bei internen Flaechen gibt es mehrere Tetraeder; die erste
            # Zuordnung reicht fuer die Orientierungsentscheidung.
            face_map.setdefault(key, (face, int(opposite)))

    oriented = np.array(tris, dtype=np.int64, copy=True)
    matched = 0
    for i, tri in enumerate(oriented):
        key = tuple(sorted(int(x) for x in tri))
        entry = face_map.get(key)
        if entry is None:
            continue
        matched += 1
        _, opposite = entry
        p = points[tri]
        normal = np.cross(p[1] - p[0], p[2] - p[0])
        centroid = p.mean(axis=0)
        if np.dot(normal, centroid - points[opposite]) < 0.0:
            oriented[i] = tri[[0, 2, 1]]
    return oriented, matched, len(oriented)


def load_gmsh_mesh(path: str | Path, prefix: str | None = None) -> dict[str, Any]:
    """Liest eine .msh ueber meshio (thread-sicher, kein Gmsh-Signal-Handler).

    Gmsh ruft in ``initialize()`` ``signal.signal()`` auf; das scheitert in
    Streamlit-Worker-Threads. meshio liefert dieselben Knoten, Dreiecks- und
    Tetraeder-Connectivities als reines Python.
    """
    mesh = mio.read(str(path))
    points = np.asarray(mesh.points, dtype=float)
    cell_sets = mesh.cell_sets_dict
    prefix = prefix or Path(path).stem.upper()

    def corner_cells(group: str, cell_type: str, corners: int) -> np.ndarray | None:
        if group not in cell_sets or cell_type not in cell_sets[group]:
            return None
        indices = np.asarray(cell_sets[group][cell_type], dtype=np.int64)
        cells = np.asarray(mesh.cells_dict[cell_type], dtype=np.int64)[indices]
        return cells[:, :corners]

    acoustic = corner_cells(f"ACOUSTIC_{prefix}", "triangle6", 3)
    if acoustic is None or len(acoustic) == 0:
        raise RuntimeError(f"Keine Dreiecke in Gruppe ACOUSTIC_{prefix}")
    fix = corner_cells(f"FIX_{prefix}", "triangle6", 3)
    if fix is None:
        fix = np.empty((0, 3), dtype=np.int64)
    volume = corner_cells(f"SOLID_{prefix}", "tetra10", 4)
    if volume is None:
        volume = np.empty((0, 4), dtype=np.int64)

    return {
        "points": points,
        "triangles": acoustic,
        "fix_points": np.unique(fix),
        "n_tet": len(volume),
        "volume_elements": volume,
        "element_types": [11] if len(volume) else [],
    }


def build_acoustic_surfaces(cfg: dict[str, Any], geom: dict[str, Any]) -> dict[str, Any]:
    """AP-04: akustische Grenzflaechen aus den Mesh-Dateien erzeugen."""
    mesh_cfg = cfg["geometry"]["mesh"]
    meta: dict[str, Any] = {"backend": "mesh_files", "bodies": {}}

    for name, key in (("teller", "teller"), ("loeffel", "loeffel")):
        path = _resolve(mesh_cfg[key])
        data = load_gmsh_mesh(path, prefix=name.upper())
        points = data["points"]
        tris = data["triangles"]

        # Orientierung noch in den Original-Node-Indizes bestimmen: die
        # Tetraeder-Connectivity bezieht sich auf `points`, nicht auf die
        # spaeter kompaktierte Vertex-Liste.
        oriented, matched, total = _orient_from_tets(
            points, tris, data["volume_elements"]
        )
        used = np.unique(oriented)
        remap = {int(old): new for new, old in enumerate(used)}
        vertices = points[used]
        elements = np.array(
            [[remap[int(n)] for n in tri] for tri in oriented], dtype=np.int32
        )
        if name == "loeffel":
            vertices = apply_placement(vertices, geom.get("placement"))

        centroid, areas, normals = _triangle_data(vertices, elements)

        if name == "teller":
            thick = geom["thickness_m"]
            # Nicht mehr nur exakt z = +-h/2: der realistische Teller hat
            # eine Mulde und einen hochgezogenen Rand, dessen Oberseite
            # zwischen 0 und +3,5 mm liegt.
            side = np.where(
                centroid[:, 2] > 0.0,
                0,
                np.where(centroid[:, 2] < -thick / 2 + 1e-4, 1, 2),
            )
        else:
            side = np.full(len(elements), 3, dtype=np.int8)

        # Sicherheitsnetz: eine geschlossene, nach aussen orientierte
        # Oberflaeche muss ein positives Volumen haben.
        volume = _signed_volume(vertices, elements)
        if volume < 0.0:
            elements = elements[:, [0, 2, 1]]
            centroid, areas, normals = _triangle_data(vertices, elements)
            volume = -volume

        surface_file = (
            "acoustic_surface_full.npz"
            if name == "teller"
            else "messer_surface_full.npz"
        )
        np.savez(
            output_path(cfg, surface_file),
            vertices=vertices,
            elements=elements,
            centroid=centroid,
            area=areas,
            normal=normals,
            side=side,
        )
        np.savez(
            output_path(cfg, f"{name}_volume_mesh.npz"),
            nodes=points,
            fix_nodes=data["fix_points"],
            n_tet=data["n_tet"],
        )
        meta["bodies"][name] = {
            "file": str(path),
            "n_nodes": int(len(points)),
            "n_volume_elements": int(data["n_tet"]),
            "n_boundary_triangles": int(len(elements)),
            "surface_area_m2": float(areas.sum()),
            "signed_volume_m3": float(volume),
            "orientation_matched_faces": int(matched),
            "orientation_total_faces": int(total),
        }

    # Kompatibler Interface-I-03 fuer das Rayleigh-Backend (nur Teller-Oberseite)
    teller = dict(np.load(output_path(cfg, "acoustic_surface_full.npz")))
    top = teller["side"] == 0
    pts, areas = teller["centroid"][top], teller["area"][top]
    total_area = float(areas.sum())
    max_points = int(cfg["acoustics"].get("max_points", 400))
    if len(pts) > max_points:
        idx = np.linspace(0, len(pts) - 1, max_points, dtype=int)
        pts, areas = pts[idx], areas[idx]
        # Flaechengewichtung erhalten: sonst unterschlaegt das Rayleigh-
        # Integral den nicht ausgewaehlten Teil der Telleroberseite.
        if areas.sum() > 0.0:
            areas = areas * (total_area / float(areas.sum()))
    np.savez(
        output_path(cfg, "acoustic_surface.npz"),
        centroid=pts,
        area=areas,
        normal=np.tile([0.0, 0.0, 1.0], (len(pts), 1)),
    )
    meta["n_acoustic_points"] = int(len(pts))
    output_path(cfg, "mesh_report.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return meta
