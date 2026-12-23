"""Build traceable retrieval chunks from ordered parser output."""

from bisect import bisect_right
from dataclasses import dataclass
import hashlib
from itertools import groupby
import json
import re

from .models import Issue, ParsedBlock, SourceFile


_SENTENCE_END = re.compile(r"[。！？!?；;]+|\.(?=\s+[A-Z])")
_CRITICAL_HEADING = re.compile(
    r"接收标准|限值|技术指标|工艺参数|操作条件|处置|应急|异常|恢复|停运|联锁|"
    r"threshold|sampling|incident|emergency|shutdown|interlock",
    re.IGNORECASE,
)
_WORKFLOW_HEADING = re.compile(r"异常|应急|停运|联锁|incident|emergency|shutdown|interlock", re.IGNORECASE)
_CRITICAL_TYPES = {
    "acceptance_standard", "operating_procedure", "process", "process_regulation",
    "process_specification", "sop", "standard", "technical_regulation", "work_instruction",
    "业务流程及sop", "工艺技术规程", "操作规程", "接收标准", "污水接收标准", "运行规程",
}
_CRITICAL_TEXT = re.compile(
    r"[≤≥<>]\s*[−-]?\d|\d\s*(?:mg\s*/\s*[lL]|MPN\s*/\s*[lL]|m[³3]\s*/\s*h|℃)|"
    r"\bpH\s*(?:[:：=]|\d)|异常(?:时|处置)|恢复判据",
    re.IGNORECASE,
)
_SCOPE_FIELDS = {
    "plant": "厂区",
    "limit_basis": "指标口径",
    "standard_ref": "依据",
    "process_unit": "工艺单元",
    "sampling_point": "采样点",
}
_TABLE_INTRO = re.compile(r"(?:下表|如下|适用条件|见表|限值如下)|[：:]\s*$")
_TABLE_NOTE = re.compile(r"^(?:注(?:\s*\d+)?|备注|说明|适用条件|例外)\s*[：:]")


@dataclass(frozen=True)
class _TextPart:
    text: str
    spans: tuple[dict, ...]
    offset: int = 0


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize(text: str) -> str:
    # Keep internal spacing, punctuation, ranges, comparisons and Unicode units.
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _unique_spans(spans) -> list[dict]:
    indexed = {}
    for span in spans:
        if span:
            indexed.setdefault(_canonical(span), span)
    return list(indexed.values())


def _heading_prefix(source: SourceFile, heading: tuple[str, ...]) -> str:
    lines = [" > ".join(heading)] if heading else []
    scope = [
        f"{label}：{source.metadata[key]}"
        for key, label in _SCOPE_FIELDS.items()
        if isinstance(source.metadata.get(key), str) and source.metadata[key].strip()
    ]
    if scope:
        lines.append(" | ".join(scope))
    return "\n".join(lines) + "\n\n" if lines else ""


def _record(source: SourceFile, heading: tuple[str, ...], kind: str, text: str, spans,
            *, heading_spans=(), parent_id: str | None = None, table: dict | None = None) -> dict:
    source_spans = _unique_spans([*spans, *heading_spans])
    content = _heading_prefix(source, heading) + text
    role = "parent" if parent_id is None else "child"
    anchor = _sha(_canonical({"role": role, "spans": source_spans}))
    content_sha256 = _sha(content)
    revision_id = f"{source.doc_id}@{source.file_hash}"
    identity = _sha(_canonical([revision_id, kind, anchor, content_sha256]))
    pages = [span["page"] for span in source_spans if span.get("kind") == "pdf" and "page" in span]
    metadata = {
        **source.metadata,
        "doc_id": source.doc_id,
        "file_hash": source.file_hash,
        "revision_id": revision_id,
        "source_file": source.metadata.get("source_file") or source.path.name,
        "source_relpath": source.relative_path,
        "section": heading[0] if heading else None,
        "subsection": " > ".join(heading[1:]) if len(heading) > 1 else None,
        "heading_path": list(heading),
        "content_type": kind,
        "page_start": min(pages) if pages else None,
        "page_end": max(pages) if pages else None,
        "source_spans": source_spans,
        "source_anchor": anchor,
        "content_sha256": content_sha256,
        "parent_id": parent_id or f"{source.doc_id}_P_{identity[:24]}",
    }
    if parent_id is not None:
        metadata["chunk_id"] = f"{source.doc_id}_C_{identity[:24]}"
    record = {"page_content": content, "metadata": metadata}
    if table is not None:
        record["table"] = table
        if table.get("caption"):
            metadata["table_caption"] = table["caption"]
    return record


def _protect(source: SourceFile, heading: tuple[str, ...], blocks: list[ParsedBlock]) -> bool:
    doc_type = str(source.metadata.get("document_type", "")).lower().replace("-", "_")
    return (
        doc_type in _CRITICAL_TYPES
        or any(_CRITICAL_HEADING.search(title) for title in heading)
        or any(block.protected or _CRITICAL_TEXT.search(block.text) for block in blocks)
    )


def _section_heading(block: ParsedBlock) -> tuple[str, ...]:
    for level, heading in enumerate(block.heading_path, start=1):
        if _WORKFLOW_HEADING.search(heading):
            return block.heading_path[:level]
    return block.heading_path


def _split(part: _TextPart, target: int, maximum: int, *, fixed: bool) -> list[_TextPart]:
    if len(part.text) <= target:
        return [part]
    bounds = [match.end() for match in _SENTENCE_END.finditer(part.text)]
    bounds.append(len(part.text))
    fragments = []
    start = 0
    while start < len(part.text):
        if fixed:
            end = min(start + target, len(part.text))
        else:
            near = bisect_right(bounds, start + target)
            if near and bounds[near - 1] > start:
                end = bounds[near - 1]
            elif near < len(bounds) and bounds[near] <= start + maximum:
                end = bounds[near]
            else:
                end = min(start + target, len(part.text))
        fragment = part.text[start:end]
        if fragment.strip():
            char_start = start + len(fragment) - len(fragment.lstrip())
            char_end = start + len(fragment.rstrip())
            spans = tuple({**span, "block_char_start": part.offset + char_start,
                           "block_char_end": part.offset + char_end}
                          for span in part.spans)
            fragments.append(_TextPart(fragment.strip(), spans))
        start = end
    return fragments


def _pack(parts: list[_TextPart], target: int) -> list[_TextPart]:
    groups = []
    pending = []
    length = 0
    for part in parts:
        if pending and length + 2 + len(part.text) > target:
            groups.append(_join_text(pending))
            pending = []
            length = 0
        length += len(part.text) + (2 if pending else 0)
        pending.append(part)
    if pending:
        groups.append(_join_text(pending))
    return groups


def _join_text(parts: list[_TextPart]) -> _TextPart:
    return _TextPart("\n\n".join(part.text for part in parts),
                     tuple(span for part in parts for span in part.spans))


def _text_children(source: SourceFile, heading: tuple[str, ...], blocks: list[ParsedBlock],
                   target: int, maximum: int, strategy: str) -> tuple[_TextPart, list[_TextPart]]:
    parts = []
    for block in blocks:
        original = _normalize(block.text)
        parts.append(_TextPart(original.strip(), block.source_spans, len(original) - len(original.lstrip())))
    parent = _join_text(parts)
    if _protect(source, heading, blocks):
        return parent, [parent]
    if strategy == "fixed":
        # Keep per-block spans when splitting for the fixed-length evaluation baseline.
        return parent, [piece for part in parts for piece in _split(part, target, maximum, fixed=True)]
    fragments = [_split(part, target, maximum, fixed=False) for part in parts]
    if strategy == "paragraph":
        return parent, [item for paragraph in fragments for item in _pack(paragraph, target)]
    return parent, _pack([item for paragraph in fragments for item in paragraph], target)


def _note_text(note) -> str:
    return _normalize(str(note.get("text", "") if isinstance(note, dict) else note)).strip()


def _row_text(row: list[dict]) -> str:
    texts = [_normalize(str(cell.get("text", "") or "")).strip() for cell in row]
    return " | ".join(text.replace("|", r"\|").replace("\n", "<br>") for text in texts)


def _table_parts(table: dict, rows: list[list[dict]]) -> tuple[list[str], list[str], list[str], list[str]]:
    title = _normalize(str(table.get("title", "") or "")).strip()
    lead = [text for line in table.get("introductions", []) if (text := _note_text(line))]
    if title:
        lead.append(title)
    caption = table.get("caption")
    if caption and caption != title:
        lead.append(caption)
    headers = [_row_text(row) for row in table["header_rows"]]
    body = [_row_text(row) for row in rows]
    notes = [text for note in table.get("notes", []) if (text := _note_text(note))]
    return lead, headers, body, notes


def _table_text(table: dict, rows: list[list[dict]]) -> str:
    return "\n".join(line for part in _table_parts(table, rows) for line in part).strip()


def _table_char_counts(table: dict, actual_chars: int) -> dict[str, int]:
    parts = _table_parts(table, table["rows"])
    rendered = "\n".join(line for part in parts for line in part)
    kept_start = len(rendered) - len(rendered.lstrip())
    kept_end = len(rendered.rstrip())
    first = 0
    counts = []
    for part in parts:
        end = first + len("\n".join(part))
        # Count only the part that survives stripping the rendered table.
        counts.append(max(0, min(end, kept_end) - max(first, kept_start)))
        if part:
            first = end + 1
    _, header_chars, data_row_chars, _ = counts
    return {
        "header_chars": header_chars,
        "data_row_chars": data_row_chars,
        # Includes the heading prefix, captions, notes and separators between parts.
        "repeated_context_chars": actual_chars - header_chars - data_row_chars,
    }


def _table_spans(table: dict, rows: list[list[dict]], fallback: tuple[dict, ...]) -> list[dict]:
    cells = [
        span for row in (*table["header_rows"], *rows) for cell in row
        for span in (cell.get("source"), *cell.get("text_box_spans", ()))
    ]
    context_spans = []
    for item in (*table.get("introductions", []), *table.get("notes", [])):
        if isinstance(item, dict):
            context_spans.extend(item.get("source_spans", [item.get("source")]))
    return _unique_spans([*cells, *context_spans, table.get("source"), table.get("title_source"), *fallback])


def _table_context(table: dict, before: ParsedBlock | None, after: ParsedBlock | None) -> dict:
    # Explicit lead-in and note paragraphs supply conditions that apply to every row group.
    result = dict(table)
    for block, pattern, key in ((before, _TABLE_INTRO, "introductions"), (after, _TABLE_NOTE, "notes")):
        if block and block.kind == "paragraph" and pattern.search(block.text.strip()):
            context = {"text": block.text.strip(), "source_spans": list(block.source_spans)}
            result[key] = [*table.get(key, []), context]
    return result


def _has_table_data(rows: list[list[dict]]) -> bool:
    return any(str(cell.get("text", "") or "").strip() for row in rows for cell in row)


def _table_groups(table: dict, target: int, maximum_rows: int) -> list[tuple[int, int]]:
    rows = table["rows"]
    boundary_exclusions = set(table.get("no_split_before_rows", []))
    result = []
    first = last = 0
    for end in range(1, len(rows) + 1):
        if end < len(rows) and end in boundary_exclusions:
            continue
        if last > first and (end - first > maximum_rows or len(_table_text(table, rows[first:end])) > target):
            result.append((first, last))
            first = last
        last = end
    if last > first:
        result.append((first, last))
    return result


def _apply_legacy_ids(source: SourceFile, children: list[dict], issues: list[Issue]) -> None:
    expected = set(source.legacy_chunks)
    for child in children:
        metadata = child["metadata"]
        anchor = metadata["source_anchor"]
        legacy = source.legacy_chunks.get(anchor)
        if legacy is None:
            continue
        expected.discard(anchor)
        if metadata["content_sha256"] == legacy["content_sha256"]:
            metadata["chunk_id"] = legacy["chunk_id"]
        else:
            issues.append(Issue("LEGACY_CHUNK_CONTENT_CHANGED", "Legacy ID content hash differs",
                                location={"source_anchor": anchor, "chunk_id": legacy["chunk_id"]}))
    for anchor in sorted(expected):
        issues.append(Issue("LEGACY_CHUNK_ANCHOR_MISSING", "Legacy chunk anchor was not found",
                            location={"source_anchor": anchor}))


def make_chunks(source: SourceFile, blocks: list[ParsedBlock], options: dict, *,
                include_preview: bool = False) -> tuple[list[dict], list[dict], list[Issue]]:
    """Return parent rows, child rows and quality issues for one source revision."""
    profiles = options.get("profiles", {})
    doc_type = source.metadata.get("document_type", "general")
    valid_keys = {"target_chars", "max_chars", "table_rows", "strategy"}
    if (set(options) - (valid_keys | {"profiles"}) or not isinstance(profiles, dict)
            or any(not isinstance(profile, dict) or set(profile) - valid_keys for profile in profiles.values())):
        return [], [], [Issue("INVALID_CHUNK_OPTIONS", "Invalid chunking option or document-type profile")]
    options = {**options, **profiles.get(doc_type, {})}
    target = options.get("target_chars", 850)
    maximum = options.get("max_chars", 1800)
    table_rows = options.get("table_rows", 18)
    strategy = options.get("strategy", "structure")
    if (any(type(value) is not int or value <= 0 for value in (target, maximum, table_rows))
            or maximum < target or strategy not in ("structure", "paragraph", "fixed")):
        issue = Issue("INVALID_CHUNK_OPTIONS", "Invalid strategy, character limits or table row limit")
        return [], [], [issue]

    parents, children, issues = [], [], []
    headings = {}
    image_blocks = [block for block in blocks if block.image is not None]
    native_blocks = (block for block in blocks if block.image is None)
    for heading, section in groupby(native_blocks, key=_section_heading):
        material = []
        for block in section:
            if block.kind == "heading":
                headings[block.heading_path] = block.source_spans
                if block.heading_path != heading and block.text.strip():
                    material.append(block)
            elif block.table is not None or block.text.strip():
                material.append(block)
        if not material:
            continue
        heading_spans = tuple(span for level in range(1, len(heading) + 1)
                              for span in headings.get(heading[:level], ()))
        prefix_length = len(_heading_prefix(source, heading))
        available = max(1, target - prefix_length)
        hard_limit = max(1, maximum - prefix_length)
        for is_table, group in groupby(enumerate(material), key=lambda item: item[1].table is not None):
            if is_table:
                for index, block in group:
                    before = material[index - 1] if index else None
                    after = material[index + 1] if index + 1 < len(material) else None
                    table = _table_context(block.table, before, after)
                    rows = table["rows"]
                    if not _has_table_data(rows):
                        issues.append(Issue("EMPTY_TABLE", "Table has no searchable data rows",
                                            location=table.get("source")))
                        continue
                    parent = _record(source, heading, "table", _table_text(table, rows),
                                     _table_spans(table, rows, block.source_spans),
                                     heading_spans=heading_spans, table=table)
                    parents.append(parent)
                    for start, end in _table_groups(table, available, table_rows):
                        child_rows = rows[start:end]
                        if not _has_table_data(child_rows):
                            continue
                        child_spans = _table_spans(table, child_rows, block.source_spans)
                        child_table = {**table, "rows": child_rows, "first_body_row": start + 1, "last_body_row": end}
                        # Merge indexes describe the complete parent table, not this slice.
                        child_table.pop("no_split_before_rows", None)
                        children.append(_record(source, heading, "table", _table_text(table, child_rows),
                                                child_spans, heading_spans=heading_spans,
                                                parent_id=parent["metadata"]["parent_id"], table=child_table))
            else:
                group_blocks = [block for _, block in group]
                parent_part, child_parts = _text_children(source, heading, group_blocks, available, hard_limit, strategy)
                parent = _record(source, heading, "text", parent_part.text, parent_part.spans, heading_spans=heading_spans)
                parents.append(parent)
                children.extend(_record(source, heading, "text", part.text, part.spans, heading_spans=heading_spans,
                                        parent_id=parent["metadata"]["parent_id"]) for part in child_parts)

    # Reviewed image evidence may attach to its section's native parent.
    # For a section with only images, create a dedicated parent.
    section_parents = {}
    for parent in parents:
        section_parents.setdefault(tuple(parent["metadata"]["heading_path"]), parent)
    for block in image_blocks:
        parent = section_parents.get(block.heading_path)
        if parent is None:
            parent = _record(source, block.heading_path, "image", block.text, block.source_spans)
            parent["metadata"].update(block.image)
            parents.append(parent)
        child = _record(source, block.heading_path, "image", block.text, block.source_spans,
                        parent_id=parent["metadata"]["parent_id"])
        child["metadata"].update(block.image)
        children.append(child)

    for child in children:
        metadata = child["metadata"]
        content = child["page_content"]
        actual_chars = len(content)
        if actual_chars > maximum:
            location = {
                "source_anchor": metadata["source_anchor"],
                "source_span": next(iter(metadata["source_spans"]), None),
                "source_spans": metadata["source_spans"],
                "actual_chars": actual_chars,
                "max_chars": maximum,
                "content_type": metadata["content_type"],
                "heading_path": metadata["heading_path"],
            }
            if "table" in child:
                location["table_char_counts"] = _table_char_counts(child["table"], actual_chars)
            if include_preview:
                location["preview"] = content[:200]
            issues.append(Issue("ATOMIC_CHUNK_TOO_LONG", "Protected chunk or repeated context exceeds max_chars",
                                location=location))
        if not metadata["source_spans"]:
            issues.append(Issue("MISSING_SOURCE_SPAN", "Chunk has no location in the original source",
                                location={"source_anchor": metadata["source_anchor"]}))
    _apply_legacy_ids(source, children, issues)
    return parents, children, issues
