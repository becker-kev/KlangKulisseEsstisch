"""Persistence for named simulation scenarios.

Each scenario lives in ``outputs/scenarios/<id>/`` and keeps its own effective
config, its resolved scene and all results. Because every scenario gets its own
``output_dir``, results of different scenarios never overwrite each other.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ..config import load_config, project_root, validate_config

SCENARIO_ROOT = "outputs/scenarios"


def scenarios_root() -> Path:
    return project_root() / SCENARIO_ROOT


def scenario_config_path(scenario_id: str) -> str:
    return f"{SCENARIO_ROOT}/{scenario_id}/config.yaml"


def scenario_result_path(scenario_id: str, filename: str) -> Path:
    name = Path(str(filename)).name
    return scenarios_root() / scenario_id / name


def _safe_id(name: str) -> str:
    ascii_name = (
        unicodedata.normalize("NFKD", name)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-") or "szenario"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{slug}-{stamp}-{uuid.uuid4().hex[:4]}"


def accuracy_from_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    """Extract the accuracy settings exposed in the UI from a config."""
    ac = cfg["acoustics"]
    modal = cfg["modal"]
    return {
        "backend": str(ac.get("backend", "bempp")),
        "n_frequencies": int(ac.get("bem", {}).get("n_frequencies", 72)),
        "f_max_hz": float(ac["f_max_hz"]),
        "n_modes_teller": int(modal.get("n_modes_teller", modal["n_modes"])),
        "n_modes_messer": int(modal.get("n_modes_messer", modal["n_modes"])),
        "gain": float(cfg["export"]["gain"]),
    }


def apply_accuracy(cfg: dict[str, Any], accuracy: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``cfg`` with the UI accuracy settings applied."""
    result = copy.deepcopy(cfg)
    ac = result["acoustics"]
    modal = result["modal"]
    ac["backend"] = str(accuracy["backend"]).lower()
    ac["f_max_hz"] = float(accuracy["f_max_hz"])
    ac.setdefault("bem", {})["n_frequencies"] = int(accuracy["n_frequencies"])
    n_teller = int(accuracy["n_modes_teller"])
    n_messer = int(accuracy["n_modes_messer"])
    modal["n_modes"] = max(n_teller, n_messer)
    modal["n_modes_teller"] = n_teller
    modal["n_modes_messer"] = n_messer
    result["export"]["gain"] = float(accuracy["gain"])
    return result


def create_scenario(
    name: str,
    base_config_path: str,
    scene: dict[str, Any],
    accuracy: dict[str, Any],
    geom: dict[str, Any],
) -> dict[str, Any]:
    """Create a scenario directory with its effective config and scene."""
    cfg = apply_accuracy(load_config(base_config_path), accuracy)
    scenario_id = _safe_id(name)
    directory = scenarios_root() / scenario_id
    directory.mkdir(parents=True, exist_ok=False)
    cfg["output_dir"] = f"{SCENARIO_ROOT}/{scenario_id}"
    validate_config(cfg)

    (directory / "config.yaml").write_text(
        yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    (directory / "geometry.json").write_text(
        json.dumps(geom, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    record: dict[str, Any] = {
        "id": scenario_id,
        "name": name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_config": base_config_path,
        "scene": scene,
        "accuracy": accuracy,
        "config_path": scenario_config_path(scenario_id),
        "geometry_path": f"{SCENARIO_ROOT}/{scenario_id}/geometry.json",
        "output_dir": cfg["output_dir"],
        "status": "prepared",
    }
    save_scenario(record)
    return record


def list_scenarios() -> list[dict[str, Any]]:
    """All saved scenarios, newest first."""
    root = scenarios_root()
    if not root.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for directory in sorted(root.iterdir(), reverse=True):
        path = directory / "scenario.json"
        if not directory.is_dir() or not path.is_file():
            continue
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return records


def load_scenario(scenario_id: str) -> dict[str, Any] | None:
    """Load one scenario by id, or ``None`` if it does not exist."""
    if not scenario_id or scenario_id in {".", ".."}:
        return None
    path = scenarios_root() / scenario_id / "scenario.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_scenario(record: dict[str, Any]) -> None:
    """Write a scenario record back to disk."""
    scenario_id = str(record["id"])
    directory = scenarios_root() / scenario_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "scenario.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def delete_scenario(scenario_id: str) -> bool:
    """Remove a scenario and all of its results."""
    if not scenario_id or scenario_id in {".", ".."} or "/" in scenario_id:
        return False
    directory = scenarios_root() / scenario_id
    if not directory.is_dir():
        return False
    shutil.rmtree(directory)
    return True
