"""Plain text and Markdown with physical line references."""

from pathlib import Path
import re

from ..diagnostic_errors import exception_issue
from ..models import Issue, ParsedBlock, ParsedDocument


ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?)|[ \t]*)$")
SETEXT_HEADING = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
LIST_START = re.compile(r"^ {0,3}(?:[-+*]|[0-9]+[.)])[ \t]+")
TABLE_SEPARATOR = re.compile(r":?-{3,}:?")
TABLE_NOTE = re.compile(r"^[ \t]*(?:注(?:[0-9]+)?[：:]|(?:notes?|footnotes?)[：:])", re.I)
TABLE_CAPTION = re.compile(r"^[ \t]*(?:表[ \t]*[0-9一二三四五六七八九十]|table[ \t]+[0-9])", re.I)
BACKTICKS = re.compile(r"`+")


def _location(start: int, end: int) -> dict:
    return {"kind": "text", "line_start": start + 1, "line_end": end + 1}


def _pipe_cells(line: str) -> list[str] | None:
    cells = []
    cell_start = 0
    index = 0
    code_width = 0
    separators = 0
    while index < len(line):
        character = line[index]
        if character == "\\" and index + 1 < len(line) and line[index + 1] in "\\|`":
            index += 2
            continue
        if character == "`":
            run = BACKTICKS.match(line, index)
            width = len(run[0])
            if not code_width:
                code_width = width
            elif code_width == width:
                code_width = 0
            index = run.end()
            continue
        if character == "|" and not code_width:
            cells.append(line[cell_start:index])
            cell_start = index + 1
            separators += 1
        index += 1
    if not separators:
        return None
    cells.append(line[cell_start:])
    if not cells[0].strip():
        cells.pop(0)
    if not cells[-1].strip():
        cells.pop()
    return cells


def _table_header(lines: list[str], index: int) -> list[str] | None:
    if index + 1 == len(lines):
        return None
    header = _pipe_cells(lines[index])
    separator = _pipe_cells(lines[index + 1])
    if header and separator:
        if all(TABLE_SEPARATOR.fullmatch(cell.strip()) for cell in separator):
            return header
    return None


def _table_cells(values: list[str], line: int) -> list[dict]:
    return [
        {
            "text": value.strip().replace(r"\|", "|"),
            "raw_text": value,
            "source": {**_location(line, line), "col": column},
        }
        for column, value in enumerate(values, 1)
    ]


def _read_table(
    lines: list[str], index: int, header: list[str], headings: tuple[str, ...]
) -> tuple[ParsedBlock, int, list[Issue]]:
    start = index
    rows = []
    issues = []
    separator = _pipe_cells(lines[index + 1])
    if len(separator) != len(header):
        issues.append(Issue("markdown_table_header_width", "Table delimiter width differs from the header.",
                            location=_location(index + 1, index + 1)))
    index += 2
    while index < len(lines):
        row = _pipe_cells(lines[index])
        if row is None:
            break
        if len(row) != len(header):
            issues.append(
                Issue("markdown_table_row_width", "Table row width differs from the header.",
                      location=_location(index, index))
            )
        rows.append(_table_cells(row, index))
        index += 1
    table_end = index - 1
    if not rows:
        issues.append(Issue("markdown_table_empty", "The table has no data rows.",
                            location=_location(start, table_end)))
    title = headings[-1] if headings else None
    title_source = None
    spans = [_location(start, table_end)]
    if start and TABLE_CAPTION.match(lines[start - 1]):
        title = lines[start - 1].strip()
        title_source = _location(start - 1, start - 1)
        spans.insert(0, title_source)
    notes = []
    note_index = index + 1 if index < len(lines) and not lines[index].strip() else index
    while note_index < len(lines) and TABLE_NOTE.match(lines[note_index]):
        location = _location(note_index, note_index)
        notes.append({"text": lines[note_index].strip(), "source": location})
        spans.append(location)
        index = note_index + 1
        note_index += 1
    table = {
        "title": title,
        "title_source": title_source,
        "header_rows": [_table_cells(header, start)],
        "rows": rows,
        "notes": notes,
        "source": _location(start, table_end),
    }
    return ParsedBlock("table", "\n".join(lines[start:index]), headings, tuple(spans), table, True), index, issues


def _heading(lines: list[str], index: int) -> tuple[int, str, int] | None:
    match = ATX_HEADING.match(lines[index])
    if match and match[2]:
        text = re.sub(r"[ \t]+#+[ \t]*$", "", match[2]).strip()
        if text:
            return len(match[1]), text, index
    if index + 1 < len(lines) and lines[index].strip():
        underline = SETEXT_HEADING.fullmatch(lines[index + 1])
        if underline and not LIST_START.match(lines[index]) and not FENCE.match(lines[index]):
            return 1 if underline[1][0] == "=" else 2, lines[index].strip(), index + 1
    return None


def parse_text(path: Path, options: dict, *, markdown: bool) -> ParsedDocument:
    encoding = options.get("encoding", "utf-8-sig")
    try:
        text = path.read_text(encoding=encoding)
    except (OSError, UnicodeError, LookupError) as exc:
        return ParsedDocument([], [exception_issue("text_read_failed", exc, "read_text")])
    if "\x00" in text:
        return ParsedDocument([], [Issue("text_binary_content", "Decoded source contains NUL bytes.")])

    lines = text.split("\n")
    blocks = []
    issues = []
    heading_levels: dict[int, str] = {}
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue

        start = index
        headings = tuple(heading_levels.values())
        fence = FENCE.match(lines[index]) if markdown else None
        if fence:
            marker = fence[1][0]
            closing = re.compile(r"^ {0,3}" + re.escape(marker) + "{" + str(len(fence[1])) + r",}[ \t]*$")
            index += 1
            while index < len(lines) and not closing.fullmatch(lines[index]):
                index += 1
            if index == len(lines):
                issues.append(Issue("markdown_unclosed_fence", "Code fence is not closed.",
                                    location=_location(start, index - 1)))
            else:
                index += 1
            blocks.append(ParsedBlock("code", "\n".join(lines[start:index]), headings,
                                      (_location(start, index - 1),), protected=True))
            continue

        header = _table_header(lines, index) if markdown else None
        if header:
            block, index, table_issues = _read_table(lines, index, header, headings)
            blocks.append(block)
            issues.extend(table_issues)
            continue

        heading = _heading(lines, index) if markdown else None
        if heading:
            level, title, end = heading
            heading_levels = {key: value for key, value in heading_levels.items() if key < level}
            heading_levels[level] = title
            blocks.append(ParsedBlock("heading", title, tuple(heading_levels.values()), (_location(index, end),)))
            index = end + 1
            continue

        kind = "list" if LIST_START.match(lines[index]) else "paragraph"
        index += 1
        while index < len(lines) and lines[index].strip():
            if markdown and (FENCE.match(lines[index]) or _table_header(lines, index) or _heading(lines, index)):
                break
            if kind == "paragraph" and LIST_START.match(lines[index]):
                break
            index += 1
        content = "\n".join(lines[start:index]).strip()
        if markdown and re.search(r"<table\b", content, flags=re.I):
            issues.append(Issue("markdown_html_table", "An HTML table requires structured extraction.",
                                location=_location(start, index - 1)))
        blocks.append(ParsedBlock(kind, content, headings, (_location(start, index - 1),), protected=kind == "list"))
    return ParsedDocument(blocks, issues)
