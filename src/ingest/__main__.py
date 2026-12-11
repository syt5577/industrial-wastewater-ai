"""Run the ingestion pipeline with python -m src.ingest."""

import argparse
import json
import logging
from pathlib import Path
import sys

from .config import load_settings
from .pipeline import run


def main(argv=None) -> int:
    cli = argparse.ArgumentParser(description="Build an offline wastewater knowledge corpus.")
    cli.add_argument("command", choices=("plan", "run", "retry"))
    cli.add_argument("--config", required=True, type=Path)
    cli.add_argument("--doc-id", action="append", default=[], help="Force a specific document on retry; repeatable.")
    args = cli.parse_args(argv)
    if args.doc_id and args.command != "retry":
        cli.error("--doc-id is only accepted with retry")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    try:
        report = run(load_settings(args.config), plan=args.command == "plan", retry_ids=set(args.doc_id))
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(f"ingestion failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
