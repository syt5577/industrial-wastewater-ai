from dataclasses import replace
from pathlib import Path

from src.ingest.chunking import make_chunks
from src.ingest.models import ParsedBlock, SourceFile


def _source(**metadata):
    return SourceFile(Path("试点.md"), "试点.md", "F002", "a" * 64, metadata)


def _block(text, line, heading=(), kind="paragraph"):
    return ParsedBlock(kind, text, heading, ({"kind": "text", "line_start": line, "line_end": line},))


def test_workflow_siblings_keep_trigger_steps_and_recovery_together():
    workflow = ("运行规程", "异常处置")
    blocks = [_block("异常处置", 1, workflow, "heading")]
    for title, text in [
        ("触发条件", "待测值超出有效范围时触发处置。"),
        ("处置步骤", "先核对采样点，再记录处理结果。"),
        ("恢复判据", "经批准并复核后恢复。"),
    ]:
        heading = (*workflow, title)
        blocks.extend([_block(title, len(blocks) + 1, heading, "heading"),
                       _block(text, len(blocks) + 2, heading)])

    parents, children, issues = make_chunks(_source(plant="示例厂"), blocks, {"target_chars": 24, "max_chars": 160})

    assert not issues
    child, = children
    assert all(text in child["page_content"] for text in ("示例厂", "触发条件", "处置步骤", "恢复判据"))
    assert child["metadata"]["parent_id"] == parents[0]["metadata"]["parent_id"]
    assert {span["line_start"] for span in child["metadata"]["source_spans"]} == set(range(1, 8))


def test_oversized_protected_section_reports_error_without_cutting():
    text = "仅在采样条件满足时，适用示例指标 ≤ 12.3 mg/L，例外以审批记录为准。"
    blocks = [_block(text, 4, ("采样条件",))]
    options = {"strategy": "fixed", "target_chars": 10, "max_chars": 3000,
               "profiles": {"general": {"max_chars": 22}}}

    _, children, issues = make_chunks(_source(), blocks, options)

    assert [issue.code for issue in issues] == ["ATOMIC_CHUNK_TOO_LONG"]
    assert children[0]["page_content"] == "采样条件\n\n" + text
    location = issues[0].location
    assert location == {
        "source_anchor": children[0]["metadata"]["source_anchor"],
        "source_span": {"kind": "text", "line_start": 4, "line_end": 4},
        "source_spans": [{"kind": "text", "line_start": 4, "line_end": 4}],
        "actual_chars": len("采样条件\n\n" + text),
        "max_chars": 22,
        "content_type": "text",
        "heading_path": ["采样条件"],
    }


def _cell(text, address, **extras):
    return {"text": text, "source": {"kind": "xlsx", "sheet": "抽检", "range": address}, **extras}


def test_table_row_groups_keep_merges_headers_notes_and_cell_evidence():
    source_span = {"kind": "xlsx", "sheet": "抽检", "range": "A1:B5"}
    footnote = _cell("仅用于试点样本。", "A5")
    table = {
        "title": "示例表",
        "source": source_span,
        "header_rows": [[_cell("项目", "A1"), _cell("实测（mg/L）", "B1")]],
        "rows": [
            [_cell("甲", "A2"), _cell("2.50", "B2", raw_value=2.5)],
            [_cell("甲", "A2"), _cell("3.50", "B3", raw_value=3.5)],
            [_cell("乙", "A4"), _cell("4.50", "B4", raw_value=4.5)],
        ],
        "notes": [footnote],
        "no_split_before_rows": [1],
    }
    block = ParsedBlock("table", "", (), (source_span,), table, True)

    parents, children, issues = make_chunks(_source(limit_basis="厂区工艺"), [block], {"table_rows": 1})

    assert not issues
    assert len(parents) == 1
    assert [len(child["table"]["rows"]) for child in children] == [2, 1]
    for child in children:
        assert "实测（mg/L）" in child["page_content"]
        assert "仅用于试点样本" in child["page_content"]
        assert "厂区工艺" in child["page_content"]
    assert children[0]["table"]["rows"][0][1]["raw_value"] == 2.5
    second_locations = {span["range"] for span in children[1]["metadata"]["source_spans"]}
    assert {"A1", "B1", "A4", "B4", "A5"} <= second_locations
    assert "B2" not in second_locations


def test_legacy_id_requires_matching_anchor_and_exact_content_hash():
    source = _source()
    original = [_block("保留此条说明。", 4)]
    first = make_chunks(source, original, {})
    assert first == make_chunks(source, original, {})
    metadata = first[1][0]["metadata"]
    legacy = replace(source, legacy_chunks={
        metadata["source_anchor"]: {"chunk_id": "F002_C016", "content_sha256": metadata["content_sha256"]},
    })

    _, children, issues = make_chunks(legacy, original, {})
    assert not issues
    assert children[0]["metadata"]["chunk_id"] == "F002_C016"
    _, changed, issues = make_chunks(legacy, [_block("已修改该说明。", 4)], {})
    assert changed[0]["metadata"]["chunk_id"] != "F002_C016"
    assert [issue.code for issue in issues] == ["LEGACY_CHUNK_CONTENT_CHANGED"]
    _, _, issues = make_chunks(legacy, [_block("保留此条说明。", 5)], {})
    assert [issue.code for issue in issues] == ["LEGACY_CHUNK_ANCHOR_MISSING"]


def test_profile_controls_ordinary_prose_and_preserves_original_offsets():
    source = _source(document_type="handbook")
    blocks = [_block("  前文结束。后文继续。  ", 2), _block("附加说明。", 3)]
    options = {"profiles": {"handbook": {"strategy": "fixed", "target_chars": 5, "max_chars": 10}}}

    _, children, issues = make_chunks(source, blocks, options)

    assert not issues
    assert [child["page_content"] for child in children] == ["前文结束。", "后文继续。", "附加说明。"]
    first_span = children[0]["metadata"]["source_spans"][0]
    assert (first_span["block_char_start"], first_span["block_char_end"]) == (2, 7)
