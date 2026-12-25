import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from src.indexing import load_or_build_snapshot_index
from src.loader import (IngestionUnavailableError, assert_documents_external_allowed, assert_external_api_allowed,
                        load_documents, load_ingestion_snapshot)
from src.retrieval_config import load_retrieval_settings
from src.rag import rag_answer
from src.retrieval import build_bm25, build_faiss


DATA_DIR = Path(__file__).resolve().parent / "data"
SILICONFLOW_BASE_URL = "https://api.siliconflow.cn/v1"
EMBEDDING_OPTIONS = {
    "model": "BAAI/bge-m3",
    "base_url": SILICONFLOW_BASE_URL,
    "check_embedding_ctx_length": False,
}


def make_chat_model(settings):
    return ChatOpenAI(model=settings.chat_model, base_url=SILICONFLOW_BASE_URL,
                      api_key=os.getenv("SILICONFLOW_API_KEY"), temperature=0)


def load_retrieval_resources(*, cache_legacy_index=True, snapshot=None, with_vectors=True, settings=None):
    load_dotenv()
    settings = settings or load_retrieval_settings()
    ingest_root = os.getenv("RAG_INGEST_ROOT")
    if snapshot is not None and not ingest_root:
        raise IngestionUnavailableError("显式选择实验快照时必须设置 RAG_INGEST_ROOT。")
    if with_vectors:
        assert_external_api_allowed()
    if ingest_root:
        documents = load_ingestion_snapshot(Path(ingest_root), snapshot=snapshot, external=with_vectors)
        default_cache = documents.root / "indexes"
    else:
        documents = load_documents(DATA_DIR / "processed")
        default_cache = DATA_DIR / "retrieval_indexes"
    if not documents:
        raise IngestionUnavailableError("找不到可检索的子块。")

    vectorstore = None
    if with_vectors:
        assert_documents_external_allowed(documents)
        options = {**EMBEDDING_OPTIONS, "model": settings.embedding_model}
        embeddings = OpenAIEmbeddings(api_key=os.getenv("SILICONFLOW_API_KEY"), **options)
        cache_root = Path(os.getenv("RAG_INDEX_ROOT") or default_cache)
        if ingest_root or cache_legacy_index:
            vectorstore = load_or_build_snapshot_index(documents, embeddings, options, cache_root)
        else:
            vectorstore = build_faiss(documents, embeddings)
    return build_bm25(documents), vectorstore, documents


def initial_rag():
    load_dotenv()
    settings = load_retrieval_settings()
    bm25, vectorstore, documents = load_retrieval_resources(settings=settings)
    return bm25, vectorstore, documents, make_chat_model(settings)


def get_rag_answer(query, bm25, vectore, documnts, llm, *, details=False, debug=False):
    return rag_answer(llm, query, vectore, bm25, documnts, details=details, debug=debug)


if __name__ == "__main__":
    bm25, vectorstore, documnts, llm = initial_rag()

    answer = get_rag_answer(
        "如何签订污水处理合同",
        bm25, vectorstore, documnts, llm
    )
    print(answer)
# api_key = os.getenv("SILICONFLOW_API_KEY")
# documents = load_documents("data/processed")

# print("Chunk数量：", len(documents))
# query="如何签订污水处理合同"
# bm25 = build_bm25(documents)
# result = bm25_search(
#     query=query,
#     documents=documents,
#     bm25=bm25,
#     k=10
# )
# for rank,item, in enumerate(result,start=1):
#     print("BM_25搜索内容：",rank,
#           item['document'].metadata['chunk_id'],
#           round(item['score'],4))
# embedding = OpenAIEmbeddings(api_key=api_key,
#                              model="BAAI/bge-m3",
#                              base_url="https://api.siliconflow.cn/v1",
#                              check_embedding_ctx_length=False
#                              )
# vectorstore = build_faiss(documents, embedding)
# faiss_result = faiss_search(query, vectorstore, k=10)
# for rank,item, in enumerate(faiss_result,start=1):
#     print("faiss结果：",rank,
#           item['document'].metadata['chunk_id'],
#           round(item['score'],4))
# from src.fusion import rrf_fusion

# rrf_result = rrf_fusion(result, faiss_result)

# for rank, item in enumerate(rrf_result, start=1):
#     print(
#         "RRF融合结果：",
#         rank,
#         item["document"].metadata["chunk_id"],
#         round(item["score"], 5)
#     )
# context = build_context(rrf_result, top_k=5)
# print('\n==========实际传给llm的context是========')
# print(context)
# llm  = ChatOpenAI(
#     model="deepseek-ai/DeepSeek-V4.1-Flash",
#     base_url="https://api.siliconflow.cn/v1",
#     api_key=api_key,
#     temperature=0
# )
# answer = generate_answer(query, context, llm)
# print("\n===== RAG 最终回答 =====")
# print(answer)


