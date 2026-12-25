import json
from pathlib import Path

def load_eval_data(file_path):
    path = Path(file_path)
    with open(path,"r",encoding="utf-8") as f:
        eval_data = json.load(f)
    return eval_data
def hit_at_k(retrieved_results, relevant_chunk_ids, k=3):
    # 1. 取前 k 条检索结果

    # 2. 提取这些结果的 chunk_id

    # 3. 判断是否有任意一个 chunk_id
    #    存在于 relevant_chunk_ids 中
    # 4. 命中返回 1，否则返回 0
    top_retrieved_results = retrieved_results[:k]
    top_retrieved_chunk_ids = [
        item['document'].metadata['chunk_id']
        for item in top_retrieved_results
    ]
    hit = any(
        chunk_id in relevant_chunk_ids
        for chunk_id in top_retrieved_chunk_ids
    )
    return int(hit)

def reciprocal_rank_at_k(retrieved_results, relevant_chunk_ids, k=3):
    top_retrieved_results = retrieved_results[:k]
    top_retrieved_chunk_ids = [
        item['document'].metadata['chunk_id']
        for item in top_retrieved_results
    ]
    for rank, item in enumerate(top_retrieved_chunk_ids,start=1):
        if item in relevant_chunk_ids:
            return 1/rank

    return 0


MODES = ("bm25", "faiss", "rrf", "rerank", "enriched_rerank")


def normalize_case(row, index):
    if not isinstance(row, dict):
        raise ValueError(f"评估第 {index} 行必须是对象")
    query = row.get("query") or row.get("question") or row.get("rewritten_query")
    case_id = row.get("id", f"Q{index:03d}")
    if not isinstance(query, str) or not query.strip() or not isinstance(case_id, str) or not case_id:
        raise ValueError(f"评估第 {index} 行缺少有效 query 或 id")
    result = {**row, "id": case_id, "query": query}
    for key in ("expected_doc_ids", "relevant_chunk_ids"):
        labels = row.get(key, [])
        if not isinstance(labels, list) or any(not isinstance(label, str) or not label for label in labels):
            raise ValueError(f"{case_id} 的 {key} 必须是非空字符串组成的列表")
        result[key] = labels
    result["answerable"] = row.get("answerable", True)
    if type(result["answerable"]) is not bool:
        raise ValueError(f"{case_id} 的 answerable 必须是布尔值")
    return result


def score_at_five(results, case):
    chunk_labels = case["relevant_chunk_ids"]
    if chunk_labels:
        labels = set(chunk_labels)
        ids = [item["document"].metadata["chunk_id"] for item in results[:5]]
        hit1 = hit_at_k(results, labels, k=1)
        hit5 = hit_at_k(results, labels, k=5)
        mrr = reciprocal_rank_at_k(results, labels, k=5)
    else:
        labels = set(case["expected_doc_ids"])
        ids = [item["document"].metadata.get("doc_id") for item in results[:5]]
        hit1 = int(bool(ids) and ids[0] in labels)
        hit5 = int(any(identity in labels for identity in ids))
        mrr = next((1 / rank for rank, identity in enumerate(ids, 1) if identity in labels), 0.0)
    matches = len(set(ids) & labels)
    return {"hit@1": hit1, "hit@5": hit5, "precision@5": matches / 5,
            "recall@5": matches / len(labels), "mrr@5": mrr}


def summarize(rows):
    from statistics import mean, quantiles

    scored = [row["metrics"] for row in rows if row.get("metrics") is not None]
    completed = [row for row in rows if row["status"] in {"ok", "unanswerable"}]
    times = sorted(row["elapsed_ms"] for row in completed)
    rerank_times = [row["timings_ms"]["rerank"] for row in completed if row.get("rerank_status") == "ok"]
    percentiles = quantiles(times, n=100, method="inclusive") if len(times) > 1 else None
    return {
        "counts": {status: sum(row["status"] == status for row in rows)
                   for status in ("ok", "unanswerable", "degraded", "failed", "invalid_labels")},
        "scored_cases": len(scored),
        **{name: mean(score[name] for score in scored) if scored else None
           for name in ("hit@1", "hit@5", "precision@5", "recall@5", "mrr@5")},
        "mean_ms": mean(times) if times else None,
        "mean_rerank_ms": mean(rerank_times) if rerank_times else None,
        "p50_ms": percentiles[49] if percentiles else next(iter(times), None),
        "p95_ms": percentiles[94] if percentiles else next(iter(times), None),
    }
