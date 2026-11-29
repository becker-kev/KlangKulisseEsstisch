"""Streamlit-Frontend fuer die interaktive Teller-Loeffel-Szene.

Der Einstiegspunkt bleibt ``app.py`` im Projektwurzelverzeichnis::

    uv run streamlit run app.py
"""

from __future__ import annotations

import json
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from .config import load_config, output_path
from .jobs import RunJob, start_run
from .scene import Scene, SceneParams, load_scene_surfaces, modal_excitation

BODY_LABELS = {"teller": "Teller", "messer": "Löffel"}

CONFIG_CHOICES = {
    "Idealisiert (13 cm, flach)": "config/config.yaml",
    "Real (21 cm, Mulde + Rand)": "config/config_real.yaml",
}


def _select_config(running: bool) -> str:
    """Teller-Modell wählen; während eines Laufs gesperrt."""
    with st.sidebar:
        st.header("Szenario")
        label = st.selectbox(
            "Teller-Modell",
            list(CONFIG_CHOICES),
            disabled=running,
            key="config_choice",
            help="Idealisiertes flaches Mesh oder realistischer 21-cm-Teller aus Scan/Foto.",
        )
    return CONFIG_CHOICES[label]


@st.cache_resource(show_spinner="Netze laden …")
def _cached_surfaces(config_path: str) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg = load_config(config_path)
    return cfg, load_scene_surfaces(cfg)


def _read_summary(cfg: dict[str, Any]) -> dict[str, Any] | None:
    path = output_path(cfg, "run_summary.json")
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@st.fragment(run_every="2s")
def _render_run_status(cfg: dict[str, Any]) -> None:
    """Pollt den Subprozess und zeigt Fortschritt/Ergebnis ohne UI-Blockade."""
    job: RunJob | None = st.session_state.get("run_job")
    if job is None:
        return

    if job.running():
        st.warning(
            "🔄 **RECHNUNG LÄUFT** — Moden → BEM → WAV. "
            "Die Oberfläche bleibt bedienbar; dieses Fenster nicht schliessen."
        )
        with st.status("Berechnung läuft …", expanded=True):
            st.write(job.current_step())
            st.caption(f"Laufzeit: {job.elapsed_s():.0f} s")
            st.code(job.log_tail(10), language="text")
        return

    returncode = job.returncode()
    if returncode == 0:
        summary = _read_summary(cfg)
        if summary is None:
            st.session_state["last_error"] = (
                "Die Rechnung ist beendet, aber run_summary.json fehlt. "
                f"Log:\n{job.log_tail(20)}"
            )
        else:
            st.session_state["last_summary"] = summary
            st.session_state["last_params"] = st.session_state.get("run_params")
        st.session_state.pop("run_job", None)
    else:
        st.session_state["last_error"] = (
            f"Rechnung fehlgeschlagen (Exit {returncode}).\n\n{job.log_tail(30)}"
        )
        st.session_state.pop("run_job", None)
    st.rerun(scope="app")


def _sidebar(
    cfg: dict[str, Any], running: bool, config_path: str
) -> tuple[SceneParams, bool, dict[str, Any], bool]:
    plate = cfg["geometry"]["plate"]
    placement = cfg["geometry"].get("placement", {})
    knife = cfg["geometry"].get("messer", {})
    max_radius = float(plate["radius_m"])
    default_radius = min(float(plate["contact_radius_m"]), max_radius)
    rotation = placement.get("loeffel_rotation_deg", [0.0, 0.0, 0.0])
    default_gap_mm = float(knife.get("gap_m", 0.0005)) * 1000.0

    with st.sidebar:
        ground_mode = st.selectbox(
            "Teller steht auf",
            ["Fussring", "Mitte", "Oberseite"],
            index=0,
            help="Welcher Punkt des Tellers auf die globale z=0-Ebene gestellt wird.",
        )
        contact_surface = st.selectbox(
            "Kontaktfläche",
            ["Oberseite", "Rand", "Automatisch"],
            index=0,
            help="Automatisch wechselt nahe dem Aussenrand auf die Randseite.",
        )
        radius = st.slider(
            "Anschlagradius (m)",
            0.0,
            max_radius,
            default_radius,
            0.001,
        )
        angle = st.slider(
            "Anschlagwinkel (°)",
            -180,
            180,
            int(round(float(plate["contact_angle_deg"]))),
            1,
        )

        st.subheader("Löffel")
        rx = st.slider(
            "Rotation X (°)", -90, 90, int(round(float(rotation[0]))), 1
        )
        ry = st.slider(
            "Rotation Y (°)", -90, 90, int(round(float(rotation[1]))), 1
        )
        rz = st.slider(
            "Rotation Z (°)", -180, 180, int(round(float(rotation[2]))), 1
        )
        gap_mm = st.slider(
            "Spalt (mm)", 0.0, 5.0, float(default_gap_mm), 0.1
        )
        wireframe = st.checkbox(
            "Nur Drahtgitter (Flächen nicht füllen)",
            value=False,
            help="Zeigt statt der gefüllten Oberflächen nur die Dreieckskanten des Netzes.",
        )

        st.caption(
            "Ziehen = drehen · Scrollen = zoomen · Rechtsziehen = verschieben "
            "(Plotly-Standardsteuerung)."
        )
        st.divider()
        compute = st.button(
            "Rechnen (Moden + BEM)",
            type="primary",
            disabled=running,
            help="Startet Moden, Kontaktpuls, BEM und WAV-Export.",
        )
        if running:
            st.caption("Es läuft bereits eine Rechnung. Bitte warten oder abbrechen.")
            if st.button("Rechnung abbrechen"):
                job: RunJob | None = st.session_state.get("run_job")
                if job is not None:
                    job.stop()
                st.session_state.pop("run_job", None)
                st.rerun()
        else:
            st.caption("Hinweis: Die Rechnung dauert mehrere Minuten (24 Moden + BEM).")

    params = SceneParams(
        ground_mode=ground_mode,
        contact_surface=contact_surface,
        contact_radius_m=float(radius),
        contact_angle_deg=float(angle),
        spoon_rotation_deg=(float(rx), float(ry), float(rz)),
        gap_m=gap_mm / 1000.0,
    )
    snapshot = {
        "config_path": config_path,
        "ground_mode": ground_mode,
        "contact_surface": contact_surface,
        "radius": float(radius),
        "angle": float(angle),
        "rx": float(rx),
        "ry": float(ry),
        "rz": float(rz),
        "gap_mm": float(gap_mm),
    }
    return params, compute, snapshot, wireframe


def _render_modal_weights(cfg: dict[str, Any], geom: dict[str, Any]) -> None:
    st.subheader("Modale Anregung wₘ am Kontaktpunkt")
    with st.spinner("Modale Gewichte berechnen …"):
        excitation = modal_excitation(cfg, geom)

    columns = st.columns(2)
    for column, body in zip(columns, ("teller", "messer")):
        items = excitation.get(body, [])
        with column:
            st.markdown(f"**{BODY_LABELS[body]}** — {len(items)} Moden")
            if not items:
                st.info(
                    "Noch keine Modendaten. Bitte einmal "
                    "„Rechnen (Moden + BEM)“ starten."
                )
                continue
            st.text(
                " ".join(f"{f:.0f}Hz:{w:+.4g}" for f, w in items[:8]) + " …"
            )
            st.dataframe(
                {
                    "f [Hz]": [f for f, _ in items],
                    "wₘ": [w for _, w in items],
                },
                height=180,
                width="stretch",
                column_config={
                    "f [Hz]": st.column_config.NumberColumn(
                        "f [Hz]", format="%.2f"
                    ),
                    "wₘ": st.column_config.NumberColumn("wₘ", format="%.4g"),
                },
            )
            figure = go.Figure(
                go.Bar(
                    x=[f"{f:.0f}" for f, _ in items],
                    y=[w for _, w in items],
                    marker_color="#e45756" if body == "teller" else "#4c78a8",
                )
            )
            figure.update_layout(
                xaxis_title="f [Hz]",
                yaxis_title="wₘ",
                height=240,
                margin=dict(l=40, r=20, t=10, b=40),
            )
            st.plotly_chart(figure, width="stretch")


def _render_results(cfg: dict[str, Any], snapshot: dict[str, Any]) -> None:
    summary = st.session_state.get("last_summary")
    if summary is None:
        return

    if st.session_state.get("last_params") != snapshot:
        st.info("Parameter wurden geändert — bitte erneut rechnen.")

    st.subheader("Ergebnisse")
    columns = st.columns(3)
    columns[0].metric(
        "Druck Spitze",
        f"{float(summary.get('pressure_peak_pa', 0.0)) * 1000:.2f} mPa",
    )
    columns[1].metric(
        "Impuls",
        f"{float(summary.get('impulse_Ns', 0.0)) * 1000:.4f} mN·s",
    )
    n_modes = summary.get("n_modes", {})
    columns[2].metric(
        "Moden",
        f"{n_modes.get('teller', 0)} + {n_modes.get('messer', 0)}",
    )

    contact = summary.get("geometry", {}).get("contact_point_m", [])
    st.caption(
        "Verwendeter Kontaktpunkt (Teller, Physik-Frame): "
        f"{[round(float(value), 5) for value in contact]} m"
    )

    wav_path = output_path(cfg, cfg["export"]["wav_filename"])
    if wav_path.is_file():
        st.audio(str(wav_path), format="audio/wav")
    else:
        st.warning(f"WAV-Datei fehlt: {wav_path}")

    metadata_path = output_path(cfg, "export_metadata.json")
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        clipped = int(metadata.get("clipped_samples", 0))
        if clipped > 0:
            st.warning(
                f"{clipped} Samples wurden geclippt. "
                "Bitte `export.gain` in der aktiven Konfiguration senken."
            )

    with st.expander("run_summary.json"):
        st.json(summary)


def main() -> None:
    st.set_page_config(page_title="Teller-Löffel-Szene", layout="wide")
    st.title("Teller-Löffel-Szene — interaktive Vorschau")
    st.caption(
        "Modale Gewichte am Kontaktpunkt · sichtbarer Rechenstatus · "
        "24 Moden · elastischer Fußring"
    )

    if st.session_state.get("last_error"):
        st.error(st.session_state.pop("last_error"))

    running = (
        (job := st.session_state.get("run_job")) is not None and job.running()
    )
    config_path = _select_config(running)
    if st.session_state.get("_active_config") != config_path:
        # Szenario gewechselt: alte Ergebnisse gehoeren zum anderen Mesh.
        st.session_state["_active_config"] = config_path
        st.session_state.pop("last_summary", None)
        st.session_state.pop("last_params", None)

    cfg, surfaces = _cached_surfaces(config_path)

    if st.session_state.get("run_job") is not None:
        _render_run_status(cfg)

    params, compute, snapshot, wireframe = _sidebar(cfg, running, config_path)

    # Kamera nur beim ersten Aufbau setzen. Der stabile key sorgt dafuer, dass
    # Plotly die vom Nutzer gedrehte Kamera ueber danach folgende Reruns behaelt.
    camera: dict[str, Any] | None = None
    if "_scene_camera_initialized" not in st.session_state:
        st.session_state["_scene_camera_initialized"] = True
        camera = {"eye": {"x": 1.45, "y": 1.25, "z": 0.95}}

    scene = Scene(cfg, surfaces, params)
    scene.resolve()
    st.plotly_chart(
        scene.figure(wireframe=wireframe, camera=camera),
        key="scene_plot",
        width="stretch",
    )
    if scene.warning:
        st.warning(scene.warning)

    geom = scene.physics_geom(cfg)
    _render_modal_weights(cfg, geom)

    st.markdown("**Kontaktpunkt (Teller, global)**")
    st.code(
        "[" + ", ".join(f"{value:.5f}" for value in scene.plate_contact) + "] m",
        language="text",
    )
    st.markdown("**Kontaktpunkt (Löffel, lokal)**")
    st.code(
        "["
        + ", ".join(f"{value:.5f}" for value in scene.spoon_contact_local)
        + "] m",
        language="text",
    )
    st.caption(
        f"Kleinster Knotenabstand Teller↔Löffel: "
        f"{scene.min_distance * 1000:.2f} mm · "
        f"Sollspalt entlang der Teller-Normalen: {params.gap_m * 1000:.2f} mm"
    )

    if compute:
        try:
            st.session_state["run_params"] = snapshot
            st.session_state["run_job"] = start_run(cfg, geom, config_path)
            st.session_state.pop("last_error", None)
        except Exception as exc:  # noqa: BLE001 - direktes UI-Feedback
            st.error(f"Rechnung konnte nicht gestartet werden: {exc}")
        else:
            st.rerun()

    _render_results(cfg, snapshot)
