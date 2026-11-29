"""Regressionstests fuer die Streamlit-App (modale Gewichte und Status)."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from iges_zu_klang import frontend


class _FakeJob:
    def __init__(self, *, running: bool, returncode: int | None = None) -> None:
        self._running = running
        self._returncode = returncode

    def running(self) -> bool:
        return self._running

    def returncode(self) -> int | None:
        return self._returncode

    def elapsed_s(self) -> float:
        return 12.0

    def current_step(self) -> str:
        return "[AP-05/06] teller: 323 Hz"

    def log_tail(self, lines: int = 12) -> str:
        return "[AP-05/06] teller: 323 Hz"

    def stop(self) -> None:
        self._running = False


def _app_path() -> str:
    return str(Path(__file__).resolve().parents[1] / "app.py")


def _patch_modal(monkeypatch) -> None:
    monkeypatch.setattr(
        frontend,
        "modal_excitation",
        lambda cfg, geom: {
            "teller": [(323.36, 0.0001234)],
            "messer": [(81.25, -0.00005678)],
        },
    )


def test_app_displays_modal_weights(monkeypatch):
    _patch_modal(monkeypatch)
    app = AppTest.from_file(_app_path(), default_timeout=120).run()

    assert not app.exception
    assert any("0.0001234" in element.value for element in app.text)
    assert any("Löffel" in element.value for element in app.markdown)
    assert app.dataframe[0].value.loc[0, "wₘ"] == pytest.approx(0.0001234)


def test_app_shows_running_feedback(monkeypatch):
    _patch_modal(monkeypatch)
    monkeypatch.setattr(
        frontend,
        "start_run",
        lambda cfg, geom, config_path=None: _FakeJob(running=True),
    )
    app = AppTest.from_file(_app_path(), default_timeout=120).run()
    run_button = next(
        button for button in app.button if button.label.startswith("Rechnen")
    )
    app = run_button.click().run()

    assert not app.exception
    assert any("RECHNUNG LÄUFT" in element.value for element in app.warning)
    assert any("Berechnung läuft" in status.label for status in app.status)


def test_app_can_select_real_plate_config(monkeypatch):
    _patch_modal(monkeypatch)
    app = AppTest.from_file(_app_path(), default_timeout=120).run()
    assert app.session_state["_active_config"] == "config/config.yaml"

    app.selectbox[0].set_value("Real (21 cm, Mulde + Rand)").run()
    assert not app.exception
    assert app.session_state["_active_config"] == "config/config_real.yaml"
    assert app.session_state.get("last_summary") is None


def test_app_shows_results_after_finished_job(monkeypatch):
    _patch_modal(monkeypatch)
    monkeypatch.setattr(
        frontend,
        "start_run",
        lambda cfg, geom, config_path=None: _FakeJob(running=False, returncode=0),
    )
    monkeypatch.setattr(
        frontend,
        "_read_summary",
        lambda cfg: {
            "pressure_peak_pa": 0.1,
            "impulse_Ns": 0.001,
            "n_modes": {"teller": 24, "messer": 24},
            "geometry": {"contact_point_m": [0.0, 0.0, 0.0]},
        },
    )
    app = AppTest.from_file(_app_path(), default_timeout=120).run()
    run_button = next(
        button for button in app.button if button.label.startswith("Rechnen")
    )
    app = run_button.click().run()

    assert not app.exception
    assert app.session_state["last_summary"]["n_modes"]["teller"] == 24
    assert any("Druck Spitze" == metric.label for metric in app.metric)
