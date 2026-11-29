"""Orchestrierung des ersten MVP in der Reihenfolge des Projektplans.

AP-00 Konfiguration -> AP-01/02 Geometrie -> AP-03/04 Netze ->
AP-05/06 Moden -> AP-07 Kraftpuls -> AP-09/10 Druck -> AP-11 WAV.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from . import audio, contact, mesh_input, modal, radiation
from .config import load_config, load_materials, output_path


def build_geometry(cfg: dict[str, Any]) -> dict[str, Any]:
    """Szenario-Geometrie inkl. Placement und koerperlokaler Kontaktpunkte.

    Verwendet denselben Kontaktfinder wie die Streamlit-App. Damit liefern
    CLI und App exakt dieselbe Anschlagpose (frueher wich der CLI-Pfad ab,
    weil er den Loeffel-Kontaktpunkt nur aus dem Weltpunkt zurueckrechnete).
    """
    from .scene import Scene, SceneParams, load_scene_surfaces

    plate = cfg["geometry"]["plate"]
    placement = cfg["geometry"].get("placement", {})
    knife = cfg["geometry"].get("messer", {})
    params = SceneParams(
        contact_surface="Oberseite",
        contact_radius_m=float(plate["contact_radius_m"]),
        contact_angle_deg=float(plate["contact_angle_deg"]),
        spoon_rotation_deg=tuple(
            float(value) for value in placement.get("loeffel_rotation_deg", (0, 0, 0))
        ),
        gap_m=float(knife.get("gap_m", 0.0005)),
    )
    scene = Scene(cfg, load_scene_surfaces(cfg), params)
    scene.resolve()
    geom = scene.physics_geom(cfg)
    geom["knife"] = dict(knife)
    return geom


def run(
    config_path: str | None = None, geom: dict[str, Any] | None = None
) -> dict[str, Any]:
    cfg = load_config(config_path)
    mats = load_materials()
    print("[AP-00] Konfiguration und Materialkatalog geladen")

    # Optional kann die Szene (z. B. aus app.py) die Geometrie inklusive
    # berechnetem Kontaktpunkt und Placement uebergeben. Ohne Override bleibt
    # der config-basierte Ausgangspunkt erhalten.
    if geom is None:
        geom = build_geometry(cfg)
    print(
        f"[AP-01] Mesh-Input: {cfg['geometry']['mesh']['teller']} + "
        f"{cfg['geometry']['mesh']['loeffel']}"
    )

    mesh_meta = mesh_input.build_acoustic_surfaces(cfg, geom)
    teller_meta = mesh_meta["bodies"]["teller"]
    spoon_meta = mesh_meta["bodies"]["loeffel"]
    print(
        f"[AP-03/04] Mesh: {teller_meta['n_volume_elements']} + "
        f"{spoon_meta['n_volume_elements']} Volumenelemente, "
        f"{teller_meta['n_boundary_triangles']} Teller-Dreiecke, "
        f"{spoon_meta['n_boundary_triangles']} Loeffel-Dreiecke"
    )

    modal.clear_caches()
    modes_by_body = modal.build_modal_sets(cfg, mats, geom)
    for name in ("teller", "messer"):
        modes = modes_by_body.get(name, [])
        print(
            f"[AP-05/06] {name}: "
            + ", ".join(f"{m['frequency_hz']:.0f} Hz" for m in modes)
        )

    fs = int(cfg["simulation"]["sample_rate_hz"])
    duration = float(cfg["simulation"]["duration_s"])
    contact_mode = cfg["contact"].get("mode", "analytic_pulse").lower()
    if contact_mode == "calculix":
        from .contact_dynamic import build_dynamic_contact

        contact_duration = float(cfg["contact"]["contact_duration_s"])
        report = build_dynamic_contact(cfg, geom, fs, contact_duration)
        data = np.load(output_path(cfg, "dynamic_force.npz"))
        force = data["force_N"]
        print(
            f"[AP-08] CalculiX-Kontakt: {report['n_contact_steps']} Schritte, "
            f"Spitze {report['peak_force_N']:.2f} N, "
            f"Impuls {report['impulse_Ns'] * 1000:.4f} mN·s"
        )
    else:
        tau = float(geom.get("pulse_duration_s") or cfg["contact"]["pulse_duration_s"])
        _, force = contact.build_force(cfg, fs, duration, pulse_duration_s=tau)
        print(
            f"[AP-07] Halbsinuspuls: tau = {tau * 1e3:.4f} ms, "
            f"Impuls {force.sum() / fs * 1000:.4f} mN·s"
        )
    impulse = float(np.trapezoid(force, np.arange(len(force)) / fs))

    surfaces = {
        "teller": dict(np.load(output_path(cfg, "acoustic_surface_full.npz"))),
        "messer": dict(np.load(output_path(cfg, "messer_surface_full.npz"))),
    }
    print(f"[AP-10] Akustik-Backend: {cfg['acoustics'].get('backend', 'rayleigh')}")
    _, _, pressure = radiation.compute_pressure(
        cfg, geom, modes_by_body, surfaces, force, fs
    )
    print(
        f"[AP-09/10] Druck am Mikrofon: Spitze {np.max(np.abs(pressure)) * 1000:.4f} mPa, "
        f"RMS {np.sqrt(np.mean(pressure**2)) * 1000:.4f} mPa"
    )

    export = audio.write_wav(cfg, pressure, fs)
    print(f"[AP-11] WAV geschrieben: {export['file']} (Gain {export['gain']})")

    summary = {
        "status": "ok",
        "geometry": geom,
        "mesh": mesh_meta,
        "n_modes": {k: len(v) for k, v in modes_by_body.items()},
        "impulse_Ns": impulse,
        "pressure_peak_pa": float(np.max(np.abs(pressure))),
        "export": export,
    }
    output_path(cfg, "run_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary
