"""Coordinate discovery, safe parsing, incremental reuse and publication."""

from dataclasses import asdict
from datetime import date, datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import logging
from pathlib import Path
import unicodedata
from uuid import uuid4

from . import publish
from .chunking import make_chunks
from .config import Settings
from .inventory import discover, hash_file
from .models import Issue, SourceFile
from .normalize import active_on, normalize_source
from .parsers import build_ocr, parse
from .validate import validate_corpus


LOG = logging.getLogger(__name__)
PIPELINE_VERSION = 1
PARSER_PACKAGES = {"docx": "python-docx", "xlsx": "openpyxl", "pdf": "pdfplumber"}


def _registry(root: Path, active: list[dict]) -> list[dict]:
    try:
        records = publish.read_json(root / "registry.json")
    except FileNotFoundError:
        records = [
            {
                "doc_id": metadata["doc_id"], "source_relpath": metadata["source_relpath"],
                "file_hash": metadata["file_hash"], "metadata": metadata,
            }
            for metadata in active
        ]
    if not isinstance(records, list):
        raise ValueError("document registry must be a list")
    return records


def _remember_sources(root: Path, prior: list[dict], sources: list[SourceFile]):
    by_path = {source.relative_path: source for source in sources}
    current_ids = {source.doc_id for source in sources}
    records = [
        record for record in prior
        if record["doc_id"] not in current_ids and record["source_relpath"] not in by_path
    ]
    records.extend(
        {
            "doc_id": source.doc_id, "source_relpath": source.relative_path, "file_hash": source.file_hash,
            "metadata": source.metadata, "parser_options": source.parser_options,
            "legacy_chunks": source.legacy_chunks, "approval_status": source.approval_status,
        }
        for source in sources
    )
    publish.write_json(root / "registry.json", sorted(records, key=lambda item: item["source_relpath"]))


def _parser_profile(source: SourceFile, settings: Settings) -> tuple[dict, str | None]:
    extension = source.path.suffix[1:].lower()
    profile = {**settings.parsers.get(extension, {}), **source.parser_options}
    package = PARSER_PACKAGES.get(extension)
    try:
        installed = version(package) if package else None
    except PackageNotFoundError:
        installed = None
    return profile, installed


def _processing_key(source: SourceFile, settings: Settings, profile: dict, parser_version: str | None) -> str:
    return publish.digest(publish.canonical_json({
        "pipeline_version": PIPELINE_VERSION,
        "metadata": source.metadata,
        "parser_profile": profile,
        "parser_version": parser_version,
        "ocr": settings.ocr if source.path.suffix.lower() == ".pdf" else {},
        "chunking": settings.chunking,
        "legacy_chunks": source.legacy_chunks,
    }))


def _issue(record: dict, issue: Issue):
    record["issues"].append(asdict(issue))


def _has_errors(issues: list[dict]) -> bool:
    return any(issue["severity"] == "error" for issue in issues)


def _process(source: SourceFile, settings: Settings, profile: dict, key: str, ocr) -> dict:
    if source.path.stat().st_size == 0:
        return {"issues": [asdict(Issue("EMPTY_FILE", "source is empty"))]}
    parsed = parse(source.path, profile, ocr=ocr)
    issues = [asdict(issue) for issue in parsed.issues]
    if _has_errors(issues):
        return {"issues": issues}
    if not parsed.blocks:
        return {"issues": [*issues, asdict(Issue("EMPTY_DOCUMENT", "parser produced no content"))]}
    if hash_file(source.path) != source.file_hash:
        return {"issues": [*issues, asdict(Issue("SOURCE_CHANGED", "source changed during processing"))]}
    parents, children, chunk_issues = make_chunks(source, parsed.blocks, settings.chunking)
    document = {"metadata": source.metadata, "processing_fingerprint": key}
    _, parents, children, review = validate_corpus([document], parents, children)
    return {
        "document": document,
        "parents": parents,
        "children": children,
        "issues": [*issues, *(asdict(issue) for issue in [*chunk_issues, *review])],
    }


def _configured_status(documents: dict, path: str) -> str | None:
    comparison = unicodedata.normalize("NFC", path.casefold())
    for name, policy in documents.items():
        if unicodedata.normalize("NFC", name.replace("\\", "/").casefold()) == comparison and isinstance(policy, dict):
            return policy.get("approval_status")
    return None


def _publication_checks(
    sources: list[SourceFile], active: list[dict], settings: Settings, today: date, report: dict,
) -> set[str]:
    current_by_path = {source.relative_path: source for source in sources}
    current_ids = {source.doc_id for source in sources}
    unsafe = set()
    for metadata in active:
        path = metadata["source_relpath"]
        identity = metadata["doc_id"]
        current = current_by_path.get(path)
        configured_status = _configured_status(settings.documents, path)
        if configured_status in {"withdrawn", "excluded", "pending"}:
            unsafe.add(identity)
            continue
        expiry = metadata.get("expiry_date")
        if expiry and expiry < today.isoformat():
            unsafe.add(identity)
        if current and current.approval_status != "approved":
            unsafe.add(identity)
        if current and metadata.get("external_api_approved") is True:
            if current.metadata.get("external_api_approved") is not True:
                unsafe.add(identity)
        if current is None and identity not in current_ids:
            _issue(report, Issue(
                "SOURCE_MISSING", "previously published source was not found; confirm its removal or restore it",
                location={"doc_id": identity, "source_relpath": path},
            ))
    return unsafe


def _handle_source(source: SourceFile, settings: Settings, ocr, today: date, *, plan: bool, force: bool):
    record = {
        "doc_id": source.doc_id, "source_relpath": source.relative_path, "file_hash": source.file_hash,
        "approval_status": source.approval_status, "issues": [],
    }
    if source.approval_status != "approved":
        record["status"] = source.approval_status
        return record, None

    try:
        source = normalize_source(source)
        if not active_on(source, today):
            record["status"] = "not_effective"
            return record, None
        if settings.archive_originals:
            archive = Path("sources") / f"{source.file_hash}{source.path.suffix.lower()}"
            source.metadata["archived_source_path"] = archive.as_posix()

        profile, parser_version = _parser_profile(source, settings)
        key = _processing_key(source, settings, profile, parser_version)
        cached = None if force else publish.read_cached(settings.output_dir, key)
        if plan:
            record["status"] = "skip" if cached else "process"
            return record, None

        payload = cached if cached is not None else _process(source, settings, profile, key, ocr)
        record["issues"] = payload["issues"]
        if _has_errors(record["issues"]):
            record["status"] = "failed"
            return record, None

        if settings.archive_originals:
            publish.archive_original(source.path, settings.output_dir / archive, source.file_hash)
        if cached is None:
            publish.write_cached(settings.output_dir, key, payload)
        record["status"] = "skipped" if cached else "processed"
        record["parents"] = len(payload["parents"])
        record["children"] = len(payload["children"])
        return record, payload
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        record["status"] = "failed"
        record["issues"] = [asdict(Issue("SOURCE_PROCESSING", str(exc) or type(exc).__name__))]
        return record, None


def _process_run(settings: Settings, report: dict, *, plan: bool, retry_ids: set[str]):
    root = settings.output_dir
    today = date.today()
    try:
        snapshot = publish.read_pointer(root)
        active = publish.active_documents(root, snapshot)
        report["previous_snapshot_id"] = snapshot
        prior = _registry(root, active)
        sources, discovery_issues = discover(
            settings.raw_dir, settings.inventory_path, settings.documents, prior,
            approve_unlisted=settings.approve_unlisted,
        )
        report["issues"].extend(asdict(issue) for issue in discovery_issues)
        explicitly_retired = {
            metadata["doc_id"] for metadata in active
            if _configured_status(settings.documents, metadata["source_relpath"]) in {"withdrawn", "excluded", "pending"}
        }
        if explicitly_retired and not plan:
            publish.block_serving(root, explicitly_retired)
        if _has_errors(report["issues"]):
            return
        if retry_ids - {source.doc_id for source in sources}:
            raise ValueError("one or more requested retry doc_id values were not discovered")

        unsafe = _publication_checks(sources, active, settings, today, report)
        if unsafe and not plan:
            publish.block_serving(root, unsafe | explicitly_retired)
        if not plan:
            _remember_sources(root, prior, sources)

        ocr = None if plan else build_ocr(settings.ocr)
        documents, parents, children = [], [], []
        for source in sorted(sources, key=lambda item: (item.doc_id, item.relative_path)):
            record, payload = _handle_source(
                source, settings, ocr, today, plan=plan, force=source.doc_id in retry_ids,
            )
            report["sources"].append(record)
            LOG.info("%s %s", record["status"], source.doc_id)
            if payload:
                documents.append(payload["document"])
                parents.extend(payload["parents"])
                children.extend(payload["children"])

        if plan or _has_errors(report["issues"]) or any(_has_errors(row["issues"]) for row in report["sources"]):
            return

        documents, parents, children, review = validate_corpus(documents, parents, children)
        report["issues"].extend(asdict(issue) for issue in review)
        if _has_errors(report["issues"]):
            return
        if not children and snapshot is None:
            _issue(report, Issue("NO_ELIGIBLE_CONTENT", "no approved searchable content; no snapshot was published", "warning"))
            return
        report["snapshot_id"] = publish.publish_snapshot(root, documents, parents, children)
        publish.unblock_serving(root)
    except (OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        _issue(report, Issue("RUN_FAILED", str(exc) or type(exc).__name__))


def run(settings: Settings, *, plan: bool = False, retry_ids: set[str] | None = None) -> dict:
    now = datetime.now(timezone.utc)
    report = {
        "run_id": f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}",
        "started_at": now.isoformat(), "mode": "plan" if plan else "run",
        "previous_snapshot_id": None, "snapshot_id": None, "issues": [], "sources": [],
    }
    if plan:
        _process_run(settings, report, plan=True, retry_ids=retry_ids or set())
    else:
        with publish.writer_lock(settings.output_dir):
            _process_run(settings, report, plan=False, retry_ids=retry_ids or set())
            _summarize(report)
            report_file = settings.output_dir / "runs" / report["run_id"] / "processing_report.json"
            report["report_file"] = str(report_file)
            publish.write_json(report_file, report)
    _summarize(report)
    return report


def _summarize(report: dict):
    counts = {}
    for record in report["sources"]:
        status = record["status"]
        counts[status] = counts.get(status, 0) + 1
    report["counts"] = counts
    report["ok"] = not _has_errors(report["issues"]) and not any(
        _has_errors(record["issues"]) for record in report["sources"]
    )
