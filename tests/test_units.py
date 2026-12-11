"""Fast unit tests for geometry, orientation, and configuration."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from klangkulisse.contact import contact_dynamic
from klangkulisse.fem import modal
from klangkulisse.geometry import mesh_input
from klangkulisse.acoustics.bem import apply_band_limit
from klangkulisse.config import load_config, output_path, validate_config
from klangkulisse.pipeline import build_geometry


def _cfg_in_tmp(tmp_path):
    cfg = copy.deepcopy(load_config())
    cfg["output_dir"] = str(tmp_path)
    return cfg


def test_orientation_signed_volume_and_element_count(tmp_path):
    cfg = _cfg_in_tmp(tmp_path)
    geom = build_geometry(cfg)
    meta = mesh_input.build_acoustic_surfaces(cfg, geom)

    teller = dict(np.load(output_path(cfg, "acoustic_surface_full.npz")))
    messer = dict(np.load(output_path(cfg, "messer_surface_full.npz")))

    # Volume count from the mesh (C3D10: 10 nodes per element).
    assert meta["bodies"]["teller"]["n_volume_elements"] == 4536
    assert meta["bodies"]["loeffel"]["n_volume_elements"] == 1755

    # Outward-oriented closed surfaces have positive volume.
    v_teller = mesh_input._signed_volume(teller["vertices"], teller["elements"])
    v_messer = mesh_input._signed_volume(messer["vertices"], messer["elements"])
    assert v_teller == pytest.approx(1.3248e-4, rel=0.02)
    assert v_messer == pytest.approx(7.4409e-6, rel=0.02)
    assert v_teller > 0 and v_messer > 0

    for name in ("teller", "loeffel"):
        body = meta["bodies"][name]
        assert body["orientation_matched_faces"] == body["orientation_total_faces"]


def test_placement_gap(tmp_path):
    cfg = _cfg_in_tmp(tmp_path)
    geom = build_geometry(cfg)
    mesh_input.build_acoustic_surfaces(cfg, geom)

    teller = dict(np.load(output_path(cfg, "acoustic_surface_full.npz")))
    messer = dict(np.load(output_path(cfg, "messer_surface_full.npz")))

    plate_top = float(teller["vertices"][:, 2].max())
    spoon_bottom = float(messer["vertices"][:, 2].min())
    gap = float(cfg["geometry"]["messer"]["gap_m"])
    assert spoon_bottom - plate_top == pytest.approx(gap, abs=1e-5)

    # No bowl node may lie inside the plate cylinder.
    xy = np.hypot(messer["vertices"][:, 0], messer["vertices"][:, 1])
    inside = (xy <= cfg["geometry"]["plate"]["radius_m"]) & (
        messer["vertices"][:, 2] <= plate_top
    )
    assert not inside.any()

    # Contact points: plate on top, spoon at the lowest point of the bowl.
    assert geom["contact_points_m"]["teller"][2] == pytest.approx(plate_top)
    assert geom["contact_points_m"]["messer"][0] == pytest.approx(0.0, abs=1e-3)
    assert geom["contact_points_m"]["messer"][2] == pytest.approx(
        -cfg["geometry"]["messer"]["bowl_c_m"], abs=1e-3
    )


def test_rayleigh_area_weighting(tmp_path):
    cfg = _cfg_in_tmp(tmp_path)
    cfg["acoustics"]["max_points"] = 10
    geom = build_geometry(cfg)
    mesh_input.build_acoustic_surfaces(cfg, geom)

    full = dict(np.load(output_path(cfg, "acoustic_surface_full.npz")))
    top_area = float(full["area"][full["side"] == 0].sum())
    rayleigh = dict(np.load(output_path(cfg, "acoustic_surface.npz")))
    assert len(rayleigh["area"]) == 10
    assert float(rayleigh["area"].sum()) == pytest.approx(top_area, rel=1e-6)


def test_band_limit():
    freqs = np.array([0.0, 100.0, 7000.0, 6500.0, 8000.0, 9000.0])
    spectrum = np.ones(len(freqs), dtype=complex)
    out = apply_band_limit(spectrum, freqs, 8000.0, 0.85)
    assert out[0] == 1  # DC is later set to 0 separately
    assert out[1] == pytest.approx(1.0)  # 100 Hz
    assert out[3] == pytest.approx(1.0)  # 6500 Hz < taper0 = 6800 Hz
    assert 0.0 < out[2].real < 1.0  # 7000 Hz in the taper region
    assert out[4] == 0.0  # f_max
    assert out[5] == 0.0  # above f_max


def test_ap08_initial_condition_syntax(tmp_path):
    mesh = {
        "points": np.array(
            [
                [0.0, 0.0, 0.001], [0.01, 0.0, 0.001], [0.0, 0.01, 0.001], [0.0, 0.0, 0.0],
                [0.1, 0.0, 0.0015], [0.11, 0.0, 0.0015],
                [0.1, 0.01, 0.0015], [0.1, 0.0, 0.0025],
            ]
        ),
        "elements": {"TELLER": [[0, 1, 2, 3]], "MESSER": [[4, 5, 6, 7]]},
        "rim": [0],
        "knife_nodes": [4, 5, 6, 7],
        "plate_top": [0, 1, 2],
        "knife_tip": [4, 5, 6],
        "slave_areas": {4: 1e-6, 5: 1e-6, 6: 1e-6},
        "z_plate_top": 0.001,
        "z_knife_bottom": 0.0015,
    }
    work = tmp_path / "ccx_contact"
    work.mkdir()
    path = contact_dynamic._write_input(mesh, work, velocity=0.05, duration=0.0005)
    lines = path.read_text(encoding="utf-8").splitlines()
    idx = lines.index("*INITIAL CONDITIONS, TYPE=VELOCITY")
    assert lines[idx + 1] == "MESSERK, 3, -5.000000e-02"


def test_config_validation_and_output_sanitization():
    cfg = load_config()
    validate_config(cfg)
    bad = copy.deepcopy(cfg)
    bad["acoustics"]["f_max_hz"] = 30000.0
    with pytest.raises(ValueError, match="Nyquist"):
        validate_config(bad)
    path = output_path(cfg, "../../evil.wav")
    assert path.name == "evil.wav"
    assert ".." not in path.parts


def test_modal_cache_clear():
    modal._interpolators["dummy"] = None
    modal._vector_interpolators["dummy"] = None
    modal.clear_caches()
    assert not modal._interpolators
    assert not modal._vector_interpolators


def test_discrete_spectrum_roundtrip():
    """pressure.npz['spectrum'] is a discrete rfft, not Pa/Hz."""
    fs = 48000
    t = np.arange(1200) / fs
    p = np.sin(2 * np.pi * 440 * t) + 0.3 * np.sin(2 * np.pi * 3131 * t)
    spectrum = np.fft.rfft(p)
    restored = np.fft.irfft(spectrum, n=len(p))
    assert restored == pytest.approx(p, abs=1e-12)


def test_mode_shape_3d_matches_mode_vector():
    """With z, mode_shape uses the real 3D interpolation."""
    points = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        dtype=float,
    )
    disp = np.array([[0, 0, 1], [0, 0, 2], [0, 0, 3], [0, 0, 4]], dtype=float)
    mode = {
        "id": "synthetic",
        "kind": "fem3d",
        "fem_points": points.tolist(),
        "fem_disp": disp.tolist(),
    }
    query = np.array([[0.1, 0.1, 0.1], [0.2, 0.1, 0.2]])
    modal.clear_caches()
    from_3d = modal.mode_shape(
        mode, query[:, 0], query[:, 1], {"radius_m": 1.0}, z=query[:, 2]
    )
    expected = modal.mode_vector(mode, query)[:, 2]
    assert from_3d == pytest.approx(expected)
