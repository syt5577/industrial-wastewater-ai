"""Offline regressions for Word compatibility, diagnosis and partial publication."""

from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

from docx import Document
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from PIL import Image
import pytest

from src.ingest import pipeline, publish
from src.ingest.__main__ import main
from src.ingest.config import Settings
from src.ingest.diagnose import diagnose
from src.ingest.models import Issue
from src.ingest.parsers import parse


def _png():
    data = BytesIO()
    Image.new("RGB", (12, 12), "red").save(data, format="PNG")
    data.seek(0)
    return data


def _object(document, paragraph, *, preview=None, ole_type="Embed", duplicate=True):
    relationship = None
    if preview == "png":
        run = paragraph.add_run()
        run.add_picture(_png())
        relationship = next(run._r.iter(qn("a:blip"))).get(qn("r:embed"))
        paragraph._p.remove(run._r)
    elif preview == "external":
        relationship = document.part.relate_to(
            "https://example.invalid/private-preview", "http://example.invalid/relationships/image", is_external=True,
        )
    elif preview == "unsupported":
        from docx.opc.packuri import PackURI
        from docx.opc.part import Part

        image = Part(PackURI("/word/media/preview.emf"), "image/x-emf", b"synthetic unsupported preview")
        relationship = document.part.relate_to(image, "http://example.invalid/relationships/image")
    object_id = document.part.relate_to("https://example.invalid/object", "http://example.invalid/ole", is_external=True)
    vml = f'<v:imagedata r:id="{relationship}"/>' if relationship else ""
    xml = f'''<w:object xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
                       xmlns:v="urn:schemas-microsoft-com:vml"
                       xmlns:o="urn:schemas-microsoft-com:office:office"
                       xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
        <v:shape>{vml}</v:shape>
        <w:pict><v:shape>{vml if duplicate else ""}</v:shape></w:pict>
        <o:OLEObject Type="{ole_type}" ProgID="AutoCAD.Drawing.15" r:id="{object_id}"/>
    </w:object>'''
    paragraph.add_run()._r.append(parse_xml(xml))
    return object_id


def _docx_with_object(path, preview):
    document = Document()
    document.add_heading("虚构工艺", 1)
    document.add_paragraph("图纸前的业务说明。")
    paragraph = document.add_paragraph("同段左侧 ≤ 12 mg/L。")
    ole_id = _object(document, paragraph, preview=preview)
    paragraph.add_run("同段右侧设备 P-0O1。")
    document.add_paragraph("图纸后的业务说明。")
    document.save(path)
    return ole_id


def _settings(tmp_path, *, documents=None, parsers=None, multimodal=None, policy="strict"):
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    return Settings(raw, tmp_path / "output", None, documents is None, False,
                    documents or {}, parsers or {}, {}, {}, multimodal or {}, policy)


@pytest.mark.parametrize(
    ("preview", "status", "image_count"),
    [("png", "available", 1), (None, None, 0), ("external", "external_relationship", 0),
     ("unsupported", "unsupported_format", 0)],
)
def test_ole_objects_are_inert_and_traceable(tmp_path, monkeypatch, preview, status, image_count):
    def forbidden(*args, **kwargs):
        pytest.fail("OLE parsing must not access a network service or run an external program")

    monkeypatch.setattr("urllib.request.urlopen", forbidden)
    monkeypatch.setattr("subprocess.run", forbidden)
    path = tmp_path / "ole.docx"
    ole_id = _docx_with_object(path, preview)
    original = path.read_bytes()
    result = parse(path, {"embedded_object_policy": "warn"}, collect_images=True)
    issue, = [entry for entry in result.issues if entry.code == "docx_unsupported_content"]
    assert issue.severity == "warning"
    assert issue.location["objects"] == [{
        "prog_id": "AutoCAD.Drawing.15", "object_type": "Embed", "relationship_id": ole_id,
        "xml_tag": "OLEObject", "xml_namespace": "urn:schemas-microsoft-com:office:office",
    }]
    assert issue.location["paragraph"] == issue.location["block"] == 3
    assert issue.location["heading_path"] == ["虚构工艺"]
    assert issue.location["has_preview"] == (preview is not None)
    if status:
        assert [entry["status"] for entry in issue.location["previews"]] == [status]
    assert len(result.images) == image_count
    if image_count:
        assert result.images[0].data.startswith(b"\x89PNG")
        assert result.images[0].source["embedded_object"] == 1
    elif preview is not None:
        assert any(entry.code == "docx_embedded_preview_unavailable" for entry in result.issues)
    assert [block.text for block in result.blocks][1:] == [
        "图纸前的业务说明。", "同段左侧 ≤ 12 mg/L。同段右侧设备 P-0O1。", "图纸后的业务说明。",
    ]
    assert path.read_bytes() == original


def test_word_embedded_policy_publishes_warn_only_and_tracks_cache(tmp_path):
    settings = _settings(tmp_path, multimodal={"enabled": True, "mode": "strict"})
    path = settings.raw_dir / "ole.docx"
    _docx_with_object(path, "png")
    strict = pipeline.run(settings)
    assert not strict["ok"] and strict["snapshot_id"] is None
    assert strict["statistics"]["images"] == 1
    warn = replace(settings, parsers={"docx": {"embedded_object_policy": "warn"}})
    assert pipeline.run(warn, plan=True)["sources"][0]["status"] == "process"
    accepted = pipeline.run(warn)
    assert accepted["ok"] and accepted["sources"][0]["content_incomplete"]
    assert accepted["statistics"]["unprocessed_objects_count"] == 1
    assert accepted["statistics"]["api_calls"] == 0
    assert accepted["statistics"]["images"] == 1
    assert pipeline.run(warn)["sources"][0]["status"] == "skipped"
    metadata, = publish.active_documents(warn.output_dir, accepted["snapshot_id"])
    assert metadata["embedded_objects_count"] == metadata["unprocessed_objects_count"] == 1
    assert metadata["content_incomplete"] is True
    assert pipeline.run(settings, plan=True)["sources"][0]["status"] == "process"


def _wrap_control(nodes):
    first = nodes[0]
    control = OxmlElement("w:sdt")
    content = OxmlElement("w:sdtContent")
    first.addprevious(control)
    control.append(OxmlElement("w:sdtPr"))
    control.append(content)
    for node in nodes:
        content.append(node)


def test_word_content_controls_cached_fields_table_and_unknown_body(tmp_path):
    document = Document()
    document.add_heading("虚构工艺", 1)
    bookmark = OxmlElement("w:bookmarkStart")
    bookmark.set(qn("w:id"), "1")
    bookmark.set(qn("w:name"), "layoutBookmark")
    document.element.body.insert(1, bookmark)
    paragraph = document.add_paragraph("开始 ")
    run = paragraph.add_run("控件内正文 ")
    _wrap_control([run._r])
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), " DOCPROPERTY Ignored ")
    paragraph._p.append(field)
    field.append(paragraph.add_run("保存的域值")._r)
    document.add_paragraph("污水处理装置出水标准")
    table = document.add_table(rows=2, cols=1)
    table.cell(0, 0).text = "项目"
    cell = table.cell(1, 0)
    cell.text = "记录 P-0O1"
    _wrap_control([cell.paragraphs[0]._p])
    _object(document, cell.add_paragraph("表格内文字"), preview=None)
    _wrap_control([paragraph._p, table._tbl.getprevious(), table._tbl])
    unknown = parse_xml('<x:unknown xmlns:x="urn:synthetic:test"/>')
    document.element.body.insert(-1, unknown)
    revision = OxmlElement("w:del")
    revision.set(qn("w:id"), "2")
    text = OxmlElement("w:delText")
    text.text = "删除文字不能进入语料"
    revision.append(text)
    document.add_paragraph("有效正文")._p.append(revision)
    path = tmp_path / "controls.docx"
    document.save(path)

    result = parse(path, {"tables": {"1": {"header_rows": 1}}, "embedded_object_policy": "warn"})
    assert [block.kind for block in result.blocks] == ["heading", "paragraph", "table", "paragraph"]
    assert result.blocks[1].text == "开始 控件内正文 保存的域值"
    table_data = result.blocks[2].table
    assert table_data["title"] == "污水处理装置出水标准"
    assert table_data["source"]["xml_path"] == [3, 2, 3]
    assert table_data["title_source"]["xml_path"] == [3, 2, 2]
    assert table_data["rows"][0][0]["text"] == "记录 P-0O1\n表格内文字"
    issue, = [issue for issue in result.issues if issue.code == "docx_body_element"]
    assert issue.location == {"kind": "docx", "block": 4, "xml_tag": "unknown", "xml_namespace": "urn:synthetic:test"}
    ole, = [issue for issue in result.issues if (issue.location or {}).get("embedded_object")]
    assert ole.location["table"] == 1 and ole.location["row"] == 2 and ole.location["cell_paragraph"] == 2
    assert any(issue.code == "docx_layout_skipped" and issue.location["count"] == 1 for issue in result.issues)
    assert any(issue.severity == "error" and issue.location.get("xml_tag") == "del" for issue in result.issues)
    assert result.blocks[-1].text == "有效正文"


def _processing_state(root):
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*")
            if path.is_file() and "diagnostics" not in path.relative_to(root).parts}


def test_diagnosis_filters_captures_safe_errors_and_never_changes_state(tmp_path, monkeypatch, capsys):
    documents = {"good.txt": {"doc_id": "GOOD", "approval_status": "approved"},
                 "broken.docx": {"doc_id": "BAD", "approval_status": "approved"},
                 "pending.txt": {"doc_id": "WAIT", "approval_status": "pending"}}
    settings = _settings(tmp_path, documents=documents)
    class FixedTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 1, 1, tzinfo=timezone.utc)

    # Runs within the same second must be sorted by completion, not the UUID suffix.
    uuids = iter([UUID(int=2**128 - 1), UUID(int=0)])
    monkeypatch.setattr(pipeline, "datetime", FixedTime)
    monkeypatch.setattr(pipeline, "uuid4", lambda: next(uuids))
    raw = settings.raw_dir
    (raw / "good.txt").write_text("虚构正文", encoding="utf-8")
    (raw / "pending.txt").write_text("待审正文", encoding="utf-8")
    assert pipeline.run(settings)["ok"]
    source = BytesIO()
    Document().save(source)
    with ZipFile(source) as original, ZipFile(raw / "broken.docx", "w") as archive:
        for name in original.namelist():
            if name != "word/document.xml":
                archive.writestr(name, original.read(name))
    assert not pipeline.run(settings)["ok"]
    before = _processing_state(settings.output_dir)

    def forbidden(*args, **kwargs):
        pytest.fail("diagnose calls no model or OCR backend")

    monkeypatch.setattr("src.ingest.multimodal.VisionClient.from_environment", forbidden)
    monkeypatch.setattr("src.ingest.multimodal.build_ocr", forbidden)
    settings = replace(settings, multimodal={"enabled": True, "mode": "auto", "ocr": {"enabled": True},
                                             "vlm": {"enabled": True}, "auto": {"vlm_fallback": True}})
    report = diagnose(settings, failed_only=True)
    bad, = report["sources"]
    issue, = bad["issues"]
    assert bad["doc_id"] == "BAD"
    assert issue["exception_type"] == "KeyError"
    assert issue["exception_message"] == "Missing package member word/document.xml."
    assert issue["processing_stage"] == "open_package"
    assert "debug_traces" not in bad
    debug = diagnose(settings, doc_ids=["BAD"], debug=True)["sources"][0]["debug_traces"][0]
    assert "Traceback" in debug["traceback"]
    assert "word/document.xml" in debug["traceback"]
    assert set(record["doc_id"] for record in diagnose(settings)["sources"]) == {"BAD", "GOOD"}
    assert diagnose(settings, doc_ids=["WAIT"])["issues"][0]["error_code"] == "DOCUMENT_NOT_APPROVED_OR_FOUND"
    assert _processing_state(settings.output_dir) == before

    config = tmp_path / "audit.toml"
    config.write_text('''[ingestion]
raw_dir = "raw"
output_dir = "output"
[documents."good.txt"]
doc_id = "GOOD"
approval_status = "approved"
''', encoding="utf-8")
    assert main(["diagnose", "--config", str(config), "--doc-id", "GOOD"]) == 0
    assert "诊断报告" in capsys.readouterr().out


def test_diagnosis_preserves_xlsx_cell_and_pdf_page_locations(tmp_path):
    from openpyxl import Workbook
    from reportlab.pdfgen.canvas import Canvas

    settings = _settings(tmp_path)
    book = Workbook()
    book.active.append(["项目", "结果"])
    book.active.append(["虚构指标", "=1+2"])
    book.save(settings.raw_dir / "formula.xlsx")
    pdf = Canvas(str(settings.raw_dir / "scan.pdf"))
    pdf.drawInlineImage(Image.open(_png()), 0, 0, width=500, height=800)
    pdf.save()
    report = diagnose(settings)
    items = [item for source in report["sources"] for item in source["issues"]]
    assert any(item["parser"] == "xlsx" and item["location"].get("cell") == "B2" for item in items)
    assert any(item["error_code"] == "pdf_ocr_required" and item["location"]["page"] == 1
               and item["location"]["needs_ocr"] and not item["location"]["has_native_text"] for item in items)


def test_overflow_diagnosis_reports_word_table_counts_and_debug_preview(tmp_path, capsys):
    settings = _settings(tmp_path, parsers={"docx": {"tables": {"1": {"header_rows": 2}}}})
    (settings.raw_dir / "reference.txt").write_text("已发布的虚构正文。", encoding="utf-8")
    assert pipeline.run(settings)["ok"]

    path = settings.raw_dir / "procedure.docx"
    document = Document()
    document.add_heading("工艺说明", 1)
    document.add_paragraph("限值如下：")
    table = document.add_table(rows=3, cols=2)
    rows = [("一级", "限值"), ("名称", "浓度"), ("模拟值", "正文片段" * 60 + "≤ 12 mg/L")]
    for row, texts in zip(table.rows, rows):
        for cell, value in zip(row.cells, texts):
            cell.text = value
    document.add_paragraph("注：仅用作合成数据。")
    document.save(path)
    original = path.read_bytes()
    settings = replace(settings, chunking={"target_chars": 100, "max_chars": 250})
    formal = pipeline.run(settings)
    assert not formal["ok"] and formal["snapshot_id"] is None
    before = _processing_state(settings.output_dir)

    diagnostic = diagnose(settings, failed_only=True)
    record, = diagnostic["sources"]
    issue, = [item for item in record["issues"] if item["error_code"] == "ATOMIC_CHUNK_TOO_LONG"]
    location = issue["location"]
    header = "一级 | 限值\n名称 | 浓度"
    body = f"模拟值 | {rows[-1][1]}"
    rendered = f"工艺说明\n\n限值如下：\n工艺说明\n{header}\n{body}\n注：仅用作合成数据。"
    assert issue["processing_stage"] == "chunking"
    assert location["actual_chars"] == len(rendered) > location["max_chars"] == 250
    assert location["heading_path"] == ["工艺说明"] and location["content_type"] == "table"
    assert location["table_char_counts"] == {
        "header_chars": len(header),
        "data_row_chars": len(body),
        "repeated_context_chars": len(rendered) - len(header) - len(body),
    }
    assert {(span["table"], span["row"]) for span in location["source_spans"] if "row" in span} == {
        (1, 1), (1, 2), (1, 3),
    }
    assert {span["paragraph"] for span in location["source_spans"] if "paragraph" in span} == {1, 2, 3}
    assert "preview" not in location
    assert "preview" not in str(formal)
    assert "正文片段" not in str(formal)
    assert "正文片段" not in str(diagnostic)

    config = tmp_path / "overflow.toml"
    config.write_text('''[ingestion]
raw_dir = "raw"
output_dir = "output"
approve_unlisted = true
[chunking]
target_chars = 100
max_chars = 250
[parsers.docx.tables."1"]
header_rows = 2
''', encoding="utf-8")
    assert main(["diagnose", "--config", str(config), "--failed-only", "--debug"]) == 1
    report_line = capsys.readouterr().out.splitlines()[-1]
    debug_report = publish.read_json(Path(report_line.removeprefix("诊断报告 ")))
    debug_issue, = [item for item in debug_report["sources"][0]["issues"]
                    if item["error_code"] == "ATOMIC_CHUNK_TOO_LONG"]
    assert debug_issue["location"] == {**location, "preview": rendered[:200]}
    assert _processing_state(settings.output_dir) == before
    assert path.read_bytes() == original


def _batch_settings(tmp_path):
    documents = {f"{name.lower()}.txt": {"doc_id": name, "approval_status": "approved"}
                 for name in ("OLD", "GOOD", "RETIRED")}
    documents["pending.txt"] = {"doc_id": "WAIT", "approval_status": "pending"}
    settings = _settings(tmp_path, documents=documents)
    for path in documents:
        (settings.raw_dir / path).write_text(f"虚构资料 {path}。", encoding="utf-8")
    return settings


def test_partial_publish_isolates_failed_versions_and_preserves_formal_snapshot(tmp_path):
    settings = _batch_settings(tmp_path)
    formal = pipeline.run(settings)
    assert formal["publication_status"] == "complete"
    root = settings.output_dir
    original = _processing_state(root / "snapshots" / formal["snapshot_id"])
    (settings.raw_dir / "old.txt").write_bytes(b"\x00badnewversion")
    settings.documents["retired.txt"]["approval_status"] = "withdrawn"
    report = pipeline.run(replace(settings, publish_policy="partial"))
    assert not report["ok"] and report["publication_status"] == "partial"
    assert publish.read_pointer(root) == formal["snapshot_id"]
    experimental = publish.read_pointer(root, experimental=True)
    assert experimental == report["snapshot_id"]
    manifest = publish.verified_snapshot(root, experimental, experimental=True)
    assert manifest["publication_status"] == "partial"
    assert manifest["publication"] == report["publication"] == {
        "channel": "experimental", "publication_status": "partial", "corpus_incomplete": True,
        "successful_files": 1, "failed_files": 1, "excluded_files": 1, "unapproved_files": 1,
        "failed_documents": [{"doc_id": "OLD", "reasons": ["text_binary_content"]}],
    }
    output = root / "snapshots" / experimental / "documents.jsonl"
    assert '"doc_id":"GOOD"' in output.read_text(encoding="utf-8")
    assert all(f'"doc_id":"{identity}"' not in output.read_text(encoding="utf-8") for identity in ("OLD", "WAIT", "RETIRED"))
    assert _processing_state(root / "snapshots" / formal["snapshot_id"]) == original
    assert publish.read_json(root / "SERVING_BLOCKED") == ["RETIRED"]
    assert pipeline.run(replace(settings, publish_policy="partial"))["snapshot_id"] == experimental
    with pytest.raises(ValueError, match="channel"):
        publish.verified_snapshot(root, experimental)


def test_partial_refuses_empty_duplicate_identity_and_invalid_relationships(tmp_path, monkeypatch):
    settings = _batch_settings(tmp_path)
    settings = replace(settings, publish_policy="partial")
    root = settings.output_dir
    settings.documents["good.txt"]["doc_id"] = "OLD"
    blocked = pipeline.run(settings)
    assert blocked["snapshot_id"] is None and blocked["issues"][0]["code"] == "DOCUMENT_ID_CONFLICT"
    settings.documents["good.txt"]["doc_id"] = "GOOD"
    validate = pipeline.validate_corpus

    def corrupted(documents, parents, children):
        return documents, parents, children, [Issue("PARENT_LINK", "Synthetic bad parent link")]

    monkeypatch.setattr(pipeline, "validate_corpus", corrupted)
    blocked = pipeline.run(settings)
    assert blocked["snapshot_id"] is None and blocked["issues"][0]["code"] == "EXPERIMENT_INTEGRITY_FAILED"
    monkeypatch.setattr(pipeline, "validate_corpus", validate)
    for config in settings.documents.values():
        config["approval_status"] = "pending"
    empty = pipeline.run(settings)
    assert empty["publication_status"] == "not_published" and empty["snapshot_id"] is None
    assert publish.read_pointer(root, experimental=True) is None


def test_partial_blocks_when_previous_experiment_is_corrupt(tmp_path):
    settings = _settings(tmp_path, policy="partial")
    (settings.raw_dir / "good.txt").write_text("合成正文", encoding="utf-8")
    initial = pipeline.run(settings)
    assert initial["ok"] and initial["publication_status"] == "complete"
    snapshot_id = initial["snapshot_id"]
    root = settings.output_dir
    file = root / "snapshots" / snapshot_id / "documents.jsonl"
    file.write_text("{}", encoding="utf-8")
    retry = pipeline.run(settings)
    assert retry["publication_status"] == "not_published" and retry["issues"][0]["code"] == "RUN_FAILED"
    assert publish.read_pointer(root, experimental=True) == snapshot_id
    assert publish.read_pointer(root) is None


def test_real_word_merges_compact_repeated_values_but_keep_protected_rows(tmp_path):
    settings = _settings(tmp_path, parsers={"docx": {"tables": {"1": {"header_rows": 1}}}})
    settings = replace(settings, chunking={"target_chars": 850, "max_chars": 3000, "table_rows": 18})
    path = settings.raw_dir / "controls.docx"
    document = Document()
    document.add_heading("设备控制", 1)
    table = document.add_table(rows=4, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "适用范围", "操作记录"
    table.cell(1, 0).merge(table.cell(2, 0)).text = "适用记录" * 460
    table.cell(1, 1).text, table.cell(2, 1).text = "记录 A", "记录 B"
    table.cell(3, 0).text, table.cell(3, 1).text = "单独一行", "记录 C"
    document.save(path)

    accepted = pipeline.run(settings)
    assert accepted["ok"]
    root = settings.output_dir / "snapshots" / accepted["snapshot_id"]
    children = [json.loads(line) for line in (root / "child_chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    protected, ordinary = children
    assert len(protected["page_content"]) <= 3000
    assert protected["page_content"].count("适用记录" * 460) == 1
    assert "（合并自第2行第1列）" in protected["page_content"]
    assert protected["table"]["rows"][1][0]["merged_from"]["row"] == 2
    assert protected["table"]["rows"][1][0]["text"] == "适用记录" * 460
    assert [child["table"]["first_body_row"] for child in children] == [1, 3]
    assert "适用范围 | 操作记录" in ordinary["page_content"]

    # A long unrelated cell can still overflow the irreducible merged group.
    table.cell(2, 1).text = "需原样保留的长单元格" * 140
    table.cell(3, 1).text = "独立原始行" * 650
    document.save(path)
    checks = diagnose(settings)["sources"][0]["issues"]
    overflows = [item["location"] for item in checks if item["error_code"] == "ATOMIC_CHUNK_TOO_LONG"]
    merged, single = overflows
    assert merged["table_source"]["table"] == 1 and merged["table_overflow_reason"] == "protected_row_group"
    assert [(row["row"], row["body_row"]) for row in merged["table_rows"]] == [(2, 1), (3, 2)]
    assert merged["table_rows"][1]["merged_fill_saved_chars"] > 1700
    assert merged["protected_row_groups"] == [{
        "body_row_start": 1, "body_row_end": 2, "row_start": 2, "row_end": 3,
        "reasons": ["no_split_before_rows", "vertical_merged_cells"],
    }]
    assert single["table_overflow_reason"] == "single_data_row"
    assert single["table_rows"][0]["row"] == 4 and single["table_rows"][0]["actual_chars"] > 3000
    assert single["protected_row_groups"] == []
    assert publish.read_pointer(settings.output_dir) == accepted["snapshot_id"]


def test_chunking_revision_invalidates_old_processing_cache(tmp_path, monkeypatch):
    settings = _settings(tmp_path)
    (settings.raw_dir / "example.txt").write_text("虚构段落。", encoding="utf-8")
    initial = pipeline.run(settings)
    assert initial["ok"] and pipeline.run(settings)["sources"][0]["status"] == "skipped"
    monkeypatch.setattr(pipeline, "CHUNKING_REVISION", pipeline.CHUNKING_REVISION + 1)
    assert pipeline.run(settings, plan=True)["sources"][0]["status"] == "process"
    rebuilt = pipeline.run(settings)
    assert rebuilt["ok"] and rebuilt["sources"][0]["status"] == "processed"
    assert rebuilt["snapshot_id"] != initial["snapshot_id"]
    assert publish.verified_snapshot(settings.output_dir, initial["snapshot_id"])
