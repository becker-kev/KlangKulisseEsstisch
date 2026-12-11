"""Radiation: modal surface velocity and sound pressure.

Two backends:
- ``rayleigh``: sound-hard plane, free field (fast approximation)
- ``bempp``: true Helmholtz exterior problem with Bempp-cl on the closed
  surface (top, bottom, edge)

Both use the same modal velocity coefficients (I-06).
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from ..config import output_path
from ..fem.modal import force_weight, mode_shape


def modal_coefficients(
    cfg: dict[str, Any],
    geom: dict[str, Any],
    modes: list[dict[str, Any]],
    force: np.ndarray,
    freqs: np.ndarray,
    contact_point: np.ndarray | list[float] | None = None,
) -> np.ndarray:
    """c[m, k]: complex amplitude of mode m at the surface."""
    # rfft returns sums over samples. Division by fs is the chosen scaling of
    # the discrete spectrum; it is NOT a conversion to a continuous Pa/Hz
    # spectrum. pressure.npz remains the discrete-time back-transformation and
    # is self-consistent.
    force_spectrum = np.fft.rfft(force) / float(cfg["simulation"]["sample_rate_hz"])
    point = geom["contact_point_m"] if contact_point is None else contact_point
    weights = np.array([force_weight(m, point, geom) for m in modes])
    omega_n = 2.0 * np.pi * np.array([m["frequency_hz"] for m in modes])
    zeta = np.array([m["damping_ratio"] for m in modes])
    mass = np.array([m["modal_mass_kg"] for m in modes])
    omega = 2.0 * np.pi * freqs

    coeffs = np.zeros((len(modes), len(freqs)), dtype=np.complex128)
    for k in range(1, len(freqs)):
        denom = mass * (omega_n**2 - omega[k] ** 2 + 2j * zeta * omega_n * omega[k])
        q = weights * force_spectrum[k] / denom
        coeffs[:, k] = 1j * omega[k] * q
    return coeffs


def _rayleigh_pressure(
    cfg: dict[str, Any],
    geom: dict[str, Any],
    modes: list[dict[str, Any]],
    surface: dict[str, Any],
    coeffs: np.ndarray,
    freqs: np.ndarray,
) -> np.ndarray:
    ac = cfg["acoustics"]
    c0, rho0 = float(ac["c0_m_s"]), float(ac["rho0_kg_m3"])
    mic = np.asarray(ac["microphone"]["position_m"], dtype=float)
    f_max = float(ac["f_max_hz"])
    taper0 = float(ac["taper_fraction"]) * f_max

    pts = np.asarray(surface["centroid"], dtype=float)
    areas = np.asarray(surface["area"], dtype=float)
    R = np.linalg.norm(mic - pts, axis=1)
    from ..fem.modal import mode_vector_world

    phi_rows = []
    for mode in modes:
        if mode.get("kind") in ("fem", "fem3d"):
            # True 3D interpolation in the world frame (placement is taken into account).
            phi_rows.append(mode_vector_world(mode, pts, geom)[:, 2])
        else:
            phi_rows.append(mode_shape(mode, pts[:, 0], pts[:, 1], geom))
    phi = np.stack(phi_rows)

    p_spec = np.zeros(len(freqs), dtype=np.complex128)
    for k in range(1, len(freqs)):
        f = freqs[k]
        if f > f_max:
            break
        omega = 2.0 * np.pi * f
        green = np.exp(-1j * (omega / c0) * np.maximum(R, 1e-6)) / np.maximum(R, 1e-6)
        velocity = np.sum(coeffs[:, k, None] * phi, axis=0)
        p_spec[k] = 1j * omega * rho0 / (2.0 * np.pi) * np.sum(velocity * areas * green)
        if f > taper0:
            s = (f_max - f) / max(f_max - taper0, 1e-9)
            p_spec[k] *= max(s, 0.0)
    return p_spec


def compute_pressure(
    cfg: dict[str, Any],
    geom: dict[str, Any],
    modes_by_body: dict[str, list[dict[str, Any]]],
    surfaces: dict[str, dict[str, Any]],
    force: np.ndarray,
    sample_rate: int,
    *,
    reuse_cache: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = len(force)
    freqs = np.fft.rfftfreq(n, 1.0 / sample_rate)

    backend = cfg["acoustics"].get("backend", "rayleigh").lower()
    coeff_parts: list[np.ndarray] = []
    bodies: list[dict[str, Any]] = []
    for name, modes in modes_by_body.items():
        if not modes or name not in surfaces:
            continue
        contact = geom.get("contact_points_m", {}).get(name, geom.get("contact_point_m"))
        coeff_parts.append(
            modal_coefficients(cfg, geom, modes, force, freqs, contact_point=contact)
        )
        bodies.append({"name": name, "modes": modes, "surface": surfaces[name]})
    if not coeff_parts:
        raise ValueError("No modes with a corresponding acoustic surface available")
    coeffs = np.vstack(coeff_parts)

    if backend == "bempp":
        from .bem import bem_radiation

        p_spec = bem_radiation(cfg, geom, bodies, coeffs, freqs, reuse_cache=reuse_cache)
    elif backend == "rayleigh":
        plate_modes = modes_by_body.get("teller", [])
        plate_contact = geom.get("contact_points_m", {}).get(
            "teller", geom.get("contact_point_m")
        )
        plate_c = modal_coefficients(
            cfg, geom, plate_modes, force, freqs, contact_point=plate_contact
        )
        p_spec = _rayleigh_pressure(
            cfg, geom, plate_modes, surfaces["teller"], plate_c, freqs
        )
    else:
        raise ValueError(f"Unknown acoustics backend: {backend}")

    p_time = np.fft.irfft(p_spec, n=n)
    np.savez(
        output_path(cfg, "pressure.npz"),
        frequency_hz=freqs,
        spectrum=p_spec,
        time_s=np.arange(n) / sample_rate,
        pressure_pa=p_time,
    )
    meta = {
        "backend": backend,
        "f_max_hz": float(cfg["acoustics"]["f_max_hz"]),
        "n_frequencies": int(len(freqs)),
        "peak_pressure_pa": float(np.max(np.abs(p_time))),
        "rms_pressure_pa": float(np.sqrt(np.mean(p_time**2))),
        "spectrum_convention": "discrete NumPy rfft/irfft (Pa), not Pa/Hz",
        "microphone_position_m": np.asarray(
            cfg["acoustics"]["microphone"]["position_m"], dtype=float
        ).tolist(),
    }
    output_path(cfg, "acoustic_report.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return freqs, p_spec, p_time
