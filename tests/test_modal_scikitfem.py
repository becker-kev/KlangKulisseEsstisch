"""Plausibility test of the scikit-fem modal analysis.

The plate is now elastically supported on the foot ring (previously: rigidly
clamped); therefore its fundamental frequency is no longer checked against the
old CalculiX values, but against the physically plausible range between a
supported (~317 Hz) and a clamped (~488 Hz) plate.
The spoon remains clamped at the handle and is still compared against the
CalculiX reference.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest

from klangkulisse.fem import fem_modal
from klangkulisse.config import load_config, load_materials, output_path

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

    # Plate: elastic support between "supported" and "clamped".
    assert 300.0 < modes["teller"][0]["frequency_hz"] < 500.0

    # Spoon: still rigidly clamped at the handle, old reference applies.
    for got, want in zip(
        [m["frequency_hz"] for m in modes["messer"][:8]], MESSER_REFERENCE_HZ
    ):
        assert abs(got - want) / want < 0.01

    # Mass normalization and interface format.
    for body in ("teller", "messer"):
        mode = modes[body][0]
        assert mode["kind"] == "fem3d"
        assert mode["modal_mass_kg"] == 1.0
        assert len(mode["fem_points"]) == len(mode["fem_disp"])
        assert np.asarray(mode["fem_disp"]).shape[1] == 3

    assert output_path(cfg, "fem_modal_report.json").exists()
