"""Hintergrundlauf der Pipeline fuer die Streamlit-App.

Die Rechnung dauert mehrere Minuten. Ein synchroner Aufruf im Streamlit-
Skript blockiert die gesamte Oberflaeche und laesst Statusmeldungen nur
unzuverlaessig erscheinen. Deshalb startet die App einen isolierten
Subprozess und pollt dessen Logdatei.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import output_path, project_root


@dataclass
class RunJob:
    """Handle auf einen laufenden Pipeline-Subprozess."""

    process: subprocess.Popen[str]
    log_path: Path
    geom_path: Path
    started_at: float = field(default_factory=time.time)

    def running(self) -> bool:
        return self.process.poll() is None

    def returncode(self) -> int | None:
        return self.process.poll()

    def elapsed_s(self) -> float:
        return max(0.0, time.time() - self.started_at)

    def log_text(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return ""

    def log_tail(self, lines: int = 12) -> str:
        content = self.log_text().splitlines()
        return "\n".join(content[-lines:])

    def current_step(self) -> str:
        """Letzte AP-Zeile aus dem Log (fuer die Statusanzeige)."""
        for line in reversed(self.log_text().splitlines()):
            if line.startswith("[AP-"):
                return line
        return "Starte Rechnung …"

    def stop(self) -> None:
        if self.running():
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()


def start_run(
    cfg: dict[str, Any], geom: dict[str, Any], config_path: str | None = None
) -> RunJob:
    """Startet ``iges-zu-klang run [--config ...] --geom <datei>`` als Subprozess."""
    geom_path = output_path(cfg, "scene_geom.json")
    geom_path.write_text(
        json.dumps(geom, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    log_path = output_path(cfg, "run.log")

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    if getattr(sys, "frozen", False):
        # In der EXE ist sys.executable die EXE selbst. Der Launcher muss
        # deshalb per Env-Var in den CLI-Modus geschaltet werden, sonst
        # startet sich die Streamlit-App endlos selbst neu.
        env["KLANGKULISSE_MODE"] = "cli"
        env["IGES_ZU_KLANG_ROOT"] = str(project_root())
        command = [sys.executable, "run"]
    else:
        command = [sys.executable, "-m", "iges_zu_klang.cli", "run"]
    if config_path:
        command += ["--config", config_path]
    command += ["--geom", str(geom_path)]
    with log_path.open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            cwd=str(project_root()),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
    return RunJob(process=process, log_path=log_path, geom_path=geom_path)
