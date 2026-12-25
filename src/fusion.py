"""Reciprocal rank fusion. Raw scores remain specific to each retriever."""


def rrf_fusion(bm25_results, faiss_results, k=60, top_k=None, bm25_weight=1.0, faiss_weight=1.0):
    fused = {}
    for channel, results, weight in (
        ("bm25", bm25_results, bm25_weight), ("faiss", faiss_results, faiss_weight),
    ):
        if not weight:
            continue
        seen = set()
        for rank, item in enumerate(results, 1):
            chunk_id = item["document"].metadata["chunk_id"]
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            result = fused.setdefault(chunk_id, {"document": item["document"], "score": 0.0})
            result["score"] += weight / (rank + k)
            result[f"{channel}_rank"] = rank
            result[f"{channel}_score"] = item["score"]

    ordered = sorted(fused.values(), key=lambda item: item["score"], reverse=True)[:top_k]
    return [{**result, "rrf_score": result["score"], "rrf_rank": rank}
            for rank, result in enumerate(ordered, 1)]
