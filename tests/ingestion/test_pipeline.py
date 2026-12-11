from pathlib import Path
import json

from src.ingest import pipeline, publish
from src.ingest.config import load_settings
from src.ingest.inventory import hash_file


def _workspace(tmp_path, *, approve_unlisted=True, archive=False, overrides=""):
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    output = tmp_path / "output"
    config = tmp_path / "ingest.toml"
    config.write_text(
        '\n'.join((
            '[ingestion]', 'raw_dir = "raw"', 'output_dir = "output"',
            f'approve_unlisted = {str(approve_unlisted).lower()}',
            f'archive_originals = {str(archive).lower()}', overrides,
        )),
        encoding="utf-8",
    )
    return raw, output, load_settings(config)


def _rows(output: Path, snapshot: str, filename: str):
    return [
        json.loads(line)
        for line in (output / "snapshots" / snapshot / filename).read_text(encoding="utf-8").splitlines()
    ]


def test_repeat_change_and_rename_keep_provenance(tmp_path, monkeypatch):
    raw, output, settings = _workspace(tmp_path, archive=True)
    source = raw / "接收规程.md"
    original = "# 水质接收\n\nCOD ≤ 60 mg/L，按进水口采样。\n".encode()
    source.write_bytes(original)
    assert pipeline.run(settings, plan=True)["counts"] == {"process": 1}
    assert not output.exists()

    first = pipeline.run(settings)
    assert first["ok"], first
    snapshot = first["snapshot_id"]
    doc = _rows(output, snapshot, "documents.jsonl")[0]["metadata"]
    child = _rows(output, snapshot, "child_chunks.jsonl")[0]
    assert child["metadata"]["source_spans"]
    assert "≤ 60 mg/L" in child["page_content"]
    assert source.read_bytes() == original
    assert (output / doc["archived_source_path"]).read_bytes() == original

    with monkeypatch.context() as patch:
        def unexpected_parse(*_args, **_kwargs):
            raise AssertionError("unchanged source should reuse its validated cache")

        patch.setattr(pipeline, "parse", unexpected_parse)
        second = pipeline.run(settings)
    assert second["counts"] == {"skipped": 1}
    assert second["snapshot_id"] == snapshot

    moved = raw / "接收规程-归档名.md"
    source.rename(moved)
    renamed = pipeline.run(settings)
    assert renamed["ok"], renamed
    renamed_doc = _rows(output, renamed["snapshot_id"], "documents.jsonl")[0]["metadata"]
    renamed_child = _rows(output, renamed["snapshot_id"], "child_chunks.jsonl")[0]["metadata"]
    assert renamed_doc["doc_id"] == doc["doc_id"]
    assert renamed_child["chunk_id"] == child["metadata"]["chunk_id"]
    assert renamed_doc["source_relpath"] == moved.name

    moved.write_text("# 水质接收\n\nCOD ≤ 75 mg/L，按进水口采样。", encoding="utf-8")
    revised = pipeline.run(settings)
    assert revised["ok"], revised
    revised_doc = _rows(output, revised["snapshot_id"], "documents.jsonl")[0]["metadata"]
    assert revised_doc["doc_id"] == doc["doc_id"]
    assert revised_doc["file_hash"] == hash_file(moved)
    assert revised_doc["revision_id"] != doc["revision_id"]
    assert publish.verified_snapshot(output, snapshot)
    assert (output / doc["archived_source_path"]).read_bytes() == original


def test_report_and_retry_keep_last_complete_snapshot(tmp_path, monkeypatch):
    raw, output, settings = _workspace(tmp_path)
    (raw / "approved.txt").write_text("现行资料。", encoding="utf-8")
    first = pipeline.run(settings)
    (raw / "new.txt").write_text("新资料。", encoding="utf-8")
    (raw / "incomplete.txt").touch()

    failed = pipeline.run(settings)
    assert not failed["ok"]
    assert failed["counts"] == {"failed": 1, "processed": 1, "skipped": 1}
    assert publish.read_pointer(output) == first["snapshot_id"]
    report = publish.read_json(Path(failed["report_file"]))
    assert any(issue["code"] == "EMPTY_FILE" for row in report["sources"] for issue in row["issues"])

    (raw / "incomplete.txt").write_text("补录后的资料。", encoding="utf-8")
    retried = pipeline.run(settings)
    assert retried["ok"]
    assert retried["counts"] == {"processed": 1, "skipped": 2}

    (raw / "incomplete.txt").write_text("再次修订。", encoding="utf-8")
    with monkeypatch.context() as patch:
        original_replace = publish._replace

        def fail_after_staging(path, value):
            if path.name == "CURRENT":
                raise OSError("simulated pointer announcement failure")
            original_replace(path, value)

        patch.setattr(publish, "_replace", fail_after_staging)
        interrupted = pipeline.run(settings)
    assert not interrupted["ok"]
    assert publish.read_pointer(output) == retried["snapshot_id"]
    assert pipeline.run(settings)["ok"]

def test_withdrawal_blocks_serving_until_a_safe_snapshot_exists(tmp_path):
    raw, output, settings = _workspace(
        tmp_path, approve_unlisted=False,
        overrides='[documents."old.txt"]\napproval_status = "approved"',
    )
    (raw / "old.txt").write_text("撤回前的资料。", encoding="utf-8")
    first = pipeline.run(settings)
    assert first["ok"], first

    (raw / "new.txt").touch()
    _, _, changes = _workspace(
        tmp_path, approve_unlisted=False,
        overrides='[documents."old.txt"]\napproval_status = "withdrawn"\n'
                  '[documents."new.txt"]\napproval_status = "approved"',
    )
    failed = pipeline.run(changes)
    assert not failed["ok"]
    assert (output / "SERVING_BLOCKED").is_file()
    assert publish.read_pointer(output) == first["snapshot_id"]

    (raw / "old.txt").unlink()
    (raw / "new.txt").write_text("现行资料。", encoding="utf-8")
    safe = pipeline.run(changes)
    assert safe["ok"], safe
    assert not (output / "SERVING_BLOCKED").exists()
    assert [r["metadata"]["source_file"] for r in _rows(output, safe["snapshot_id"], "child_chunks.jsonl")] == ["new.txt"]


def test_external_approval_must_be_present_in_current_policy(tmp_path):
    raw, output, settings = _workspace(
        tmp_path, approve_unlisted=False,
        overrides='[documents."demo.txt"]\napproval_status = "approved"\n'
                  '[documents."demo.txt".metadata]\nexternal_api_approved = true',
    )
    (raw / "demo.txt").write_text("测试正文。", encoding="utf-8")
    first = pipeline.run(settings)
    assert _rows(output, first["snapshot_id"], "documents.jsonl")[0]["metadata"]["external_api_approved"]

    _, _, changes = _workspace(
        tmp_path, approve_unlisted=False,
        overrides='[documents."demo.txt"]\napproval_status = "approved"',
    )
    second = pipeline.run(changes)
    assert second["ok"], second
    assert not _rows(output, second["snapshot_id"], "documents.jsonl")[0]["metadata"]["external_api_approved"]
