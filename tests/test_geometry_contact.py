"""Regression tests for the contact point, placement, and compact modal data."""

from __future__ import annotations

import copy
import json

import numpy as np
import pytest

from klangkulisse.fem import modal
from klangkulisse.geometry import mesh_input
from klangkulisse.config import load_config, output_path, validate_config
from klangkulisse.geometry.mesh_input import _euler_matrix
from klangkulisse.geometry.scene import Surface, _closest_on_triangles


def _brute_closest_on_triangle(
    point: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray
) -> np.ndarray:
    def segment(start, end):
        direction = end - start
        length_sq = float(direction @ direction)
        t = 0.0 if length_sq < 1e-30 else float((point - start) @ direction / length_sq)
        return start + np.clip(t, 0.0, 1.0) * direction

    candidates = [
        segment(a, b),
        segment(b, c),
        segment(c, a),
    ]
    normal = np.cross(b - a, c - a)
    normal_sq = float(normal @ normal)
    if normal_sq > 1e-30:
        plane_point = point - ((point - a) @ normal / normal_sq) * normal
        v0, v1, v2 = b - a, c - a, plane_point - a
        d00, d01, d11 = v0 @ v0, v0 @ v1, v1 @ v1
        d20, d21 = v2 @ v0, v2 @ v1
        denom = d00 * d11 - d01 * d01
        if abs(denom) > 1e-30:
            v = (d11 * d20 - d01 * d21) / denom
            w = (d00 * d21 - d01 * d20) / denom
            if v >= 0.0 and w >= 0.0 and v + w <= 1.0:
                candidates.append(plane_point)
    return min(candidates, key=lambda candidate: np.linalg.norm(candidate - point))


def test_closest_on_triangles_matches_brute_force():
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    surface = Surface(
        "test",
        vertices,
        np.array([[0, 1, 2]]),
        np.array([[0.0, 0.0, 1.0]]),
    )
    rng = np.random.default_rng(42)
    for _ in range(200):
        point = rng.uniform(-1.0, 2.0, size=3)
        got, _ = _closest_on_triangles(point, surface)
        expected = _brute_closest_on_triangle(point, *vertices)
        np.testing.assert_allclose(got, expected, atol=1e-12)


def test_closest_on_triangles_edge_and_vertex_regions():
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    surface = Surface(
        "test",
        vertices,
        np.array([[0, 1, 2]]),
        np.array([[0.0, 0.0, 1.0]]),
    )
    cases = {
        (0.5, -0.2, 0.3): (0.5, 0.0, 0.0),
        (-0.2, 0.5, 0.3): (0.0, 0.5, 0.0),
        (0.8, 0.8, 0.3): (0.5, 0.5, 0.0),
        (1.2, 0.1, 0.3): (1.0, 0.0, 0.0),
        (0.2, 0.2, 0.3): (0.2, 0.2, 0.0),
    }
    for point, expected in cases.items():
        got, _ = _closest_on_triangles(np.array(point), surface)
        np.testing.assert_allclose(got, expected, atol=1e-12)


def test_mode_vector_world_applies_spoon_placement():
    points = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=float,
    )
    mode = {
        "id": "placement-test",
        "kind": "fem3d",
        "body": "messer",
        "fem_points": points.tolist(),
        "fem_disp": points.tolist(),  # linear field u(x)=x
    }
    placement = {
        "loeffel_translation_m": [0.1, -0.05, 0.2],
        "loeffel_rotation_deg": [0.0, 0.0, 90.0],
    }
    rotation = _euler_matrix(placement["loeffel_rotation_deg"])
    translation = np.asarray(placement["loeffel_translation_m"])
    local = np.array([[0.2, 0.1, 0.3]])
    world = local @ rotation.T + translation

    modal.clear_caches()
    got = modal.mode_vector_world(mode, world, {"placement": placement})
    expected = local @ rotation.T
    np.testing.assert_allclose(got, expected, atol=1e-12)


def test_save_and_load_compact_modal_modes(tmp_path):
    cfg = copy.deepcopy(load_config())
    cfg["output_dir"] = str(tmp_path)
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    modes = [
        {
            "id": f"mode-{index}",
            "kind": "fem3d",
            "body": "teller",
            "force_sign": 1.0,
            "frequency_hz": 100.0 * (index + 1),
            "damping_ratio": 0.01,
            "modal_mass_kg": 1.0,
            "source": "test",
            "fem_points": points,
            "fem_disp": points * (index + 1),
        }
        for index in range(2)
    ]

    modal.clear_caches()
    modal.save_modal_modes(cfg, "teller", modes)
    assert output_path(cfg, "modal_teller.npz").is_file()
    assert output_path(cfg, "modal_teller.json").stat().st_size < 2000

    loaded = modal.load_modal_modes(cfg, "teller")
    assert [mode["frequency_hz"] for mode in loaded] == [100.0, 200.0]
    np.testing.assert_allclose(loaded[1]["fem_disp"], points * 2)
    assert loaded[0]["fem_points"] is loaded[1]["fem_points"]


def test_real_plate_mesh_and_config():
    """Realistic plate: 21 cm, depression, lip rim, foot ring."""
    cfg = load_config("config/config_real.yaml")
    assert cfg["geometry"]["plate"]["radius_m"] == pytest.approx(0.105)
    assert cfg["geometry"]["support"]["inner_radius_m"] == pytest.approx(0.056)
    assert cfg["geometry"]["support"]["outer_radius_m"] == pytest.approx(0.067)

    mesh = mesh_input.load_gmsh_mesh(
        mesh_input._resolve(cfg["geometry"]["mesh"]["teller"]), prefix="TELLER"
    )
    assert mesh["n_tet"] > 8000
    assert mesh["points"][:, :2].max() <= 0.105 + 1e-9
    assert mesh["points"][:, 2].min() >= -0.007 - 1e-9


def test_cli_geom_option_is_forwarded(monkeypatch, tmp_path):
    from klangkulisse.app import cli

    geom = {"contact_point_m": [0.0, 0.0, 0.001], "placement": {}}
    geom_path = tmp_path / "geom.json"
    geom_path.write_text(json.dumps(geom), encoding="utf-8")
    received = {}

    def fake_run(config_path=None, geom=None):
        received["config_path"] = config_path
        received["geom"] = geom
        return {}

    monkeypatch.setattr(cli, "run", fake_run)
    assert cli.main(["run", "--geom", str(geom_path)]) == 0
    assert received == {"config_path": None, "geom": geom}


def test_config_allows_contact_at_center_and_rejects_negative_radius():
    cfg = load_config()
    cfg["geometry"]["plate"]["contact_radius_m"] = 0.0
    validate_config(cfg)

    bad = copy.deepcopy(cfg)
    bad["geometry"]["plate"]["contact_radius_m"] = -0.01
    with pytest.raises(ValueError, match="contact_radius_m"):
        validate_config(bad)
