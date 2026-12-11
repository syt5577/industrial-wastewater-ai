import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_community.vectorstores import FAISS
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from src.indexing import (
    collect_file_metadata,
    generate_metadata_hash,
    is_index_valid,
    load_or_build_snapshot_index,
    save_manifest,
)
from src.loader import assert_external_api_allowed, load_documents, load_ingestion_snapshot
from src.rag import rag_answer
from src.retrieval import build_bm25, build_faiss


DATA_DIR = Path(__file__).resolve().parent / "data"
SILICONFLOW_BASE_URL = "https://api.siliconflow.cn/v1"
EMBEDDING_OPTIONS = {
    "model": "BAAI/bge-m3",
    "base_url": SILICONFLOW_BASE_URL,
    "check_embedding_ctx_length": False,
}


def _load_legacy_index(documents, embeddings):
    index_path = DATA_DIR / "faiss_index"
    current_hash = generate_metadata_hash(collect_file_metadata(DATA_DIR / "processed"))
    if is_index_valid(index_path, current_hash):
        print("索引及hash有效，加载FAISS向量存储。")
        return FAISS.load_local(str(index_path), embeddings, allow_dangerous_deserialization=True)
    print("索引或hash无效，重新构建FAISS向量存储。")
    vectorstore = build_faiss(documents, embeddings)
    vectorstore.save_local(str(index_path))
    save_manifest(index_path, current_hash)
    return vectorstore


def load_retrieval_resources(*, cache_legacy_index=True):
    load_dotenv()
    ingest_root = os.getenv("RAG_INGEST_ROOT")
    if ingest_root:
        assert_external_api_allowed()
        documents = load_ingestion_snapshot(Path(ingest_root))
        embeddings = OpenAIEmbeddings(api_key=os.getenv("SILICONFLOW_API_KEY"), **EMBEDDING_OPTIONS)
        cache_root = Path(os.getenv("RAG_INDEX_ROOT") or documents.root / "indexes")
        vectorstore = load_or_build_snapshot_index(documents, embeddings, EMBEDDING_OPTIONS, cache_root)
        documents.assert_current()
    else:
        documents = load_documents(DATA_DIR / "processed")
        embeddings = OpenAIEmbeddings(api_key=os.getenv("SILICONFLOW_API_KEY"), **EMBEDDING_OPTIONS)
        if cache_legacy_index:
            vectorstore = _load_legacy_index(documents, embeddings)
        else:
            vectorstore = build_faiss(documents, embeddings)

    return build_bm25(documents), vectorstore, documents


def initial_rag():
    bm25, vectorstore, documents = load_retrieval_resources()
    llm = ChatOpenAI(
        model="deepseek-ai/DeepSeek-V4.1-Flash",
        base_url=SILICONFLOW_BASE_URL,
        api_key=os.getenv("SILICONFLOW_API_KEY"),
        temperature=0,
    )
    return bm25, vectorstore, documents, llm


def get_rag_answer(query,bm25,vectore,documnts,llm):
    response = rag_answer(llm,query,vectore,bm25,documnts)
    return response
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


