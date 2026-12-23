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
    cli.add_argument("command", choices=("plan", "run", "retry", "diagnose"))
    cli.add_argument("--config", required=True, type=Path)
    cli.add_argument("--doc-id", action="append", default=[], help="Select a document for retry or diagnosis; repeatable.")
    cli.add_argument("--failed-only", action="store_true", help="Diagnose failures from the last processing report.")
    cli.add_argument("--debug", action="store_true",
                     help="Include local exception tracebacks and oversized chunk previews in the diagnosis JSON.")
    args = cli.parse_args(argv)
    if args.doc_id and args.command not in {"retry", "diagnose"}:
        cli.error("--doc-id is only accepted with retry and diagnose")
    if (args.failed_only or args.debug) and args.command != "diagnose":
        cli.error("--failed-only and --debug are only accepted with diagnose")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    try:
        settings = load_settings(args.config)
        if args.command == "diagnose":
            from .diagnose import diagnose

            report = diagnose(settings, doc_ids=args.doc_id, failed_only=args.failed_only, debug=args.debug)
        else:
            report = run(settings, plan=args.command == "plan", retry_ids=set(args.doc_id))
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(f"ingestion failed: {exc}", file=sys.stderr)
        return 1
    if args.command == "diagnose":
        print("\n".join([*report["summary"], f'诊断报告 {report["report_file"]}']))
    else:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
