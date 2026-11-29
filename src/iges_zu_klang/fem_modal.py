"""AP-05 / AP-06: Modale Analyse mit scikit-fem (rein Python, kein Solver-Binary).

Es wird dasselbe Gmsh-Volumennetz wie in AP-03/04 verwendet. Das Format
entspricht dem bisherigen ``calculix.py``: Frequenz, Daempfung, massennormierte
Eigenvektoren und eine auswertbare 3D-Modenform.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import meshio as mio
import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import eigsh
from scipy.spatial import cKDTree
from skfem import (
    Basis,
    BilinearForm,
    ElementTetP2,
    ElementVector,
    MeshTet2,
    asm,
)
from skfem.helpers import dot
from skfem.models.elasticity import lame_parameters, linear_elasticity

from .config import output_path
from .mesh_input import _resolve

# scikit-fem kann die Gmsh-Physical-Names nicht als Boundary-Sets parsen;
# wir nutzen cell_sets direkt und brauchen die Warnung nicht.
logging.getLogger("skfem.io.meshio").setLevel(logging.ERROR)


@BilinearForm
def _mass_form(u, v, _):
    """Konsistente Massenmatrix (Dichte wird spaeter multipliziert)."""
    return dot(u, v)


def _solve_body(
    cfg: dict[str, Any],
    mat: dict[str, Any],
    *,
    body: str,
    mesh_key: str,
    fix_set: str,
    force_sign: float,
    elastic_support: bool = False,
    n_modes: int | None = None,
) -> list[dict[str, Any]]:
    path = _resolve(cfg["geometry"]["mesh"][mesh_key])
    meshio_mesh = mio.read(str(path))

    # Gmsh C3D10 -> meshio 'tetra10' -> skfem MeshTet2 (ElementTetP2).
    # Wir bauen das skfem-Netz direkt aus den meshio-Arrays. `from_meshio`
    # wuerde bei Rotationskoerpern die Nahtknoten duplizieren/verschieben;
    # hier bleibt die Knotenreihenfolge identisch (4 Ecken + 6 Kantenmitten).
    original_points = np.asarray(meshio_mesh.points, dtype=float)
    doflocs = np.ascontiguousarray(original_points.T)
    t_corners_and_edges = np.ascontiguousarray(meshio_mesh.cells_dict["tetra10"].T)
    mesh = MeshTet2(doflocs, t_corners_and_edges)
    basis = Basis(mesh, ElementVector(ElementTetP2()))

    # MeshTet2 sortiert die Knoten (Ecken zuerst); die meshio-Indizes der
    # C3D10-Connectivity muessen auf die skfem-Indizes abgebildet werden.
    sk_points = np.asarray(mesh.p.T, dtype=float)
    _, original_to_sk = cKDTree(sk_points).query(original_points)
    if np.max(np.linalg.norm(sk_points[original_to_sk] - original_points, axis=1)) > 1e-9:
        raise RuntimeError("Knoten konnten nicht zwischen meshio und skfem zugeordnet werden")

    E = float(mat["youngs_modulus_pa"])
    nu = float(mat["poisson_ratio"])
    rho = float(mat["density_kg_m3"])
    lam, mu = lame_parameters(E, nu)

    stiffness = asm(linear_elasticity(lam, mu), basis)
    mass = rho * asm(_mass_form, basis)

    vertices = np.unique(mesh.t[:4])
    vertex_index = {int(n): i for i, n in enumerate(vertices)}
    edges = np.asarray(mesh.edges)

    # Abbildung der P2-Knoten auf Mesh-Knoten: 4 Ecken + 6 Kantenmitten je Tet.
    vertex_nodes = np.unique(mesh.t[:4])
    # Kantenmitten aus der C3D10-Connectivity (Gmsh-Reihenfolge
    # 0-1, 1-2, 2-0, 0-3, 1-3, 2-3), in skfem-Indizes uebersetzt.
    local_edges = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))
    midpoint_by_pair: dict[tuple[int, int], int] = {}
    for tet in meshio_mesh.cells_dict["tetra10"]:
        nodes = original_to_sk[tet]
        for (a, b), midpoint in zip(local_edges, nodes[4:10]):
            midpoint_by_pair[tuple(sorted((int(nodes[a]), int(nodes[b]))))] = int(midpoint)
    midpoint_nodes = np.array(
        [
            midpoint_by_pair[tuple(sorted((int(edges[0, e]), int(edges[1, e]))))]
            for e in range(edges.shape[1])
        ],
        dtype=np.int64,
    )
    midpoint_index = {int(node): i for i, node in enumerate(midpoint_nodes)}

    if elastic_support:
        # Realistische Lagerung auf dem Fussring: keine starren DOFs am
        # Aussenrand, sondern Federn an allen P2-Knoten (Ecken und
        # Kantenmitten) der Plattenunterseite im Ringbereich. Dadurch bleiben
        # Kippen und Aufheben moeglich.
        support = cfg["geometry"]["support"]
        radius = np.linalg.norm(sk_points[:, :2], axis=1)
        mask = (
            (radius >= float(support["inner_radius_m"]))
            & (radius <= float(support["outer_radius_m"]))
            & (
                np.abs(
                    sk_points[:, 2] + float(cfg["geometry"]["plate"]["thickness_m"]) / 2.0
                )
                < 1e-4
            )
        )
        support_nodes = np.where(mask)[0]
        support_dofs: list[np.ndarray] = []
        for node in support_nodes:
            node_id = int(node)
            if node_id in vertex_index:
                support_dofs.append(basis.nodal_dofs[:, vertex_index[node_id]])
            elif node_id in midpoint_index:
                support_dofs.append(basis.edge_dofs[:, midpoint_index[node_id]])
        if not support_dofs:
            raise RuntimeError("Keine Fussring-Knoten fuer die elastische Lagerung gefunden")
        k_total = float(support["vertical_stiffness_n_per_m"])
        k_h = k_total * float(support["horizontal_stiffness_fraction"])
        kv = k_total / len(support_dofs)
        kh = k_h / len(support_dofs)
        spring_diag = np.full(basis.N, 1e-6)  # minimale Regularisierung
        for dofs in support_dofs:
            spring_diag[dofs[0]] += kh
            spring_diag[dofs[1]] += kh
            spring_diag[dofs[2]] += kv
        stiffness = stiffness + diags(spring_diag)
        constrained = np.empty(0, dtype=np.int64)
    else:
        # Dirichlet-Rand: alle P2-DOFs auf den FIX-Flaechen (Ecken + Kantenmitten).
        fixed_cells = meshio_mesh.cell_sets_dict[fix_set]["triangle6"]
        fixed_original = np.unique(
            meshio_mesh.cells_dict["triangle6"][fixed_cells][:, :3]
        )
        fixed_nodes = np.unique(original_to_sk[fixed_original])
        fixed_vertex_cols = np.array(
            [vertex_index[int(n)] for n in fixed_nodes if int(n) in vertex_index],
            dtype=np.int64,
        )
        d_vertex = basis.nodal_dofs[:, fixed_vertex_cols].ravel()
        on_fixed = np.isin(edges[0], fixed_nodes) & np.isin(edges[1], fixed_nodes)
        d_edge = basis.edge_dofs[:, on_fixed].ravel()
        constrained = np.unique(np.concatenate([d_vertex, d_edge]))

    free = np.setdiff1d(np.arange(basis.N), constrained)

    # Eingeschraenktes generalisiertes Eigenproblem K x = lambda M x.
    K = stiffness[free][:, free].tocsc()
    Mc = mass[free][:, free].tocsc()
    n_modes = int(n_modes if n_modes is not None else cfg["modal"]["n_modes"])
    if n_modes >= len(free):
        raise ValueError(
            f"modal.n_modes={n_modes} ist zu gross fuer {len(free)} freie DOFs"
        )
    lambdas, vectors = eigsh(K, k=n_modes, M=Mc, sigma=0.0)
    order = np.argsort(lambdas)
    lambdas = lambdas[order]
    vectors = vectors[:, order]

    base_zeta = float(cfg["modal"]["damping_ratio"])
    frequencies = np.sqrt(np.maximum(lambdas, 0.0)) / (2.0 * np.pi)
    f0 = max(float(frequencies[0]), 1.0)
    # Hoehere Moden daempfen schneller (realistischer als konstantes zeta).
    zetas = base_zeta * (1.0 + 0.5 * frequencies / f0)
    points = np.asarray(mesh.p.T, dtype=float)

    results: list[dict[str, Any]] = []
    for idx, (lam_value, vector_c, zeta) in enumerate(
        zip(lambdas, vectors.T, zetas), start=1
    ):
        # Auf freie DOFs expandieren und massennormieren (phi^T M phi = 1 kg).
        phi = np.zeros(basis.N, dtype=float)
        phi[free] = vector_c
        norm_sq = float(phi @ (mass @ phi))
        if not norm_sq > 0.0:
            raise RuntimeError(f"Mode {idx} hat keine positive Modalmasse")
        phi = phi / np.sqrt(norm_sq)

        disp_nodes = np.zeros_like(points)
        for i, node in enumerate(vertex_nodes):
            disp_nodes[node] = phi[basis.nodal_dofs[:, i]]
        for i, node in enumerate(midpoint_nodes):
            disp_nodes[node] = phi[basis.edge_dofs[:, i]]
        results.append(
            {
                "id": f"skfem-{body}-{idx}",
                "kind": "fem3d",
                "body": body,
                "force_sign": force_sign,
                "frequency_hz": float(np.sqrt(max(lam_value, 0.0)) / (2.0 * np.pi)),
                "damping_ratio": zeta,
                "modal_mass_kg": 1.0,
                "source": "scikit_fem_p2",
                "fem_node_ids": np.arange(len(points), dtype=np.int64).tolist(),
                "fem_points": points.tolist(),
                "fem_disp": disp_nodes.tolist(),
            }
        )
    return results


def build_all_modes(
    cfg: dict[str, Any], mats: dict[str, Any], geom: dict[str, Any] | None = None
) -> dict[str, list[dict[str, Any]]]:
    """AP-05 + AP-06: Moden beider Koerper aus den Mesh-Dateien."""
    modal_cfg = cfg["modal"]
    n_default = int(modal_cfg["n_modes"])
    n_teller = int(modal_cfg.get("n_modes_teller", n_default))
    n_messer = int(modal_cfg.get("n_modes_messer", n_default))
    teller = _solve_body(
        cfg,
        mats["teller"],
        body="teller",
        mesh_key="teller",
        fix_set="FIX_TELLER",
        force_sign=1.0,
        elastic_support=True,
        n_modes=n_teller,
    )
    messer = _solve_body(
        cfg,
        mats["messer"],
        body="messer",
        mesh_key="loeffel",
        fix_set="FIX_LOEFFEL",
        force_sign=-1.0,
        n_modes=n_messer,
    )

    from .modal import save_modal_modes

    save_modal_modes(cfg, "teller", teller)
    save_modal_modes(cfg, "messer", messer)
    output_path(cfg, "fem_modal_report.json").write_text(
        json.dumps(
            {
                "solver": "scikit-fem 12 (ElementTetP2), scipy.sparse.linalg.eigsh",
                "mesh_files": {
                    "teller": str(_resolve(cfg["geometry"]["mesh"]["teller"])),
                    "loeffel": str(_resolve(cfg["geometry"]["mesh"]["loeffel"])),
                },
                "teller_frequencies_hz": [m["frequency_hz"] for m in teller],
                "messer_frequencies_hz": [m["frequency_hz"] for m in messer],
                "modal_mass_kg": 1.0,
                "modal_mass_note": "Eigenvektoren auf phi^T M phi = 1 kg normiert.",
                "damping_model": "zeta(f) = zeta_0 * (1 + 0.5 * f / f_1)",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {"teller": teller, "messer": messer}


def build_fem_modes(
    cfg: dict[str, Any], mats: dict[str, Any], geom: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Nur die Teller-Moden (Kompatibilitaet zum Surrogat-Pfad)."""
    return build_all_modes(cfg, mats, geom)["teller"]
