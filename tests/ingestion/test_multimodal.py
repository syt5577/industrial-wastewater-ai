"""Synthetic parsing, review, permissions, transport and incremental ingestion tests."""

import json
from pathlib import Path
import urllib.error

import pytest

from scripts.generate_multimodal_samples import generate
from src.ingest.config import load_settings
from src.ingest.multimodal import ImageProcessor, load_multimodal
from src.ingest.parsers import parse
from src.ingest.parsers.pdf import OCRPage, TesseractOCR
from src.ingest.pipeline import run
from src.ingest.publish import read_pointer
from src.ingest.vision import VisionClient, VisionFailure, validate_result
from src.loader import IngestionUnavailableError, _chunk_fields


@pytest.fixture
def samples(tmp_path):
    raw = tmp_path / "raw"
    generate(raw)
    return raw


def config(root, mode, doc, extra="", *, external=False):
    target = root / "settings.toml"
    target.write_text(f'''
[ingestion]
raw_dir = "raw"
output_dir = "output"

[documents."{doc}"]
approval_status = "approved"

[documents."{doc}".metadata]
external_api_approved = {str(external).lower()}

[multimodal]
enabled = true
mode = "{mode}"
{extra}
''', encoding="utf-8")
    return load_settings(target)


def rows(root, snapshot, kind):
    filename = {"children": "child_chunks.jsonl", "parents": "parent_chunks.jsonl"}[kind]
    return [json.loads(line) for line in
            (root / "snapshots" / snapshot / filename).read_text(encoding="utf-8").splitlines()]


def ocr_mock(monkeypatch, text="COD ≤ 120 mg/L"):
    monkeypatch.setattr(TesseractOCR, "recognize_png", lambda self, data: OCRPage(text, 0.96))


def result():
    return {"image_type": "process_flow", "title": "合成流程", "original_text": "DEMO inlet",
            "description": "观察到进水与采样节点。", "entities": ["进水", "采样"], "relationships": [],
            "parameters": [], "uncertain_items": [], "needs_review": True}


def env(monkeypatch):
    monkeypatch.setenv("VLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("VLM_MODEL", "fictional-model")
    monkeypatch.delenv("VLM_API_KEY", raising=False)


def test_docx_body_table_context_and_strict_compatibility(samples):
    assert parse(samples / "text.docx", {}).issues == []
    assert any(x.code == "docx_image_without_text" and x.severity == "error"
               for x in parse(samples / "mixed.docx", {}).issues)
    word = parse(samples / "mixed.docx", {}, collect_images=True)
    assert word.images[0].heading_path == ("虚构污水站演练规程",)
    assert word.images[0].source["paragraph"] == 3
    assert any("下文" in line for line in word.images[0].context)
    table = parse(samples / "table_image.docx", {}, collect_images=True)
    assert any(block.table for block in table.blocks)
    assert table.images[0].source["row"] == 2
    assert table.images[0].source["col"] == 2
    assert table.images[0].data == word.images[0].data
    assert parse(samples / "image_only.docx", {}, collect_images=True).images


def test_native_scanned_and_mixed_pdf(samples):
    native = parse(samples / "native.pdf", {}, collect_images=True)
    scan = parse(samples / "scanned.pdf", {}, collect_images=True)
    mixed = parse(samples / "mixed.pdf", {}, collect_images=True)
    assert native.blocks and not native.images
    assert not scan.blocks and scan.images[0].source["layout"] == "scan"
    assert mixed.blocks and mixed.images[0].source["layout"] == "mixed"
    assert mixed.images[0].source["page"] == 1 and len(mixed.images[0].source["bbox"]) == 4


def test_warn_publishes_native_partial_and_strict_blocks(samples):
    directory = samples.parent
    strict = config(directory, "strict", "mixed.docx")
    assert not run(strict)["ok"]
    settings = config(directory, "warn", "mixed.docx")
    report = run(settings)
    assert report["ok"] and report["statistics"]["unprocessed_images"] == 1
    published = rows(settings.output_dir, report["snapshot_id"], "children")
    assert all(row["metadata"]["content_incomplete"] for row in published)
    assert {row["metadata"]["content_type"] for row in published} == {"text"}


def test_review_cache_publish_and_revoke(samples, monkeypatch):
    ocr_mock(monkeypatch)
    directory = samples.parent
    extra = '[multimodal.ocr]\nenabled = true\n'
    settings = config(directory, "ocr", "mixed.docx", extra)
    pending = run(settings)
    image = next(row["images"][0] for row in pending["sources"] if row.get("images"))
    assert pending["statistics"]["pending_review_images"] == 1
    assert "COD ≤ 120" not in json.dumps(rows(settings.output_dir, pending["snapshot_id"], "parents"), ensure_ascii=False)
    approval = f'[multimodal.review.approved]\n"{image["image_id"]}" = "{image["review_digest"]}"\n'
    approved = run(config(directory, "ocr", "mixed.docx", extra + approval))
    assert approved["statistics"]["image_cache_hits"] == 1
    children = rows(settings.output_dir, approved["snapshot_id"], "children")
    child = next(row for row in children if row["metadata"]["content_type"] == "image")
    assert child["metadata"]["review_status"] == "approved" and "COD ≤ 120" in child["page_content"]
    parents = rows(settings.output_dir, approved["snapshot_id"], "parents")
    assert any(row["metadata"]["parent_id"] == child["metadata"]["parent_id"] for row in parents)
    assert run(config(directory, "ocr", "mixed.docx", extra + approval))["counts"]["skipped"] == 1
    revoked = run(settings)
    assert all(row["metadata"]["content_type"] != "image"
               for row in rows(settings.output_dir, revoked["snapshot_id"], "children"))


def test_image_only_waits_for_review_and_ocr_failure_is_reported(samples, monkeypatch):
    config_ocr = '[multimodal.ocr]\nenabled = true\n'
    ocr_mock(monkeypatch)
    settings = config(samples.parent, "ocr", "image_only.docx", config_ocr)
    pending = run(settings)
    assert not pending["ok"] and read_pointer(settings.output_dir) is None
    entry = next(source["images"][0] for source in pending["sources"] if source.get("images"))
    approval = f'[multimodal.review.approved]\n"{entry["image_id"]}" = "{entry["review_digest"]}"'
    assert run(config(samples.parent, "ocr", "image_only.docx", config_ocr + approval))["ok"]
    ocr_mock(monkeypatch, "")
    settings = config(samples.parent, "ocr", "scanned.pdf", config_ocr)
    failed = run(settings)
    assert any(issue["code"] == "IMAGE_OCR_UNRELIABLE"
               for source in failed["sources"] for issue in source["issues"])


def test_duplicate_vision_cache_and_denied_consent(samples, monkeypatch):
    env(monkeypatch)
    calls = []
    monkeypatch.setattr(VisionClient, "recognize", lambda self, png, context: (calls.append(png) or result(), None))
    # Same bytes and context at both adjacent drawing occurrences.
    extra = '[multimodal.vlm]\nenabled = true\n'
    settings = config(samples.parent, "vlm", "diagram.docx", extra, external=True)
    report = run(settings)
    assert report["statistics"]["images"] == 2 and report["statistics"]["api_calls"] == 1
    assert report["statistics"]["total_tokens"] is None
    assets = next(source["images"] for source in report["sources"] if source.get("images"))
    assert assets[0]["image_hash"] == assets[1]["image_hash"] and assets[0]["image_id"] != assets[1]["image_id"]
    denied = run(config(samples.parent, "vlm", "diagram.docx", extra))
    assert len(calls) == 1 and denied["statistics"]["image_cache_hits"] == 0
    assert any(issue["code"] == "IMAGE_EXTERNAL_NOT_APPROVED"
               for source in denied["sources"] for issue in source["issues"])


def test_api_timeout_and_invalid_json_no_real_request(monkeypatch):
    class Opener:
        def open(self, request, timeout):
            raise urllib.error.URLError(TimeoutError())
    monkeypatch.setattr("src.ingest.vision.build_opener", lambda *handlers: Opener())
    client = VisionClient("https://example.invalid/v1/chat/completions", "fictional", 1, "external")
    with pytest.raises(VisionFailure, match="VLM_TRANSPORT_ERROR") as error:
        client.recognize(b"test", ())
    assert error.value.retryable
    with pytest.raises(ValueError, match="schema"):
        validate_result({"image_type": "process_flow"})
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def read(self, *_):
            return b'{"choices":[{"message":{"content":"not JSON"}}]}'
    monkeypatch.setattr("src.ingest.vision.build_opener", lambda *handlers:
                        type("Fake", (), {"open": lambda self, *a, **kw: Response()})())
    with pytest.raises(VisionFailure, match="VLM_INVALID_RESPONSE"):
        client.recognize(b"test", ())


def test_snapshot_loader_rejects_pending_images_in_parent_and_child():
    pending = {"page_content": "未经复核的数值", "metadata": {
        "content_type": "image", "parent_id": "parent", "review_status": "pending",
    }}
    for name in ("parent_chunks.jsonl", "child_chunks.jsonl"):
        with pytest.raises(IngestionUnavailableError, match="未复核"):
            _chunk_fields(pending, name)


def test_auto_routes_to_opt_in_vlm_and_prompt_version_invalidates(samples, monkeypatch):
    env(monkeypatch)
    ocr_mock(monkeypatch, "123")
    monkeypatch.setattr(VisionClient, "recognize", lambda self, png, context: (result(), 12))
    options = load_multimodal({
        "enabled": True, "mode": "auto", "ocr": {"enabled": True}, "vlm": {"enabled": True},
        "auto": {"vlm_fallback": True},
    })
    processor = ImageProcessor(options, samples.parent / "output")
    assert processor.vision is not None
    from src.ingest.models import SourceFile
    source = SourceFile(samples / "mixed.docx", "mixed.docx", "DEMO", "abc", {"external_api_approved": True})
    assets = parse(source.path, {}, collect_images=True).images
    _, images, _ = processor.process(source, assets)
    assert images[0]["extraction_method"] == "vlm" and processor.stats["token_total"] == 12
    monkeypatch.setattr("src.ingest.multimodal.PROMPT_VERSION", "test-next-prompt")
    next_processor = ImageProcessor(options, samples.parent / "output")
    next_processor.process(source, assets)
    assert next_processor.stats["api_calls"] == 1


def test_review_token_bound_to_revision_even_when_image_cache_is_reused(samples, monkeypatch):
    from docx import Document

    ocr_mock(monkeypatch)
    base = '[multimodal.ocr]\nenabled = true\n'
    settings = config(samples.parent, "ocr", "mixed.docx", base)
    old = run(settings)
    entry = next(row["images"][0] for row in old["sources"] if row.get("images"))
    approval = f'[multimodal.review.approved]\n"{entry["image_id"]}" = "{entry["review_digest"]}"\n'
    approved_settings = config(samples.parent, "ocr", "mixed.docx", base + approval)
    assert run(approved_settings)["ok"]
    word = Document(samples / "mixed.docx")
    word.add_paragraph("附录演练记录。")
    word.save(samples / "mixed.docx")
    changed = run(approved_settings)
    latest = next(row["images"][0] for row in changed["sources"] if row.get("images"))
    assert changed["statistics"]["image_cache_hits"] == 1
    assert latest["image_id"] == entry["image_id"] and latest["review_digest"] != entry["review_digest"]
    assert latest["review_status"] == "pending"
    assert all(row["metadata"]["content_type"] != "image"
               for row in rows(settings.output_dir, changed["snapshot_id"], "children"))


def test_unextractable_word_drawing_is_reported_at_its_location(samples):
    from docx import Document

    path = samples / "mixed.docx"
    doc = Document(path)
    graphic = next(node for node in doc.element.iter() if node.tag.endswith("}graphicData"))
    graphic.set("uri", "http://schemas.openxmlformats.org/drawingml/2006/diagram")
    doc.save(path)
    report = run(config(samples.parent, "warn", path.name))
    source = next(row for row in report["sources"] if row.get("images"))
    assert source["images"][0]["image_hash"] is None
    issue = next(issue for issue in source["issues"] if issue["code"] == "IMAGE_UNSUPPORTED_DRAWING")
    assert issue["location"]["paragraph"] == 3 and report["ok"]


def test_retry_budget_and_unknown_usage(samples, monkeypatch):
    env(monkeypatch)
    calls = []
    def recognize(self, png, context):
        calls.append(1)
        if len(calls) == 1:
            raise VisionFailure("VLM_TRANSPORT_ERROR", retryable=True)
        return result(), 17
    monkeypatch.setattr(VisionClient, "recognize", recognize)
    monkeypatch.setattr("src.ingest.multimodal.sleep", lambda seconds: None)
    setup = '[multimodal.vlm]\nenabled = true\nmax_retries = 1\n'
    report = run(config(samples.parent, "vlm", "mixed.docx", setup, external=True))
    assert report["statistics"]["api_calls"] == 2
    assert report["statistics"]["known_tokens"] == 17
    assert report["statistics"]["total_tokens"] is None
