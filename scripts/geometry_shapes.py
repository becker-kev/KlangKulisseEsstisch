"""Gemeinsame CAD-Bausteine fuer IGES-Export und Visualisierung.

Alle Masse in Metern, alle Koerper in je einem lokalen Ursprung:
- Teller: Ursprung Plattenmitte, Oberseite z = +0,001
- Loeffel: Ursprung Laffenmitte, Stiel zeigt in +x
"""

from __future__ import annotations

from typing import Any

# Teller
R_TELLER = 0.130
H_TELLER = 0.002
R_FUSS_AUSSEN = 0.075
R_FUSS_INNEN = 0.065
H_FUSS = 0.006

# Loeffel
BOWL_A = 0.026       # Halbachse x (Laenge der Laffe)
BOWL_B = 0.017       # Halbachse y (Breite)
BOWL_C = 0.0065      # Halbachse z (Tiefe)
INNER_A = 0.0240
INNER_B = 0.0152
INNER_C = 0.0058
INNER_SHIFT_Z = 0.0016   # Innenform nach oben verschoben -> offene Schale
HANDLE_X0 = 0.020
HANDLE_X1 = 0.125
HANDLE_HY0, HANDLE_HZ0 = 0.0055, 0.0022
HANDLE_HY1, HANDLE_HZ1 = 0.0038, 0.0016
GAP = 0.0005
CONTACT_X = 0.100


def build_teller(gmsh: Any) -> None:
    """Tellerplatte + Fussring, verschmolzen zu einem Volumen."""
    plate = gmsh.model.occ.addCylinder(
        0, 0, -H_TELLER / 2, 0, 0, H_TELLER, R_TELLER
    )
    outer = gmsh.model.occ.addCylinder(
        0, 0, -H_TELLER / 2 - H_FUSS, 0, 0, H_FUSS, R_FUSS_AUSSEN
    )
    inner = gmsh.model.occ.addCylinder(
        0, 0, -H_TELLER / 2 - H_FUSS - 1e-4, 0, 0, H_FUSS + 2e-4, R_FUSS_INNEN
    )
    ring = gmsh.model.occ.cut([(3, outer)], [(3, inner)])[0]
    gmsh.model.occ.fuse([(3, plate)], ring)


# Realer Teller (aus Foto + Scan abgeschätzt): 21 cm Durchmesser, flache
# Mulde, schmaler hochgezogener Rand, Fussring unter der Mitte.
R_TELLER_REAL = 0.105
H_TELLER_REAL = 0.002
FUSS_INNEN_REAL = 0.056
FUSS_AUSSEN_REAL = 0.067
FUSS_HOEHE_REAL = 0.006
RIM_START_REAL = 0.095       # Beginn des hochgezogenen Randes
RIM_STEP_REAL = 0.0020       # Hoehe des Randes über der Mulde


def _real_teller_profile() -> list[tuple[float, float]]:
    """Nur noch als Dokumentation des Zielprofils (r, z) in Metern."""
    z_bottom = -H_TELLER_REAL / 2.0
    z_fuss = z_bottom - FUSS_HOEHE_REAL
    z_center = 0.0005
    z_rim = z_center + RIM_STEP_REAL
    return [
        (0.0, z_bottom),
        (FUSS_INNEN_REAL, z_bottom),
        (FUSS_INNEN_REAL, z_fuss),
        (FUSS_AUSSEN_REAL, z_fuss),
        (FUSS_AUSSEN_REAL, z_bottom),
        (R_TELLER_REAL, z_bottom),
        (R_TELLER_REAL, z_rim + 0.0005),
        (RIM_START_REAL, z_rim),
        (0.0, z_center),
    ]


def build_teller_real(gmsh: Any) -> None:
    """Teller mit flacher Mulde, Lippenrand und Fussring (CSG statt Rotation).

    Eine rotierte Profilflaeche erzeugt an der Naht doppelte Knoten, die
    scikit-fem spaeter zusammenlegt und dabei verschiebt. Die CSG-Variante
    aus Zylinder/Kugel/Ring ist frei von dieser Naht.
    """
    z_bottom = -H_TELLER_REAL / 2.0
    z_top = H_TELLER_REAL / 2.0

    # Grundplatte
    plate = gmsh.model.occ.addCylinder(
        0.0, 0.0, z_bottom, 0.0, 0.0, H_TELLER_REAL, R_TELLER_REAL
    )

    # Flache Mulde: Kugel mit sehr grossem Radius schneidet die Oberseite.
    sag = RIM_STEP_REAL
    sphere_r = RIM_START_REAL**2 / (2.0 * sag) + sag / 2.0
    sphere_z = 0.0005 + sphere_r
    sphere = gmsh.model.occ.addSphere(0.0, 0.0, sphere_z, sphere_r)
    plate = gmsh.model.occ.cut([(3, plate)], [(3, sphere)])[0]

    # Lippenrand: schmaler Ring am Aussenrand, leicht über der Mulde.
    rim_outer = gmsh.model.occ.addCylinder(
        0.0, 0.0, z_top - 0.0005, 0.0, 0.0, 0.0030, R_TELLER_REAL
    )
    rim_inner = gmsh.model.occ.addCylinder(
        0.0, 0.0, z_top - 0.0006, 0.0, 0.0, 0.0032, RIM_START_REAL
    )
    rim = gmsh.model.occ.cut([(3, rim_outer)], [(3, rim_inner)])[0]

    # Fussring unter der Mitte
    foot_outer = gmsh.model.occ.addCylinder(
        0.0,
        0.0,
        z_bottom - FUSS_HOEHE_REAL,
        0.0,
        0.0,
        FUSS_HOEHE_REAL,
        FUSS_AUSSEN_REAL,
    )
    foot_inner = gmsh.model.occ.addCylinder(
        0.0,
        0.0,
        z_bottom - FUSS_HOEHE_REAL - 1e-4,
        0.0,
        0.0,
        FUSS_HOEHE_REAL + 2e-4,
        FUSS_INNEN_REAL,
    )
    foot = gmsh.model.occ.cut([(3, foot_outer)], [(3, foot_inner)])[0]

    body = gmsh.model.occ.fuse(plate, rim)[0]
    gmsh.model.occ.fuse(body, foot)


def _rect_wire(gmsh: Any, x: float, hy: float, z: float, hz: float) -> int:
    p = [
        gmsh.model.occ.addPoint(x, -hy, z - hz),
        gmsh.model.occ.addPoint(x, hy, z - hz),
        gmsh.model.occ.addPoint(x, hy, z + hz),
        gmsh.model.occ.addPoint(x, -hy, z + hz),
    ]
    lines = [gmsh.model.occ.addLine(p[i], p[(i + 1) % 4]) for i in range(4)]
    return gmsh.model.occ.addWire(lines)


def build_loeffel(gmsh: Any) -> None:
    """Realistischerer Loeffel: hohle Laffe + verjuengter Stiel."""
    # Aussenform der Laffe: ellipsoidale Schale
    outer = gmsh.model.occ.addSphere(0, 0, 0, 1.0)
    gmsh.model.occ.affineTransform(
        [(3, outer)],
        [BOWL_A, 0, 0, 0, 0, BOWL_B, 0, 0, 0, 0, BOWL_C, 0],
    )
    # Innenform: kleiner, nach oben verschoben -> konkave Schale mit Rand
    inner = gmsh.model.occ.addSphere(0, 0, 0, 1.0)
    gmsh.model.occ.affineTransform(
        [(3, inner)],
        [
            INNER_A, 0, 0, 0,
            0, INNER_B, 0, 0,
            0, 0, INNER_C, INNER_SHIFT_Z,
        ],
    )
    bowl = gmsh.model.occ.cut([(3, outer)], [(3, inner)])[0]

    # Stiel als Loft zwischen zwei Rechteckquerschnitten
    w0 = _rect_wire(gmsh, HANDLE_X0, HANDLE_HY0, 0, HANDLE_HZ0)
    w1 = _rect_wire(gmsh, HANDLE_X1, HANDLE_HY1, 0, HANDLE_HZ1)
    handle = gmsh.model.occ.addThruSections(
        [w0, w1], makeSolid=True, makeRuled=True
    )[0]

    gmsh.model.occ.fuse(bowl, [handle])
