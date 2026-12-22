"""Synthetic Word text boxes and their original source coordinates."""

import json

from docx import Document
from lxml import etree

from src.ingest.config import load_settings
from src.ingest.parsers.word import parse_docx
from src.ingest.parsers.word_textbox import MC, VML, W, WPS
from src.ingest import pipeline


def _append(parent, tag):
    return etree.SubElement(parent, tag)


def _box(parent, text, *, legacy=False):
    run = _append(parent, W + "r")
    if legacy:
        shape = _append(_append(run, W + "pict"), VML + "shape")
        host = _append(shape, VML + "textbox")
    else:
        drawing = _append(run, W + "drawing")
        inline = _append(drawing, "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline")
        graphic_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        data = _append(_append(inline, graphic_ns + "graphic"), graphic_ns + "graphicData")
        data.set("uri", WPS[1:-1])
        host = _append(_append(data, WPS + "wsp"), WPS + "txbx")
    content = _append(host, W + "txbxContent")
    p = _append(content, W + "p")
    if text is not None:
        r = _append(p, W + "r")
        _append(r, W + "t").text = text
    return p


def _alternatives(paragraph, modern, legacy):
    alternate = _append(paragraph._p, MC + "AlternateContent")
    choice = etree.SubElement(alternate, MC + "Choice", nsmap={"wps": WPS[1:-1]})
    choice.set("Requires", "wps")
    _box(choice, modern)
    _box(_append(alternate, MC + "Fallback"), legacy, legacy=True)


def _settings(tmp_path, mode):
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    config = tmp_path / "config.toml"
    config.write_text(f'''
[ingestion]
raw_dir = "raw"
output_dir = "output"
approve_unlisted = true

[multimodal]
enabled = true
mode = "{mode}"
''', encoding="utf-8")
    return raw, load_settings(config)


def test_native_and_legacy_boxes_preserve_anchor_section_and_values(tmp_path):
    doc = Document()
    doc.add_heading("采样控制", level=1)
    before = doc.add_paragraph("工艺条件：")
    _alternatives(before, "COD ≤ 120 mg/L", "COD ≤ 120 mg/L")
    after = doc.add_paragraph()
    _box(after._p, "复核后再启动设备。", legacy=True)
    doc.add_paragraph("登记结果。")
    path = tmp_path / "boxes.docx"
    doc.save(path)

    parsed = parse_docx(path, {}, collect_images=True)
    assert not parsed.issues and not parsed.images
    assert [block.text for block in parsed.blocks] == [
        "采样控制", "工艺条件：\nCOD ≤ 120 mg/L", "复核后再启动设备。", "登记结果。",
    ]
    assert parsed.blocks[1].protected and parsed.blocks[2].protected
    assert parsed.blocks[1].heading_path == ("采样控制",)
    assert parsed.blocks[1].source_spans[-1] == {"kind": "docx", "paragraph": 2, "block": 2, "text_box": 1}
    assert not parse_docx(path, {}).issues


def test_fallback_only_and_repeated_distinct_boxes_not_deduplicated(tmp_path):
    doc = Document()
    anchor = doc.add_paragraph("两项独立操作：")
    _alternatives(anchor, None, "锁定阀门。")
    _box(anchor._p, "锁定阀门。")
    path = tmp_path / "fallback.docx"
    doc.save(path)
    parsed = parse_docx(path, {})
    assert not parsed.issues
    block, = parsed.blocks
    assert block.text.count("锁定阀门。") == 2
    assert [span["text_box"] for span in block.source_spans if "text_box" in span] == [1, 2]


def test_unreadable_warn_publishes_native_only_and_preserves_other_errors(tmp_path):
    raw, warn = _settings(tmp_path, "warn")
    path = raw / "boxes.docx"
    doc = Document()
    doc.add_paragraph("仅依据已确认的运行规程。")
    ambiguous = doc.add_paragraph()
    _alternatives(ambiguous, "工况 ≤ 12 mg/L", "工况 ≤ 21 mg/L")
    _box(doc.add_paragraph()._p, None)
    doc.save(path)
    _, strict = _settings(tmp_path, "strict")

    result = pipeline.run(strict)
    assert not result["ok"]
    assert sum(issue["code"] == "docx_textbox_unreadable" and issue["severity"] == "error"
               for source in result["sources"] for issue in source["issues"]) == 2
    result = pipeline.run(warn)
    assert result["ok"] and result["snapshot_id"]
    source, = result["sources"]
    assert [(issue["severity"], issue["location"]["paragraph"]) for issue in source["issues"]] == [
        ("warning", 2), ("warning", 3),
    ]
    snapshot = warn.output_dir / "snapshots" / result["snapshot_id"]
    for name in ("documents.jsonl", "parent_chunks.jsonl", "child_chunks.jsonl"):
        rows = [json.loads(line) for line in (snapshot / name).read_text(encoding="utf-8").splitlines()]
        assert rows and all(row["metadata"]["content_incomplete"] for row in rows)
        assert all("12 mg/L" not in row.get("page_content", "") and "21 mg/L" not in row.get("page_content", "")
                   for row in rows)

    _append(ambiguous._p, W + "ins")
    doc.save(path)
    result = pipeline.run(warn)
    assert not result["ok"]
    assert any(issue["code"] == "docx_unsupported_content" and issue["severity"] == "error"
               for source in result["sources"] for issue in source["issues"])


def test_table_box_text_and_coordinates_reach_child_and_docx_cache_rebuilds(tmp_path, monkeypatch):
    raw, settings = _settings(tmp_path, "warn")
    doc = Document()
    doc.add_heading("检验参数", level=1)
    table = doc.add_table(rows=1, cols=1)
    _box(table.cell(0, 0).paragraphs[0]._p, "流量 ≥ 25 m³/h", legacy=True)
    doc.save(raw / "table.docx")
    (raw / "native.txt").write_text("普通原文", encoding="utf-8")

    first = pipeline.run(settings)
    assert first["ok"]
    snapshot = settings.output_dir / "snapshots" / first["snapshot_id"]
    children = [json.loads(line) for line in (snapshot / "child_chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    child = next(row for row in children if row["metadata"]["source_file"] == "table.docx")
    assert "流量 ≥ 25 m³/h" in child["page_content"]
    assert any(span.get("text_box") == 1 and span["row"] == span["col"] == 1
               for span in child["metadata"]["source_spans"])
    assert pipeline.run(settings)["counts"]["skipped"] == 2
    monkeypatch.setattr(pipeline, "DOCX_PARSER_REVISION", pipeline.DOCX_PARSER_REVISION + 1)
    latest = pipeline.run(settings)
    assert {source["source_relpath"]: source["status"] for source in latest["sources"]} == {
        "native.txt": "skipped", "table.docx": "processed",
    }
