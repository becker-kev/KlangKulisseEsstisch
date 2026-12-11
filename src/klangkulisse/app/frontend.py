"""Streamlit frontend for the interactive plate-spoon scene.

The entry point remains ``app.py`` in the project root directory::

    uv run streamlit run app.py

Two tabs: the live scene, and named scenarios with their own parameters and
results.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from ..config import load_config, output_path, project_root
from ..geometry.scene import Scene, SceneParams, load_scene_surfaces, modal_excitation
from .jobs import RunJob, start_run
from .scenarios import (
    accuracy_from_cfg,
    create_scenario,
    delete_scenario,
    list_scenarios,
    load_scenario,
    save_scenario,
    scenario_config_path,
    scenario_result_path,
)

BODY_LABELS = {"teller": "Teller", "messer": "Löffel"}

CONFIG_CHOICES = {
    "Idealisiert (13 cm, flach)": "config/config.yaml",
    "Real (21 cm, Mulde + Rand)": "config/config_real.yaml",
}

SCENE_KEYS = (
    "ground_mode",
    "contact_surface",
    "radius",
    "angle",
    "rx",
    "ry",
    "rz",
    "gap_mm",
)


def _select_config(running: bool) -> str:
    """Select the plate model; disabled while a run is in progress."""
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
    """Poll the subprocess and show progress/results without blocking the UI."""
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
    summary = None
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
    else:
        st.session_state["last_error"] = (
            f"Rechnung fehlgeschlagen (Exit {returncode}).\n\n{job.log_tail(30)}"
        )

    scenario_id = st.session_state.get("active_scenario_id")
    if scenario_id:
        record = load_scenario(scenario_id)
        if record is not None:
            record["status"] = "done" if returncode == 0 and summary else "error"
            save_scenario(record)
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


def _scene_params_from_dict(scene: dict[str, Any]) -> SceneParams:
    return SceneParams(
        ground_mode=scene["ground_mode"],
        contact_surface=scene["contact_surface"],
        contact_radius_m=float(scene["radius"]),
        contact_angle_deg=float(scene["angle"]),
        spoon_rotation_deg=(float(scene["rx"]), float(scene["ry"]), float(scene["rz"])),
        gap_m=float(scene["gap_mm"]) / 1000.0,
    )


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


def _render_new_scenario(
    cfg: dict[str, Any],
    surfaces: dict[str, Any],
    config_path: str,
    snapshot: dict[str, Any],
    running: bool,
) -> None:
    """Form for creating and immediately computing a named scenario."""
    with st.expander("Neues Szenario anlegen", expanded=True):
        name = st.text_input("Szenario-Name", key="scenario_name")
        use_current = st.checkbox(
            "Ausrichtung und Kontaktpunkt aus der aktuellen Szene übernehmen",
            value=True,
            key="scenario_use_current",
        )
        if use_current:
            scene = {key: snapshot[key] for key in SCENE_KEYS}
        else:
            plate = cfg["geometry"]["plate"]
            placement = cfg["geometry"].get("placement", {})
            knife = cfg["geometry"].get("messer", {})
            rotation = placement.get("loeffel_rotation_deg", [0.0, 0.0, 0.0])
            scene = {
                "ground_mode": st.selectbox(
                    "Teller steht auf",
                    ["Fussring", "Mitte", "Oberseite"],
                    key="sc_ground",
                ),
                "contact_surface": st.selectbox(
                    "Kontaktfläche",
                    ["Oberseite", "Rand", "Automatisch"],
                    key="sc_surface",
                ),
                "radius": float(
                    st.slider(
                        "Anschlagradius (m)",
                        0.0,
                        float(plate["radius_m"]),
                        float(plate["contact_radius_m"]),
                        0.001,
                        key="sc_radius",
                    )
                ),
                "angle": float(
                    st.slider(
                        "Anschlagwinkel (°)", -180, 180, 0, 1, key="sc_angle"
                    )
                ),
                "rx": float(st.slider("Rotation X (°)", -90, 90, int(rotation[0]), 1, key="sc_rx")),
                "ry": float(st.slider("Rotation Y (°)", -90, 90, int(rotation[1]), 1, key="sc_ry")),
                "rz": float(st.slider("Rotation Z (°)", -180, 180, int(rotation[2]), 1, key="sc_rz")),
                "gap_mm": float(
                    st.slider(
                        "Spalt (mm)",
                        0.0,
                        5.0,
                        float(knife.get("gap_m", 0.0005)) * 1000.0,
                        0.1,
                        key="sc_gap",
                    )
                ),
            }

        st.subheader("Genauigkeit")
        defaults = accuracy_from_cfg(cfg)
        backend = st.selectbox(
            "Akustik-Backend",
            ["bempp", "rayleigh"],
            index=0 if defaults["backend"] == "bempp" else 1,
            key="sc_backend",
            help="BEM = exakte Helmholtz-Aussenraumloesung (langsam); Rayleigh = schnelle Näherung.",
        )
        n_frequencies = st.slider(
            "BEM-Frequenzstützstellen",
            8,
            120,
            int(defaults["n_frequencies"]),
            4,
            key="sc_n_freq",
            disabled=backend == "rayleigh",
            help="Weniger Stützstellen beschleunigen die BEM-Rechnung deutlich.",
        )
        n_modes_teller = st.slider(
            "Moden Teller", 4, 80, int(defaults["n_modes_teller"]), 2, key="sc_n_teller"
        )
        n_modes_messer = st.slider(
            "Moden Löffel", 4, 80, int(defaults["n_modes_messer"]), 2, key="sc_n_messer"
        )
        f_max_hz = st.slider(
            "Bandgrenze f_max (Hz)",
            1000,
            20000,
            int(defaults["f_max_hz"]),
            500,
            key="sc_fmax",
        )
        gain = st.slider(
            "Export-Gain", 0.05, 2.0, float(defaults["gain"]), 0.05, key="sc_gain"
        )

        if st.button(
            "Szenario anlegen & rechnen",
            type="primary",
            disabled=running,
            key="scenario_create",
        ):
            if not name.strip():
                st.warning("Bitte einen Szenario-Namen eingeben.")
                return
            try:
                params = _scene_params_from_dict(scene)
                scene_obj = Scene(cfg, surfaces, params)
                scene_obj.resolve()
                geom = scene_obj.physics_geom(cfg)
                accuracy = {
                    "backend": backend,
                    "n_frequencies": int(n_frequencies),
                    "f_max_hz": float(f_max_hz),
                    "n_modes_teller": int(n_modes_teller),
                    "n_modes_messer": int(n_modes_messer),
                    "gain": float(gain),
                }
                record = create_scenario(
                    name.strip(), config_path, scene, accuracy, geom
                )
                record["status"] = "running"
                save_scenario(record)
                run_cfg_path = scenario_config_path(record["id"])
                run_cfg = load_config(run_cfg_path)
                st.session_state["run_config_path"] = run_cfg_path
                st.session_state["active_scenario_id"] = record["id"]
                st.session_state["run_params"] = snapshot
                st.session_state["run_job"] = start_run(
                    run_cfg, geom, run_cfg_path
                )
                st.session_state.pop("last_error", None)
                st.rerun()
            except Exception as exc:  # noqa: BLE001 - direct UI feedback
                st.error(f"Szenario konnte nicht angelegt werden: {exc}")


def _render_saved_scenarios(running: bool) -> None:
    """List, inspect, recompute and delete saved scenarios."""
    st.subheader("Gespeicherte Szenarien")
    records = list_scenarios()
    if not records:
        st.info(
            "Noch keine Szenarien gespeichert. Oben ein neues Szenario anlegen "
            "und berechnen."
        )
        return

    labels = {
        f"{record['name']} — {str(record.get('created_at', ''))[:19]}": record["id"]
        for record in records
    }
    label = st.selectbox("Szenario auswählen", list(labels), key="scenario_select")
    record = load_scenario(labels[label])
    if record is None:
        st.error("Szenario konnte nicht geladen werden.")
        return

    st.caption(
        f"Status: **{record.get('status', 'unbekannt')}** · "
        f"erstellt: {record.get('created_at', 'unbekannt')}"
    )
    with st.expander("Gespeichertes Szenario (alle Parameter)", expanded=True):
        st.json(record)

    config_path = scenario_config_path(record["id"])
    config_file = project_root() / config_path
    if config_file.is_file():
        with st.expander("Wirksame Konfiguration (config.yaml)"):
            st.code(config_file.read_text(encoding="utf-8"), language="yaml")

    summary_path = scenario_result_path(record["id"], "run_summary.json")
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        st.subheader("Ergebnis")
        columns = st.columns(3)
        columns[0].metric(
            "Druck Spitze",
            f"{float(summary.get('pressure_peak_pa', 0.0)) * 1000:.2f} mPa",
        )
        columns[1].metric(
            "Impuls", f"{float(summary.get('impulse_Ns', 0.0)) * 1000:.4f} mN·s"
        )
        n_modes = summary.get("n_modes", {})
        columns[2].metric(
            "Moden", f"{n_modes.get('teller', 0)} + {n_modes.get('messer', 0)}"
        )
        try:
            wav_name = load_config(config_path)["export"]["wav_filename"]
        except Exception:  # noqa: BLE001 - keep the detail view usable
            wav_name = ""
        wav_path = scenario_result_path(record["id"], wav_name)
        if wav_name and wav_path.is_file():
            st.audio(str(wav_path), format="audio/wav")
        with st.expander("run_summary.json"):
            st.json(summary)
    else:
        st.info("Für dieses Szenario liegt noch kein Ergebnis vor.")

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button(
            "Szenario erneut rechnen", disabled=running, key="scenario_rerun"
        ):
            try:
                geom = json.loads(
                    scenario_result_path(record["id"], "geometry.json").read_text(
                        encoding="utf-8"
                    )
                )
                run_cfg = load_config(config_path)
                record["status"] = "running"
                save_scenario(record)
                st.session_state["run_config_path"] = config_path
                st.session_state["active_scenario_id"] = record["id"]
                st.session_state["run_params"] = {
                    key: record["scene"].get(key) for key in SCENE_KEYS
                }
                st.session_state["run_job"] = start_run(
                    run_cfg, geom, config_path
                )
                st.session_state.pop("last_error", None)
                st.rerun()
            except Exception as exc:  # noqa: BLE001 - direct UI feedback
                st.error(f"Neuberechnung konnte nicht gestartet werden: {exc}")
    with col_b:
        if st.button("Szenario löschen", key="scenario_delete"):
            delete_scenario(record["id"])
            for key in ("active_scenario_id", "run_config_path"):
                st.session_state.pop(key, None)
            st.rerun()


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
        # Model changed: old results belong to a different mesh.
        st.session_state["_active_config"] = config_path
        st.session_state.pop("last_summary", None)
        st.session_state.pop("last_params", None)

    cfg, surfaces = _cached_surfaces(config_path)

    run_config_path = st.session_state.get("run_config_path", config_path)
    try:
        run_cfg = load_config(run_config_path)
    except Exception:  # noqa: BLE001 - fall back to the selected model
        run_cfg = cfg
    if st.session_state.get("run_job") is not None:
        _render_run_status(run_cfg)

    params, compute, snapshot, wireframe = _sidebar(cfg, running, config_path)

    tab_scene, tab_scenarios = st.tabs(["Szene", "Szenarien"])

    with tab_scene:
        # Set the camera only on the first build. The stable key ensures that
        # Plotly keeps the camera rotated by the user across subsequent reruns.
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
                st.session_state["run_config_path"] = config_path
                st.session_state.pop("active_scenario_id", None)
                st.session_state["run_job"] = start_run(cfg, geom, config_path)
                st.session_state.pop("last_error", None)
            except Exception as exc:  # noqa: BLE001 - direct UI feedback
                st.error(f"Rechnung konnte nicht gestartet werden: {exc}")
            else:
                st.rerun()

        _render_results(cfg, snapshot)

    with tab_scenarios:
        _render_new_scenario(cfg, surfaces, config_path, snapshot, running)
        st.divider()
        _render_saved_scenarios(running)
