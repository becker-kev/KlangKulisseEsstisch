"""AP-05 / AP-06: Modaldaten (Interface I-04).

Standard ist die scikit-fem-Modalanalyse (``fem_modal.py``). Alternativ
steht ein analytisches Bessel-Surrogat fuer eine Kreisplatte bereit.
Beide liefern dasselbe Interface: Frequenz, Daempfung, effektive Masse
und eine auswertbare Modenform phi(x, y[, z]).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree
from scipy.special import jv

from .config import output_path
from .mesh_input import _euler_matrix

_interpolators: dict[str, LinearNDInterpolator] = {}
_vector_interpolators: dict[str, tuple[LinearNDInterpolator, ...]] = {}
_nearest_trees: dict[str, cKDTree] = {}


def clear_caches() -> None:
    """Modul-Caches leeren (wichtig bei mehreren Laeufen im selben Prozess)."""
    _interpolators.clear()
    _vector_interpolators.clear()
    _nearest_trees.clear()
    _load_modal_npz.cache_clear()
    _load_modal_json.cache_clear()


def build_modal_sets(
    cfg: dict[str, Any], mats: dict[str, Any], geom: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """I-04 fuer beide Koerper: {teller: [...], messer: [...]}."""
    source = cfg["modal"].get("source", "scikit_fem").lower()
    if source == "scikit_fem":
        from .fem_modal import build_all_modes

        return build_all_modes(cfg, mats, geom)
    if source == "surrogate":
        return {"teller": build_modal_data(cfg, mats, geom), "messer": []}
    raise ValueError(f"Unbekannte Modenquelle: {source}")


def _mode_points(mode: dict[str, Any]) -> np.ndarray:
    pts = mode.get("fem_points", mode.get("fem_xy"))
    if pts is None:
        raise ValueError(f"Mode {mode.get('id')!r} hat keine fem_points")
    return np.asarray(pts, dtype=float)


def _mode_disp(mode: dict[str, Any]) -> np.ndarray:
    raw = mode.get("fem_disp")
    if raw is None:
        raw = mode.get("fem_uz")
    if raw is None:
        raise ValueError(f"Mode {mode.get('id')!r} hat keine fem_disp/fem_uz")
    disp = np.asarray(raw, dtype=float)
    if disp.ndim == 1 or (disp.ndim == 2 and disp.shape[1] != 3):
        disp = np.column_stack([np.zeros(len(disp)), np.zeros(len(disp)), disp])
    return disp


def mode_vector(mode: dict[str, Any], points: np.ndarray) -> np.ndarray:
    """Verschiebungsvektor (N,3) einer FEM-Mode an beliebigen Punkten."""
    if mode.get("kind") not in ("fem", "fem3d"):
        raise ValueError("mode_vector ist nur fuer FEM-Moden definiert")
    key = mode["id"]
    if key not in _vector_interpolators:
        pts = _mode_points(mode)
        disp = _mode_disp(mode)
        _vector_interpolators[key] = tuple(
            LinearNDInterpolator(pts, disp[:, i], fill_value=0.0) for i in range(3)
        )
    pts = np.atleast_2d(np.asarray(points, dtype=float))
    return np.column_stack([f(pts) for f in _vector_interpolators[key]])


def mode_vector_nearest(mode: dict[str, Any], points: np.ndarray) -> np.ndarray:
    """Schnelle Naeherung fuer UI-Anzeigen: Verschiebung des naechsten Knotens.

    Fuer die Akustik wird weiterhin :func:`mode_vector` (lineare 3D-Interpolation)
    verwendet. Die Kraftprojektion in der Streamlit-App braucht nur einen
    Punkt; dort waere der Aufbau eines vollen Delaunay-Interpolators pro Mode
    unnoetig teuer.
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
    """Starre Transformation des Koerpers (nur Loeffel ist verschoben)."""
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
    """Verschiebung im Weltframe (Placement des Loeffels beruecksichtigt).

    Die FEM-Moden liegen im lokalen Koerperframe. ``build_acoustic_surfaces``
    transformiert die Loeffel-Oberflaeche bereits ins Weltframe; daher muessen
    Abfragepunkte vor der Interpolation zuruecktransformiert und die
    Verschiebungsvektoren anschliessend mitrotiert werden.
    """
    pts = np.atleast_2d(np.asarray(points, dtype=float))
    rotation, translation = _body_placement(mode, geom)
    if rotation is None or translation is None:
        return mode_vector(mode, pts)
    local_points = (pts - translation) @ rotation
    return mode_vector(mode, local_points) @ rotation.T

# Nullstellen der Bessel-Funktionen J_m (erste drei Ordnungen)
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
        raise ValueError(f"Unbekannte Modenquelle: {source}")

    plate = mats["teller"]
    r = geom["radius_m"]
    h = geom["thickness_m"]
    E = float(plate["youngs_modulus_pa"])
    nu = float(plate["poisson_ratio"])
    rho = float(plate["density_kg_m3"])

    # Plattensteifigkeit und Biegewellen-Vorlauf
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
    # Platzhalter fuer AP-06: Messer ist im MVP keine schwingende Struktur
    save_modal_modes(cfg, "messer", [])
    return result


def save_modal_modes(
    cfg: dict[str, Any], body: str, modes: list[dict[str, Any]]
) -> None:
    """Schreibt Moden kompakt als NPZ + kleine JSON-Zusammenfassung.

    Die vollstaendigen Knotenkoordinaten und Verschiebungen pro Mode sind
    fuer JSON ungeeignet (zweistellige MB pro Lauf). Im NPZ werden die
    Koordinaten nur einmal und alle Moden als ein 3D-Array gespeichert.
    """
    json_path = output_path(cfg, f"modal_{body}.json")
    npz_path = output_path(cfg, f"modal_{body}.npz")

    if not modes:
        json_path.write_text("[]", encoding="utf-8")
        if npz_path.exists():
            npz_path.unlink()
        return

    if modes[0].get("kind") not in ("fem", "fem3d"):
        # Surrogat-Moden sind klein und bleiben im JSON-Format.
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
    """Laedt die Moden eines Koerpers (NPZ bevorzugt, altes JSON als Fallback)."""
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
    """Projektion einer globalen z-Kraft auf die Mode am Anschlagort.

    ``point`` liegt im lokalen Koerperframe (so liefert es die Szene). Fuer
    den Loeffel wird die Kraftrichtung mit der Placement-Rotation in dieses
    Frame gedreht, damit auch gedrehte Loeffel korrekt angeregt werden.
    ``nearest=True`` ist die schnelle UI-Naeherung (naechster FEM-Knoten).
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
            # R.T @ [0, 0, 1] = dritte Zeile von R.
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
    """phi(x, y[, z]) der Mode, ausgewertet an akustischen Punkten.

    Fuer FEM-Moden mit ``z`` wird die echte 3D-Interpolation verwendet.
    Ohne ``z`` bleibt der 2D-Pfad als Kompatibilitaetsfall erhalten; er ist
    bei Volumenmoden mit mehrdeutigen ``(x, y)``-Paaren nur eine Naeherung.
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
