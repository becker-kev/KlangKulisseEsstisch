"""Load the configuration and the materials catalog."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


def project_root() -> Path:
    """Find the project root (source tree, environment variable, or CWD)."""
    env = os.environ.get("KLANGKULISSE_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    candidates = (
        Path.cwd(),
        *Path.cwd().parents,
        Path(__file__).resolve().parents[1],  # site-packages for a wheel installation
        ROOT,
    )
    for candidate in candidates:
        if (candidate / "config" / "config.yaml").is_file():
            return candidate
    return ROOT


def load_yaml(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_absolute():
        p = project_root() / p
    with p.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"YAML must contain a mapping: {p}")
    return data


def _require(mapping: dict[str, Any], key: str, context: str) -> Any:
    if key not in mapping:
        raise ValueError(f"{context}: required field '{key}' is missing")
    return mapping[key]


def _positive(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not number > 0.0:
        raise ValueError(f"{name} must be > 0, got {number}")
    return number


def _non_negative(value: Any, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if number < 0.0:
        raise ValueError(f"{name} must be >= 0, got {number}")
    return number


def validate_config(cfg: dict[str, Any]) -> None:
    """Early, comprehensible validation of the central configuration."""
    if not isinstance(cfg, dict):
        raise ValueError("Configuration must be a mapping")

    geometry = _require(cfg, "geometry", "config")
    plate = _require(geometry, "plate", "geometry")
    radius = _positive(_require(plate, "radius_m", "geometry.plate"), "geometry.plate.radius_m")
    _positive(_require(plate, "thickness_m", "geometry.plate"), "geometry.plate.thickness_m")
    contact_r = _non_negative(
        _require(plate, "contact_radius_m", "geometry.plate"),
        "geometry.plate.contact_radius_m",
    )
    if contact_r > radius:
        raise ValueError("geometry.plate.contact_radius_m must not be greater than radius_m")
    if "contact_angle_deg" not in plate:
        raise ValueError("geometry.plate: required field 'contact_angle_deg' is missing")

    support = _require(geometry, "support", "geometry")
    inner = _positive(
        _require(support, "inner_radius_m", "geometry.support"),
        "geometry.support.inner_radius_m",
    )
    outer = _positive(
        _require(support, "outer_radius_m", "geometry.support"),
        "geometry.support.outer_radius_m",
    )
    if outer <= inner:
        raise ValueError("geometry.support.outer_radius_m must be > inner_radius_m")
    _positive(
        _require(support, "vertical_stiffness_n_per_m", "geometry.support"),
        "geometry.support.vertical_stiffness_n_per_m",
    )
    horizontal_fraction = float(
        support.get("horizontal_stiffness_fraction", 0.1)
    )
    if not 0.0 <= horizontal_fraction <= 1.0:
        raise ValueError(
            "geometry.support.horizontal_stiffness_fraction must be in [0, 1]"
        )

    mesh = _require(geometry, "mesh", "geometry")
    for key in ("teller", "loeffel"):
        if not mesh.get(key):
            raise ValueError(f"geometry.mesh.{key} is missing")

    placement = geometry.get("placement", {})
    if not isinstance(placement, dict):
        raise ValueError("geometry.placement must be a mapping")
    trans = placement.get("loeffel_translation_m", [0.0, 0.0, 0.0])
    rot = placement.get("loeffel_rotation_deg", [0.0, 0.0, 0.0])
    if not isinstance(trans, list) or not isinstance(rot, list) or len(trans) != 3 or len(rot) != 3:
        raise ValueError("geometry.placement: translation/rotation must have 3 values")

    acoustics = _require(cfg, "acoustics", "config")
    c0 = _positive(_require(acoustics, "c0_m_s", "acoustics"), "acoustics.c0_m_s")
    _positive(_require(acoustics, "rho0_kg_m3", "acoustics"), "acoustics.rho0_kg_m3")
    f_max = _positive(_require(acoustics, "f_max_hz", "acoustics"), "acoustics.f_max_hz")
    taper = float(_require(acoustics, "taper_fraction", "acoustics"))
    if not 0.0 <= taper <= 1.0:
        raise ValueError("acoustics.taper_fraction must be between 0 and 1")
    backend = str(acoustics.get("backend", "bempp")).lower()
    if backend not in {"bempp", "rayleigh"}:
        raise ValueError(f"acoustics.backend must be 'bempp' or 'rayleigh', got {backend!r}")
    if int(acoustics.get("max_points", 400)) <= 0:
        raise ValueError("acoustics.max_points must be > 0")
    if backend == "bempp":
        bem = acoustics.get("bem")
        if not isinstance(bem, dict):
            raise ValueError("acoustics.bem is missing for backend='bempp'")
        if int(bem.get("n_frequencies", 0)) <= 0:
            raise ValueError("acoustics.bem.n_frequencies must be > 0")
        if float(bem.get("stabilization", 0.0)) < 0.0:
            raise ValueError("acoustics.bem.stabilization must be >= 0")
    mic = acoustics.get("microphone", {}).get("position_m")
    if not isinstance(mic, list) or len(mic) != 3:
        raise ValueError("acoustics.microphone.position_m must have 3 values")

    simulation = _require(cfg, "simulation", "config")
    fs = _positive(
        _require(simulation, "sample_rate_hz", "simulation"),
        "simulation.sample_rate_hz",
    )
    _positive(_require(simulation, "duration_s", "simulation"), "simulation.duration_s")
    if f_max >= fs / 2.0:
        raise ValueError(
            f"acoustics.f_max_hz ({f_max}) must be below the Nyquist frequency ({fs / 2.0})"
        )
    if c0 <= 0:
        raise ValueError("acoustics.c0_m_s must be > 0")

    modal = _require(cfg, "modal", "config")
    source = str(modal.get("source", "scikit_fem")).lower()
    if source not in {"scikit_fem", "surrogate"}:
        raise ValueError(
            f"modal.source must be 'scikit_fem' or 'surrogate', got {source!r}"
        )
    if int(modal.get("n_modes", 0)) <= 0:
        raise ValueError("modal.n_modes must be > 0")
    for override in ("n_modes_teller", "n_modes_messer"):
        if override in modal and int(modal[override]) <= 0:
            raise ValueError(f"modal.{override} must be > 0")
    zeta = float(modal.get("damping_ratio", 0.0))
    if not 0.0 <= zeta < 1.0:
        raise ValueError("modal.damping_ratio must be in [0, 1)")
    mass_fraction = float(modal.get("eff_modal_mass_fraction", 0.5))
    if not 0.0 < mass_fraction <= 1.0:
        raise ValueError("modal.eff_modal_mass_fraction must be in (0, 1]")

    contact = _require(cfg, "contact", "config")
    mode = str(contact.get("mode", "analytic_pulse")).lower()
    if mode not in {"analytic_pulse", "calculix"}:
        raise ValueError(
            f"contact.mode must be 'analytic_pulse' or 'calculix', got {mode!r}"
        )
    _positive(_require(contact, "impulse_Ns", "contact"), "contact.impulse_Ns")
    _positive(
        _require(contact, "pulse_duration_s", "contact"),
        "contact.pulse_duration_s",
    )
    _non_negative(
        contact.get("pulse_offset_s", 0.0), "contact.pulse_offset_s"
    )
    if mode == "calculix":
        messer = geometry.get("messer")
        if not isinstance(messer, dict):
            raise ValueError("contact.mode=calculix requires geometry.messer")
        for key in (
            "gap_m",
            "blade_length_m",
            "blade_width_m",
            "blade_thickness_m",
            "handle_length_m",
            "handle_width_m",
            "handle_height_m",
        ):
            _positive(_require(messer, key, "geometry.messer"), f"geometry.messer.{key}")

    export = _require(cfg, "export", "config")
    _positive(_require(export, "gain", "export"), "export.gain")
    if not str(export.get("wav_filename", "")).strip():
        raise ValueError("export.wav_filename is missing")

    if not str(cfg.get("output_dir", "")).strip():
        raise ValueError("output_dir is missing")


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg = load_yaml(path or "config/config.yaml")
    validate_config(cfg)
    return cfg


def load_materials(path: str | Path | None = None) -> dict[str, Any]:
    return load_yaml(path or "config/materials.yaml")


def output_directory(cfg: dict[str, Any]) -> Path:
    """Directory in which all artefacts of this configuration are written."""
    out = Path(cfg.get("output_dir", "outputs/mvp"))
    if not out.is_absolute():
        root = project_root()
        # For a wheel installation (config in site-packages), write relative to
        # the current working directory instead of into site-packages.
        if not (root / "pyproject.toml").is_file() and Path.cwd() != root:
            out = Path.cwd() / out
        else:
            out = root / out
    return out


def output_path(cfg: dict[str, Any], filename: str) -> Path:
    # Use only the file name: prevents path traversal from the configuration.
    name = Path(str(filename)).name
    if not name or name in {".", ".."}:
        raise ValueError(f"Invalid output file name: {filename!r}")
    out = output_directory(cfg)
    out.mkdir(parents=True, exist_ok=True)
    return out / name
