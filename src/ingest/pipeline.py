"""Coordinate discovery, safe parsing, incremental reuse and publication."""

from dataclasses import asdict
from datetime import date, datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import logging
from pathlib import Path
import unicodedata
from time import monotonic
from uuid import uuid4

from . import publish
from .chunking import make_chunks
from .config import Settings
from .diagnostic_errors import exception_issue
from .inventory import discover, hash_file
from .models import Issue, SourceFile
from .multimodal import ImageProcessor, load_multimodal
from .normalize import active_on, normalize_source
from .parsers import build_ocr, parse
from .validate import validate_corpus


LOG = logging.getLogger(__name__)
PIPELINE_VERSION = 1
CHUNKING_REVISION = 2
DOCX_PARSER_REVISION = 4
TABLE_PARSER_REVISION = 2
CORPUS_INTEGRITY_ERRORS = {
    "ID_COLLISION", "MISSING_ID", "DOCUMENT_LINK", "PARENT_LINK", "UNAPPROVED_DOCUMENT",
    "SOURCE_CHANGED", "INVALID_CHUNK_OPTIONS", "SOURCE_STRUCTURE_FAILED",
}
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


def _processing_key(source: SourceFile, settings: Settings, profile: dict, parser_version: str | None, images=None) -> str:
    return publish.digest(publish.canonical_json({
        "pipeline_version": PIPELINE_VERSION,
        "chunking_revision": CHUNKING_REVISION,
        "metadata": source.metadata,
        "parser_profile": profile,
        "parser_version": parser_version,
        **({"docx_parser_revision": DOCX_PARSER_REVISION} if source.path.suffix.lower() == ".docx" else {}),
        **({"table_parser_revision": TABLE_PARSER_REVISION}
           if source.path.suffix.lower() in {".pdf", ".xlsx"} else {}),
        "ocr": settings.ocr if source.path.suffix.lower() == ".pdf" else {},
        "chunking": settings.chunking,
        "legacy_chunks": source.legacy_chunks,
        **({"multimodal": images.policy} if images and images.active and source.path.suffix.lower() in {".docx", ".pdf"} else {}),
    }))


def _issue(record: dict, issue: Issue):
    record["issues"].append(asdict(issue))


def _has_errors(issues: list[dict]) -> bool:
    return any(issue["severity"] == "error" for issue in issues)


def _object_count(issues: list[dict]) -> int:
    return sum(len(issue["location"]["objects"]) for issue in issues
               if issue["code"] == "docx_unsupported_content" and "embedded_object" in (issue["location"] or {}))


def _process(source: SourceFile, settings: Settings, profile: dict, key: str, ocr, images=None, *,
             diagnostic=False, diagnostic_debug=False) -> dict:
    if source.path.stat().st_size == 0:
        return {"issues": [asdict(Issue("EMPTY_FILE", "source is empty"))]}
    include_images = (images is not None and images.collect_images
                      and not (diagnostic and source.path.suffix.lower() == ".pdf"))
    parse_options = {
        "collect_images": True, "image_resolution": images.options["pdf_resolution"],
        "extract_image_data": images.options["extract_images"],
        "warn_textboxes": images.mode == "warn",
    } if include_images else {}
    parsed = parse(source.path, profile, ocr=ocr, **parse_options)
    issues = [asdict(issue) for issue in parsed.issues]
    image_records = []
    blocks = parsed.blocks
    incomplete_textboxes = any(issue.code == "docx_textbox_unreadable" and issue.severity == "warning"
                                for issue in parsed.issues)
    object_count = _object_count(issues)
    incomplete_native = incomplete_textboxes or bool(object_count)
    if object_count:
        source.metadata.update(embedded_objects_count=object_count, unprocessed_objects_count=object_count)
    if incomplete_native:
        source.metadata["content_incomplete"] = True
    if hash_file(source.path) != source.file_hash:
        return {"issues": [*issues, asdict(Issue("SOURCE_CHANGED", "source changed during processing"))]}
    if include_images and parsed.images:
        if diagnostic or _has_errors(issues):
            image_records = images.describe(source, parsed.images)
            if diagnostic:
                issues.append(asdict(Issue("IMAGE_DIAGNOSIS_SKIPPED",
                                            "Image recognition omitted during offline diagnosis.", "info",
                                            {"count": len(parsed.images)})))
        else:
            image_blocks, image_records, image_issues = images.process(source, parsed.images)
            issues.extend(asdict(issue) for issue in image_issues)
            source.metadata["content_incomplete"] = incomplete_native or len(image_blocks) != len(image_records)
            source.metadata["multimodal_reviewed"] = bool(image_blocks)
            source.metadata["multimodal_policy"] = images.policy
            blocks = [*blocks, *image_blocks]
    if _has_errors(issues):
        return {"issues": issues, "images": image_records}
    if not blocks:
        return {"issues": [*issues, asdict(Issue("EMPTY_DOCUMENT", "parser produced no approved content"))],
                "images": image_records}
    document = {"metadata": source.metadata, "processing_fingerprint": key}
    stage = "chunking"
    try:
        parents, children, chunk_issues = make_chunks(source, blocks, settings.chunking,
                                                     include_preview=diagnostic and diagnostic_debug)
        issues.extend({**asdict(issue), "processing_stage": stage} for issue in chunk_issues)
        stage = "document_validation"
        _, parents, children, review = validate_corpus([document], parents, children)
    except (KeyError, IndexError, TypeError, ValueError, RuntimeError) as exc:
        return {"issues": [*issues, asdict(exception_issue("SOURCE_STRUCTURE_FAILED", exc, stage))],
                "images": image_records}
    return {
        "document": document,
        "parents": parents,
        "children": children,
        "issues": [*issues, *({**asdict(issue), "processing_stage": stage} for issue in review)],
        "images": image_records,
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


def _handle_source(source: SourceFile, settings: Settings, ocr, today: date, *, plan: bool, force: bool, images=None):
    record = {
        "doc_id": source.doc_id, "source_relpath": source.relative_path, "file_hash": source.file_hash,
        "approval_status": source.approval_status, "issues": [],
    }
    if source.approval_status != "approved":
        record["status"] = source.approval_status
        return record, None

    stage = "normalize"
    try:
        source = normalize_source(source)
        if not active_on(source, today):
            record["status"] = "not_effective"
            return record, None
        if settings.archive_originals:
            archive = Path("sources") / f"{source.file_hash}{source.path.suffix.lower()}"
            source.metadata["archived_source_path"] = archive.as_posix()

        stage = "process_source"
        profile, parser_version = _parser_profile(source, settings)
        key = _processing_key(source, settings, profile, parser_version, images)
        cached = None if force else publish.read_cached(settings.output_dir, key)
        if plan:
            record["status"] = "skip" if cached else "process"
            return record, None

        payload = cached if cached is not None else _process(source, settings, profile, key, ocr, images)
        record["issues"] = payload["issues"]
        if payload.get("images"):
            record["images"] = [
                {key: value for key, value in entry.items() if key != "cache_hit"} if cached else entry
                for entry in payload["images"]
            ]
        if _has_errors(record["issues"]):
            record["status"] = "failed"
            return record, None

        stage = "archive_and_cache"
        if settings.archive_originals:
            publish.archive_original(source.path, settings.output_dir / archive, source.file_hash)
        retry_images = images is not None and images.mode != "warn" and any(
            entry["review_status"] == "unprocessed"
            and not (images.mode == "strict" and "embedded_object" in entry["source"])
            for entry in record.get("images", [])
        )
        if cached is None and not retry_images:
            publish.write_cached(settings.output_dir, key, payload)
        record["status"] = "skipped" if cached else "processed"
        record["parents"] = len(payload["parents"])
        record["children"] = len(payload["children"])
        return record, payload
    except (OSError, KeyError, IndexError, TypeError, ValueError, RuntimeError) as exc:
        record["status"] = "failed"
        record["issues"] = [asdict(exception_issue("SOURCE_PROCESSING", exc, stage))]
        return record, None


def _process_run(settings: Settings, report: dict, *, plan: bool, retry_ids: set[str]):
    root = settings.output_dir
    today = date.today()
    try:
        experimental = settings.publish_policy == "partial"
        snapshot = publish.read_pointer(root)
        if experimental:
            previous_experiment = publish.read_pointer(root, experimental=True)
            if previous_experiment:
                publish.verified_snapshot(root, previous_experiment, experimental=True)
            report["previous_experimental_snapshot_id"] = previous_experiment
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
        images = ImageProcessor(load_multimodal(settings.multimodal), root)
        report["multimodal_runtime"] = images.stats
        source_hashes = {source.doc_id: source.file_hash for source in sources}
        changed_images = {
            metadata["doc_id"] for metadata in active if metadata.get("multimodal_reviewed") and (
                not images.active or metadata.get("multimodal_policy") != images.policy
                or source_hashes.get(metadata["doc_id"]) != metadata["file_hash"]
            )
        }
        if changed_images and not plan:
            publish.block_serving(root, unsafe | explicitly_retired | changed_images)
        documents, parents, children = [], [], []
        for source in sorted(sources, key=lambda item: (item.doc_id, item.relative_path)):
            record, payload = _handle_source(
                source, settings, ocr, today, plan=plan, force=source.doc_id in retry_ids, images=images,
            )
            report["sources"].append(record)
            LOG.info("%s %s", record["status"], source.doc_id)
            if payload:
                documents.append(payload["document"])
                parents.extend(payload["parents"])
                children.extend(payload["children"])

        if plan or _has_errors(report["issues"]):
            return
        failed = [record for record in report["sources"] if record["status"] == "failed"]
        fatal = sorted({issue["code"] for record in failed for issue in record["issues"]
                        if issue["severity"] == "error" and issue["code"] in CORPUS_INTEGRITY_ERRORS})
        if fatal and experimental:
            _issue(report, Issue("EXPERIMENT_INTEGRITY_FAILED", "Document integrity errors prevent experimental publication.",
                                 location={"error_codes": fatal}))
        if fatal or (failed and not experimental):
            return

        documents, parents, children, review = validate_corpus(documents, parents, children)
        report["issues"].extend(asdict(issue) for issue in review)
        if _has_errors(report["issues"]):
            return
        if not children and (experimental or snapshot is None):
            _issue(report, Issue("NO_ELIGIBLE_CONTENT", "no approved searchable content; no snapshot was published", "warning"))
            return

        status = "partial" if failed else "complete"
        publication = {
            "publication_status": status, "corpus_incomplete": bool(failed), "channel": "experimental",
            "successful_files": len(documents), "failed_files": len(failed),
            "excluded_files": sum(record["status"] in {"excluded", "withdrawn", "not_effective"}
                                  for record in report["sources"]),
            "unapproved_files": sum(record["status"] == "pending" for record in report["sources"]),
            "failed_documents": [{"doc_id": record["doc_id"],
                                  "reasons": sorted({issue["code"] for issue in record["issues"] if issue["severity"] == "error"})}
                                 for record in failed],
        } if experimental else None
        report["snapshot_id"] = publish.publish_snapshot(root, documents, parents, children, publication=publication)
        report["publication_status"] = status
        if experimental:
            report["publication"] = publication
        else:
            publish.unblock_serving(root)
    except (OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        _issue(report, exception_issue("RUN_FAILED", exc, "run"))


def run(settings: Settings, *, plan: bool = False, retry_ids: set[str] | None = None) -> dict:
    if settings.publish_policy not in ("strict", "partial"):
        raise ValueError("ingestion.publish_policy must be strict or partial")
    start = monotonic()
    now = datetime.now(timezone.utc)
    report = {
        "run_id": f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}",
        "started_at": now.isoformat(), "mode": "plan" if plan else "run",
        "previous_snapshot_id": None, "snapshot_id": None, "issues": [], "sources": [],
        "publication_status": "not_published",
        "publication_channel": "experimental" if settings.publish_policy == "partial" else "formal",
    }
    if plan:
        _process_run(settings, report, plan=True, retry_ids=retry_ids or set())
    else:
        with publish.writer_lock(settings.output_dir):
            _process_run(settings, report, plan=False, retry_ids=retry_ids or set())
            _summarize(report, start)
            report_file = settings.output_dir / "runs" / report["run_id"] / "processing_report.json"
            report["report_file"] = str(report_file)
            publish.write_json(report_file, report)
    if plan:
        _summarize(report, start)
    return report


def _summarize(report: dict, start: float):
    counts = {}
    for record in report["sources"]:
        status = record["status"]
        counts[status] = counts.get(status, 0) + 1
    report["counts"] = counts
    report["ok"] = not _has_errors(report["issues"]) and not any(
        _has_errors(record["issues"]) for record in report["sources"]
    )

    entries = [entry for record in report["sources"] for entry in record.get("images", [])]
    source_issues = [issue for record in report["sources"] for issue in record["issues"]]
    runtime = report.pop("multimodal_runtime", {})
    missing_usage = runtime.get("api_calls_without_token_usage", 0)
    report["statistics"] = {
        "scanned_files": len(report["sources"]),
        "successful_files": counts.get("processed", 0) + counts.get("skipped", 0),
        "failed_files": counts.get("failed", 0),
        "embedded_objects_count": _object_count(source_issues),
        "docx_layout_skipped": sum(issue["location"]["count"] for issue in source_issues
                                   if issue["code"] == "docx_layout_skipped"),
        "docx_toc_removed_blocks": sum(issue["location"]["count"]
                                       for issue in source_issues if issue["code"] == "docx_toc_removed"),
        "docx_toc_uncertain_groups": sum(issue["code"] == "docx_toc_uncertain" for issue in source_issues),
        "images": len(entries),
        "ocr_images": sum(entry.get("extraction_method") == "ocr" for entry in entries),
        "vlm_images": sum(entry.get("extraction_method") == "vlm" for entry in entries),
        "image_cache_hits": runtime.get("image_cache_hits", 0),
        "unprocessed_images": sum(entry["review_status"] == "unprocessed" for entry in entries),
        "pending_review_images": sum(entry["review_status"] == "pending" for entry in entries),
        "parent_chunks": sum(record.get("parents", 0) for record in report["sources"]),
        "child_chunks": sum(record.get("children", 0) for record in report["sources"]),
        "api_calls": runtime.get("api_calls", 0),
        "known_tokens": runtime.get("token_total", 0),
        "total_tokens": None if missing_usage else runtime.get("token_total", 0),
        "api_calls_without_token_usage": missing_usage,
        "api_seconds": round(runtime.get("api_seconds", 0), 4),
        "ocr_attempts": runtime.get("ocr_attempts", 0),
        "elapsed_seconds": round(monotonic() - start, 4),
    }
    report["statistics"]["unprocessed_objects_count"] = report["statistics"]["embedded_objects_count"]
    for record in report["sources"]:
        object_count = _object_count(record["issues"])
        if object_count:
            record.update(embedded_objects_count=object_count, unprocessed_objects_count=object_count, content_incomplete=True)
