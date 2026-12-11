"""Command-line interface for the MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from ..pipeline import run


def _load_geom(path: str | None) -> dict[str, Any] | None:
    if path is None:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="klangkulisse")
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="Run the MVP chain and generate a WAV")
    run_parser.add_argument("--config", help="Path to config.yaml")
    run_parser.add_argument(
        "--geom",
        help="JSON file with a geometry resolved by the scene",
    )
    run_parser.add_argument(
        "--no-reuse-cache",
        action="store_true",
        help="Recompute modes and BEM even if matching cached results exist",
    )
    args = parser.parse_args(argv)

    if args.command == "run":
        kwargs: dict[str, Any] = {}
        if args.no_reuse_cache:
            kwargs["reuse_cache"] = False
        run(args.config, geom=_load_geom(args.geom), **kwargs)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
