"""Tests for scenario accuracy overrides and cache fingerprints."""

from __future__ import annotations

from klangkulisse.app.scenarios import accuracy_from_cfg, apply_accuracy
from klangkulisse.cache import fingerprint
from klangkulisse.config import load_config, validate_config


def test_accuracy_roundtrip_does_not_mutate_base_config():
    cfg = load_config()
    original_backend = cfg["acoustics"]["backend"]
    accuracy = accuracy_from_cfg(cfg)
    assert accuracy["backend"] == original_backend

    overrides = {
        **accuracy,
        "backend": "rayleigh",
        "n_frequencies": 12,
        "f_max_hz": 6000.0,
        "n_modes_teller": 10,
        "n_modes_messer": 8,
        "gain": 0.5,
    }
    modified = apply_accuracy(cfg, overrides)
    validate_config(modified)

    assert modified["acoustics"]["backend"] == "rayleigh"
    assert modified["acoustics"]["bem"]["n_frequencies"] == 12
    assert modified["acoustics"]["f_max_hz"] == 6000.0
    assert modified["modal"]["n_modes"] == 10
    assert modified["modal"]["n_modes_teller"] == 10
    assert modified["modal"]["n_modes_messer"] == 8
    assert modified["export"]["gain"] == 0.5
    assert cfg["acoustics"]["backend"] == original_backend


def test_fingerprint_is_order_independent_and_sensitive():
    payload = {"mesh": "a.msh", "frequencies": [8, 16, 24]}
    same = {"frequencies": [8, 16, 24], "mesh": "a.msh"}
    changed = {"mesh": "b.msh", "frequencies": [8, 16, 24]}
    assert fingerprint(payload) == fingerprint(same)
    assert fingerprint(payload) != fingerprint(changed)
