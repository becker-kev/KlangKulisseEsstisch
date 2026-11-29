"""Kommandozeile fuer den MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from .pipeline import run


def _load_geom(path: str | None) -> dict[str, Any] | None:
    if path is None:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iges-zu-klang")
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="MVP-Kette ausfuehren und WAV erzeugen")
    run_parser.add_argument("--config", help="Pfad zu config.yaml")
    run_parser.add_argument(
        "--geom",
        help="JSON-Datei mit einer von der Szene aufgeloesten Geometrie",
    )
    args = parser.parse_args(argv)

    if args.command == "run":
        run(args.config, geom=_load_geom(args.geom))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
