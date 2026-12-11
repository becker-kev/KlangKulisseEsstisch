"""Background pipeline run for the Streamlit app.

The calculation takes several minutes. A synchronous call in the Streamlit
script blocks the entire UI and makes status messages appear only
unreliably. The app therefore starts an isolated subprocess and polls its
log file.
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

from ..config import output_path, project_root


@dataclass
class RunJob:
    """Handle for a running pipeline subprocess."""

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
        """Last stage line from the log (for the status display)."""
        for line in reversed(self.log_text().splitlines()):
            if line.startswith("["):
                return line
        return "Starting calculation …"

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
    """Start ``klangkulisse run [--config ...] --geom <file>`` as a subprocess."""
    geom_path = output_path(cfg, "scene_geom.json")
    geom_path.write_text(
        json.dumps(geom, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    log_path = output_path(cfg, "run.log")

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    if getattr(sys, "frozen", False):
        # In the EXE, sys.executable is the EXE itself. The launcher must
        # therefore switch to CLI mode via an environment variable, otherwise
        # the Streamlit app keeps restarting itself endlessly.
        env["KLANGKULISSE_MODE"] = "cli"
        env["KLANGKULISSE_ROOT"] = str(project_root())
        command = [sys.executable, "run"]
    else:
        command = [sys.executable, "-m", "klangkulisse.app.cli", "run"]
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
