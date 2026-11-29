"""AP-07: analytischer Halbsinus-Kraftpuls (Interface I-05).

F(t) = pi*J/(2*tau) * sin(pi*t/tau) fuer t in [0, tau], sonst 0.
Das Zeitintegral wird numerisch auf genau J normiert, damit kurze Pulse
(nahe der Einspannung) nicht durch das Zeitraster an Impuls verlieren.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np

from .config import output_path


def half_sine_pulse(t: np.ndarray, impulse: float, tau: float, offset: float) -> np.ndarray:
    local = np.asarray(t) - offset
    inside = (local >= 0.0) & (local <= tau)
    amp = math.pi * impulse / (2.0 * tau)
    return np.where(inside, amp * np.sin(math.pi * local / tau), 0.0)


def pulse_duration_for_radius(
    base_tau: float, radius_m: float, contact_radius_m: float
) -> float:
    """Kuerzerer Kraftpuls nahe der Einspannung (hoehere lokale Steifigkeit).

    tau(r) = tau_0 * (1 - 0.6 * (r/R)^2), begrenzt auf [0.35 tau_0, tau_0].
    Bei r=0 bleibt der Puls unveraendert; am Rand ist er deutlich kuerzer
    und damit spectrally heller.
    """
    ratio = float(np.clip(contact_radius_m / max(radius_m, 1e-9), 0.0, 1.0))
    return float(max(base_tau * (1.0 - 0.6 * ratio**2), 0.35 * base_tau))


def build_force(
    cfg: dict[str, Any],
    sample_rate: int,
    duration: float,
    pulse_duration_s: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    contact = cfg["contact"]
    impulse = float(contact["impulse_Ns"])
    tau = float(pulse_duration_s if pulse_duration_s is not None else contact["pulse_duration_s"])
    offset = float(contact["pulse_offset_s"])

    n = int(round(sample_rate * duration))
    t = np.arange(n, dtype=float) / sample_rate
    force = half_sine_pulse(t, impulse, tau, offset)
    # Numerische Impulsnormierung: unabhaengig von tau und Zeitraster.
    integral = float(np.trapezoid(force, t))
    if integral > 0.0:
        force = force * (impulse / integral)

    np.savez(output_path(cfg, "force.csv.npz"), t=t, force=force)
    np.savetxt(
        output_path(cfg, "force.csv"),
        np.column_stack([t, force]),
        delimiter=",",
        header="t_s,force_N",
        comments="",
    )
    meta = {
        "mode": "analytic_half_sine",
        "impulse_Ns_target": impulse,
        "impulse_Ns_numeric": float(np.trapezoid(force, t)),
        "pulse_duration_s": tau,
        "offset_s": offset,
    }
    output_path(cfg, "force_report.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return t, force
