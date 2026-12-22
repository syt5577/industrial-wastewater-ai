"""Regression coverage for structural noise and industrial table provenance."""

import json

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE
from openpyxl import Workbook

from src.ingest import pipeline
from src.ingest.chunking import make_chunks
from src.ingest.config import Settings
from src.ingest.models import SourceFile
from src.ingest.parsers import parse
from src.ingest.parsers.pdf import _read_table


def _field(paragraph, *, kind=None, instruction=None):
    run = paragraph.add_run()._r
    node = OxmlElement("w:fldChar" if kind else "w:instrText")
    if kind:
        node.set(qn("w:fldCharType"), kind)
    else:
        node.text = instruction
    run.append(node)


def _source(path):
    return SourceFile(path, path.name, "TEST", "a" * 64, {})


def test_native_fields_styles_and_structured_toc_are_excluded(tmp_path):
    doc = Document()
    doc.styles.add_style("TOC 1", WD_STYLE_TYPE.PARAGRAPH)
    doc.add_heading("目录", level=1)
    begin = doc.add_paragraph()
    _field(begin, kind="begin")
    _field(begin, instruction=' TO')
    _field(begin, instruction='C \\o "1-3" ')
    _field(begin, kind="separate")
    doc.add_paragraph("目录字段条目\t6", style="Heading 2")
    _field(doc.add_paragraph(), kind="end")
    doc.add_paragraph("目录样式条目\t7", style="TOC 1")
    sdt = OxmlElement("w:sdt")
    props = OxmlElement("w:sdtPr")
    part = OxmlElement("w:docPartObj")
    gallery = OxmlElement("w:docPartGallery")
    gallery.set(qn("w:val"), "Table of Contents")
    part.append(gallery)
    props.append(part)
    sdt.append(props)
    sdt.append(OxmlElement("w:sdtContent"))
    doc.element.body.insert(len(doc.element.body) - 1, sdt)
    doc.add_heading("真实装置", level=1)
    doc.add_paragraph("原文泵号 P-0O1，工艺上限 ≤ 12.0 mg/L。")
    path = tmp_path / "native.docx"
    doc.save(path)
    original = path.read_bytes()

    parsed = parse(path, {})
    assert [block.text for block in parsed.blocks] == ["真实装置", "原文泵号 P-0O1，工艺上限 ≤ 12.0 mg/L。"]
    assert parsed.blocks[-1].heading_path == ("真实装置",)
    assert parsed.blocks[-1].source_spans[0]["paragraph"] == 7
    removed, = parsed.issues
    assert removed.code == "docx_toc_removed" and removed.location["count"] == 6
    assert path.read_bytes() == original
    _, children, _ = make_chunks(_source(path), parsed.blocks, {})
    assert len(children) == 1 and "目录" not in children[0]["page_content"]


def test_simulated_toc_drops_run_but_retains_uncertain_text_and_unclosed_field(tmp_path):
    doc = Document()
    doc.styles.add_style("TOC 1", WD_STYLE_TYPE.PARAGRAPH)
    doc.add_heading("目录", level=1)
    doc.add_paragraph("")
    for text in ("1．装置概况\t6", "1.1装置的地位与作用\t6", "1.1.1污水处理装置\t6"):
        doc.add_paragraph(text)
    doc.add_heading("真实正文", level=1)
    doc.add_paragraph("2.1 仍待核对\t12", style="Heading 2")
    doc.add_paragraph("流量\t120")
    doc.add_paragraph("3.1 流量不宜超过 12 mg/L\t6")
    mixed = doc.add_paragraph("目录样式段落仍含有需审计的对象", style="TOC 1")
    mixed.add_run()._r.append(OxmlElement("w:object"))
    begin = doc.add_paragraph()
    _field(begin, kind="begin")
    _field(begin, instruction=" TOC ")
    _field(begin, kind="separate")
    doc.add_paragraph("未闭合字段后的文字必须保留。")
    path = tmp_path / "simulated.docx"
    doc.save(path)

    parsed = parse(path, {})
    assert [block.text for block in parsed.blocks] == [
        "真实正文", "2.1 仍待核对\t12", "流量\t120", "3.1 流量不宜超过 12 mg/L\t6",
        "目录样式段落仍含有需审计的对象", "未闭合字段后的文字必须保留。",
    ]
    assert all(block.heading_path == ("真实正文",) for block in parsed.blocks)
    assert any(issue.code == "docx_toc_uncertain" and issue.severity == "warning" for issue in parsed.issues)
    assert any(issue.code == "docx_unsupported_content" and issue.severity == "error" for issue in parsed.issues)


def _word_table(doc, header_count):
    table = doc.add_table(rows=4, cols=2)
    for row, values in zip(table.rows, [
        ("项目", "质量标准"), ("代号", "限值（mg/L）"), ("P-0O1", "≤ 12.0"), ("P-00I", "≥ 13.0"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    for row in table.rows[:header_count]:
        row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def test_adjacent_business_captions_and_confirmed_headers_repeat_with_original_rows(tmp_path):
    doc = Document()
    doc.add_heading("共用质量标准", level=1)
    captions = ["（1）污水处理装置进水指标", "污水处理装置出水标准", "（2）深度处理装置进、出水指标"]
    for caption in captions:
        doc.add_paragraph(caption)
        _word_table(doc, 2)
    doc.add_paragraph("操作时必须按出水标准")
    _word_table(doc, 0)
    doc.add_paragraph("设备运行参数")
    doc.add_heading("另一个章节", level=1)
    _word_table(doc, 0)
    path = tmp_path / "table.docx"
    doc.save(path)
    parsed = parse(path, {"tables": {"5": {"header_rows": 1}}})
    assert sum(issue.code == "docx_table_header_unmarked" for issue in parsed.issues) == 1
    parents, children, issues = make_chunks(_source(path), parsed.blocks, {"table_rows": 1})
    assert not issues
    for table_number, caption in enumerate(captions, 1):
        rows = [row for row in children if row.get("table", {}).get("source", {}).get("table") == table_number]
        assert len(rows) == 2
        assert [row["table"]["rows"][0][0]["source"]["row"] for row in rows] == [3, 4]
        assert all(row["metadata"]["table_caption"] == caption for row in rows)
        assert all(row["table"]["title_source"] in row["metadata"]["source_spans"] for row in rows)
        assert all(f"{caption}\n项目 | 质量标准\n代号 | 限值（mg/L）" in row["page_content"] for row in rows)
        assert "P-0O1 | ≤ 12.0" in rows[0]["page_content"]
        assert "P-00I | ≥ 13.0" in rows[1]["page_content"]
        assert not any(caption in row["page_content"] for row in (*parents, *children) if "table" not in row)
    for index in (4, 5):
        assert all("table_caption" not in row["metadata"] for row in children
                   if row.get("table", {}).get("source", {}).get("table") == index)
    assert any("操作时必须按出水标准" in row["page_content"] for row in children)
    _, _, overflow = make_chunks(_source(path), parsed.blocks, {"table_rows": 1, "target_chars": 24, "max_chars": 40})
    assert any(issue.code == "ATOMIC_CHUNK_TOO_LONG" for issue in overflow)


def test_unmarked_xlsx_and_pdf_do_not_promote_first_data_row(tmp_path):
    book = Workbook()
    book.active.append(["P-01", "≤ 3 mg/L"])
    book.active.append(["P-02", "≥ 4 mg/L"])
    path = tmp_path / "unknown.xlsx"
    book.save(path)
    result = parse(path, {})
    assert result.issues[0].severity == "warning"
    assert result.blocks[0].table["header_rows"] == []
    assert result.blocks[0].table["rows"][0][0]["source"]["cell"] == "A1"

    class Geometry:
        bbox = (0, 0, 20, 20)
        rows = [type("Row", (), {"cells": [(0, top, 10, top + 10), (10, top, 20, top + 10)]})()
                for top in (0, 10)]

        def extract(self):
            return [["P-01", "≤ 3 mg/L"], ["P-02", "≥ 4 mg/L"]]

    issues = []
    pdf = _read_table(Geometry(), 1, 1, (), {}, issues)
    assert pdf.table["header_rows"] == [] and pdf.table["rows"][0][0]["source"]["row"] == 1
    assert issues[0].code == "pdf_table_header_unconfirmed" and issues[0].severity == "warning"


def test_toc_report_cached_and_revision_rebuild_preserve_snapshots(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    doc = Document()
    doc.add_heading("目录", level=1)
    for text in ("1．装置概况\t6", "1.1用途\t6", "1.1.1设备\t6"):
        doc.add_paragraph(text)
    doc.add_heading("正文", level=1)
    doc.add_paragraph("只按原始记录审核。")
    doc.save(raw / "regulation.docx")
    source_bytes = (raw / "regulation.docx").read_bytes()
    (raw / "note.txt").write_text("独立的纯文本文件。", encoding="utf-8")
    settings = Settings(raw, tmp_path / "output", None, True, False, {}, {}, {}, {})
    first = pipeline.run(settings)
    assert first["ok"] and first["statistics"]["docx_toc_removed_blocks"] == 4
    assert pipeline.run(settings)["statistics"]["docx_toc_removed_blocks"] == 4
    old_dir = settings.output_dir / "snapshots" / first["snapshot_id"]
    before = (old_dir / "child_chunks.jsonl").read_bytes()
    monkeypatch.setattr(pipeline, "DOCX_PARSER_REVISION", pipeline.DOCX_PARSER_REVISION + 1)
    revised = pipeline.run(settings)
    assert {row["source_relpath"]: row["status"] for row in revised["sources"]} == {
        "note.txt": "skipped", "regulation.docx": "processed",
    }
    assert revised["snapshot_id"] != first["snapshot_id"]
    assert (old_dir / "child_chunks.jsonl").read_bytes() == before
    assert (raw / "regulation.docx").read_bytes() == source_bytes
