"""Orchestrate the first MVP in the order of the project plan.

The stages load the configuration, resolve the geometry, build the meshes,
compute the modes, apply the contact pulse, calculate the acoustic pressure,
and export a WAV file.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from .acoustics import audio, radiation
from .config import load_config, load_materials, output_path
from .contact import contact
from .fem import modal
from .geometry import mesh_input


def build_geometry(cfg: dict[str, Any]) -> dict[str, Any]:
    """Scenario geometry including placement and body-local contact points.

    Uses the same contact finder as the Streamlit app so that the CLI and the
    app produce exactly the same strike pose (previously the CLI path differed
    because it back-calculated the spoon contact point only from the world
    point).
    """
    from .geometry.scene import Scene, SceneParams, load_scene_surfaces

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
    config_path: str | None = None,
    geom: dict[str, Any] | None = None,
    *,
    reuse_cache: bool = True,
) -> dict[str, Any]:
    cfg = load_config(config_path)
    mats = load_materials()
    print("[config] Configuration and materials catalog loaded")

    # Optionally, the scene (e.g. from app.py) can pass in the geometry
    # including the computed contact point and placement. Without an override,
    # the configuration-based starting point is retained.
    if geom is None:
        geom = build_geometry(cfg)
    print(
        f"[geometry] Mesh input: {cfg['geometry']['mesh']['teller']} + "
        f"{cfg['geometry']['mesh']['loeffel']}"
    )

    mesh_meta = mesh_input.build_acoustic_surfaces(cfg, geom)
    teller_meta = mesh_meta["bodies"]["teller"]
    spoon_meta = mesh_meta["bodies"]["loeffel"]
    print(
        f"[mesh] Mesh: {teller_meta['n_volume_elements']} + "
        f"{spoon_meta['n_volume_elements']} volume elements, "
        f"{teller_meta['n_boundary_triangles']} plate triangles, "
        f"{spoon_meta['n_boundary_triangles']} spoon triangles"
    )

    modal.clear_caches()
    modes_by_body = modal.build_modal_sets(cfg, mats, geom, reuse_cache=reuse_cache)
    for name in ("teller", "messer"):
        modes = modes_by_body.get(name, [])
        print(
            f"[modes] {name}: "
            + ", ".join(f"{m['frequency_hz']:.0f} Hz" for m in modes)
        )

    fs = int(cfg["simulation"]["sample_rate_hz"])
    duration = float(cfg["simulation"]["duration_s"])
    contact_mode = cfg["contact"].get("mode", "analytic_pulse").lower()
    if contact_mode == "calculix":
        from .contact.contact_dynamic import build_dynamic_contact

        contact_duration = float(cfg["contact"]["contact_duration_s"])
        report = build_dynamic_contact(cfg, geom, fs, contact_duration)
        data = np.load(output_path(cfg, "dynamic_force.npz"))
        force = data["force_N"]
        print(
            f"[contact] CalculiX contact: {report['n_contact_steps']} steps, "
            f"peak {report['peak_force_N']:.2f} N, "
            f"impulse {report['impulse_Ns'] * 1000:.4f} mN·s"
        )
    else:
        tau = float(geom.get("pulse_duration_s") or cfg["contact"]["pulse_duration_s"])
        _, force = contact.build_force(cfg, fs, duration, pulse_duration_s=tau)
        print(
            f"[pulse] Half-sine pulse: tau = {tau * 1e3:.4f} ms, "
            f"impulse {force.sum() / fs * 1000:.4f} mN·s"
        )
    impulse = float(np.trapezoid(force, np.arange(len(force)) / fs))

    surfaces = {
        "teller": dict(np.load(output_path(cfg, "acoustic_surface_full.npz"))),
        "messer": dict(np.load(output_path(cfg, "messer_surface_full.npz"))),
    }
    print(f"[acoustics] Acoustics backend: {cfg['acoustics'].get('backend', 'rayleigh')}")
    _, _, pressure = radiation.compute_pressure(
        cfg, geom, modes_by_body, surfaces, force, fs, reuse_cache=reuse_cache
    )
    print(
        f"[pressure] Pressure at microphone: peak {np.max(np.abs(pressure)) * 1000:.4f} mPa, "
        f"RMS {np.sqrt(np.mean(pressure**2)) * 1000:.4f} mPa"
    )

    export = audio.write_wav(cfg, pressure, fs)
    print(f"[export] WAV written: {export['file']} (gain {export['gain']})")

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
