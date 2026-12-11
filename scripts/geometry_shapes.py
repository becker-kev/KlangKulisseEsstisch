"""Shared CAD building blocks for IGES export and visualization.

All dimensions in meters, each body in its own local origin:
- Plate: origin at the plate center, top surface at z = +0.001
- Spoon: origin at the bowl center, handle points in +x
"""

from __future__ import annotations

from typing import Any

# Plate
R_TELLER = 0.130
H_TELLER = 0.002
R_FUSS_AUSSEN = 0.075
R_FUSS_INNEN = 0.065
H_FUSS = 0.006

# Spoon
BOWL_A = 0.026       # semi-axis x (bowl length)
BOWL_B = 0.017       # semi-axis y (width)
BOWL_C = 0.0065      # semi-axis z (depth)
INNER_A = 0.0240
INNER_B = 0.0152
INNER_C = 0.0058
INNER_SHIFT_Z = 0.0016   # inner shape shifted upward -> open bowl
HANDLE_X0 = 0.020
HANDLE_X1 = 0.125
HANDLE_HY0, HANDLE_HZ0 = 0.0055, 0.0022
HANDLE_HY1, HANDLE_HZ1 = 0.0038, 0.0016
GAP = 0.0005
CONTACT_X = 0.100


def build_teller(gmsh: Any) -> None:
    """Plate disk + foot ring, fused into a single volume."""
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


# Real plate (estimated from photo + scan): 21 cm diameter, shallow
# depression, narrow raised rim, foot ring beneath the center.
R_TELLER_REAL = 0.105
H_TELLER_REAL = 0.002
FUSS_INNEN_REAL = 0.056
FUSS_AUSSEN_REAL = 0.067
FUSS_HOEHE_REAL = 0.006
RIM_START_REAL = 0.095       # start of the raised rim
RIM_STEP_REAL = 0.0020       # height of the rim above the depression


def _real_teller_profile() -> list[tuple[float, float]]:
    """Kept only as documentation of the target profile (r, z) in meters."""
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
    """Plate with a shallow depression, lip rim, and foot ring (CSG instead of revolution).

    A revolved profile surface creates duplicate nodes at the seam, which
    scikit-fem later merges and thereby displaces. The CSG variant built
    from cylinder/sphere/ring is free of this seam.
    """
    z_bottom = -H_TELLER_REAL / 2.0
    z_top = H_TELLER_REAL / 2.0

    # Base plate
    plate = gmsh.model.occ.addCylinder(
        0.0, 0.0, z_bottom, 0.0, 0.0, H_TELLER_REAL, R_TELLER_REAL
    )

    # Shallow depression: a sphere with a very large radius cuts the top surface.
    sag = RIM_STEP_REAL
    sphere_r = RIM_START_REAL**2 / (2.0 * sag) + sag / 2.0
    sphere_z = 0.0005 + sphere_r
    sphere = gmsh.model.occ.addSphere(0.0, 0.0, sphere_z, sphere_r)
    plate = gmsh.model.occ.cut([(3, plate)], [(3, sphere)])[0]

    # Lip rim: narrow ring at the outer edge, slightly above the depression.
    rim_outer = gmsh.model.occ.addCylinder(
        0.0, 0.0, z_top - 0.0005, 0.0, 0.0, 0.0030, R_TELLER_REAL
    )
    rim_inner = gmsh.model.occ.addCylinder(
        0.0, 0.0, z_top - 0.0006, 0.0, 0.0, 0.0032, RIM_START_REAL
    )
    rim = gmsh.model.occ.cut([(3, rim_outer)], [(3, rim_inner)])[0]

    # Foot ring beneath the center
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
    """More realistic spoon: hollow bowl + tapered handle."""
    # Outer shape of the bowl: ellipsoidal shell
    outer = gmsh.model.occ.addSphere(0, 0, 0, 1.0)
    gmsh.model.occ.affineTransform(
        [(3, outer)],
        [BOWL_A, 0, 0, 0, 0, BOWL_B, 0, 0, 0, 0, BOWL_C, 0],
    )
    # Inner shape: smaller, shifted upward -> concave bowl with a rim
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

    # Handle as a loft between two rectangular cross-sections
    w0 = _rect_wire(gmsh, HANDLE_X0, HANDLE_HY0, 0, HANDLE_HZ0)
    w1 = _rect_wire(gmsh, HANDLE_X1, HANDLE_HY1, 0, HANDLE_HZ1)
    handle = gmsh.model.occ.addThruSections(
        [w0, w1], makeSolid=True, makeRuled=True
    )[0]

    gmsh.model.occ.fuse(bowl, [handle])
