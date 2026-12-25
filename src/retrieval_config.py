"""Runtime settings shared by API and retrieval evaluation."""

from dataclasses import dataclass
import math
import os
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class RetrievalSettings:
    bm25_top_k: int = 50
    faiss_top_k: int = 50
    rrf_k: int = 60
    bm25_weight: float = 1.0
    faiss_weight: float = 1.0
    fusion_top_k: int = 50
    rerank_enabled: bool = True
    rerank_top_n: int = 5
    metadata_enrichment_enabled: bool = True
    query_rewrite_enabled: bool = False
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_timeout: float = 30
    rerank_max_retries: int = 2
    rerank_failure_policy: str = "fallback"
    embedding_model: str = "BAAI/bge-m3"
    chat_model: str = "deepseek-ai/DeepSeek-V4.1-Flash"

    def __post_init__(self):
        for key in ("bm25_top_k", "faiss_top_k", "fusion_top_k", "rerank_top_n", "rrf_k"):
            value = getattr(self, key)
            if type(value) is not int or value < 1:
                raise ValueError(f"{key} must be a positive integer")
        for key in ("bm25_weight", "faiss_weight", "rerank_timeout"):
            value = getattr(self, key)
            if type(value) not in (int, float) or not 0 <= value < math.inf:
                raise ValueError(f"{key} must be nonnegative and finite")
        if self.rerank_timeout == 0 or not (self.bm25_weight or self.faiss_weight):
            raise ValueError("rerank_timeout and at least one fusion weight must be positive")
        for key in ("rerank_enabled", "metadata_enrichment_enabled", "query_rewrite_enabled"):
            if type(getattr(self, key)) is not bool:
                raise ValueError(f"{key} must be boolean")
        for key in ("rerank_model", "embedding_model", "chat_model"):
            value = getattr(self, key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{key} must be a model name")
        if type(self.rerank_max_retries) is not int or not 0 <= self.rerank_max_retries <= 5:
            raise ValueError("rerank_max_retries must be an integer from 0 to 5")
        if self.rerank_failure_policy not in ("fallback", "error"):
            raise ValueError("rerank_failure_policy must be fallback or error")


def load_retrieval_settings():
    path = os.getenv("RAG_RETRIEVAL_CONFIG")
    if not path:
        return RetrievalSettings()
    with Path(path).expanduser().open("rb") as stream:
        config = tomllib.load(stream)
    if set(config) != {"retrieval"} or not isinstance(config["retrieval"], dict):
        raise ValueError("expected a [retrieval] configuration table")
    return RetrievalSettings(**config["retrieval"])
