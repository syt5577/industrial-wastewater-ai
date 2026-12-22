from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from openpyxl import Workbook
from PIL import Image

from src.ingest.parsers import OCRPage, parse


def test_text_source_lines_and_strict_encoding(tmp_path):
    source = tmp_path / "运行.TXT"
    source.write_bytes("运行条件\r\n\r\n技术指标\r\n".encode("gb18030"))

    wrong = parse(source, {})
    assert [issue.code for issue in wrong.issues] == ["text_read_failed"]
    parsed = parse(source, {"encoding": "gb18030"})

    assert [block.text for block in parsed.blocks] == ["运行条件", "技术指标"]
    assert parsed.blocks[1].source_spans == ({"kind": "text", "line_start": 3, "line_end": 3},)


def test_markdown_preserves_escaped_table_cells_notes_and_fences(tmp_path):
    source = tmp_path / "protocol.md"
    source.write_text(
        "# 操作\n\n## 指标\n\n表 1 水质要求\n"
        "| 指标 | 上限 |\n| --- | ---: |\n| A\\|B | `≤ 10` mg/L |\n\n注：按混合水样检测。\n\n"
        "```text\n# not a heading\n```\n",
        encoding="utf-8",
    )

    parsed = parse(source, {})

    assert not parsed.issues
    assert [block.kind for block in parsed.blocks] == ["heading", "heading", "paragraph", "table", "code"]
    table = parsed.blocks[3]
    assert table.heading_path == ("操作", "指标")
    assert table.table["title"] == "表 1 水质要求"
    assert table.table["rows"][0][0]["text"] == "A|B"
    assert table.table["rows"][0][1]["text"] == "`≤ 10` mg/L"
    assert table.table["rows"][0][1]["source"]["line_start"] == 8
    assert table.table["notes"][0]["text"] == "注：按混合水样检测。"
    assert parsed.blocks[4].protected


def test_markdown_ambiguous_table_width_is_an_error(tmp_path):
    path = tmp_path / "ambiguous.md"
    path.write_text("| 指标 | 上限 |\n| --- | --- |\n| COD | 12 | mg/L |\n", encoding="utf-8")

    parsed = parse(path, {})

    assert parsed.issues[0].code == "markdown_table_row_width"
    assert parsed.issues[0].severity == "error"


def test_word_body_order_headers_and_merged_source(tmp_path):
    path = tmp_path / "规程.docx"
    doc = Document()
    doc.add_heading("设备规程", 1)
    doc.add_heading("接收检查", 2)
    doc.add_paragraph("表 1 水质")
    table = doc.add_table(rows=3, cols=2)
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    table.cell(0, 0).text = "适用工况"
    table.cell(0, 1).text = "限制"
    table.cell(1, 0).merge(table.cell(2, 0)).text = "常温"
    table.cell(1, 1).text = "COD ≤ 4 mg/L"
    table.cell(2, 1).text = "pH 6–9"
    doc.add_paragraph("注：按混合水样检测。")
    doc.add_paragraph("复核后签字。")
    doc.save(path)
    original_bytes = path.read_bytes()

    parsed = parse(path, {})

    assert not parsed.issues
    assert [block.kind for block in parsed.blocks] == ["heading", "heading", "table", "paragraph"]
    table = parsed.blocks[2]
    assert table.table["caption"] == "表 1 水质"
    assert table.table["title_source"]["paragraph"] == 3
    assert table.heading_path == ("设备规程", "接收检查")
    assert table.table["title"] == "表 1 水质"
    assert len(table.table["header_rows"]) == 1
    assert table.table["rows"][1][0]["merged_from"]["row"] == 2
    assert table.table["no_split_before_rows"] == [1]
    assert table.table["notes"][0]["source"]["paragraph"] == 4
    assert path.read_bytes() == original_bytes


def test_excel_explicit_range_with_merged_body_and_typed_values(tmp_path):
    path = tmp_path / "limits.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.title = "接收"
    sheet.append(["工况", "上限", "统计口径"])
    sheet.append(["常温", 0, "日报"])
    sheet.append([None, 0.025, "总量"])
    sheet["B2"].number_format = '0.00 "mg/L"'
    sheet["B3"].number_format = "0.0%"
    sheet.merge_cells("A2:A3")
    sheet.append(["范围外", "未授权数据"])
    book.save(path)

    parsed = parse(path, {"regions": [{"sheet": "接收", "range": "A1:C3", "header_rows": 1}]})

    assert not parsed.issues
    table = parsed.blocks[0].table
    assert table["source"]["range"] == "A1:C3"
    assert table["rows"][0][1]["value"] == 0
    assert table["rows"][0][1]["text"] == "0.00 mg/L"
    assert table["rows"][1][1]["text"] == "2.5%"
    assert table["rows"][1][1]["source"]["cell"] == "B3"
    assert table["rows"][1][0]["merged_from"]["cell"] == "A2"
    assert table["no_split_before_rows"] == [1]
    assert "未授权数据" not in parsed.blocks[0].text


def test_excel_does_not_calculate_missing_formula_cache(tmp_path):
    path = tmp_path / "formula.xlsx"
    book = Workbook()
    sheet = book.active
    sheet.append(["项目", "值"])
    sheet.append(["COD", "=400/10"])
    book.save(path)

    parsed = parse(path, {"accept_formula_cache": True})

    assert "xlsx_formula_cache_missing" in {item.code for item in parsed.issues}
    assert parsed.blocks[0].table["rows"][0][1]["formula"] == "=400/10"
    assert parsed.blocks[0].table["rows"][0][1]["cached_value"] is None
    assert parsed.blocks[0].table["rows"][0][1]["text"] == ""


def _minimal_pdf(path: Path, drawing: str) -> None:
    drawing_bytes = drawing.encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(drawing_bytes)} >>\nstream\n".encode() + drawing_bytes + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, item in enumerate(objects, 1):
        offsets.append(len(content))
        content.extend(f"{number} 0 obj\n".encode() + item + b"\nendobj\n")
    cross_reference = len(content)
    content.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        content.extend(f"{offset:010d} 00000 n \n".encode())
    content.extend(
        f"trailer\n<< /Root 1 0 R /Size {len(offsets)} >>\nstartxref\n{cross_reference}\n%%EOF\n".encode()
    )
    path.write_bytes(content)


def test_pdf_native_text_and_table_keep_page_coordinates(tmp_path):
    path = tmp_path / "limits.pdf"
    _minimal_pdf(
        path,
        "BT /F1 12 Tf 40 750 Td (Water Intake) Tj ET\n"
        "40 620 270 90 re S 180 620 m 180 710 l S 40 680 m 310 680 l S 40 650 m 310 650 l S\n"
        "BT /F1 11 Tf 50 695 Td (Parameter) Tj ET BT /F1 11 Tf 190 695 Td (Limit) Tj ET\n"
        "BT /F1 11 Tf 50 661 Td (COD) Tj ET BT /F1 11 Tf 190 661 Td (< 40 mg/L) Tj ET\n"
        "BT /F1 11 Tf 50 635 Td (pH) Tj ET BT /F1 11 Tf 190 635 Td (6-9) Tj ET\n"
        "BT /F1 11 Tf 40 596 Td (Note: Composite sampling.) Tj ET",
    )

    parsed = parse(path, {"heading_patterns": ["Water Intake"]})

    assert not parsed.issues
    assert [block.kind for block in parsed.blocks] == ["heading", "table"]
    table = parsed.blocks[1].table
    assert table["rows"][0][1]["text"] == "< 40 mg/L"
    assert table["rows"][0][1]["source"]["page"] == 1
    assert table["rows"][0][1]["source"]["bbox"]
    assert table["notes"][0]["text"] == "Note: Composite sampling."


def test_pdf_scanned_page_requires_review_before_success(tmp_path):
    path = tmp_path / "scanned.pdf"
    Image.new("RGB", (100, 100), "white").save(path, "PDF")

    class SyntheticOCR:
        def recognize(self, page, *, page_number):
            assert page_number == 1
            return OCRPage("COD ≤ 40 mg/L", 0.98)

    assert parse(path, {}).issues[0].code == "pdf_ocr_required"
    unreviewed = parse(path, {}, ocr=SyntheticOCR())
    assert unreviewed.issues[0].code == "pdf_ocr_review_required"
    digest = unreviewed.issues[0].location["ocr_review_sha256"]
    reviewed = {"ocr_reviewed_pages": {"1": digest}}
    approved = parse(path, reviewed, ocr=SyntheticOCR())
    assert not approved.issues
    assert approved.blocks[0].source_spans[0]["extraction_method"] == "ocr"
    Image.new("RGB", (100, 100), "black").save(path, "PDF")
    assert parse(path, reviewed, ocr=SyntheticOCR()).issues[0].code == "pdf_ocr_review_required"
