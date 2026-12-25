from datetime import date, timedelta

from langchain_core.embeddings import Embeddings
import pytest

import main
from src import rag
from src.ingest.publish import publish_snapshot
from src.loader import IngestionUnavailableError, load_ingestion_snapshot
from src.retrieval_config import RetrievalSettings


class LocalEmbeddings(Embeddings):
    def __init__(self):
        self.build_calls = 0

    def embed_documents(self, texts):
        self.build_calls += 1
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        return [1.0, 0.0] if text.startswith("污水") else [0.0, 1.0]


def publish_fixture(root, *, external_approval=True, expiry_date=None):
    document = {
        "doc_id": "F002",
        "source_file": "水质标准.txt",
        "approval_status": "approved",
        "external_api_approved": external_approval,
        "expiry_date": expiry_date,
    }
    parent = {**document, "parent_id": "F002-P1"}
    children = [
        {
            "page_content": text,
            "metadata": {**parent, "chunk_id": chunk_id},
        }
        for text, chunk_id in [("污水接收条件", "F002_C015"), ("水质控制指标", "F002_C016")]
    ]
    parents = [{"page_content": "污水接收条件和水质控制指标", "metadata": parent}]
    snapshot_id = publish_snapshot(root, [{"metadata": document}], parents, children)
    return root / "snapshots" / snapshot_id


def test_canonical_selection_requires_process_and_document_approval(tmp_path, monkeypatch):
    publish_fixture(tmp_path, external_approval=False)
    monkeypatch.setenv("RAG_INGEST_ROOT", str(tmp_path))
    monkeypatch.setenv("RAG_ALLOW_EXTERNAL_API", "0")

    def fail_if_called(**options):
        pytest.fail("External embeddings were initialized before approval")

    monkeypatch.setattr(main, "OpenAIEmbeddings", fail_if_called)
    with pytest.raises(IngestionUnavailableError, match="RAG_ALLOW_EXTERNAL_API"):
        main.load_retrieval_resources()
    monkeypatch.setenv("RAG_ALLOW_EXTERNAL_API", "1")
    with pytest.raises(IngestionUnavailableError, match="未经外部模型调用授权"):
        main.load_retrieval_resources()


def test_canonical_faiss_cache_reuses_verified_child_rows(tmp_path, monkeypatch):
    root = tmp_path / "业务快照"
    publish_fixture(root)
    embeddings = LocalEmbeddings()
    monkeypatch.setenv("RAG_INGEST_ROOT", str(root))
    monkeypatch.setenv("RAG_ALLOW_EXTERNAL_API", "1")
    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-only")
    cache_root = root / "索引缓存"
    monkeypatch.setenv("RAG_INDEX_ROOT", str(cache_root))
    monkeypatch.setattr(main, "OpenAIEmbeddings", lambda **options: embeddings)

    _, _, documents = main.load_retrieval_resources()
    _, cached, _ = main.load_retrieval_resources(settings=RetrievalSettings(
        bm25_weight=2, rerank_top_n=2, metadata_enrichment_enabled=False,
    ))
    assert embeddings.build_calls == 1
    assert [doc.metadata["chunk_id"] for doc in documents] == ["F002_C015", "F002_C016"]
    match = cached.similarity_search("水质", k=1)[0]
    assert rag.build_context([{"document": match}]) == "来源：水质标准.txt|F002_C016\n内容：水质控制指标"
    assert not list(cache_root.rglob("*.pkl"))

    index_path, = cache_root.rglob("*.faiss")
    index_path.write_bytes(b"invalid index")
    _, rebuilt, _ = main.load_retrieval_resources()
    assert embeddings.build_calls == 2
    assert rebuilt.similarity_search("水质", k=1)[0].metadata["chunk_id"] == "F002_C016"
    main.load_retrieval_resources(settings=RetrievalSettings(embedding_model="mock/other-model"))
    assert embeddings.build_calls == 3


def test_snapshot_rejects_tampered_rows(tmp_path):
    directory = publish_fixture(tmp_path)
    path = directory / "child_chunks.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("接收条件", "新增条款"), encoding="utf-8")
    with pytest.raises(IngestionUnavailableError, match="校验和或记录数"):
        load_ingestion_snapshot(tmp_path)


def test_pinned_snapshot_stops_after_current_changes(tmp_path):
    publish_fixture(tmp_path)
    documents = load_ingestion_snapshot(tmp_path)
    (tmp_path / "CURRENT").write_text("b" * 64 + "\n", encoding="ascii")
    with pytest.raises(IngestionUnavailableError, match="已切换"):
        documents.assert_current()


def test_rag_rechecks_serving_block_after_query_rewrite(tmp_path, monkeypatch):
    publish_fixture(tmp_path)
    documents = load_ingestion_snapshot(tmp_path)
    monkeypatch.setenv("RAG_ALLOW_EXTERNAL_API", "1")

    def rewrite_and_block(query, llm):
        (tmp_path / "SERVING_BLOCKED").write_text("withdrawal", encoding="utf-8")
        return query

    def fail_if_called(*args, **kwargs):
        pytest.fail("FAISS queried after the approval block")

    monkeypatch.setattr(rag, "rewrite_query", rewrite_and_block)
    monkeypatch.setattr(rag, "faiss_search", fail_if_called)
    with pytest.raises(IngestionUnavailableError, match="暂停服务"):
        rag.rag_answer(None, "污水接收标准", None, None, documents,
                       settings=RetrievalSettings(query_rewrite_enabled=True))


def test_runtime_parent_context_is_opt_in_and_keeps_child_citations(tmp_path, monkeypatch):
    publish_fixture(tmp_path)
    monkeypatch.setenv("RAG_ALLOW_EXTERNAL_API", "1")
    monkeypatch.setenv("RAG_PARENT_CONTEXT", "0")
    children_only = load_ingestion_snapshot(tmp_path)
    monkeypatch.setenv("RAG_PARENT_CONTEXT", "1")
    include_parent = load_ingestion_snapshot(tmp_path)
    matches = [{"document": document, "score": 0.01} for document in include_parent]

    monkeypatch.setattr(rag, "rewrite_query", lambda query, llm: query)
    monkeypatch.setattr(rag, "faiss_search", lambda *args, **kwargs: matches)
    monkeypatch.setattr(rag, "bm25_search", lambda *args, **kwargs: [])
    monkeypatch.setattr(rag, "generate_answer", lambda query, context, llm: context)

    parent_text = "污水接收条件和水质控制指标"
    default_context = rag.rag_answer(None, "污水接收标准", None, None, children_only)
    expanded_context = rag.rag_answer(None, "污水接收标准", None, None, include_parent)
    assert parent_text not in default_context
    assert expanded_context.count(parent_text) == 1
    assert "来源：水质标准.txt|F002_C015\n内容：污水接收条件" in expanded_context
    assert "来源：水质标准.txt|F002_C016\n内容：水质控制指标" in expanded_context
    assert rag.build_context(matches, parent_contents=include_parent.parent_contents, parent_char_budget=1) == default_context


def test_snapshot_rejects_expired_documents(tmp_path):
    publish_fixture(tmp_path, expiry_date=(date.today() - timedelta(days=1)).isoformat())
    with pytest.raises(IngestionUnavailableError, match="已过有效期"):
        load_ingestion_snapshot(tmp_path)
