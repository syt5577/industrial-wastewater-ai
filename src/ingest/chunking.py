"""Build traceable retrieval chunks from ordered parser output."""

from bisect import bisect_right
from dataclasses import dataclass
import hashlib
from itertools import groupby
import json
import re

from .models import Issue, ParsedBlock, SourceFile
from .parsers.text import LIST_START


_SENTENCE_END = re.compile(r"[。！？!?]+[”’」』】）)]*|\.(?=\s+[A-Z])")
_CLAUSE_END = re.compile(r"[，、；;]+")
_SPACE_END = re.compile(r"\s+")
_CRITICAL_HEADING = re.compile(
    r"接收标准|限值|技术指标|工艺参数|操作条件|处置|应急|异常|恢复|停运|联锁|安全|"
    r"threshold|sampling|incident|emergency|shutdown|interlock|safety",
    re.IGNORECASE,
)
_WORKFLOW_HEADING = re.compile(r"异常|应急|停运|联锁|incident|emergency|shutdown|interlock", re.IGNORECASE)
_CRITICAL_TEXT = re.compile(
    r"(?:[≤≥＜＞]|[<>]=?|不超过|不得低于|至少|应小于)\s*[−+\-]?\d|"
    r"\d\s*(?:(?:[mμµ]?g|MPN)\s*/\s*l|(?:m[³3]|l|kg)\s*/\s*(?:h|min|s)|"
    r"kPa|MPa|bar|rpm|ppm|NTU|mA|mV|Hz|kW|mm|cm|V|A|Ω|℃|°C|%|‰|毫克|毫安|千帕|分钟|小时)(?![a-z])|"
    r"\bpH\s*(?:[:：=]|\d)|异常|恢复判据|前置条件|警告|严禁|必须|不得",
    re.IGNORECASE,
)
_FORWARD_CONTEXT = re.compile(
    r"^(?:(?:[（(]?\d+[).、）]|[-*+])\s*|[【\[])?"
    r"(?:适用条件|前置条件|操作前|启动前|触发条件|处置步骤|恢复判据|警告|注意(?:事项)?|"
    r"如果|如(?:发生|发现|遇到)|若|当.+?时|在.+?(?:之前|时)|(?:if|when|before|warning|caution)\b)",
    re.IGNORECASE,
)
_BACKWARD_CONTEXT = re.compile(
    r"^(?:(?:[（(]?\d+[).、）]|[-*+])\s*)?"
    r"(?:仅(?:限|在|当|适用)|适用(?:范围|条件|于)|前提|例外|备注|注\s*[：:]|否则|"
    r"其中|上述|其(?:值|限值|适用)|该(?:值|指标|限值|步骤|操作|条件)|此时|随后|完成后|确认后|"
    r"在.{1,50}(?:时|条件下|范围内)(?:适用|有效)|(?:otherwise|only if|provided that|after that|applies only)\b)",
    re.IGNORECASE,
)
_ACTION = re.compile(
    r"停(?:止|运|机|泵)|启(?:动|泵)|关闭|开启|切换|隔离|检查|复核|核对|记录|通知|报告|撤离|"
    r"暂停|执行|禁止|严禁|不得|应当|必须|调节|维持|继续|保持|解除|切断|"
    r"\b(?:stop|start|close|open|switch|isolate|check|verify|record|notify|report|evacuate|keep)\b",
    re.IGNORECASE,
)
_TRIGGER_HEADING = re.compile(r"^(?:触发(?:条件|判据)|异常(?:条件|判定)|(?:启动|操作)前置条件|前置条件)$")
_ACTION_HEADING = re.compile(r"^(?:处置(?:步骤|措施)|应对措施|处理(?:步骤|措施)|操作步骤)$")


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


def _opens_context(text: str) -> bool:
    if text.endswith(("：", ":")):
        return True
    if not _FORWARD_CONTEXT.match(text):
        return False
    # A conditional rule with its own action need not swallow the next rule.
    pieces = re.split(r"[，,]", text, maxsplit=1)
    return len(pieces) == 1 or not _ACTION.search(pieces[1])


def _section_heading(block: ParsedBlock) -> tuple[str, ...]:
    for level, heading in enumerate(block.heading_path, start=1):
        if _WORKFLOW_HEADING.search(heading):
            return block.heading_path[:level]
    return block.heading_path


def _part_slice(part: _TextPart, start: int, end: int) -> _TextPart:
    text = part.text[start:end]
    first = start + len(text) - len(text.lstrip())
    last = start + len(text.rstrip())
    spans = tuple({**span, "block_char_start": part.offset + first, "block_char_end": part.offset + last}
                  for span in part.spans)
    return _TextPart(text.strip(), spans, part.offset + first)


def _boundary_before(bounds: list[int], start: int, limit: int) -> int:
    at = bisect_right(bounds, limit)
    return bounds[at - 1] if at and bounds[at - 1] > start else 0


def _split(part: _TextPart, target: int, maximum: int, *, fixed: bool) -> list[_TextPart]:
    if len(part.text) <= target:
        return [part]
    sentences = [match.end() for match in _SENTENCE_END.finditer(part.text)]
    clauses = [match.end() for match in _CLAUSE_END.finditer(part.text)]
    spaces = [match.end() for match in _SPACE_END.finditer(part.text)]
    size = len(part.text)
    fragments = []
    start = 0
    while start < size:
        if fixed:
            end = min(start + target, size)
        else:
            end = _boundary_before(sentences, start, start + target)
            if not end:
                following = bisect_right(sentences, start + target)
                next_sentence = sentences[following] if following < len(sentences) else size
                if next_sentence - start <= min(maximum, target + target // 2):
                    end = next_sentence
                else:
                    end = (_boundary_before(clauses, start, start + target)
                           or _boundary_before(spaces, start, start + target))
                if not end:
                    # Keep the shortest unsplittable part intact, even when it overflows.
                    following_clause = bisect_right(clauses, start + target)
                    following_space = bisect_right(spaces, start + target)
                    end = min(next_sentence,
                              clauses[following_clause] if following_clause < len(clauses) else size,
                              spaces[following_space] if following_space < len(spaces) else size)
        if end == size and start == 0:
            return [part]
        fragment = _part_slice(part, start, end)
        if fragment.text:
            fragments.append(fragment)
        start = end
    return fragments


def _critical_sentences(part: _TextPart) -> list[_TextPart]:
    # A semicolon, numeric format or wrapped line is not a safe boundary for a rule.
    ranges = []
    start = 0
    for match in _SENTENCE_END.finditer(part.text):
        end = match.end()
        if end < len(part.text):
            ranges.append((start, end))
            start = end
    ranges.append((start, len(part.text)))
    if len(ranges) == 1:
        return [part]
    merged = []
    start, end = ranges[0]
    previous_start = start
    for first, last in ranges[1:]:
        previous = part.text[previous_start:end].strip()
        following = part.text[first:last].lstrip()
        if _BACKWARD_CONTEXT.match(following) or _opens_context(previous):
            end = last
        else:
            merged.append((start, end))
            start, end = first, last
        previous_start = first
    merged.append((start, end))
    return [part] if len(merged) == 1 else [_part_slice(part, start, end) for start, end in merged]


def _list_items(part: _TextPart) -> list[_TextPart]:
    lines = part.text.splitlines(keepends=True)
    spans = part.spans
    if len(lines) == len(spans) and all(span.get("numbering") for span in spans):
        # Word records each numbered paragraph separately even though the parser
        # presents consecutive items as one list. Keep nested steps with their item.
        base_level = min(span["numbering"].get("level", 0) for span in spans)
        starts = [index for index, span in enumerate(spans) if span["numbering"].get("level", 0) == base_level]
        if starts and starts[0] == 0:
            return [_TextPart("".join(lines[start:end]).rstrip(), spans[start:end])
                    for start, end in zip(starts, [*starts[1:], len(lines)])]
    if len(spans) == 1 and spans[0].get("kind") == "text" and LIST_START.match(part.text):
        indent = len(lines[0]) - len(lines[0].lstrip(" "))
        starts = [index for index, line in enumerate(lines)
                  if LIST_START.match(line) and len(line) - len(line.lstrip(" ")) == indent]
        return [_TextPart("".join(lines[start:end]).rstrip(),
                          ({**spans[0], "line_start": spans[0]["line_start"] + start,
                            "line_end": spans[0]["line_start"] + end - 1},))
                for start, end in zip(starts, [*starts[1:], len(lines)])]
    return [part]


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


def _text_children(heading: tuple[str, ...], blocks: list[ParsedBlock],
                   target: int, maximum: int, strategy: str) -> tuple[_TextPart, list[_TextPart]]:
    parts = []
    for block in blocks:
        original = _normalize(block.text)
        parts.append(_TextPart(original.strip(), block.source_spans, len(original) - len(original.lstrip())))
    parent = _join_text(parts)
    workflow = any(_WORKFLOW_HEADING.search(title) for title in heading)
    if workflow and len(parent.text) <= min(maximum, max(target * 2, 128)):
        return parent, [parent]

    groups: list[tuple[int, list[_TextPart]]] = []
    link_next = False
    waiting_for_action = False
    for index, (block, part) in enumerate(zip(blocks, parts)):
        is_heading = block.kind == "heading"
        trigger_heading = workflow and is_heading and _TRIGGER_HEADING.fullmatch(part.text)
        response_heading = workflow and is_heading and _ACTION_HEADING.fullmatch(part.text)
        if is_heading and not (trigger_heading or response_heading):
            waiting_for_action = False
        if trigger_heading:
            waiting_for_action = True
        scoped_rule = any(_CRITICAL_HEADING.search(title) for title in block.heading_path)
        if block.kind == "list":
            fragments = _list_items(part)
        elif block.protected or is_heading or len(part.text) <= target:
            fragments = [part]
        elif (scoped_rule or link_next or _CRITICAL_TEXT.search(part.text)
              or _FORWARD_CONTEXT.match(part.text) or _BACKWARD_CONTEXT.match(part.text)):
            fragments = _critical_sentences(part)
        else:
            fragments = _split(part, target, maximum, fixed=strategy == "fixed")

        # Keep preconditions with the following statement and qualifications with
        # the preceding rule. Content unrelated to either can pack on its own.
        for fragment in fragments:
            if groups and (link_next or _BACKWARD_CONTEXT.match(fragment.text)
                           or (waiting_for_action and (not is_heading or response_heading))):
                groups[-1][1].append(fragment)
            else:
                groups.append((index, [fragment]))
            last_sentence = _SENTENCE_END.split(fragment.text.rstrip("。！？!?.”’」』】）)"))[-1].strip()
            link_next = is_heading or _opens_context(last_sentence)
            if response_heading or (not is_heading and waiting_for_action
                                    and re.match(r"^(?:请|立即|应立即|先|必须|须|then\b)", fragment.text, re.I)
                                    and _ACTION.search(fragment.text)):
                waiting_for_action = False

    units = [(index, items[0] if len(items) == 1 else _join_text(items)) for index, items in groups]
    if strategy == "fixed":
        return parent, [part for _, part in units]
    if strategy == "paragraph":
        return parent, [chunk for _, group in groupby(units, key=lambda unit: unit[0])
                        for chunk in _pack([part for _, part in group], target)]
    return parent, _pack([part for _, part in units], target)


def _note_text(note) -> str:
    return _normalize(str(note.get("text", "") if isinstance(note, dict) else note)).strip()


def _row_text(row: list[dict]) -> str:
    texts = [_normalize(str(cell.get("text", "") or "")).strip() for cell in row]
    return " | ".join(text.replace("|", r"\|").replace("\n", "<br>") for text in texts)


def _compact_body_rows(rows: list[list[dict]]) -> list[list[dict]]:
    """Replace redundant merged-cell fill with an explicit reference to its local anchor."""
    if not any(cell.get("merged_from") for row in rows for cell in row):
        return rows
    anchors = {}
    compact = []
    for row in rows:
        rendered = []
        for cell in row:
            source = cell.get("source") or {}
            original = cell.get("merged_from") or {}
            text = cell.get("text")
            row_number, column = original.get("row"), original.get("col")
            if type(row_number) is int and type(column) is int and isinstance(text, str):
                reference = f"（合并自第{row_number}行第{column}列）"
                if len(reference) < len(_row_text([cell])) and anchors.get(_canonical(original)) == text:
                    rendered.append({**cell, "text": reference})
                    continue
            if source and not original:
                anchors[_canonical(source)] = text
            rendered.append(cell)
        compact.append(rendered)
    return compact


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


def _table_char_counts(table: dict, rows: list[list[dict]], actual_chars: int) -> dict[str, int]:
    parts = _table_parts(table, rows)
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
        if last > first and (end - first > maximum_rows or len(_table_text(table, _compact_body_rows(rows[first:end]))) > target):
            result.append((first, last))
            first = last
        last = end
    if last > first:
        result.append((first, last))
    return result


def _table_overflow(table: dict, start: int, end: int, actual_chars: int, maximum: int) -> dict:
    rows = table["rows"][start:end]
    rendered = _compact_body_rows(rows)
    excluded = set(table.get("no_split_before_rows", []))
    details = []
    vertical_boundaries = set()
    for index, (row, compact) in enumerate(zip(rows, rendered), start):
        locations = [cell.get("source") or {} for cell in row]
        original_row = next((span.get("row", span.get("line_start")) for span in locations
                             if "row" in span or "line_start" in span), None)
        merged = []
        merged_fill_chars = 0
        for cell in row:
            if original := cell.get("merged_from"):
                merged_fill_chars += len(_row_text([cell]))
                merged.append({key: original[key] for key in ("row", "col", "cell") if key in original})
                if type(original_row) is int and type(original.get("row")) is int and original["row"] < original_row:
                    vertical_boundaries.add(index)
        original_chars = len(_row_text(row))
        rendered_chars = len(_row_text(compact))
        details.append({"body_row": index + 1, "row": original_row, "actual_chars": rendered_chars,
                        "expanded_chars": original_chars, "merged_fill_chars": merged_fill_chars,
                        "merged_fill_saved_chars": original_chars - rendered_chars,
                        "merged_from": merged})

    protected = []
    for _, boundaries in groupby(enumerate(index for index in range(start + 1, end) if index in excluded),
                                 key=lambda item: item[1] - item[0]):
        indices = [index for _, index in boundaries]
        first, last = indices[0] - start - 1, indices[-1] - start
        reasons = ["no_split_before_rows"]
        if any(index in vertical_boundaries for index in indices):
            reasons.append("vertical_merged_cells")
        protected.append({"body_row_start": details[first]["body_row"], "body_row_end": details[last]["body_row"],
                          "row_start": details[first]["row"], "row_end": details[last]["row"], "reasons": reasons})

    counts = _table_char_counts(table, rendered, actual_chars)
    if counts["header_chars"] + counts["repeated_context_chars"] >= maximum:
        reason = "repeated_context"
    elif protected:
        reason = "protected_row_group"
    else:
        reason = "single_data_row"
    return {"table_source": table.get("source"), "table_rows": details, "protected_row_groups": protected,
            "table_char_counts": counts, "table_overflow_reason": reason}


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
    table_overflows = {}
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
                        child_text = _table_text(table, _compact_body_rows(child_rows))
                        child = _record(source, heading, "table", child_text, child_spans, heading_spans=heading_spans,
                                        parent_id=parent["metadata"]["parent_id"], table=child_table)
                        children.append(child)
                        actual_chars = len(child["page_content"])
                        if actual_chars > maximum:
                            table_overflows[child["metadata"]["chunk_id"]] = _table_overflow(table, start, end, actual_chars, maximum)
            else:
                group_blocks = [block for _, block in group]
                parent_part, child_parts = _text_children(heading, group_blocks, available, hard_limit, strategy)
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
                location.update(table_overflows[metadata["chunk_id"]])
            if include_preview:
                location["preview"] = content[:200]
            issues.append(Issue("ATOMIC_CHUNK_TOO_LONG", "Protected chunk or repeated context exceeds max_chars",
                                location=location))
        if not metadata["source_spans"]:
            issues.append(Issue("MISSING_SOURCE_SPAN", "Chunk has no location in the original source",
                                location={"source_anchor": metadata["source_anchor"]}))
    _apply_legacy_ids(source, children, issues)
    return parents, children, issues
