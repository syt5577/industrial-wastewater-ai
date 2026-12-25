"""SiliconFlow cross-encoder with a shallow, validated response contract."""

import math
import os
from time import sleep

import httpx

from src.loader import assert_documents_external_allowed


RERANK_URL = "https://api.siliconflow.cn/v1/rerank"
DOCUMENT_TYPES = {
    "contract": "合同协议", "sop": "工艺技术规程", "policy": "管理制度", "manual": "业务手册",
    "technical_regulation": "工艺技术规程", "process_standard": "工艺标准",
    "acceptance_standard": "接收标准", "discharge_standard": "排放标准",
    "water_quality_report": "水质检测报告", "contract_standard": "合同标准",
    "report": "报告", "general": "一般资料", "template": "模板", "technical_standard": "技术标准",
    "pricing_standard": "报价标准", "pricing_record": "报价记录", "settlement_record": "结算记录",
    "operating_procedure": "操作规程", "process_regulation": "工艺规程",
}


def metadata_text(value):
    if isinstance(value, str) and value.strip().casefold() not in {"", "none", "null"}:
        return value.strip()
    return ""


def heading_text(value):
    parts = value if isinstance(value, (list, tuple)) else [value]
    return " > ".join(filter(None, map(metadata_text, parts)))


def enrich_text(doc):
    metadata = doc.metadata
    text = doc.page_content
    title = metadata_text(metadata.get("document_title")) or metadata_text(metadata.get("source_file"))
    doc_type = metadata_text(metadata.get("document_type"))
    doc_type = DOCUMENT_TYPES.get(doc_type, doc_type)
    fields = (
        ("文档名称", title), ("文档类型", doc_type), ("厂区", metadata_text(metadata.get("plant"))),
        ("章节", heading_text(metadata.get("heading_path"))),
    )
    return "\n\n".join([*(f"{label}：{value}" for label, value in fields if value and value not in text), text])


class RerankError(RuntimeError):
    pass


def _parse_results(response, candidates, expected):
    try:
        rows = response.json()["results"]
    except (ValueError, KeyError, TypeError):
        raise RerankError("invalid_response") from None
    if not isinstance(rows, list) or len(rows) != expected:
        raise RerankError("invalid_response")
    seen = set()
    results = []
    for row in rows:
        if not isinstance(row, dict):
            raise RerankError("invalid_response")
        index, score = row.get("index"), row.get("relevance_score")
        if type(index) is not int or not 0 <= index < len(candidates) or index in seen:
            raise RerankError("invalid_index")
        if type(score) not in (int, float) or not -math.inf < score < math.inf:
            raise RerankError("invalid_score")
        seen.add(index)
        results.append({**candidates[index], "score": score, "rerank_score": score})
    return sorted(results, key=lambda item: item["rerank_score"], reverse=True)


def rerank(query, candidates, settings, *, check_access=None):
    if not candidates:
        return []
    documents = [item["document"] for item in candidates]
    assert_documents_external_allowed(documents)
    api_key = os.getenv("SILICONFLOW_API_KEY")
    if not api_key:
        raise RerankError("missing_api_key")
    expected = min(settings.rerank_top_n, len(documents))
    payload = {
        "model": settings.rerank_model, "query": query, "top_n": expected, "return_documents": False,
        "documents": [enrich_text(doc) if settings.metadata_enrichment_enabled else doc.page_content for doc in documents],
    }
    for attempt in range(settings.rerank_max_retries + 1):
        assert_documents_external_allowed(documents)
        if check_access:
            check_access()
        retry_after = ""
        try:
            response = httpx.post(RERANK_URL, headers={"Authorization": f"Bearer {api_key}"},
                                  json=payload, timeout=settings.rerank_timeout, follow_redirects=False)
        except httpx.TransportError:
            failure = "transport_error"
        else:
            status = response.status_code
            if status == 200:
                return _parse_results(response, candidates, expected)
            failure = f"http_{status}"
            if status != 429 and not 500 <= status < 600:
                raise RerankError(failure)
            retry_after = response.headers.get("Retry-After", "")
        if attempt == settings.rerank_max_retries:
            raise RerankError(failure)
        delay = min(8, 2**attempt)
        if retry_after.isascii() and retry_after.isdigit() and len(retry_after) <= 8:
            delay = min(30, max(delay, int(retry_after)))
        sleep(delay)
