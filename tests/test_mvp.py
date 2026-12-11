"""Smoke tests for the first MVP (fast tests without a solver)."""

import json
import wave
from pathlib import Path

import numpy as np
import pytest

from klangkulisse.contact import contact
from klangkulisse.geometry import mesh_input
from klangkulisse.config import ROOT, load_config, load_materials, output_path


def test_config_and_units():
    cfg = load_config()
    mats = load_materials()
    assert cfg["geometry"]["plate"]["radius_m"] == 0.130
    assert mats["teller"]["density_kg_m3"] == 2400.0
    assert (ROOT / "config/config.yaml").exists()


def test_mesh_input_files():
    cfg = load_config()
    for key, expected_tets in (("teller", 4536), ("loeffel", 1755)):
        path = mesh_input._resolve(cfg["geometry"]["mesh"][key])
        assert path.exists()
        mesh = mesh_input.load_gmsh_mesh(path)
        assert len(mesh["points"]) > 100
        assert len(mesh["triangles"]) > 100
        assert mesh["n_tet"] == expected_tets
        assert len(mesh["volume_elements"]) == expected_tets


def test_half_sine_impulse():
    cfg = load_config()
    fs = int(cfg["simulation"]["sample_rate_hz"])
    t, force = contact.build_force(cfg, fs, 0.05)
    target = cfg["contact"]["impulse_Ns"]
    assert abs(np.trapezoid(force, t) - target) / target < 0.02
    assert force.max() > 0


@pytest.mark.slow
def test_end_to_end_wav():
    from klangkulisse.pipeline import run

    summary = run()
    assert summary["status"] == "ok"
    assert summary["mesh"]["n_acoustic_points"] > 0
    assert summary["n_modes"]["teller"] >= 1
    assert summary["n_modes"]["messer"] >= 1

    wav_path = output_path(load_config(), "mvp_plate.wav")
    assert wav_path.exists()
    with wave.open(str(wav_path), "rb") as wav:
        assert wav.getframerate() == 48000
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    assert len(samples) == 14400
    assert np.count_nonzero(samples) > 1000
    assert np.max(np.abs(samples)) > 100

    cfg = load_config()
    report = json.loads(output_path(cfg, "acoustic_report.json").read_text())
    assert report["backend"] == "bempp"
    assert Path(output_path(cfg, "bem_report.json")).exists()
