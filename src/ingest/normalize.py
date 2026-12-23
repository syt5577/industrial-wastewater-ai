"""Source metadata shared by the ingestion and publication stages."""

from dataclasses import replace
from datetime import date, datetime
import re

from .models import SourceFile


MANAGED_FIELDS = {
    "doc_id", "revision_id", "file_hash", "source_file", "source_relpath",
    "parent_id", "chunk_id", "approval_status", "section", "subsection",
    "heading_path", "content_type", "source_anchor", "source_spans", "table_caption",
    "page_start", "page_end", "archived_source_path", "content_incomplete",
    "embedded_objects_count", "unprocessed_objects_count",
    "multimodal_policy", "multimodal_reviewed", "image_id", "image_hash", "image_type",
    "needs_review", "review_status", "review_digest", "extraction_method", "model_name", "prompt_version",
}
NULLABLE_FIELDS = ("department", "plant", "scope", "version", "effective_date", "expiry_date")
STANDARDS = {
    "acceptance_standard", "discharge_standard", "process_standard", "pricing_standard",
    "contract_standard", "technical_standard",
}


def _iso_date(value):
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return value
    raise ValueError("expected an ISO calendar date (YYYY-MM-DD)")


def normalize_source(source: SourceFile) -> SourceFile:
    metadata = {key: value for key, value in source.metadata.items() if key not in MANAGED_FIELDS}
    for key in NULLABLE_FIELDS:
        metadata.setdefault(key, None)

    metadata.setdefault("document_title", source.path.stem)
    metadata.setdefault("document_type", "general")
    for key in ("document_title", "document_type", "department", "plant", "scope", "version"):
        value = metadata[key]
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"{key} must be a nonempty string")

    for key in ("effective_date", "expiry_date"):
        if metadata[key] is not None:
            try:
                metadata[key] = _iso_date(metadata[key])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} must use YYYY-MM-DD") from exc

    start, end = metadata["effective_date"], metadata["expiry_date"]
    if start and end and end < start:
        raise ValueError("expiry_date precedes effective_date")
    if metadata["document_type"] in STANDARDS:
        for key in ("standard_ref", "limit_basis"):
            value = metadata.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{key} is required for a standard")
        if not start or not (metadata.get("scope") or metadata.get("plant")):
            raise ValueError("standards require an effective_date and plant or scope")

    metadata.setdefault("external_api_approved", False)
    if type(metadata["external_api_approved"]) is not bool:
        raise ValueError("external_api_approved must be boolean")

    metadata.update(
        doc_id=source.doc_id,
        revision_id=f"{source.doc_id}@{source.file_hash}",
        source_relpath=source.relative_path,
        source_file=source.path.name,
        file_hash=source.file_hash,
        approval_status=source.approval_status,
    )
    if re.fullmatch(r"F[0-9]{3}", source.doc_id):
        metadata["file_id"] = source.doc_id
    return replace(source, metadata=metadata)


def active_on(source: SourceFile, today: date) -> bool:
    start = source.metadata["effective_date"]
    end = source.metadata["expiry_date"]
    day = today.isoformat()
    return (start is None or start <= day) and (end is None or end >= day)
