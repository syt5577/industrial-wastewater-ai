from dataclasses import replace

from fastapi.testclient import TestClient
import httpx
from langchain_core.documents import Document
import pytest

import api
from src import rag
from src.evaluation import score_at_five
from src.fusion import rrf_fusion
from src.ingest.publish import publish_snapshot, write_json
from src.loader import IngestionUnavailableError, load_ingestion_snapshot
from src.reranking import RerankError, enrich_text, rerank
from src.retrieval import faiss_search
from src.retrieval_config import RetrievalSettings
from src.retrieval_evaluation import evaluate_matrix


def _doc(chunk, *, approved=True, **metadata):
    return Document(page_content=f"工艺原文 {chunk}", metadata={
        "doc_id": "DEMO", "chunk_id": chunk, "parent_id": "DEMO-P", "source_file": "demo.docx",
        "approval_status": "approved", "external_api_approved": approved, "file_hash": "a" * 64, **metadata,
    })


def _hit(doc, score=0.5):
    return {"document": doc, "score": score}


@pytest.fixture
def grant(monkeypatch):
    monkeypatch.setenv("RAG_ALLOW_EXTERNAL_API", "1")
    monkeypatch.setenv("SILICONFLOW_API_KEY", "mock-key")


def test_rrf_deduplicates_and_preserves_raw_scores():
    a, b, c = (_doc(letter) for letter in "ABC")
    results = rrf_fusion([_hit(a, 9), _hit(a, 8), _hit(c, 7)], [_hit(b, 0.1), _hit(a, 0.2)])
    lead = results[0]
    assert lead["document"] is a
    assert lead["rrf_score"] == pytest.approx(1 / 61 + 1 / 62)
    assert (lead["bm25_rank"], lead["faiss_rank"], lead["bm25_score"], lead["faiss_score"]) == (1, 2, 9, 0.2)
    assert [item["document"].metadata["chunk_id"] for item in results] == ["A", "B", "C"]
    assert results[2]["bm25_rank"] == 3


def test_enrichment_avoids_nulls_and_mutation():
    doc = _doc("A", document_title=None, document_type="contract", heading_path=["水质", None, "限值"],
               plant="已列厂区")
    doc.page_content += " 已列厂区"
    original = doc.model_dump()
    enhanced = enrich_text(doc)
    assert enhanced == "文档名称：demo.docx\n\n文档类型：合同协议\n\n章节：水质 > 限值\n\n工艺原文 A 已列厂区"
    assert doc.model_dump() == original
    assert "章节：" not in enrich_text(_doc("B", heading_path=["", "null"], document_type="None"))


def test_rerank_maps_to_originals_and_clamps_candidate_count(grant, monkeypatch):
    a, b = _doc("A"), _doc("B")
    candidates = rrf_fusion([_hit(a), _hit(b)], [])
    payloads = []

    def respond(url, **options):
        payloads.append(options["json"])
        return httpx.Response(200, json={"results": [
            {"index": 1, "relevance_score": 0.85}, {"index": 0, "relevance_score": 0.1},
        ]})

    monkeypatch.setattr("src.reranking.httpx.post", respond)
    ranked = rerank("原始问题", candidates, RetrievalSettings())
    assert ranked[0]["document"] is b
    assert (ranked[0]["score"], ranked[0]["rrf_rank"]) == (0.85, 2)
    assert payloads[0]["top_n"] == 2 and payloads[0]["return_documents"] is False
    assert payloads[0]["documents"][0].startswith("文档名称：demo.docx")
    assert rerank("空", [], RetrievalSettings()) == [] and len(payloads) == 1


@pytest.mark.parametrize("index", (2, -1, True, "0", 0))
def test_rerank_rejects_invalid_or_duplicate_index(grant, monkeypatch, index):
    monkeypatch.setattr("src.reranking.httpx.post", lambda *args, **kwargs: httpx.Response(200, json={
        "results": [{"index": 0, "relevance_score": 0.5}, {"index": index, "relevance_score": 0.4}],
    }))
    with pytest.raises(RerankError, match="invalid_index"):
        rerank("问题", [_hit(_doc("A")), _hit(_doc("B"))], RetrievalSettings())


def test_retry_defers_429_and_never_retries_authentication(grant, monkeypatch):
    out = iter([httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(503), httpx.Response(401)])
    delays = []
    monkeypatch.setattr("src.reranking.httpx.post", lambda *args, **kwargs: next(out))
    monkeypatch.setattr("src.reranking.sleep", delays.append)
    candidates = rrf_fusion([_hit(_doc("A"))], [])
    results, debug = rag.rank_candidates("问题", candidates, [candidates[0]["document"]], RetrievalSettings())
    assert delays == [3, 2]
    assert debug["degraded"] and debug["degradation_reason"] == "http_401"
    assert results == candidates and "rerank_score" not in results[0]


def test_authorization_denials_cannot_fall_back(grant, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Network request attempted on denied evidence")

    monkeypatch.setattr("src.reranking.httpx.post", forbidden)
    secret = _doc("X", approved=False)
    with pytest.raises(IngestionUnavailableError, match="未经外部"):
        rag.rank_candidates("问题", [_hit(secret)], [secret], RetrievalSettings())
    monkeypatch.delenv("RAG_ALLOW_EXTERNAL_API")
    with pytest.raises(IngestionUnavailableError, match="RAG_ALLOW_EXTERNAL_API"):
        rerank("问题", [_hit(_doc("A"))], RetrievalSettings())


def test_faiss_clamps_k_to_corpus_length():
    class Store:
        index = type("Index", (), {"ntotal": 1})()

        def similarity_search_with_score(self, query, k):
            assert k == 1
            return [(_doc("A"), 0.1)]

    assert len(faiss_search("问题", Store(), k=50)) == 1


def test_api_ask_and_business_route_use_reranked_original_evidence(grant, monkeypatch):
    a, b = _doc("A"), _doc("B", version="2", heading_path=["采样"], source_spans=[{"table": 3, "row": 4}])
    monkeypatch.setattr(api.app.state, "rag_resources", (object(), object(), [a, b], object()), raising=False)

    def should_not_rewrite(*args):
        pytest.fail("Default rewrite must be disabled")

    monkeypatch.setattr(rag, "rewrite_query", should_not_rewrite)
    monkeypatch.setattr(rag, "bm25_search", lambda *args, **opts: [_hit(a), _hit(b)])
    monkeypatch.setattr(rag, "faiss_search", lambda *args, **opts: [_hit(a)])
    monkeypatch.setattr("src.reranking.httpx.post", lambda *args, **kwargs: httpx.Response(200, json={
        "results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1}],
    }))

    def generate(query, context, llm):
        assert context.index("工艺原文 B") < context.index("工艺原文 A")
        assert "table=3, row=4" in context and "版本：2" in context
        assert "文档名称：demo.docx" not in context
        return "证据〔B〕，另有〔UNSEEN〕"

    monkeypatch.setattr(rag, "generate_answer", generate)
    client = TestClient(api.app)
    response = client.post("/ask", json={"question": "问题", "debug": True})
    assert response.status_code == 200
    ask = response.json()
    response = client.post("/agent", json={"business_type": "rag", "payload": {"question": "问题"}})
    assert response.status_code == 200
    result = response.json()
    assert ask["question"] == "问题"
    assert ask["answer"] == result["answer"] == "证据〔B〕，另有〔引用无法核验〕"
    assert ask["sources"][0]["page_content"] == b.page_content
    assert ask["debug"]["hits"][0]["rrf_rank"] == 2
    assert ask["debug"]["hits"][0]["rerank_score"] == 0.9
    assert ask["debug"]["rerank_count"] == 2 and "debug" not in result


def test_rag_unavailability_keeps_existing_business_routes(monkeypatch):
    monkeypatch.setattr(api.app.state, "rag_unavailable", "语料待审批", raising=False)
    monkeypatch.setattr(api, "pricing_handler", lambda payload: {"pricing": payload["question"]})
    monkeypatch.setattr(api, "contract_handler", lambda payload: {"contract": payload["question"]})
    client = TestClient(api.app)
    assert client.post("/ask", json={"question": "问题"}).status_code == 503
    for name in ("pricing", "contract"):
        response = client.post("/agent", json={"business_type": name, "payload": {"question": "原问题"}})
        assert response.json() == {name: "原问题"}


def _publish(root, letter, publication=None):
    doc = _doc(letter)
    parent = {"metadata": doc.metadata, "page_content": doc.page_content}
    return publish_snapshot(root, [{"metadata": doc.metadata}], [parent], [parent], publication=publication)


def test_experimental_snapshot_separation_and_live_approval(tmp_path, grant):
    formal = _publish(tmp_path, "A")
    partial = _publish(tmp_path, "B", {"channel": "experimental", "publication_status": "partial"})
    registry = {"doc_id": "DEMO", "file_hash": "a" * 64, "approval_status": "approved",
                "metadata": {"external_api_approved": True}}
    write_json(tmp_path / "registry.json", [registry])
    assert load_ingestion_snapshot(tmp_path).snapshot_id == formal
    experiment = load_ingestion_snapshot(tmp_path, snapshot="CURRENT_PARTIAL")
    assert experiment.snapshot_id == partial
    assert load_ingestion_snapshot(tmp_path, snapshot=partial).snapshot_id == partial
    with pytest.raises(IngestionUnavailableError, match="正式问答"):
        rag.rag_answer(None, "问题", None, None, experiment)
    (tmp_path / "CURRENT").write_text(partial, encoding="ascii")
    with pytest.raises(IngestionUnavailableError, match="通道"):
        load_ingestion_snapshot(tmp_path)
    registry["metadata"]["external_api_approved"] = False
    write_json(tmp_path / "registry.json", [registry])
    with pytest.raises(IngestionUnavailableError, match="当前版本"):
        experiment.assert_current()


def test_evaluation_metrics_missing_labels_and_resume(tmp_path, grant, monkeypatch):
    a, b = _doc("A"), _doc("B")
    settings = replace(RetrievalSettings(), rerank_max_retries=0)
    data = [{"id": "Q1", "query": "测试", "relevant_chunk_ids": ["B"]},
            {"id": "Q2", "query": "无答案", "answerable": False},
            {"id": "Q3", "query": "旧标签", "relevant_chunk_ids": ["OLD"]}]
    calls = []
    monkeypatch.setattr(rag, "bm25_search", lambda *args, **kwargs: [_hit(a), _hit(b)])

    def vectors(*args, **kwargs):
        calls.append("faiss")
        return [_hit(b), _hit(a)]

    def response(*args, **kwargs):
        calls.append("rerank")
        if kwargs["json"]["query"] == "测试" and calls.count("rerank") == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"results": [
            {"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1},
        ]})

    monkeypatch.setattr(rag, "faiss_search", vectors)
    monkeypatch.setattr("src.reranking.httpx.post", response)
    first = evaluate_matrix(data, None, None, [a, b], settings, tmp_path)
    assert first["summary"]["rerank"]["counts"]["degraded"] == 1
    assert first["summary"]["rerank"]["recall@5"] is None
    assert first["summary"]["enriched_rerank"]["recall@5"] == 1
    assert first["summary"]["enriched_rerank"]["counts"]["invalid_labels"] == 1
    assert first["summary"]["bm25"]["counts"]["unanswerable"] == 1
    assert score_at_five([_hit(a), _hit(b)], data[0]) == {
        "hit@1": 0, "hit@5": 1, "mrr@5": 0.5, "precision@5": 0.2, "recall@5": 1.0,
    }
    resumed = evaluate_matrix(data, None, None, [a, b], settings, tmp_path)
    assert resumed["summary"]["rerank"]["recall@5"] == 1
    assert calls.count("faiss") == 2 and calls.count("rerank") == 5
    assert (tmp_path / "failures.json").exists() and (tmp_path / "degraded.json").exists()
