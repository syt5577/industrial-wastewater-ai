"""Resumable local retrieval comparisons. Degraded routes never enter aggregate scores."""

from dataclasses import asdict, replace
from time import perf_counter

from src.evaluation import MODES, normalize_case, score_at_five, summarize
from src.fusion import rrf_fusion
from src.ingest.publish import canonical_json, digest, read_json, write_json
from src.rag import check_access, rank_candidates, recall_and_fuse
from src.query_processing import rewrite_query
from src.reranking import RerankError


CACHE_VERSION = 1


def _identity(documents):
    if hasattr(documents, "snapshot_id"):
        return [documents.snapshot_id, documents.child_sha256]
    return [digest(canonical_json([[doc.metadata, doc.page_content] for doc in documents]))]


def _pack(items):
    return [{key: value for key, value in item.items() if key != "document"} |
            {"chunk_id": item["document"].metadata["chunk_id"]} for item in items]


def _restore(rows, docs_by_id):
    return [{**row, "document": docs_by_id[row["chunk_id"]]} for row in rows]


def _cached(root, key, compute, *, validate=lambda result: None):
    filename = root / "cache" / f"{digest(canonical_json([CACHE_VERSION, key]))}.json"
    try:
        record = read_json(filename)
        if not isinstance(record, dict):
            raise ValueError("invalid evaluation cache")
        validate(record)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        result = compute()
        if not result.get("degraded"):
            write_json(filename, result)
        return result, False
    return record, True


def _detail(case, mode):
    return {"id": case["id"], "query": case["query"], "category": case.get("category"), "mode": mode,
            "answerable": case["answerable"], "label_unit": "chunk" if case["relevant_chunk_ids"] else "document"}


def _elapsed_ms(start):
    return (perf_counter() - start) * 1000


def evaluate_matrix(data, bm25, vectorstore, documents, settings, output_dir, *, modes=MODES, llm=None):
    if not isinstance(data, list):
        raise ValueError("评估集需要是 JSON 数组")
    cases = [normalize_case(row, number) for number, row in enumerate(data, 1)]
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("评估集含重复 id")
    if not modes or set(modes) - set(MODES):
        raise ValueError("无效评估模式")
    check_access(documents, external=settings.query_rewrite_enabled or any(mode != "bm25" for mode in modes))
    corpus = _identity(documents)
    docs_by_id = {doc.metadata["chunk_id"]: doc for doc in documents}
    doc_ids = {doc.metadata.get("doc_id") for doc in documents}
    details = []
    for case in cases:
        missing_chunks = sorted(set(case["relevant_chunk_ids"]) - docs_by_id.keys())
        missing_docs = sorted(set(case["expected_doc_ids"]) - doc_ids)
        if missing_chunks or missing_docs or (case["answerable"] and not (
            case["relevant_chunk_ids"] or case["expected_doc_ids"]
        )):
            details.extend({**_detail(case, mode), "status": "invalid_labels", "missing_chunk_ids": missing_chunks,
                            "missing_doc_ids": missing_docs} for mode in modes)
            continue
        details.extend(_compare(case, bm25, vectorstore, documents, settings, output_dir,
                                modes, llm, corpus, docs_by_id))
    report = {"corpus": corpus, "settings": asdict(settings), "summary": {
        mode: summarize([row for row in details if row["mode"] == mode]) for mode in modes
    }, "details": details}
    write_json(output_dir / "retrieval_evaluation.json", report)
    write_json(output_dir / "failures.json", [row for row in details if row["status"] in {"failed", "invalid_labels"}
                                             or (row.get("metrics") is not None and not row["metrics"]["hit@5"])])
    write_json(output_dir / "degraded.json", [row for row in details if row["status"] == "degraded"])
    return report


def _compare(case, bm25, vectorstore, documents, settings, root, modes, llm, corpus, docs_by_id):
    original = case["query"]
    query = original
    rewrite_ms = 0.0
    key = [corpus, original, settings.query_rewrite_enabled, settings.chat_model if settings.query_rewrite_enabled else None]
    if settings.query_rewrite_enabled:
        def rewrite():
            start = perf_counter()
            check_access(documents)
            return {"query": rewrite_query(original, llm), "elapsed_ms": _elapsed_ms(start)}

        try:
            result, _ = _cached(root, [*key, "rewrite"], rewrite, validate=lambda row: row["query"].strip())
            query, rewrite_ms = result["query"], result["elapsed_ms"]
        except Exception as exc:
            return [{**_detail(case, mode), "status": "failed", "stage": "rewrite",
                     "error_type": type(exc).__name__} for mode in modes]
    key = [*key, query]
    recall_settings = replace(settings, query_rewrite_enabled=False)
    recalls, errors, timing, cached = {}, {}, {}, {}
    needed = set(modes) if set(modes) <= {"bm25", "faiss"} else {"bm25", "faiss"}
    for channel in sorted(needed):
        def retrieve():
            start = perf_counter()
            result, _ = recall_and_fuse(query, vectorstore, bm25, documents, recall_settings,
                                        use_bm25=channel == "bm25", use_faiss=channel == "faiss", fuse=False)
            return {"items": _pack(result[channel]), "elapsed_ms": _elapsed_ms(start)}

        options = settings.bm25_top_k if channel == "bm25" else [settings.faiss_top_k, settings.embedding_model]
        try:
            result, cached[channel] = _cached(root, [*key, channel, options], retrieve,
                                              validate=lambda row: _restore(row["items"], docs_by_id))
            recalls[channel] = _restore(result["items"], docs_by_id)
            timing[channel] = result["elapsed_ms"]
        except Exception as exc:
            errors[channel] = type(exc).__name__

    fused, fused_ms = [], 0.0
    if not errors and set(recalls) == {"bm25", "faiss"} and set(modes) - {"bm25", "faiss"}:
        start = perf_counter()
        fused = rrf_fusion(recalls["bm25"], recalls["faiss"], k=settings.rrf_k, top_k=settings.fusion_top_k,
                           bm25_weight=settings.bm25_weight, faiss_weight=settings.faiss_weight)
        fused_ms = _elapsed_ms(start)

    rows = []
    for mode in modes:
        row = _detail(case, mode)
        required = {mode} if mode in {"bm25", "faiss"} else {"bm25", "faiss"}
        if failed := sorted(required & errors.keys()):
            rows.append({**row, "status": "failed", "stage": failed[0], "error_type": errors[failed[0]]})
            continue
        results = recalls[mode] if mode in recalls else fused
        fallback = None
        timings = {"rewrite": rewrite_ms, **{channel: timing[channel] for channel in required}}
        row["cache_hits"] = {channel: cached[channel] for channel in required}
        if mode not in {"bm25", "faiss"}:
            timings["fusion"] = fused_ms
        if mode in {"rerank", "enriched_rerank"}:
            variant = replace(settings, rerank_enabled=True, metadata_enrichment_enabled=mode == "enriched_rerank")

            def rerank_stage():
                items, info = rank_candidates(original, fused, documents, variant)
                return {"items": _pack(items), **info}

            try:
                result, row["cache_hits"]["rerank"] = _cached(
                    root, [*key, mode, asdict(variant), _pack(fused)], rerank_stage,
                    validate=lambda entry: _restore(entry["items"], docs_by_id),
                )
                results = _restore(result["items"], docs_by_id)
                timings["rerank"] = result["rerank_ms"]
                fallback = result["degradation_reason"]
                row["rerank_status"] = result["rerank_status"]
            except Exception as exc:
                reason = str(exc.__cause__) if isinstance(exc.__cause__, RerankError) else type(exc).__name__
                rows.append({**row, "status": "failed", "stage": "rerank", "error_type": reason})
                continue
        status = "degraded" if fallback else "ok" if case["answerable"] else "unanswerable"
        rows.append({**row, "status": status, "degradation_reason": fallback,
                     "elapsed_ms": sum(timings.values()), "timings_ms": timings,
                     "results": _pack(results[:5]), "metrics": score_at_five(results, case) if status == "ok" else None})
    return rows
