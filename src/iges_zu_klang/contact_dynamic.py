"""AP-08: Kontaktkraft aus einer dynamischen CalculiX-Kollision.

Es wird ein gemeinsames Explicit-Dynamic-Modell mit Teller und Messer
gebaut. Das Messer startet mit der gemessenen Relativgeschwindigkeit,
die Kontaktkraft wird von CalculiX ueber *CONTACT PRINT, CFN ausgegeben.

Das Input-Deck wird hier nur geschrieben (Dateiformat), nicht die
Kontaktmechanik -- geloest wird ausschliesslich von ccx.
"""

from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np

from .config import ROOT, output_path
from .gmsh_compat import ensure_gmsh_ready


def _ccx_path() -> Path:
    path = ROOT / ".calculix" / "bin" / "ccx"
    if not path.exists():
        raise FileNotFoundError(f"CalculiX nicht gefunden: {path}")
    return path


def _build_mesh(geom: dict[str, Any]) -> dict[str, Any]:
    """Gmsh: Teller + Messer in einer Anschlagpose, lineare Tetraeder."""
    ensure_gmsh_ready()
    import gmsh

    knife = geom["knife"]
    radius, thick = geom["radius_m"], geom["thickness_m"]
    cx, cy, _ = geom["contact_point_m"]
    # Startposition: Laffenunterseite gap_m ueber der Telleroberseite.
    z0 = thick / 2.0 + float(knife["gap_m"])
    bl, bw, bt = (float(knife[k]) for k in ("blade_length_m", "blade_width_m", "blade_thickness_m"))
    hl, hw, hh = (float(knife[k]) for k in ("handle_length_m", "handle_width_m", "handle_height_m"))

    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("anschlag")
    try:
        plate = gmsh.model.occ.addCylinder(0, 0, -thick / 2, 0, 0, thick, radius)
        blade = gmsh.model.occ.addBox(cx, cy - bw / 2, z0, bl, bw, bt)
        handle = gmsh.model.occ.addBox(cx + bl, cy - hw / 2, z0, hl, hw, hh)
        gmsh.model.occ.fuse([(3, blade)], [(3, handle)])
        gmsh.model.occ.synchronize()
        vols = gmsh.model.getEntities(3)
        if len(vols) != 2:
            raise RuntimeError(f"Zwei Koerper erwartet, gefunden {len(vols)}")
        plate_vol = next(v[1] for v in vols if v[1] == plate)
        knife_vol = next(v[1] for v in vols if v[1] != plate)

        gmsh.model.addPhysicalGroup(3, [plate_vol], name="TELLER")
        gmsh.model.addPhysicalGroup(3, [knife_vol], name="MESSER")

        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.04)
        gmsh.option.setNumber("Mesh.ElementOrder", 1)
        gmsh.model.mesh.generate(3)

        node_ids, coords, _ = gmsh.model.mesh.getNodes()
        points = np.asarray(coords, dtype=float).reshape(-1, 3)
        nid_to_idx = {int(n): i for i, n in enumerate(node_ids)}

        elements: dict[str, list[list[int]]] = {"TELLER": [], "MESSER": []}
        for name, tag in (("TELLER", plate_vol), ("MESSER", knife_vol)):
            types, _, nodes = gmsh.model.mesh.getElements(3, tag)
            for typ, ntags in zip(types, nodes):
                if typ != 4:  # C3D4
                    continue
                for tet in np.asarray(ntags, dtype=np.int64).reshape(-1, 4):
                    elements[name].append([nid_to_idx[int(n)] for n in tet])

        # Knotenmengen anhand der Geometrie
        rim = np.flatnonzero(
            (np.abs(np.hypot(points[:, 0], points[:, 1]) - radius) < 0.002)
            & (np.abs(points[:, 2]) > thick * 0.4)
        )
        plate_top = np.flatnonzero(
            (np.abs(points[:, 2] - thick / 2) < 1e-5)
            & (np.hypot(points[:, 0] - cx, points[:, 1] - cy) < 0.022)
        )
        knife_nodes = np.flatnonzero(
            (points[:, 0] > cx - 1e-6)
            & (points[:, 2] > z0 - 1e-6)
        )
        knife_tip = np.flatnonzero(
            (np.abs(points[:, 2] - z0) < 1e-5)
            & (np.abs(points[:, 0] - cx) < 0.012)
            & (np.abs(points[:, 1] - cy) < 0.012)
        )
        if len(plate_top) == 0 or len(knife_tip) == 0 or len(rim) == 0:
            raise RuntimeError("Kontakt- oder Lagerungsmengen sind leer")

        # Tributaerflaechen der Slave-Knoten (Dreiecksflaechen an der Messerspitze)
        areas: dict[int, float] = {}
        for tet in elements["MESSER"]:
            for tri in combinations(tet, 3):
                pts = points[list(tri)]
                if np.max(np.abs(pts[:, 2] - z0)) < 1e-6:
                    a = 0.5 * np.linalg.norm(
                        np.cross(pts[1] - pts[0], pts[2] - pts[0])
                    )
                    for n in tri:
                        # Schluessel ist die Gmsh-Knoten-ID, nicht der
                        # lokale Array-Index; die .frd-Ausgabe verwendet IDs.
                        node_id = int(node_ids[int(n)])
                        areas[node_id] = areas.get(node_id, 0.0) + a / 3.0

        return {
            "points": points,
            "elements": elements,
            "rim": rim,
            "plate_top": plate_top,
            "knife_nodes": knife_nodes,
            "knife_tip": knife_tip,
            "slave_areas": areas,
            "z_plate_top": thick / 2.0,
            "z_knife_bottom": z0,
        }
    finally:
        gmsh.finalize()


def _write_input(mesh: dict[str, Any], work_dir: Path, velocity: float, duration: float) -> Path:
    lines: list[str] = ["*HEADING", "Anschlag Teller-Messer", ""]
    lines.append("*NODE")
    for i, (x, y, z) in enumerate(mesh["points"]):
        lines.append(f"{i + 1}, {x:.8e}, {y:.8e}, {z:.8e}")

    eid = 0
    for name in ("TELLER", "MESSER"):
        lines.append(f"*ELEMENT, TYPE=C3D4, ELSET=E{name}")
        for quad in mesh["elements"][name]:
            eid += 1
            lines.append(f"{eid}, " + ", ".join(str(n + 1) for n in quad))

    for name, ids in (
        ("RAND", mesh["rim"]),
        ("MESSERK", mesh["knife_nodes"]),
        ("MASTER", mesh["plate_top"]),
        ("SLAVE", mesh["knife_tip"]),
    ):
        lines.append(f"*NSET, NSET={name}")
        ids = np.asarray(ids)
        for i in range(0, len(ids), 8):
            lines.append(", ".join(str(int(n) + 1) for n in ids[i : i + 8]))

    # Elementflaechen der Kontaktzonen (C3D4: 1-2-3, 1-4-2, 2-4-3, 3-4-1)
    tet_faces = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))

    def face_entries(elems: list[list[int]], z_target: float, first_id: int) -> list[str]:
        out: list[str] = []
        for i, tet in enumerate(elems):
            for f, local in enumerate(tet_faces):
                pts = mesh["points"][[tet[k] for k in local]]
                if np.max(np.abs(pts[:, 2] - z_target)) < 1e-6:
                    out.append(f"{first_id + i}, S{f + 1}")
        return out

    master = face_entries(
        mesh["elements"]["TELLER"], mesh["z_plate_top"], 1
    )
    if not master:
        raise RuntimeError("Keine Elementflaechen fuer den Kontakt gefunden")

    lines += ["*SURFACE, NAME=MAST"] + master
    lines += ["*SURFACE, NAME=SLAV, TYPE=NODE"]
    lines += [str(int(n) + 1) for n in mesh["knife_tip"]]
    lines += [
        "*SURFACE INTERACTION, NAME=SINT",
        "*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR", "1.0e7",
        "*MATERIAL, NAME=PORZELLAN", "*DENSITY", "2400.0",
        "*ELASTIC", "7.0e10, 0.22",
        "*MATERIAL, NAME=STAHL", "*DENSITY", "7850.0",
        "*ELASTIC", "2.0e11, 0.30",
        "*SOLID SECTION, ELSET=ETELLER, MATERIAL=PORZELLAN",
        "*SOLID SECTION, ELSET=EMESSER, MATERIAL=STAHL",
        "*BOUNDARY", "RAND, 1, 3",
        # CalculiX: node set, DOF, Wert (kein vierter Eintrag).
        "*INITIAL CONDITIONS, TYPE=VELOCITY", f"MESSERK, 3, {-velocity:.6e}",
        "*CONTACT PAIR, INTERACTION=SINT, TYPE=NODE TO SURFACE", "SLAV, MAST",
        "*STEP,INC=200000,NLGEOM",
        "*DYNAMIC, EXPLICIT, DIRECT", f"1.0e-7, {duration:.6e}",
        "*CONTACT FILE, FREQUENCY=20", "CSTR",
        "*END STEP",
        "",
    ]
    work_dir.mkdir(parents=True, exist_ok=True)
    path = work_dir / "anschlag.inp"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _parse_contact_frd(frd_path: Path, areas: dict[int, float]) -> tuple[np.ndarray, np.ndarray]:
    """Kontaktdruck CPRESS ueber die Slave-Knoten aufintegrieren."""
    from pygccx import enums
    from pygccx.result_reader import FrdResult

    frd = FrdResult.from_file(str(frd_path))
    sets = frd.get_result_sets_by(entity=enums.EFrdEntities.CONTACT)
    if not sets:
        raise RuntimeError("Keine Kontakt Ergebnisse in der .frd gefunden")

    comp = list(sets[0].component_names)
    if "CPRESS" not in comp:
        raise RuntimeError(
            "Kontakt-.frd enthaelt kein CPRESS (vorhanden: "
            + ", ".join(comp)
            + "). Bitte die Kontaktausgabe auf CPRESS/CFN umstellen; "
            "AP-08 bleibt damit experimentell."
        )
    pressure_idx = comp.index("CPRESS")

    times, forces = [], []
    for result in sets:
        total = 0.0
        for node_id, components in result.values.items():
            area = areas.get(int(node_id), 0.0)
            if area > 0.0:
                total += float(components[pressure_idx]) * area
        times.append(float(result.step_time))
        forces.append(total)
    return np.asarray(times), np.asarray(forces)


def build_dynamic_contact(
    cfg: dict[str, Any], geom: dict[str, Any], sample_rate: int, duration: float
) -> dict[str, Any]:
    contact_cfg = cfg["contact"]
    velocity = float(contact_cfg["impact_velocity_m_s"])
    mesh = _build_mesh(geom)
    work_dir = output_path(cfg, "ccx_contact")
    work_dir.mkdir(parents=True, exist_ok=True)
    inp = _write_input(mesh, work_dir, velocity, duration)

    import subprocess

    result = subprocess.run(
        [str(_ccx_path()), "-i", "anschlag"],
        cwd=str(work_dir),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    (work_dir / "ccx.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(
            f"CalculiX-Kontaktlauf fehlgeschlagen (exit {result.returncode}): "
            + result.stdout[-800:]
        )

    times, force = _parse_contact_frd(work_dir / "anschlag.frd", mesh["slave_areas"])
    if len(times) < 3:
        raise RuntimeError("Keine Kontaktkraft-Zeitreihe in der .dat gefunden")

    # Auf das gemeinsame FFT-Raster bringen
    t = np.arange(int(round(sample_rate * duration)), dtype=float) / sample_rate
    f = np.interp(t, times, force, left=0.0, right=0.0)
    np.savez(output_path(cfg, "dynamic_force.npz"), time_s=t, force_N=f)
    np.savetxt(
        output_path(cfg, "force_dynamic.csv"),
        np.column_stack([t, f]),
        delimiter=",",
        header="t_s,force_N",
        comments="",
    )
    report = {
        "mode": "calculix_explicit_contact",
        "impact_velocity_m_s": velocity,
        "n_contact_steps": int(len(times)),
        "peak_force_N": float(np.max(np.abs(force))),
        "contact_duration_s": float(times[-1] - times[0]),
        "impulse_Ns": float(np.trapezoid(f, t)),
        "input_deck": inp.name,
    }
    output_path(cfg, "contact_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report
