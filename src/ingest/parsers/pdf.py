"""Page-level native PDF extraction and optional local OCR."""

from dataclasses import dataclass, replace
import hashlib
from io import BytesIO, StringIO
from pathlib import Path
from typing import Protocol
import csv
import re
import subprocess

from ..diagnostic_errors import exception_issue
from ..models import ImageAsset, Issue, ParsedBlock, ParsedDocument
from .text import TABLE_CAPTION, TABLE_NOTE
from .table_headers import likely_single_header


@dataclass(frozen=True)
class OCRPage:
    text: str
    confidence: float | None = None


class OCR(Protocol):
    def recognize(self, page, *, page_number: int) -> OCRPage: ...


@dataclass(frozen=True)
class TesseractOCR:
    language: str = "chi_sim+eng"
    binary: str = "tesseract"
    resolution: int = 300
    timeout: float = 90

    def recognize(self, page, *, page_number: int) -> OCRPage:
        stream = BytesIO()
        page.to_image(resolution=self.resolution).original.save(stream, format="PNG")
        return self.recognize_png(stream.getvalue())

    def recognize_png(self, data: bytes) -> OCRPage:
        result = subprocess.run(
            [self.binary, "stdin", "stdout", "-l", self.language, "tsv"],
            input=data, capture_output=True, check=True, timeout=self.timeout,
        )
        lines = {}
        confidences = []
        for row in csv.DictReader(StringIO(result.stdout.decode("utf-8")), delimiter="\t"):
            text = row.get("text", "").strip()
            if row.get("level") != "5" or not text:
                continue
            key = tuple(row[field] for field in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(text)
            confidence = float(row["conf"])
            if confidence >= 0:
                confidences.append(confidence / 100)
        confidence = sum(confidences) / len(confidences) if confidences else None
        return OCRPage("\n".join(" ".join(words) for words in lines.values()), confidence)


def build_ocr(options: dict) -> OCR | None:
    if not options:
        return None
    engine = options.get("engine")
    if engine != "tesseract":
        raise ValueError("Unsupported OCR engine. Configure engine = 'tesseract'.")
    return TesseractOCR(
        language=options.get("language", "chi_sim+eng"),
        binary=options.get("binary", "tesseract"),
        resolution=options.get("resolution", 300),
        timeout=options.get("timeout", 90),
    )


def _source(page_number: int, bbox=None, **fields) -> dict:
    location = {"kind": "pdf", "page": page_number, **fields}
    if bbox is not None:
        location["bbox"] = [round(coordinate, 4) for coordinate in bbox]
        location["coordinate_system"] = "pdf_points_top_left"
    return location


def _page_bbox(line: dict) -> tuple:
    return line["x0"], line["top"], line["x1"], line["bottom"]


def _image_dominates(page) -> bool:
    page_area = page.width * page.height
    if not page_area:
        return False
    for image in page.images:
        area = max(0, image["x1"] - image["x0"]) * max(0, image["bottom"] - image["top"])
        if area / page_area >= 0.7:
            return True
    return False


def _read_ocr(page, page_number, headings, options, ocr, issues, source_hash) -> list[ParsedBlock]:
    location = _source(page_number, page.bbox, extraction_method="ocr")
    if ocr is None:
        issues.append(Issue("pdf_ocr_required", "PDF page has no reliable native text and requires OCR.",
                            location=location))
        return []
    try:
        result = ocr.recognize(page, page_number=page_number)
    except Exception as exc:
        issues.append(Issue("pdf_ocr_failed", f"OCR failed ({type(exc).__name__}).", location=location))
        return []
    if not isinstance(result, OCRPage) or not isinstance(result.text, str):
        issues.append(Issue("pdf_ocr_invalid_result", "OCR engine returned an invalid result.", location=location))
        return []
    text = result.text.strip()
    if not text:
        issues.append(Issue("pdf_ocr_empty", "OCR yielded no readable content.", location=location))
        return []
    location["ocr_confidence"] = result.confidence
    if result.confidence is not None and (
        type(result.confidence) not in (int, float) or not 0 <= result.confidence <= 1
    ):
        location["ocr_confidence"] = None
        issues.append(Issue("pdf_ocr_confidence_invalid", "OCR confidence must be between zero and one.",
                            location=location))
    elif result.confidence is not None and result.confidence < options.get("minimum_ocr_confidence", 0.85):
        issues.append(Issue("pdf_ocr_low_confidence", "OCR confidence is below the configured threshold.",
                            location=location))
    digest = hashlib.sha256(f"{source_hash}\n{page_number}\n{text}".encode("utf-8")).hexdigest()
    location["ocr_review_sha256"] = digest
    reviewed = options.get("ocr_reviewed_pages", {})
    if reviewed.get(str(page_number)) != digest:
        issues.append(Issue("pdf_ocr_review_required", "Verify OCR text, symbols, units, and table structure.",
                            location=location))
    return [ParsedBlock("paragraph", text, headings, (location,), protected=True)]


def _in_table(character: dict, tables: list) -> bool:
    center_x = (character["x0"] + character["x1"]) / 2
    center_y = (character["top"] + character["bottom"]) / 2
    return any(table.bbox[0] <= center_x <= table.bbox[2] and table.bbox[1] <= center_y <= table.bbox[3]
               for table in tables)


def _looks_multicolumn(lines: list[dict], bbox: tuple) -> bool:
    if len(lines) < 4:
        return False
    width = bbox[2] - bbox[0]
    for ratio in (0.35, 0.45, 0.5, 0.55, 0.65):
        divider = bbox[0] + width * ratio
        matching = 0
        for line in lines:
            left = [char for char in line["chars"] if char["x1"] < divider and char["text"].strip()]
            right = [char for char in line["chars"] if char["x0"] > divider and char["text"].strip()]
            if len(left) >= 8 and len(right) >= 8:
                gap = min(char["x0"] for char in right) - max(char["x1"] for char in left)
                if gap >= max(24, width * 0.06):
                    matching += 1
        if matching >= 4 and matching / len(lines) >= 0.55:
            return True
    return False


def _read_table(table, page_number, table_number, headings, options, issues):
    source = _source(page_number, table.bbox, table=table_number, extraction_method="native")
    values = table.extract()
    header_count = options.get("table_header_rows")
    if "table_header_rows" not in options:
        header_count = int(bool(values) and likely_single_header(values[0], has_body=len(values) > 1))
        if not header_count:
            issues.append(Issue("pdf_table_header_unconfirmed",
                                "PDF table header not confirmed; all rows retained as data.",
                                "warning", source))
    if type(header_count) is not int or not 0 <= header_count < len(values):
        issues.append(Issue("pdf_table_header_rows", "Detected PDF table has no valid header/data layout.",
                            location=source))
        header_count = 0
    if not any(value and value.strip() for row in values for value in row):
        issues.append(Issue("pdf_empty_table", "Detected PDF table has no readable cell text.", location=source))

    rows = []
    no_split = set()
    for row_number, (row_geometry, row_values) in enumerate(zip(table.rows, values), 1):
        row = []
        for column, (cell_bbox, value) in enumerate(zip(row_geometry.cells, row_values), 1):
            cell_source = _source(page_number, cell_bbox, table=table_number, row=row_number, col=column,
                                  extraction_method="native")
            cell = {"text": value or "", "source": cell_source}
            if cell_bbox is None:
                previous = next(
                    (previous_row[column - 1] for previous_row in reversed(rows)
                     if column <= len(previous_row) and previous_row[column - 1]["source"].get("bbox")),
                    None,
                )
                if previous and previous["source"]["bbox"][3] > row_geometry.bbox[1] + 0.1:
                    cell["text"] = previous["text"]
                    cell["merged_from"] = previous["source"]
                    if previous["source"]["row"] > header_count:
                        no_split.add(row_number - header_count - 1)
                    elif row_number > header_count:
                        issues.append(Issue("pdf_table_merge_across_header", "Merged PDF cell crosses the header.",
                                            location=cell_source))
                elif not any(
                    bbox is not None and bbox[2] > table.columns[column - 1].bbox[0] + 0.1
                    for bbox in row_geometry.cells[:column - 1]
                ):
                    issues.append(Issue("pdf_table_cell_ambiguous", "Detected PDF table contains an ambiguous cell.",
                                        location=cell_source))
            row.append(cell)
        rows.append(row)

    table_data = {
        "title": headings[-1] if headings else None,
        "header_rows": rows[:header_count],
        "rows": rows[header_count:],
        "notes": [],
        "source": source,
        "no_split_before_rows": sorted(no_split),
    }
    text = "\n".join(" | ".join(cell["text"] for cell in row) for row in rows)
    return ParsedBlock("table", text, headings, (source,), table_data, True)


def _heading(text: str, patterns: list) -> int | None:
    return next((level for level, pattern in enumerate(patterns, 1) if pattern.fullmatch(text)), None)


def _finish_paragraph(lines: list[dict], page_number: int, headings: tuple[str, ...]) -> ParsedBlock:
    bbox = (min(line["x0"] for line in lines), lines[0]["top"],
            max(line["x1"] for line in lines), lines[-1]["bottom"])
    source = _source(page_number, bbox, extraction_method="native")
    return ParsedBlock("paragraph", "\n".join(line["text"].strip() for line in lines), headings, (source,))


def _native_region(page, page_number, heading_levels, heading_patterns, options, issues, table_offset):
    tables = page.find_tables(options.get("table_settings") or {})
    contents = page.filter(
        lambda item: item["object_type"] != "char" or not _in_table(item, tables)
    )
    lines = contents.extract_text_lines(strip=True, return_chars=True)
    if not options.get("allow_column_layout") and _looks_multicolumn(lines, page.bbox):
        issues.append(Issue("pdf_layout_ambiguous", "PDF appears to have multiple columns or an unruled table.",
                            location=_source(page_number, page.bbox)))
        return [], heading_levels, table_offset

    events = [(line["top"], line["x0"], "line", line) for line in lines]
    events.extend((table.bbox[1], table.bbox[0], "table", table) for table in tables)
    blocks = []
    paragraph = []

    def flush(headings):
        if paragraph:
            blocks.append(_finish_paragraph(paragraph, page_number, headings))
            paragraph.clear()

    for _, _, kind, record in sorted(events, key=lambda item: (item[0], item[1])):
        headings = tuple(heading_levels.values())
        if kind == "table":
            flush(headings)
            table_offset += 1
            block = _read_table(record, page_number, table_offset, headings, options, issues)
            if blocks and blocks[-1].kind == "paragraph" and TABLE_CAPTION.match(blocks[-1].text):
                block.table["title"] = blocks[-1].text
                block.table["title_source"] = blocks[-1].source_spans[0]
                block = ParsedBlock("table", block.text, headings,
                                    blocks[-1].source_spans + block.source_spans, block.table, True)
            blocks.append(block)
            continue
        text = record["text"].strip()
        if not text:
            continue
        level = _heading(text, heading_patterns)
        location = _source(page_number, _page_bbox(record), extraction_method="native")
        if level is not None:
            flush(headings)
            heading_levels = {key: title for key, title in heading_levels.items() if key < level}
            heading_levels[level] = text
            blocks.append(ParsedBlock("heading", text, tuple(heading_levels.values()), (location,)))
        elif not paragraph and blocks and blocks[-1].kind == "table" and TABLE_NOTE.match(text):
            table_block = blocks.pop()
            table_block.table["notes"].append({"text": text, "source": location})
            blocks.append(ParsedBlock("table", table_block.text + "\n" + text, headings,
                                      table_block.source_spans + (location,), table_block.table, True))
        else:
            if paragraph:
                previous = paragraph[-1]
                line_height = max(previous["bottom"] - previous["top"], record["bottom"] - record["top"])
                if record["top"] - previous["bottom"] > line_height * 0.85:
                    flush(headings)
            paragraph.append(record)
    flush(tuple(heading_levels.values()))
    return blocks, heading_levels, table_offset


def _render_asset(page, number, bbox, headings, resolution, image_index, *, native, extract=True):
    from PIL import ImageDraw

    location = _source(number, bbox, image=image_index,
                       layout="mixed" if native else "scan")
    if not extract:
        return ImageAsset(None, location, headings)
    try:
        cropped = page.crop(bbox, strict=False)
        if cropped.width * cropped.height * (resolution / 72) ** 2 > 24_000_000:
            return ImageAsset(None, location, headings)
        raster = cropped.to_image(resolution=resolution).original
        if native:
            # Exclude native text from the input raster so it does not become
            # duplicate OCR or VLM evidence in a mixed page.
            draw = ImageDraw.Draw(raster)
            sx = raster.width / cropped.width
            sy = raster.height / cropped.height
            for char in cropped.chars:
                if char["text"].strip():
                    left, top, right, bottom = _page_bbox(char)
                    draw.rectangle(((left - bbox[0]) * sx, (top - bbox[1]) * sy,
                                    (right - bbox[0]) * sx, (bottom - bbox[1]) * sy), fill="white")
        stream = BytesIO()
        raster.save(stream, format="PNG")
        return ImageAsset(stream.getvalue(), location, headings)
    except Exception:
        return ImageAsset(None, location, headings)


def _mixed_images(page, number, headings, resolution, extract):
    boxes = set()
    for image in page.images:
        x0, top, x1, bottom = _page_bbox(image)
        box = (max(x0, page.bbox[0]), max(top, page.bbox[1]),
               min(x1, page.bbox[2]), min(bottom, page.bbox[3]))
        if box[0] < box[2] and box[1] < box[3]:
            boxes.add(box)
        else:
            # Retain a locator for an object that cannot be cropped.
            boxes.add((x0, top, x1, bottom))
    for index, box in enumerate(sorted(boxes, key=lambda box: (box[1], box[0], box)), 1):
        yield _render_asset(page, number, box, headings, resolution, index, native=True, extract=extract)


def parse_pdf(path: Path, options: dict, *, ocr: OCR | None,
              collect_images: bool = False, image_resolution: int = 150, extract_image_data: bool = True) -> ParsedDocument:
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    from pdfminer.pdfparser import PDFSyntaxError

    issues = []
    blocks = []
    heading_levels = {}
    images = []
    file_hash = page_location = None
    stage = "open_pdf"
    try:
        heading_patterns = [re.compile(pattern) for pattern in options.get("heading_patterns", [])]
        if not isinstance(options.get("ocr_reviewed_pages", {}), dict):
            raise ValueError("ocr_reviewed_pages must map page numbers to review SHA-256 digests")
        with path.open("rb") as source, pdfplumber.open(source) as document:
            for page_number, page in enumerate(document.pages, 1):
                stage = "parse_pdf_page"
                page_location = _source(page_number)
                issue_offset = len(issues)
                native_count = sum(len(char["text"].strip()) for char in page.chars)
                needs_ocr = (
                    native_count < options.get("minimum_native_chars", 1)
                    or native_count < 40 and _image_dominates(page)
                )
                if collect_images and native_count >= options.get("minimum_native_chars", 1) and native_count:
                    needs_ocr = False
                page_location.update(has_native_text=bool(native_count), needs_ocr=needs_ocr)
                if collect_images and needs_ocr and (page.images or native_count or page.rects or page.curves or page.lines):
                    images.append(_render_asset(page, page_number, page.bbox,
                                                tuple(heading_levels.values()), image_resolution, 1, native=False, extract=extract_image_data))
                elif needs_ocr and (page.images or native_count):
                    if ocr is not None and file_hash is None:
                        position = source.tell()
                        source.seek(0)
                        file_hash = hashlib.file_digest(source, "sha256").hexdigest()
                        source.seek(position)
                    blocks.extend(_read_ocr(page, page_number, tuple(heading_levels.values()), options, ocr,
                                            issues, file_hash))
                elif needs_ocr:
                    severity = "error" if page.rects or page.curves or page.lines else "warning"
                    issues.append(Issue("pdf_empty_page", "PDF page has no extractable text.", severity,
                                        _source(page_number, page.bbox)))
                else:
                    if any("\ufffd" in char["text"] or "(cid:" in char["text"] for char in page.chars):
                        issues.append(Issue("pdf_unmapped_glyph", "Native PDF text contains unmapped glyphs.",
                                            location=_source(page_number, page.bbox)))
                    configured = options.get("page_regions", {}).get(str(page_number), [])
                    regions = [page.crop(tuple(bbox)) for bbox in configured] if configured else [page]
                    table_offset = 0
                    for region in regions:
                        page_blocks, heading_levels, table_offset = _native_region(
                            region, page_number, heading_levels, heading_patterns, options, issues, table_offset,
                        )
                        blocks.extend(page_blocks)
                    if collect_images:
                        images.extend(_mixed_images(page, page_number, tuple(heading_levels.values()),
                                                    image_resolution, extract_image_data))
                for index in range(issue_offset, len(issues)):
                    issue = issues[index]
                    if issue.location is not None:
                        issues[index] = replace(issue, location={**issue.location, "has_native_text": bool(native_count),
                                                                "needs_ocr": needs_ocr})
                page.close()
    except (OSError, TypeError, ValueError, PDFPasswordIncorrect, PDFSyntaxError, re.error) as exc:
        issues.append(exception_issue("pdf_read_failed", exc, stage, page_location))
    return ParsedDocument(blocks, issues, images)
