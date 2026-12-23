"""Offline, read-only diagnosis of approved ingestion sources."""

from collections import Counter
from dataclasses import asdict
from datetime import date, datetime, timezone
from uuid import uuid4

from . import publish
from .diagnostic_errors import capture_traces, exception_issue
from .inventory import discover
from .models import Issue
from .multimodal import ImageProcessor, load_multimodal
from .normalize import active_on, normalize_source
from .pipeline import _parser_profile, _process, _registry


ACTIONS = {
    "docx_body_element": "检查指定块的 XML 标签和命名空间，确认是否是正文容器或修订。",
    "docx_cell_element": "检查表格单元格内的 XML 结构与受影响内容。",
    "docx_unsupported_content": "核对原文位置与对象类型。若为 OLE，可评估 warn 策略；修订和公式仍需原件复核。",
    "docx_table_header_invalid": "确认原表有效数据行数，再为对应表配置 header_rows。",
    "docx_read_failed": "用 Word 或 WPS 打开并检查文件能否另存为有效 DOCX。必要时在本地用 --debug 检查包组件。",
    "xlsx_read_failed": "确认文件为可打开的 XLSX；如仍失败，在本地用 --debug 检查工作簿组件。",
    "xlsx_disjoint_rows": "核对工作表空白分隔区域，必要时显式配置表格范围。",
    "xlsx_formula_cache_unverified": "复核源表公式和值后，按现有流程登记缓存批准。",
    "pdf_ocr_required": "核对该页是否为扫描件，在获准的本地流程中识别并复核。",
    "pdf_empty_page": "检查页面是否为空白，或只有图片和矢量文字。",
    "IMAGE_DIAGNOSIS_SKIPPED": "诊断未运行图像识别。到正式处理报告核对图片审批和识别结果。",
    "NO_PREVIOUS_RUN": "运行一次正式入库，或去掉 --failed-only 直接诊断当前文档。",
    "DOCUMENT_NOT_APPROVED_OR_FOUND": "核对文档编号、路径与配置中的批准状态。",
    "ATOMIC_CHUNK_TOO_LONG": "核对受保护的行或段落及当前切片长度上限。",
}

# Keep locators and structural identifiers. Overflow has its own reporting fields.
LOCATION_FIELDS = {
    "kind", "block", "paragraph", "table", "row", "col", "row_start", "row_end", "cell_paragraph",
    "xml_namespace", "xml_tag", "xml_path", "cell_xml_path", "embedded_object", "objects", "preview_status",
    "has_preview", "previews", "relationship_id", "sheet", "range", "cell", "page", "bbox", "has_native_text",
    "needs_ocr", "text_box", "line_start", "line_end", "source_relpath", "doc_id", "count", "header_rows", "rows",
    "source_anchor", "chunk_id", "path", "paths", "inventory_path",
}
OVERFLOW_FIELDS = {
    "actual_chars", "max_chars", "content_type", "heading_path", "table_char_counts",
    "table_source", "table_rows", "protected_row_groups", "table_overflow_reason",
}
SPAN_FIELDS = LOCATION_FIELDS | {
    "block_char_start", "block_char_end", "numbering", "note_kind", "note_id",
    "image", "image_id", "drawing", "extraction_method", "paragraph_index", "table_index",
}


def _span_location(span):
    return {field: span[field] for field in SPAN_FIELDS & span.keys()} if span is not None else None


def _item(issue, source=None, *, debug=False):
    raw = issue["location"] or {}
    code = issue["code"]
    location = {field: raw[field] for field in LOCATION_FIELDS & raw.keys()}
    if code == "ATOMIC_CHUNK_TOO_LONG":
        location.update({field: raw[field] for field in OVERFLOW_FIELDS & raw.keys()})
        if "source_span" in raw:
            location["source_span"] = _span_location(raw["source_span"])
        if "source_spans" in raw:
            location["source_spans"] = [_span_location(span) for span in raw["source_spans"]]
        if debug and "preview" in raw:
            location["preview"] = raw["preview"]
    return {
        "doc_id": source.doc_id if source else raw.get("doc_id"),
        "source_relpath": source.relative_path if source else raw.get("source_relpath") or raw.get("path"),
        "parser": source.path.suffix.lower()[1:] if source else None,
        "processing_stage": issue.get("processing_stage") or raw.get("processing_stage") or
        ("parse" if source else "discovery"),
        "error_code": code, "severity": issue["severity"],
        "exception_type": raw.get("exception_type"), "exception_message": raw.get("exception_message"),
        "xml_tag": raw.get("xml_tag"), "location": location,
        "suggested_action": ACTIONS.get(code, "检查所列源文件位置和当前解析配置，必要时用 --debug 定位异常。"),
    }


def _last_failed(root):
    latest = max(
        root.glob("runs/*/processing_report.json"),
        key=lambda report: (report.parent.name.split("-", 1)[0], report.stat().st_mtime_ns),
        default=None,
    )
    if latest is None:
        return None
    previous = publish.read_json(latest)
    return {row["doc_id"] for row in previous["sources"] if row["status"] == "failed"}


def _diagnose_source(source, settings, images, debug):
    stage = "normalize"
    with capture_traces(debug) as traces:
        try:
            source = normalize_source(source)
            if not active_on(source, date.today()):
                return {"doc_id": source.doc_id, "source_relpath": source.relative_path,
                        "status": "not_effective", "issues": []}
            stage = "process_source"
            profile, _ = _parser_profile(source, settings)
            # No backend or formal cache. The diagnostic flag prevents image processing and review writes.
            payload = _process(source, settings, profile, "diagnostic", None, images, diagnostic=True,
                               diagnostic_debug=debug)
            issues = [_item(issue, source, debug=debug) for issue in payload["issues"]]
        except (OSError, KeyError, IndexError, ValueError, RuntimeError, TypeError) as exc:
            issues = [_item(asdict(exception_issue("SOURCE_PROCESSING", exc, stage)), source)]
    return {"doc_id": source.doc_id, "source_relpath": source.relative_path,
            "status": "failed" if any(item["severity"] == "error" for item in issues) else "checked",
            "issues": issues, **({"debug_traces": traces} if debug else {})}


def diagnose(settings, *, doc_ids=(), failed_only=False, debug=False):
    root = settings.output_dir
    issues, records = [], []
    with capture_traces(debug) as traces:
        try:
            snapshot = publish.read_pointer(root)
            prior = _registry(root, publish.active_documents(root, snapshot))
            sources, discovery = discover(settings.raw_dir, settings.inventory_path, settings.documents, prior,
                                          approve_unlisted=settings.approve_unlisted)
            issues.extend(_item(asdict(issue)) for issue in discovery)
            selected = set(doc_ids)
            if failed_only:
                failed = _last_failed(root)
                if failed is None:
                    issues.append(_item(asdict(Issue("NO_PREVIOUS_RUN", "No processing report exists."))))
                selected = (selected & (failed or set())) if selected else (failed or set())
            approved = {source.doc_id for source in sources if source.approval_status == "approved"}
            for doc_id in sorted(set(doc_ids) - approved):
                issues.append(_item(asdict(Issue("DOCUMENT_NOT_APPROVED_OR_FOUND", "No approved source was found.",
                                                 location={"doc_id": doc_id}))))
            options = load_multimodal(settings.multimodal)
            options["ocr"]["enabled"] = options["vlm"]["enabled"] = options["extract_images"] = False
            images = ImageProcessor(options, root)
            for source in sorted(sources, key=lambda item: item.doc_id):
                if source.approval_status == "approved" and (
                    not (doc_ids or failed_only) or source.doc_id in selected
                ):
                    records.append(_diagnose_source(source, settings, images, debug))
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
            issues.append(_item(asdict(exception_issue("DIAGNOSIS_FAILED", exc, "discovery"))))

    now = datetime.now(timezone.utc)
    report_path = root / "diagnostics" / f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:12]}.json"
    all_issues = [*issues, *(item for record in records for item in record["issues"])]
    failed_count = sum(record["status"] == "failed" for record in records)
    code_counts = dict(Counter(item["error_code"] for item in all_issues))
    status_counts = dict(Counter(record["status"] for record in records))
    summary = [f"已选择 {len(records)} 份获批文档，{failed_count} 份出现阻断错误。"]
    if failed_only and not records and not issues:
        summary.append("上次运行没有仍获批且符合筛选条件的失败文档。")
    if code_counts:
        summary.append("按错误码统计：" + "，".join(f"{code} × {count}" for code, count in sorted(code_counts.items())))
    summary.extend(f'{item["error_code"]} {item["suggested_action"]}' for item in issues if item["severity"] == "error")
    summary.extend(f'{row["doc_id"]}（{row["source_relpath"]}）'
                   f' {sum(issue["severity"] == "error" for issue in row["issues"])} 条错误'
                   for row in records if row["status"] == "failed")
    report = {"mode": "diagnose", "started_at": now.isoformat(), "ok": not any(
        item["severity"] == "error" for item in all_issues),
        "summary": summary, "by_error_code": code_counts, "by_status": status_counts, "issues": issues,
        "sources": records, "api_calls": 0, "report_file": str(report_path),
        **({"debug_traces": traces} if debug else {}),
    }
    publish.write_json(report_path, report)
    return report
