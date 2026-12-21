"""Validate new corpus records before making them visible to retrieval."""

from collections.abc import Iterable
from itertools import chain
import re

from .models import Issue


def _locator_exists(span: object) -> bool:
    if not isinstance(span, dict):
        return False
    kind = span.get("kind")
    if kind == "pdf":
        return type(span.get("page")) is int and span["page"] >= 1
    if kind == "docx":
        return any(key in span for key in ("paragraph", "table", "paragraph_index", "table_index"))
    if kind == "xlsx":
        return bool(span.get("sheet")) and any(key in span for key in ("range", "cell", "row"))
    if kind == "text":
        start, end = span.get("line_start"), span.get("line_end")
        return type(start) is int and type(end) is int and 1 <= start <= end
    return False


def _by_id(records: Iterable[dict], id_field: str, issues: list[Issue]) -> dict:
    indexed = {}
    for record in records:
        metadata = record.get("metadata", {})
        identity = metadata.get(id_field)
        if not isinstance(identity, str) or not identity:
            issues.append(Issue("MISSING_ID", f"record is missing {id_field}"))
            continue
        if identity in indexed:
            if record == indexed[identity]:
                issues.append(Issue("DUPLICATE_RECORD", f"identical {identity} collapsed", "warning"))
            else:
                issues.append(Issue("ID_COLLISION", f"different records share {identity}"))
            continue
        indexed[identity] = record
    return indexed


def image_is_reviewed(metadata: dict) -> bool:
    if metadata.get("content_type") != "image":
        return "image_id" not in metadata
    return (
        metadata.get("review_status") == "approved" and metadata.get("needs_review") is False
        and isinstance(metadata.get("image_id"), str)
        and re.fullmatch(r"IMG_[0-9a-f]{64}", metadata["image_id"]) is not None
        and all(isinstance(metadata.get(key), str) and re.fullmatch(r"[0-9a-f]{64}", metadata[key])
                for key in ("image_hash", "review_digest"))
    )


def validate_corpus(documents: list[dict], parents: list[dict], children: list[dict]):
    issues: list[Issue] = []
    by_doc = _by_id(documents, "doc_id", issues)
    by_parent = _by_id(parents, "parent_id", issues)
    by_child = _by_id(children, "chunk_id", issues)
    parents_with_children = set()
    docs_with_children = set()

    for identity, document in by_doc.items():
        metadata = document["metadata"]
        needed = ("revision_id", "document_title", "document_type", "source_file", "source_relpath", "file_hash")
        if any(not metadata.get(field) for field in needed):
            issues.append(Issue("INCOMPLETE_DOCUMENT", f"metadata incomplete for {identity}"))
        if metadata.get("approval_status") != "approved":
            issues.append(Issue("UNAPPROVED_DOCUMENT", f"document {identity} has no publication approval"))

    chunks = chain(
        ((identity, record, False) for identity, record in by_parent.items()),
        ((identity, record, True) for identity, record in by_child.items()),
    )
    for identity, record, is_child in chunks:
        metadata = record["metadata"]
        location = {"id": identity}
        if not isinstance(record.get("page_content"), str) or not record["page_content"].strip():
            issues.append(Issue("EMPTY_CHUNK", "chunk has no searchable/citable text", location=location))
        if metadata.get("content_type") not in {"text", "table", "mixed", "image"}:
            issues.append(Issue("CONTENT_TYPE", "chunk is missing a supported content type", location=location))
        if not image_is_reviewed(metadata):
            issues.append(Issue("UNREVIEWED_IMAGE", "Image evidence has not been approved.", location=location))
        spans = metadata.get("source_spans")
        if not spans or any(not _locator_exists(span) for span in spans):
            issues.append(Issue("SOURCE_SPAN", "chunk is missing a valid source locator", location=location))
        else:
            pages = [span["page"] for span in spans if span["kind"] == "pdf"]
            span_range = (min(pages), max(pages)) if pages else (None, None)
            if (metadata.get("page_start"), metadata.get("page_end")) != span_range:
                issues.append(Issue("PAGE_RANGE", "chunk page range disagrees with its source spans", location=location))
        doc_id = metadata.get("doc_id")
        doc = by_doc.get(doc_id)
        if doc is None or any(
            metadata.get(key) != doc["metadata"].get(key)
            for key in ("revision_id", "source_relpath", "file_hash", "external_api_approved", "expiry_date")
        ):
            issues.append(Issue("DOCUMENT_LINK", "chunk does not match its source document", location=location))
        if is_child:
            parent_id = metadata.get("parent_id")
            parent = by_parent.get(parent_id)
            if parent is None or parent["metadata"].get("revision_id") != metadata.get("revision_id"):
                issues.append(Issue("PARENT_LINK", "child does not match a parent in its source revision", location=location))
            else:
                parents_with_children.add(parent_id)
            docs_with_children.add(doc_id)

    for identity in by_doc.keys() - docs_with_children:
        issues.append(Issue("EMPTY_DOCUMENT", f"{identity} has no searchable chunks"))
    for identity in by_parent.keys() - parents_with_children:
        issues.append(Issue("EMPTY_PARENT", f"{identity} has no children"))

    return list(by_doc.values()), list(by_parent.values()), list(by_child.values()), issues
