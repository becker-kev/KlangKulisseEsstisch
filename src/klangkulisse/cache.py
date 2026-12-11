"""Fingerprint-based reuse of expensive modal and BEM results.

A fingerprint is stored next to the cached artefacts. It describes exactly
which inputs produced them. When a later run has the same inputs, the saved
NPZ files are loaded instead of repeating the modal eigenvalue solve or the
72 BEM frequency solves.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .config import output_directory


def fingerprint(payload: Any) -> str:
    """Stable SHA-256 hash of a JSON-serialisable input description."""
    encoded = json.dumps(
        payload, sort_keys=True, default=str, ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def file_fingerprint(path: Path) -> str:
    """Hash of a file's bytes (used for the generated acoustic surfaces)."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint_path(directory: Path, name: str) -> Path:
    return directory / f"{name}_fingerprint.json"


def cache_valid(directory: Path, name: str, expected: str) -> bool:
    """True if a stored fingerprint matches the current inputs."""
    path = fingerprint_path(directory, name)
    if not path.is_file():
        return False
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return stored.get("fingerprint") == expected


def write_fingerprint(directory: Path, name: str, expected: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    fingerprint_path(directory, name).write_text(
        json.dumps({"fingerprint": expected}, indent=2), encoding="utf-8"
    )
