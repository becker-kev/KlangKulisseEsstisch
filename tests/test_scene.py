"""Tests for the local scene transformation and contact resolution."""

from __future__ import annotations

import numpy as np
import pytest

from klangkulisse.config import load_config
from klangkulisse.geometry.scene import Scene, SceneParams, load_scene_surfaces


@pytest.fixture(scope="module")
def surfaces():
    return load_scene_surfaces(load_config())


def test_ground_modes(surfaces):
    cfg = load_config()
    for mode, zmin, zmax in (
        ("Fussring", 0.0, 0.008),
        ("Mitte", -0.007, 0.001),
        ("Oberseite", -0.008, 0.0),
    ):
        scene = Scene(cfg, surfaces, SceneParams(ground_mode=mode, contact_radius_m=0.0))
        scene.resolve()
        z = scene.plate_vertices_global[:, 2]
        assert z.min() == pytest.approx(zmin, abs=1e-6)
        assert z.max() == pytest.approx(zmax, abs=1e-6)


def test_default_contact_is_bowl_bottom(surfaces):
    cfg = load_config()
    scene = Scene(cfg, surfaces, SceneParams(contact_radius_m=0.0))
    scene.resolve()

    # Plate: top surface at the center, after foot-ring grounding at z = 0.008 m.
    assert abs(scene.plate_contact[0]) < 1e-4
    assert abs(scene.plate_contact[1]) < 1e-4
    assert scene.plate_contact[2] == pytest.approx(0.008, abs=1e-6)

    # Spoon: lowest point of the bowl in the local frame.
    np.testing.assert_allclose(
        scene.spoon_contact_local, [0.0, 0.0, -0.0065], atol=1e-4
    )

    gap = np.linalg.norm(scene.spoon_contact_global - scene.plate_contact)
    assert gap == pytest.approx(0.0005, abs=1e-9)


def test_contact_follows_radius_and_angle(surfaces):
    cfg = load_config()
    r, phi = 0.08, 45.0
    scene = Scene(
        cfg,
        surfaces,
        SceneParams(contact_radius_m=r, contact_angle_deg=phi),
    )
    scene.resolve()
    assert scene.plate_contact[0] == pytest.approx(r * np.cos(np.radians(phi)), abs=1e-3)
    assert scene.plate_contact[1] == pytest.approx(r * np.sin(np.radians(phi)), abs=1e-3)


def test_rotation_keeps_contact_on_surface(surfaces):
    cfg = load_config()
    scene = Scene(
        cfg,
        surfaces,
        SceneParams(spoon_rotation_deg=(30.0, 0.0, 0.0), contact_radius_m=0.05),
    )
    scene.resolve()
    # The contact point is a mesh node of the bowl.
    distances = np.linalg.norm(surfaces["loeffel"].vertices - scene.spoon_contact_local, axis=1)
    assert distances.min() < 1e-9
    assert np.linalg.norm(scene.spoon_contact_global - scene.plate_contact) == pytest.approx(
        0.0005, abs=1e-9
    )


def test_physics_geom_uses_resolved_contact(surfaces):
    cfg = load_config()
    params = SceneParams(
        contact_radius_m=0.06,
        contact_angle_deg=30.0,
        spoon_rotation_deg=(10.0, 0.0, 15.0),
    )
    scene = Scene(cfg, surfaces, params)
    scene.resolve()
    geom = scene.physics_geom(cfg)

    np.testing.assert_allclose(geom["contact_point_m"], scene.plate_contact_local)
    np.testing.assert_allclose(geom["contact_points_m"]["teller"], scene.plate_contact_local)
    np.testing.assert_allclose(geom["contact_points_m"]["messer"], scene.spoon_contact_local)
    np.testing.assert_allclose(
        geom["placement"]["loeffel_translation_m"], scene.spoon_translation_m
    )
    assert geom["placement"]["loeffel_rotation_deg"] == [10.0, 0.0, 15.0]
    assert "knife" in geom


def test_automatic_contact_surface_switches_to_rim(surfaces):
    cfg = load_config()
    params = dict(contact_radius_m=0.125, contact_angle_deg=0.0)
    automatic = Scene(cfg, surfaces, SceneParams(contact_surface="Automatisch", **params))
    rim = Scene(cfg, surfaces, SceneParams(contact_surface="Rand", **params))
    top = Scene(cfg, surfaces, SceneParams(contact_surface="Oberseite", **params))
    for scene in (automatic, rim, top):
        scene.resolve()
    np.testing.assert_allclose(automatic.plate_contact, rim.plate_contact, atol=1e-9)
    assert not np.allclose(automatic.plate_contact, top.plate_contact, atol=1e-4)


def test_radius_clamp_and_pulse_duration(surfaces):
    cfg = load_config()
    scene = Scene(
        cfg,
        surfaces,
        SceneParams(contact_radius_m=0.13, contact_angle_deg=0.0),
    )
    scene.resolve()
    radius = float(cfg["geometry"]["plate"]["radius_m"])
    assert scene.contact_radius_effective_m == pytest.approx(radius)
    assert scene.warning is None  # the rim is elastically supported, not clamped

    geom = scene.physics_geom(cfg)
    base_tau = float(cfg["contact"]["pulse_duration_s"])
    assert geom["pulse_duration_s"] < base_tau
    assert geom["pulse_duration_s"] >= 0.35 * base_tau


def test_figure_has_all_traces(surfaces):
    cfg = load_config()
    scene = Scene(cfg, surfaces, SceneParams())
    fig = scene.figure()
    assert len(fig.data) == 4  # plate, spoon, z=0 plane, contact point

    # Render opaquely: otherwise the underside/foot ring shows through the
    # top surface (dark spots) and the view appears unusable.
    for trace in fig.data[:2]:
        assert trace.type == "mesh3d"
        assert trace.opacity == 1.0
        assert trace.flatshading is False
    assert fig.layout.uirevision == "scene"


def test_wireframe_shows_only_line_traces(surfaces):
    cfg = load_config()
    scene = Scene(cfg, surfaces, SceneParams())
    fig = scene.figure(wireframe=True)

    assert len(fig.data) == 3  # plate, spoon, contact point (no z=0 surface)
    for trace in fig.data[:2]:
        assert trace.type == "scatter3d"
        assert trace.mode == "lines"
        # Each triangle ends with a NaN point so that no cross lines appear
        # between adjacent triangles.
        assert np.isnan(trace.x).any()
        body = "teller" if trace.name == "Teller" else "loeffel"
        assert len(trace.x) == 5 * len(surfaces[body].triangles)
