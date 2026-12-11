"""Modal data (interface I-04).

The default is the scikit-fem modal analysis (``fem_modal.py``). An analytic
Bessel surrogate for a circular plate is available as an alternative. Both
provide the same interface: frequency, damping, effective mass, and an
evaluable mode shape phi(x, y[, z]).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import Delaunay, cKDTree
from scipy.special import jv

from ..cache import cache_valid, fingerprint, write_fingerprint
from ..config import output_directory, output_path
from ..geometry.mesh_input import _euler_matrix

_interpolators: dict[str, LinearNDInterpolator] = {}
_vector_interpolators: dict[str, tuple[LinearNDInterpolator, ...]] = {}
_nearest_trees: dict[str, cKDTree] = {}


def clear_caches() -> None:
    """Clear the module caches (important for multiple runs in one process)."""
    _interpolators.clear()
    _vector_interpolators.clear()
    _nearest_trees.clear()
    _load_modal_npz.cache_clear()
    _load_modal_json.cache_clear()


def _modal_fingerprint(cfg: dict[str, Any], mats: dict[str, Any]) -> str:
    """Inputs that determine the eigenvectors: meshes, material, support and settings."""
    return fingerprint(
        {
            "mesh": cfg["geometry"]["mesh"],
            "plate": {"thickness_m": cfg["geometry"]["plate"]["thickness_m"]},
            "support": cfg["geometry"]["support"],
            "modal": cfg["modal"],
            "materials": mats,
        }
    )


def build_modal_sets(
    cfg: dict[str, Any],
    mats: dict[str, Any],
    geom: dict[str, Any],
    *,
    reuse_cache: bool = True,
) -> dict[str, list[dict[str, Any]]]:
    """I-04 for both bodies: {teller: [...], messer: [...]}.

    With ``reuse_cache=True`` the saved ``modal_*.npz`` files are loaded when
    their fingerprint matches the current inputs, skipping the expensive
    eigenvalue solve.
    """
    source = cfg["modal"].get("source", "scikit_fem").lower()
    if source == "scikit_fem":
        expected = _modal_fingerprint(cfg, mats)
        directory = output_directory(cfg)
        if reuse_cache and cache_valid(directory, "modal", expected):
            teller = load_modal_modes(cfg, "teller")
            messer = load_modal_modes(cfg, "messer")
            if teller and messer:
                print("[modes] Reusing cached modal analysis (NPZ)")
                return {"teller": teller, "messer": messer}
        from .fem_modal import build_all_modes

        result = build_all_modes(cfg, mats, geom)
        write_fingerprint(directory, "modal", expected)
        return result
    if source == "surrogate":
        return {"teller": build_modal_data(cfg, mats, geom), "messer": []}
    raise ValueError(f"Unknown mode source: {source}")


def _mode_points(mode: dict[str, Any]) -> np.ndarray:
    pts = mode.get("fem_points", mode.get("fem_xy"))
    if pts is None:
        raise ValueError(f"Mode {mode.get('id')!r} has no fem_points")
    return np.asarray(pts, dtype=float)


def _mode_disp(mode: dict[str, Any]) -> np.ndarray:
    raw = mode.get("fem_disp")
    if raw is None:
        raw = mode.get("fem_uz")
    if raw is None:
        raise ValueError(f"Mode {mode.get('id')!r} has no fem_disp/fem_uz")
    disp = np.asarray(raw, dtype=float)
    if disp.ndim == 1 or (disp.ndim == 2 and disp.shape[1] != 3):
        disp = np.column_stack([np.zeros(len(disp)), np.zeros(len(disp)), disp])
    return disp


def mode_vector(mode: dict[str, Any], points: np.ndarray) -> np.ndarray:
    """Displacement vector (N,3) of a FEM mode at arbitrary points."""
    if mode.get("kind") not in ("fem", "fem3d"):
        raise ValueError("mode_vector is only defined for FEM modes")
    key = mode["id"]
    if key not in _vector_interpolators:
        pts = _mode_points(mode)
        disp = _mode_disp(mode)
        # One Delaunay triangulation for all three components; building a
        # LinearNDInterpolator from points would repeat it three times.
        triangulation = Delaunay(pts)
        _vector_interpolators[key] = tuple(
            LinearNDInterpolator(triangulation, disp[:, i], fill_value=0.0)
            for i in range(3)
        )
    pts = np.atleast_2d(np.asarray(points, dtype=float))
    return np.column_stack([f(pts) for f in _vector_interpolators[key]])


def mode_vector_nearest(mode: dict[str, Any], points: np.ndarray) -> np.ndarray:
    """Fast approximation for UI displays: displacement of the nearest node.

    The acoustics still use :func:`mode_vector` (linear 3D interpolation).
    The force projection in the Streamlit app needs only one point; there,
    building a full Delaunay interpolator for every mode would be unnecessarily
    expensive.
    """
    key = mode["id"]
    if key not in _nearest_trees:
        _nearest_trees[key] = cKDTree(_mode_points(mode))
    pts = np.atleast_2d(np.asarray(points, dtype=float))
    _, indices = _nearest_trees[key].query(pts)
    return _mode_disp(mode)[np.atleast_1d(indices)]


def _body_placement(
    mode: dict[str, Any], geom: dict[str, Any]
) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Rigid transformation of the body (only the spoon is displaced)."""
    if mode.get("body") not in {"messer", "loeffel"}:
        return None, None
    placement = geom.get("placement") or {}
    rotation = _euler_matrix(placement.get("loeffel_rotation_deg", [0.0, 0.0, 0.0]))
    translation = np.asarray(
        placement.get("loeffel_translation_m", [0.0, 0.0, 0.0]), dtype=float
    )
    return rotation, translation


def mode_vector_world(
    mode: dict[str, Any], points: np.ndarray, geom: dict[str, Any]
) -> np.ndarray:
    """Displacement in the world frame (spoon placement taken into account).

    The FEM modes lie in the local body frame. ``build_acoustic_surfaces``
    already transforms the spoon surface into the world frame; therefore query
    points must be transformed back before interpolation and the displacement
    vectors must then be rotated accordingly.
    """
    pts = np.atleast_2d(np.asarray(points, dtype=float))
    rotation, translation = _body_placement(mode, geom)
    if rotation is None or translation is None:
        return mode_vector(mode, pts)
    local_points = (pts - translation) @ rotation
    return mode_vector(mode, local_points) @ rotation.T

# Zeros of the Bessel functions J_m (first three orders)
_BESSEL_ZEROS = {
    0: [2.4048255577, 5.5200781103, 8.6537279129, 11.7915344391],
    1: [3.8317059702, 7.0155866698, 10.1734681351],
    2: [5.1356223018, 8.4172441404, 11.6198411721],
}


def _mode_list() -> list[tuple[int, float]]:
    modes: list[tuple[int, float]] = []
    for m, zeros in _BESSEL_ZEROS.items():
        for z in zeros:
            modes.append((m, z))
    return sorted(modes, key=lambda item: item[1])


def build_modal_data(
    cfg: dict[str, Any], mats: dict[str, Any], geom: dict[str, Any]
) -> list[dict[str, Any]]:
    source = cfg["modal"].get("source", "surrogate").lower()
    if source == "scikit_fem":
        from .fem_modal import build_fem_modes

        return build_fem_modes(cfg, mats, geom)
    if source != "surrogate":
        raise ValueError(f"Unknown mode source: {source}")

    plate = mats["teller"]
    r = geom["radius_m"]
    h = geom["thickness_m"]
    E = float(plate["youngs_modulus_pa"])
    nu = float(plate["poisson_ratio"])
    rho = float(plate["density_kg_m3"])

    # Plate stiffness and bending-wave advance
    D = E * h**3 / (12.0 * (1.0 - nu**2))
    c_bend = math.sqrt(D / (rho * h))

    zeta = float(cfg["modal"]["damping_ratio"])
    frac = float(cfg["modal"]["eff_modal_mass_fraction"])
    m_total = rho * math.pi * r**2 * h
    n = int(cfg["modal"]["n_modes"])

    result: list[dict[str, Any]] = []
    for idx, (m, lam) in enumerate(_mode_list()[:n], start=1):
        f = lam**2 / (2.0 * math.pi * r**2) * c_bend
        result.append(
            {
                "id": f"Bessel-{m}-{idx}",
                "m": m,
                "lambda": lam,
                "frequency_hz": f,
                "damping_ratio": zeta,
                "modal_mass_kg": m_total * frac,
                "source": "surrogate_analytic_plate",
            }
        )

    save_modal_modes(cfg, "teller", result)
    # Placeholder for modal analysis: the knife is not a vibrating structure
    # in the MVP.
    save_modal_modes(cfg, "messer", [])
    return result


def save_modal_modes(
    cfg: dict[str, Any], body: str, modes: list[dict[str, Any]]
) -> None:
    """Write modes compactly as NPZ plus a small JSON summary.

    The full node coordinates and displacements per mode are unsuitable for
    JSON (tens of MB per run). In the NPZ the coordinates are stored only once
    and all modes as a single 3D array.
    """
    json_path = output_path(cfg, f"modal_{body}.json")
    npz_path = output_path(cfg, f"modal_{body}.npz")

    if not modes:
        json_path.write_text("[]", encoding="utf-8")
        if npz_path.exists():
            npz_path.unlink()
        return

    if modes[0].get("kind") not in ("fem", "fem3d"):
        # Surrogate modes are small and remain in JSON format.
        json_path.write_text(
            json.dumps(modes, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if npz_path.exists():
            npz_path.unlink()
        return

    points = _mode_points(modes[0])
    disp = np.asarray([_mode_disp(mode) for mode in modes], dtype=float)
    frequencies = np.asarray([float(m["frequency_hz"]) for m in modes])
    damping = np.asarray([float(m["damping_ratio"]) for m in modes])
    masses = np.asarray([float(m.get("modal_mass_kg", 1.0)) for m in modes])
    ids = np.asarray([str(m["id"]) for m in modes])
    force_sign = float(modes[0].get("force_sign", 1.0))
    source = str(modes[0].get("source", "scikit_fem_p2"))

    np.savez_compressed(
        npz_path,
        points=points,
        disp=disp,
        frequency_hz=frequencies,
        damping_ratio=damping,
        modal_mass_kg=masses,
        ids=ids,
        body=np.asarray(body),
        kind=np.asarray("fem3d"),
        source=np.asarray(source),
        force_sign=np.asarray(force_sign),
    )

    summary = [
        {
            key: value
            for key, value in mode.items()
            if key not in {"fem_points", "fem_disp", "fem_node_ids"}
        }
        for mode in modes
    ]
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )


@lru_cache(maxsize=8)
def _load_modal_npz(path: str, _modified_ns: int) -> tuple[dict[str, Any], ...]:
    with np.load(path, allow_pickle=False) as data:
        points = np.asarray(data["points"], dtype=float)
        disp = np.asarray(data["disp"], dtype=float)
        frequencies = np.asarray(data["frequency_hz"], dtype=float)
        damping = np.asarray(data["damping_ratio"], dtype=float)
        masses = np.asarray(data["modal_mass_kg"], dtype=float)
        ids = [str(value) for value in data["ids"]]
        body = str(data["body"])
        kind = str(data["kind"])
        source = str(data["source"])
        force_sign = float(data["force_sign"])
    modes: list[dict[str, Any]] = []
    for index, mode_id in enumerate(ids):
        modes.append(
            {
                "id": mode_id,
                "kind": kind,
                "body": body,
                "force_sign": force_sign,
                "frequency_hz": float(frequencies[index]),
                "damping_ratio": float(damping[index]),
                "modal_mass_kg": float(masses[index]),
                "source": source,
                "fem_points": points,
                "fem_disp": disp[index],
            }
        )
    return tuple(modes)


@lru_cache(maxsize=8)
def _load_modal_json(path: str, _modified_ns: int) -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(Path(path).read_text(encoding="utf-8")))


def load_modal_modes(cfg: dict[str, Any], body: str) -> list[dict[str, Any]]:
    """Load the modes of a body (NPZ preferred, old JSON as fallback)."""
    npz_path = output_path(cfg, f"modal_{body}.npz")
    if npz_path.is_file():
        return list(_load_modal_npz(str(npz_path), npz_path.stat().st_mtime_ns))
    json_path = output_path(cfg, f"modal_{body}.json")
    if json_path.is_file():
        return list(_load_modal_json(str(json_path), json_path.stat().st_mtime_ns))
    return []


def force_weight(
    mode: dict[str, Any],
    point: np.ndarray,
    geom: dict[str, Any],
    *,
    nearest: bool = False,
) -> float:
    """Projection of a global z-force onto the mode at the contact location.

    ``point`` lies in the local body frame (that is how the scene provides it).
    For the spoon, the force direction is rotated into that frame with the
    placement rotation so that rotated spoons are also excited correctly.
    ``nearest=True`` is the fast UI approximation (nearest FEM node).
    """
    p = np.asarray(point, dtype=float).reshape(1, 3)
    if mode.get("kind") in ("fem", "fem3d"):
        vec = (
            mode_vector_nearest(mode, p)[0]
            if nearest
            else mode_vector(mode, p)[0]
        )
        rotation, _ = _body_placement(mode, geom)
        if rotation is None:
            value = float(vec[2])
        else:
            # R.T @ [0, 0, 1] = third row of R.
            value = float(vec @ rotation[2, :])
        return value * float(mode.get("force_sign", 1.0))
    return float(
        mode_shape(mode, np.array([point[0]]), np.array([point[1]]), geom)[0]
    ) * float(mode.get("force_sign", 1.0))


def mode_shape(
    mode: dict[str, Any],
    x: np.ndarray,
    y: np.ndarray,
    geom: dict[str, Any],
    z: np.ndarray | None = None,
) -> np.ndarray:
    """phi(x, y[, z]) of the mode, evaluated at the acoustic points.

    For FEM modes with ``z`` the real 3D interpolation is used. Without ``z``
    the 2D path is retained as a compatibility case; for volume modes with
    ambiguous ``(x, y)`` pairs it is only an approximation.
    """
    if mode.get("kind") in ("fem", "fem3d"):
        if z is not None:
            points3 = np.column_stack(
                [np.asarray(x, dtype=float), np.asarray(y, dtype=float), np.asarray(z, dtype=float)]
            )
            return np.asarray(mode_vector(mode, points3)[:, 2], dtype=float)
        key = mode["id"] + ":2d"
        if key not in _interpolators:
            pts = np.asarray(mode.get("fem_points", mode.get("fem_xy")), dtype=float)
            raw_disp = mode.get("fem_disp")
            if raw_disp is None:
                raw_disp = mode.get("fem_uz")
            disp = np.asarray(raw_disp, dtype=float)
            uz = disp if disp.ndim == 1 else disp[:, 2]
            _interpolators[key] = LinearNDInterpolator(
                pts[:, :2], uz, fill_value=0.0
            )
        points = np.column_stack([np.asarray(x), np.asarray(y)])
        return np.asarray(_interpolators[key](points), dtype=float)

    r = geom["radius_m"]
    rad = np.sqrt(np.asarray(x) ** 2 + np.asarray(y) ** 2)
    arg = mode["lambda"] * np.clip(rad / r, 0.0, 1.0)
    m = int(mode["m"])
    if m == 0:
        return jv(0, arg)
    theta = np.arctan2(np.asarray(y), np.asarray(x))
    return jv(m, arg) * np.cos(m * theta)
