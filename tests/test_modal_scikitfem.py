"""Plausibilitätstest der scikit-fem Modalanalyse.

Der Teller ist jetzt elastisch auf dem Fussring gelagert (früher: starr
eingespannt); daher wird seine Grundfrequenz nicht mehr gegen die alten
CalculiX-Werte geprüft, sondern gegen den physikalisch sinnvollen Bereich
zwischen gelagerter (~317 Hz) und eingespannter (~488 Hz) Platte.
Der Löffel bleibt am Stiel eingespannt und wird weiterhin gegen die
CalculiX-Referenz verglichen.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest

from iges_zu_klang import fem_modal
from iges_zu_klang.config import load_config, load_materials, output_path

MESSER_REFERENCE_HZ = [81.2, 193.9, 778.5, 879.3, 1783.2, 2370.5, 4585.4, 5305.3]


@pytest.mark.slow
def test_scikit_fem_plausibility(tmp_path):
    cfg = copy.deepcopy(load_config())
    cfg["output_dir"] = str(tmp_path)
    modes = fem_modal.build_all_modes(cfg, load_materials())

    for body in ("teller", "messer"):
        frequencies = [m["frequency_hz"] for m in modes[body]]
        assert len(frequencies) == int(cfg["modal"]["n_modes"])
        assert all(f > 0 for f in frequencies)
        assert frequencies == sorted(frequencies)

    # Teller: elastische Lagerung zwischen "gelagert" und "eingespannt".
    assert 300.0 < modes["teller"][0]["frequency_hz"] < 500.0

    # Löffel: weiterhin starr am Stiel, alte Referenz gilt.
    for got, want in zip(
        [m["frequency_hz"] for m in modes["messer"][:8]], MESSER_REFERENCE_HZ
    ):
        assert abs(got - want) / want < 0.01

    # Massennormierung und Interface-Format.
    for body in ("teller", "messer"):
        mode = modes[body][0]
        assert mode["kind"] == "fem3d"
        assert mode["modal_mass_kg"] == 1.0
        assert len(mode["fem_points"]) == len(mode["fem_disp"])
        assert np.asarray(mode["fem_disp"]).shape[1] == 3

    assert output_path(cfg, "fem_modal_report.json").exists()
