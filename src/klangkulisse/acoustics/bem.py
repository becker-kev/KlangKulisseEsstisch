"""Radiation: true Helmholtz exterior solution with Bempp-cl.

Direct formulation (validated on a sphere against an analytical reference)::

    (0.5 I - K') nu = g        on the closed surface
    p(x) = - S nu              at the microphone

with g = i omega rho v_n. Both bodies (plate and knife) are in a shared
exterior domain; their meshes are combined into one BEM grid. Since the BEM
uses the exp(-i omega t) convention, the output is conjugated for the FFT
back-transformation.

The solution is computed per mode (linearity): R_m(f) is the pressure response
to the unit normal velocity of mode m. The smooth R_m(f) are then interpolated
onto the FFT grid and combined with the modal velocity coefficients. A saved
``bem_response.npz`` is reused when its fingerprint matches the current inputs;
only the cheap combination with the force coefficients is repeated.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from scipy.linalg import lu_factor, lu_solve
from scipy.sparse import issparse
from scipy.sparse.linalg import splu

from ..cache import cache_valid, file_fingerprint, fingerprint, write_fingerprint
from ..config import output_directory, output_path
from ..fem.modal import mode_shape, mode_vector_world


def apply_band_limit(
    spectrum: np.ndarray, freqs: np.ndarray, f_max: float, taper_fraction: float
) -> np.ndarray:
    """Band limiting and smooth tapering as in the Rayleigh path."""
    result = np.array(spectrum, dtype=np.complex128, copy=True)
    taper0 = float(taper_fraction) * f_max
    result[freqs > f_max] = 0.0
    taper = np.clip((f_max - freqs) / max(f_max - taper0, 1e-9), 0.0, 1.0)
    return result * taper


def _mode_neumann_data(
    mode: dict[str, Any], surface: dict[str, Any], geom: dict[str, Any]
) -> np.ndarray:
    """v_n on the acoustic elements (unit amplitude of the mode)."""
    centroid = np.asarray(surface["centroid"], dtype=float)
    normal = np.asarray(surface["normal"], dtype=float)
    side = np.asarray(surface["side"], dtype=int)
    if mode.get("kind") in ("fem", "fem3d"):
        # The surface is in the world frame, the FEM mode in the local frame.
        # mode_vector_world transforms points forward and displacements back.
        disp = mode_vector_world(mode, centroid, geom)
        values = np.einsum("ij,ij->i", disp, normal)
    else:
        phi = mode_shape(mode, centroid[:, 0], centroid[:, 1], geom)
        values = np.where(side == 0, phi, np.where(side == 1, -phi, 0.0))
    return np.asarray(values, dtype=np.complex128)


def _bem_fingerprint(
    cfg: dict[str, Any], geom: dict[str, Any], bodies: list[dict[str, Any]]
) -> str:
    """Everything that changes the modal pressure responses R_m(f)."""
    ac = cfg["acoustics"]
    surfaces = [
        output_path(cfg, "acoustic_surface_full.npz"),
        output_path(cfg, "messer_surface_full.npz"),
    ]
    return fingerprint(
        {
            "acoustics": {
                "c0_m_s": ac["c0_m_s"],
                "rho0_kg_m3": ac["rho0_kg_m3"],
                "f_max_hz": ac["f_max_hz"],
                "taper_fraction": ac["taper_fraction"],
                "backend": ac.get("backend", "bempp"),
                "bem": ac.get("bem", {}),
                "microphone": ac["microphone"],
            },
            "mesh": cfg["geometry"]["mesh"],
            "placement": geom.get("placement", {}),
            "surface_hashes": [file_fingerprint(path) for path in surfaces],
            "modal_ids": [mode["id"] for body in bodies for mode in body["modes"]],
        }
    )


def _combine_response(
    cfg: dict[str, Any],
    coeffs: np.ndarray,
    freqs: np.ndarray,
    solve_freqs: np.ndarray,
    response: np.ndarray,
) -> np.ndarray:
    """Interpolate R_m(f) and sum the modal contributions into a spectrum."""
    n_modes = response.shape[0]
    interp = np.zeros((n_modes, len(freqs)), dtype=np.complex128)
    for m in range(n_modes):
        interp[m] = np.interp(freqs, solve_freqs, response[m].real) + 1j * np.interp(
            freqs, solve_freqs, response[m].imag
        )

    omega = 2.0 * np.pi * freqs
    p_spec = np.sum((-1j * omega * cfg["acoustics"]["rho0_kg_m3"]) * coeffs * np.conj(interp), axis=0)
    p_spec[0] = 0.0

    ac = cfg["acoustics"]
    p_spec = apply_band_limit(
        p_spec, freqs, float(ac["f_max_hz"]), float(ac["taper_fraction"])
    )
    # Do not extrapolate constantly below the first solved frequency.
    p_spec[(freqs > 0.0) & (freqs < solve_freqs[0])] = 0.0
    return p_spec


def bem_radiation(
    cfg: dict[str, Any],
    geom: dict[str, Any],
    bodies: list[dict[str, Any]],
    coeffs: np.ndarray,
    freqs: np.ndarray,
    *,
    reuse_cache: bool = True,
) -> np.ndarray:
    """Complex pressure spectrum at the microphone (FFT convention exp(+i wt))."""
    import bempp_cl.api as api
    from bempp_cl.api.operators.boundary import helmholtz, sparse
    from bempp_cl.api.operators.potential import helmholtz as helmholtz_potential

    ac = cfg["acoustics"]
    bem_cfg = ac["bem"]
    c0 = float(ac["c0_m_s"])
    mic = np.asarray(ac["microphone"]["position_m"], dtype=float)
    n_solve = int(bem_cfg["n_frequencies"])
    stab = float(bem_cfg["stabilization"])

    n_modes = sum(len(body["modes"]) for body in bodies)
    all_vertices: list[np.ndarray] = []
    all_elements: list[np.ndarray] = []
    body_slices: list[tuple[int, int]] = []
    for body in bodies:
        surface = body["surface"]
        offset = sum(len(v) for v in all_vertices)
        verts = np.asarray(surface["vertices"], dtype=float)
        elems = np.asarray(surface["elements"], dtype=np.int32) + offset
        start = sum(len(e) for e in all_elements)
        all_vertices.append(verts)
        all_elements.append(elems)
        body_slices.append((start, start + len(elems)))

    if coeffs.shape[0] != n_modes:
        raise ValueError("Modes and coefficients do not match")

    f_max = float(ac["f_max_hz"])
    solve_freqs = np.linspace(f_max / n_solve, f_max, n_solve)
    expected = _bem_fingerprint(cfg, geom, bodies)
    directory = output_directory(cfg)
    response: np.ndarray | None = None
    reused = False

    if reuse_cache and cache_valid(directory, "bem", expected):
        path = output_path(cfg, "bem_response.npz")
        if path.is_file():
            with np.load(path) as data:
                cached_solve_freqs = np.asarray(data["solve_frequencies_hz"])
                cached_response = np.asarray(data["modal_response"])
            if cached_response.shape == (n_modes, len(cached_solve_freqs)):
                response = cached_response
                solve_freqs = cached_solve_freqs
                reused = True
                print("[acoustics] Reusing cached BEM response (NPZ)")

    if response is None:
        # Neumann data and right-hand sides are only needed when solving again.
        body_data = [
            [
                _mode_neumann_data(mode, body["surface"], geom)
                for mode in body["modes"]
            ]
            for body in bodies
        ]
        n_elements = sum(len(e) for e in all_elements)
        g_vectors: list[np.ndarray] = []
        for (start, stop), data in zip(body_slices, body_data):
            for values in data:
                full = np.zeros(n_elements, dtype=np.complex128)
                full[start:stop] = values
                g_vectors.append(full)

        vertices = np.vstack(all_vertices)
        elements = np.vstack(all_elements)
        grid = api.Grid(vertices.T, elements.T)
        space = api.function_space(grid, "DP", 0)
        identity = sparse.identity(space, space, space)
        points = mic.reshape(3, 1)

        response = np.zeros((n_modes, n_solve), dtype=np.complex128)
        for j, f in enumerate(solve_freqs):
            k = 2.0 * np.pi * f / c0
            k_c = k * (1.0 + 1j * stab)
            adjoint = helmholtz.adjoint_double_layer(space, space, space, k_c)
            system = (0.5 * identity - adjoint).weak_form().A
            if issparse(system):
                lu = splu(system.tocsc())
                solve = lu.solve
            else:
                mat = np.asarray(system)
                lu, piv = lu_factor(mat)

                def solve(b: np.ndarray) -> np.ndarray:
                    return lu_solve((lu, piv), b)

            single_pot = helmholtz_potential.single_layer(space, points, k_c)
            for m in range(n_modes):
                nu = solve(g_vectors[m])
                response[m, j] = -np.asarray(
                    single_pot.evaluate(api.GridFunction(space, coefficients=nu))
                ).ravel()[0]

        np.savez(
            output_path(cfg, "bem_response.npz"),
            solve_frequencies_hz=solve_freqs,
            modal_response=response,
            frequency_hz=freqs,
        )
        write_fingerprint(directory, "bem", expected)

    p_spec = _combine_response(cfg, coeffs, freqs, solve_freqs, response)

    output_path(cfg, "bem_report.json").write_text(
        json.dumps(
            {
                "solver": "bempp-cl, direct formulation (0.5 I - K') nu = g",
                "n_boundary_elements": int(sum(len(e) for e in all_elements)),
                "n_bodies": len(bodies),
                "n_frequencies": int(len(solve_freqs)),
                "f_max_hz": f_max,
                "taper_fraction": float(ac["taper_fraction"]),
                "stabilization_imag_part": stab,
                "convention": "exp(-iwt) in BEM, conjugation for exp(+iwt) FFT",
                "cached_response_reused": reused,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return p_spec
