"""AP-10: echte Helmholtz-Aussenraumloesung mit Bempp-cl.

Direkte Formulierung (an einer Kugel gegen eine analytische Referenz
validiert)::

    (0.5 I - K') nu = g        auf der geschlossenen Oberflaeche
    p(x) = - S nu              am Mikrofon

mit g = i omega rho v_n. Beide Koerper (Teller und Messer) stehen in
einem gemeinsamen Aussenraum; ihre Netze werden zu einem BEM-Grid
zusammengefasst. Da das BEM die Konvention exp(-i omega t) nutzt, wird
die Ausgabe fuer die FFT-Ruecktransformation konjugiert.

Die Aeloesung erfolgt pro Mode (Linearitaet): R_m(f) ist die Druckantwort
auf die Einheits-Normalgeschwindigkeit der Mode m. Danach werden die
glatten R_m(f) auf das FFT-Raster interpoliert und mit den modalen
Geschwindigkeitskoeffizienten kombiniert.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from scipy.linalg import lu_factor, lu_solve
from scipy.sparse import issparse
from scipy.sparse.linalg import splu

from .config import output_path
from .modal import mode_shape, mode_vector_world


def apply_band_limit(
    spectrum: np.ndarray, freqs: np.ndarray, f_max: float, taper_fraction: float
) -> np.ndarray:
    """Bandbegrenzung und weiches Ausblenden wie im Rayleigh-Pfad."""
    result = np.array(spectrum, dtype=np.complex128, copy=True)
    taper0 = float(taper_fraction) * f_max
    result[freqs > f_max] = 0.0
    taper = np.clip((f_max - freqs) / max(f_max - taper0, 1e-9), 0.0, 1.0)
    return result * taper


def _mode_neumann_data(
    mode: dict[str, Any], surface: dict[str, Any], geom: dict[str, Any]
) -> np.ndarray:
    """v_n auf den akustischen Elementen (Einheitsamplitude der Mode)."""
    centroid = np.asarray(surface["centroid"], dtype=float)
    normal = np.asarray(surface["normal"], dtype=float)
    side = np.asarray(surface["side"], dtype=int)
    if mode.get("kind") in ("fem", "fem3d"):
        # Die Oberflaeche liegt im Weltframe, die FEM-Mode im lokalen Frame.
        # mode_vector_world transformiert Punkte hin und Verschiebungen zurueck.
        disp = mode_vector_world(mode, centroid, geom)
        values = np.einsum("ij,ij->i", disp, normal)
    else:
        phi = mode_shape(mode, centroid[:, 0], centroid[:, 1], geom)
        values = np.where(side == 0, phi, np.where(side == 1, -phi, 0.0))
    return np.asarray(values, dtype=np.complex128)


def bem_radiation(
    cfg: dict[str, Any],
    geom: dict[str, Any],
    bodies: list[dict[str, Any]],
    coeffs: np.ndarray,
    freqs: np.ndarray,
) -> np.ndarray:
    """Komplexes Druckspektrum am Mikrofon (FFT-Konvention exp(+i wt))."""
    import bempp_cl.api as api
    from bempp_cl.api.operators.boundary import helmholtz, sparse
    from bempp_cl.api.operators.potential import helmholtz as helmholtz_potential

    ac = cfg["acoustics"]
    bem_cfg = ac["bem"]
    c0, rho0 = float(ac["c0_m_s"]), float(ac["rho0_kg_m3"])
    mic = np.asarray(ac["microphone"]["position_m"], dtype=float)
    n_solve = int(bem_cfg["n_frequencies"])
    stab = float(bem_cfg["stabilization"])

    all_vertices: list[np.ndarray] = []
    all_elements: list[np.ndarray] = []
    body_slices: list[tuple[int, int]] = []
    body_data: list[list[np.ndarray]] = []
    for body in bodies:
        surface = body["surface"]
        offset = sum(len(v) for v in all_vertices)
        verts = np.asarray(surface["vertices"], dtype=float)
        elems = np.asarray(surface["elements"], dtype=np.int32) + offset
        start = sum(len(e) for e in all_elements)
        all_vertices.append(verts)
        all_elements.append(elems)
        stop = start + len(elems)
        body_slices.append((start, stop))
        body_data.append(
            [_mode_neumann_data(mode, surface, geom) for mode in body["modes"]]
        )

    n_modes = sum(len(data) for data in body_data)
    n_elements = sum(len(e) for e in all_elements)
    g_vectors: list[np.ndarray] = []
    for (start, stop), data in zip(body_slices, body_data):
        for values in data:
            full = np.zeros(n_elements, dtype=np.complex128)
            full[start:stop] = values
            g_vectors.append(full)

    if coeffs.shape[0] != n_modes:
        raise ValueError("Moden und Koeffizienten passen nicht zusammen")

    vertices = np.vstack(all_vertices)
    elements = np.vstack(all_elements)
    grid = api.Grid(vertices.T, elements.T)
    space = api.function_space(grid, "DP", 0)
    identity = sparse.identity(space, space, space)
    points = mic.reshape(3, 1)

    f_max = float(ac["f_max_hz"])
    solve_freqs = np.linspace(f_max / n_solve, f_max, n_solve)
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

    interp = np.zeros((n_modes, len(freqs)), dtype=np.complex128)
    for m in range(n_modes):
        interp[m] = np.interp(freqs, solve_freqs, response[m].real) + 1j * np.interp(
            freqs, solve_freqs, response[m].imag
        )

    omega = 2.0 * np.pi * freqs
    p_spec = np.sum((-1j * omega * rho0) * coeffs * np.conj(interp), axis=0)
    p_spec[0] = 0.0

    # Bandbegrenzung: identisch zum Rayleigh-Pfad. Ohne diesen Schritt
    # wuerde np.interp die Antwort ueber 8 kHz konstant extrapolieren.
    p_spec = apply_band_limit(
        p_spec, freqs, f_max, float(ac["taper_fraction"])
    )
    # Unterhalb der ersten geloesten Frequenz nicht konstant extrapolieren.
    p_spec[(freqs > 0.0) & (freqs < solve_freqs[0])] = 0.0

    np.savez(
        output_path(cfg, "bem_response.npz"),
        solve_frequencies_hz=solve_freqs,
        modal_response=response,
        frequency_hz=freqs,
        spectrum=p_spec,
    )
    output_path(cfg, "bem_report.json").write_text(
        json.dumps(
            {
                "solver": "bempp-cl, direkte Formulierung (0.5 I - K') nu = g",
                "n_boundary_elements": int(len(elements)),
                "n_bodies": len(bodies),
                "n_frequencies": n_solve,
                "f_max_hz": f_max,
                "taper_fraction": float(ac["taper_fraction"]),
                "stabilization_imag_part": stab,
                "convention": "exp(-iwt) im BEM, Konjugation fuer exp(+iwt)-FFT",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return p_spec
