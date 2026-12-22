"""Word body blocks and table grid coordinates in source order."""

from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import BadZipFile

from ..models import ImageAsset, Issue, ParsedBlock, ParsedDocument
from .text import TABLE_CAPTION, TABLE_NOTE
from .word_toc import classify_toc
from .word_textbox import is_textbox_drawing, read_textboxes


WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MATH_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
BUSINESS_CAPTION = re.compile(
    r"^(?:[（(][0-9一二三四五六七八九十]+[）)]\s*)?"
    r"[\w、/（）()·－-]{3,50}?(?:进、出水|进水|出水|水质|运行|工艺|设备)"
    r"(?:质量)?(?:控制)?(?:指标|标准|参数|限值|条件)(?:表)?$"
)
CAPTION_PROSE = re.compile(r"必须|应当|不得|需要|符合|执行|按照|参见|见下|规定|要求|满足|详见|采用")
HEADING_STYLE = re.compile(r"(?:heading\s*|标题\s*)([1-9])$", re.I)


def _word(name: str) -> str:
    return WORD_NS + name


def _format_paragraph(paragraph, configured_levels: dict) -> tuple[int | None, dict | None]:
    properties = paragraph._p.pPr
    style = paragraph.style
    candidates = [properties]
    level = None
    visited = set()
    while style is not None and style.style_id not in visited:
        visited.add(style.style_id)
        candidates.append(style.element.find(_word("pPr")))
        if style.name in configured_levels:
            level = configured_levels[style.name]
            break
        if level is None:
            heading = HEADING_STYLE.fullmatch(style.name or "")
            if heading:
                level = int(heading[1])
        style = style.base_style
    for candidate in candidates:
        if candidate is None:
            continue
        outline = candidate.find(_word("outlineLvl"))
        if outline is not None:
            outline_level = int(outline.get(_word("val"), "9"))
            level = outline_level + 1 if outline_level < 9 else None
            break
    numbering = {}
    for candidate in candidates:
        if candidate is None:
            continue
        number = candidate.find(_word("numPr"))
        if number is None:
            continue
        for field, tag in (("id", "numId"), ("level", "ilvl")):
            value = number.find(_word(tag))
            if value is not None and field not in numbering:
                numbering[field] = int(value.get(_word("val"), "0"))
    if numbering.get("id", 0) == 0:
        return level, None
    return level, numbering


def _load_notes(document) -> dict[tuple[str, str], str]:
    notes = {}
    for name in ("footnote", "endnote"):
        relationship = f"http://schemas.openxmlformats.org/officeDocument/2006/relationships/{name}s"
        try:
            part = document.part.part_related_by(relationship)
        except KeyError:
            continue
        root = ElementTree.fromstring(part.blob)
        for note in root.findall(_word(name)):
            note_id = note.get(_word("id"))
            # OOXML pretty-printing can add indentation text outside w:t.
            content = []
            for paragraph in note.findall(".//" + _word("p")):
                content.append("".join(text.text or "" for text in paragraph.iter(_word("t"))))
            if content and note_id is not None:
                notes[(name, note_id)] = "\n".join(content).strip()
    return notes


def _read_notes(element, source, notes_by_id, issues) -> list[dict]:
    notes = []
    for name in ("footnote", "endnote"):
        for ref in element.iter(_word(name + "Reference")):
            note_id = ref.get(_word("id"))
            location = {**source, "note_kind": name, "note_id": note_id}
            text = notes_by_id.get((name, note_id))
            if not text:
                issues.append(Issue("docx_note_unreadable", "Referenced Word note could not be read.",
                                    location=location))
            else:
                notes.append({"text": text, "source": location})
    return notes


def _unsupported_content(element, source: dict, issues: list[Issue]) -> None:
    unsupported = {
        "ins": "unresolved tracked insertion",
        "del": "unresolved tracked deletion",
        "moveFrom": "unresolved tracked move",
        "moveTo": "unresolved tracked move",
        "object": "embedded object",
    }
    for tag, description in unsupported.items():
        if next(element.iter(_word(tag)), None) is not None:
            issues.append(Issue("docx_unsupported_content", f"Word block contains {description}.",
                                location=source))
    if next(element.iter(MATH_NS + "oMath"), None) is not None:
        issues.append(Issue("docx_unsupported_content", "Word block contains an equation.", location=source))


def _table_options(options: dict) -> dict[int, dict]:
    configured = options.get("tables", {})
    if isinstance(configured, dict):
        entries = [(int(key), item) for key, item in configured.items()]
    elif isinstance(configured, list):
        entries = [(item.get("table"), item) for item in configured]
    else:
        raise ValueError("Word table configuration must be a mapping or list")
    result = {}
    for index, item in entries:
        if type(index) is not int or index < 1 or not isinstance(item, dict) or index in result:
            raise ValueError("Each Word table must have one configuration with its 1-based index")
        result[index] = item
    return result


def _drawings(element):
    return (node for node in element.iter() if node.tag in {_word("drawing"), _word("pict")})


def _has_other_drawing(element):
    return any(node.tag == _word("drawing") and not is_textbox_drawing(node) for node in _drawings(element))


def _collect_drawings(element, part, source, headings, images, context=(), *, extract=True):
    for drawing_index, drawing in enumerate(_drawings(element), 1):
        if is_textbox_drawing(drawing):
            continue
        modern = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
        legacy = "{urn:schemas-microsoft-com:vml}imagedata"
        relationship = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
        pictures = [node for node in drawing.iter() if node.tag in {modern, legacy}]
        # DrawingML that contains charts, grouped shapes or SmartArt can have
        # fallback/preview rasters without representing the complete drawing.
        graphic_uri = next((node.get("uri") for node in drawing.iter()
                            if node.tag.endswith("}graphicData")), None)
        if graphic_uri and not graphic_uri.endswith("/picture"):
            pictures = []
        for picture_index, picture in enumerate(pictures or [None], 1):
            relation_id = None if picture is None else (
                picture.get(relationship + "embed") or picture.get(relationship + "id")
            )
            relation = part.rels.get(relation_id) if relation_id else None
            data = None
            if extract and relation is not None and not relation.is_external and relation.reltype.endswith("/image"):
                data = relation.target_part.blob
                if len(data) > 30_000_000:
                    data = None
            position = {**source, "drawing": drawing_index, "image": picture_index}
            images.append(ImageAsset(data, position, headings, context, relation_id))


def _nearby_text(elements, index, paragraph_type, document):
    text = []
    for direction in (-1, 1):
        for step in range(1, 5):
            neighbor = index + direction * step
            if not 0 <= neighbor < len(elements) or elements[neighbor].tag != _word("p"):
                break
            candidate = paragraph_type(elements[neighbor], document).text.strip()
            if candidate:
                text.append(candidate[:1500])
                break
    return tuple(text)


def _has_unreadable_table_box(issues, table_number):
    return any(issue.code == "docx_textbox_unreadable" and issue.severity == "warning"
               and (issue.location or {}).get("table") == table_number for issue in issues)


def _read_table(
    table, table_number: int, block_number: int, headings: tuple[str, ...],
    config: dict, notes_by_id: dict, issues: list[Issue], images=None, context=(), extract_image_data=True, warn_textboxes=False,
) -> ParsedBlock:
    row_count = len(table.rows)
    source = {"kind": "docx", "table": table_number, "block": block_number,
              "row_start": 1, "row_end": row_count}
    _unsupported_content(table._tbl, source, issues)
    if config.get("header_rows") is None:
        header_count = 0
        for row in table.rows:
            properties = row._tr.trPr
            marker = properties.find(_word("tblHeader")) if properties is not None else None
            if marker is None or marker.get(_word("val"), "true") in {"0", "false", "off"}:
                break
            header_count += 1
        if not header_count:
            issues.append(Issue("docx_table_header_unmarked",
                                "Word table has no marked header rows. Configure header_rows if applicable.",
                                "warning", source))
    else:
        header_count = config["header_rows"]
    if type(header_count) is not int or not 0 <= header_count < row_count:
        issues.append(Issue("docx_table_header_invalid", "Table header count leaves no valid data rows.",
                            location=source))
        header_count = 0

    rows = []
    seen_cells = {}
    no_split = set()
    notes = config.get("notes", [])
    if not isinstance(notes, list):
        raise ValueError("Word table notes must be a list")
    notes = list(notes)
    for row_number, row in enumerate(table.rows, 1):
        cells = []
        for column, cell in enumerate(row.cells, row.grid_cols_before + 1):
            location = {"kind": "docx", "table": table_number, "block": block_number,
                        "row": row_number, "col": column}
            original = seen_cells.get(cell._tc)
            entry = {"text": cell.text, "source": location}
            if original:
                entry["merged_from"] = original
                if original["row"] < row_number and row_number > header_count:
                    if original["row"] <= header_count:
                        issues.append(Issue("docx_table_merge_across_header",
                                            "Merged table cell crosses the header/data boundary.", location=location))
                    else:
                        no_split.add(row_number - header_count - 1)
            else:
                seen_cells[cell._tc] = location
                if cell.tables:
                    issues.append(Issue("docx_nested_table", "Nested Word table requires explicit review.",
                                        location=location))
                if images is not None:
                    cell_context = tuple(p.text.strip()[:1500] for p in cell.paragraphs if p.text.strip())
                    for number, paragraph in enumerate(cell.paragraphs, 1):
                        _collect_drawings(paragraph._p, cell.part, {**location, "cell_paragraph": number},
                                          headings, images, (*context, *cell_context), extract=extract_image_data)
                elif _has_other_drawing(cell._tc):
                    issues.append(Issue("docx_drawing", "Word drawing content requires review.", location=location))
                boxes = [
                    box
                    for number, paragraph in enumerate(cell.paragraphs, 1)
                    for box in read_textboxes(paragraph._p, {**location, "cell_paragraph": number},
                                              issues, warn=warn_textboxes)
                ]
                if boxes:
                    entry["text"] = "\n".join(filter(None, [entry["text"], *(box["text"] for box in boxes)]))
                    entry["text_box_spans"] = [box["source"] for box in boxes]
                notes.extend(_read_notes(cell._tc, location, notes_by_id, issues))
            cells.append(entry)
        rows.append(cells)
    if not any(cell["text"].strip() for row in rows for cell in row) and not (
        (images is not None and any(asset.source.get("table") == table_number for asset in images))
        or _has_unreadable_table_box(issues, table_number)
    ):
        issues.append(Issue("docx_empty_table", "Word table has no extractable cell text.", location=source))

    table_data = {
        "title": config.get("title") or (headings[-1] if headings else None),
        "header_rows": rows[:header_count],
        "rows": rows[header_count:],
        "notes": notes,
        "source": source,
        "no_split_before_rows": sorted(no_split),
    }
    text = "\n".join(" | ".join(cell["text"] for cell in row) for row in rows)
    return ParsedBlock("table", text, headings, (source,), table_data, True)


def _is_caption(paragraph, text: str) -> bool:
    style = paragraph.style.name if paragraph.style is not None else ""
    return (
        "\n" not in text and "\t" not in text and len(text) <= 100
        and (style.casefold() in {"caption", "题注"} or bool(TABLE_CAPTION.match(text))
             or bool(BUSINESS_CAPTION.fullmatch(text) and not CAPTION_PROSE.search(text)))
    )


def parse_docx(path: Path, options: dict, *, collect_images: bool = False,
               extract_image_data: bool = True, warn_textboxes: bool = False) -> ParsedDocument:
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from lxml.etree import XMLSyntaxError

    try:
        with path.open("rb") as source:
            document = Document(source)
        notes_by_id = _load_notes(document)
        return _parse_body(document, options, notes_by_id, Paragraph, Table, collect_images, extract_image_data, warn_textboxes)
    except (OSError, KeyError, TypeError, ValueError, BadZipFile, PackageNotFoundError,
            ElementTree.ParseError, XMLSyntaxError) as exc:
        return ParsedDocument([], [Issue("docx_read_failed", f"Reading Word failed ({type(exc).__name__}).")])


def _parse_body(document, options, notes_by_id, paragraph_type, table_type,
                collect_images=False, extract_image_data=True, warn_textboxes=False) -> ParsedDocument:
    blocks = []
    issues = []
    heading_levels = {}
    paragraph_number = 0
    table_number = 0
    last_caption = None
    table_options = _table_options(options)
    heading_styles = options.get("heading_styles", {})
    if not isinstance(heading_styles, dict) or any(
        type(level) is not int or not 1 <= level <= 9 for level in heading_styles.values()
    ):
        raise ValueError("Word heading_styles must map style names to levels between 1 and 9")

    images = [] if collect_images else None
    elements = list(document.element.body)
    toc_blocks, toc_without_heading, toc_issues = classify_toc(elements, document, paragraph_type)
    issues.extend(toc_issues)
    for block_number, element in enumerate(elements, 1):
        headings = tuple(heading_levels.values())
        if block_number - 1 in toc_blocks:
            paragraph_number += element.tag == _word("p")
            continue
        if element.tag == _word("tbl"):
            table_number += 1
            config = table_options.get(table_number, {})
            table = table_type(element, document)
            block = _read_table(table, table_number, block_number, headings, config, notes_by_id, issues, images,
                                _nearby_text(elements, block_number - 1, paragraph_type, document) if collect_images else (),
                                extract_image_data, warn_textboxes)
            if last_caption is not None and last_caption[1]["block"] == block_number - 1:
                title, location = last_caption
                block.table["caption"] = title
                block.table["title_source"] = location
                if not config.get("title"):
                    block.table["title"] = title
                block = ParsedBlock("table", block.text, headings, (location,) + block.source_spans, block.table, True)
            image_only_body = (
                ((collect_images and any(asset.source.get("table") == table_number for asset in images))
                 or _has_unreadable_table_box(issues, table_number))
                and not any(cell["text"].strip() for row in block.table["rows"] for cell in row)
            )
            if image_only_body:
                headers = "\n".join(" | ".join(cell["text"] for cell in row)
                                    for row in block.table["header_rows"]).strip()
                heading_text = block.table.get("caption")
                if headers or heading_text:
                    blocks.append(ParsedBlock("paragraph", "\n".join(filter(None, [heading_text, headers])),
                                              headings, block.source_spans))
            else:
                blocks.append(block)
            last_caption = None
            continue
        if element.tag != _word("p"):
            if element.tag != _word("sectPr"):
                issues.append(Issue("docx_body_element", "Word body contains an unsupported block.",
                                    location={"kind": "docx", "block": block_number}))
            continue

        paragraph_number += 1
        paragraph = paragraph_type(element, document)
        source = {"kind": "docx", "paragraph": paragraph_number, "block": block_number}
        _unsupported_content(element, source, issues)
        text = paragraph.text.strip()
        level, numbering = _format_paragraph(paragraph, heading_styles) if text else (None, None)
        if block_number - 1 in toc_without_heading:
            level = None
        if images is not None:
            context = _nearby_text(elements, block_number - 1, paragraph_type, document)
            image_headings = (
                (*[title for key, title in heading_levels.items() if key < level], text)
                if level is not None else headings
            )
            _collect_drawings(element, paragraph.part, source, image_headings, images,
                              (*context, text[:1500]), extract=extract_image_data)
        boxes = read_textboxes(element, source, issues, warn=warn_textboxes)
        if not text and images is None and _has_other_drawing(element):
            issues.append(Issue("docx_image_without_text", "Word drawing has no extractable body text.",
                                location=source))
        if not text and not boxes:
            continue
        if text and images is None and _has_other_drawing(element):
            issues.append(Issue("docx_drawing", "Word drawing content requires review.", location=source))

        notes = _read_notes(element, source, notes_by_id, issues)
        data_text = "\n".join(filter(None, [text, *(note["text"] for note in notes)]))
        spans = (source,) + tuple(note["source"] for note in notes)
        if (level is None and not boxes and not notes and not _has_other_drawing(element)
                and block_number < len(elements) and elements[block_number].tag == _word("tbl")
                and _is_caption(paragraph, text)):
            last_caption = (text, source)
            continue
        if level is not None:
            heading_levels = {key: value for key, value in heading_levels.items() if key < level}
            heading_levels[level] = text
            section = tuple(heading_levels.values())
            blocks.append(ParsedBlock("heading", data_text, section, spans))
            if boxes:
                blocks.append(ParsedBlock("paragraph", "\n".join(box["text"] for box in boxes),
                                          section, tuple(box["source"] for box in boxes), protected=True))
        elif boxes:
            # Keep the anchor paragraph and its figures together, before the next body block.
            body = "\n".join(filter(None, [data_text, *(box["text"] for box in boxes)]))
            blocks.append(ParsedBlock("paragraph", body, headings,
                                      spans + tuple(box["source"] for box in boxes), protected=True))
        elif blocks and blocks[-1].kind == "table" and TABLE_NOTE.match(text):
            table = blocks.pop()
            table.table["notes"].extend([{"text": text, "source": source}, *notes])
            blocks.append(ParsedBlock("table", table.text + "\n" + data_text, table.heading_path,
                                      table.source_spans + spans, table.table, True))
        elif numbering:
            source["numbering"] = numbering
            if blocks and blocks[-1].kind == "list" and blocks[-1].heading_path == headings:
                previous = blocks.pop()
                blocks.append(ParsedBlock("list", previous.text + "\n" + data_text, headings,
                                          previous.source_spans + spans, protected=True))
            else:
                blocks.append(ParsedBlock("list", data_text, headings, spans, protected=True))
        else:
            blocks.append(ParsedBlock("paragraph", data_text, headings, spans, protected=bool(notes)))
        last_caption = None

    for table in table_options:
        if table > table_number:
            issues.append(Issue("docx_table_missing", "Configured Word table was not found."))
    return ParsedDocument(blocks, issues, images or [])
