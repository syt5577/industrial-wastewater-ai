"""Batch retrieval evaluation using the same configuration and search as RAG."""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from main import load_retrieval_resources, make_chat_model
from src.evaluation import MODES, hit_at_k, load_eval_data, normalize_case, reciprocal_rank_at_k
from src.fusion import rrf_fusion
from src.retrieval import bm25_search, faiss_search
from src.retrieval_config import load_retrieval_settings
from src.retrieval_evaluation import evaluate_matrix


def _legacy_three(data, search):
    scores = []
    for number, item in enumerate(data, 1):
        case = normalize_case(item, number)
        results = search(case["query"])
        labels = case["relevant_chunk_ids"]
        scores.append((hit_at_k(results, labels, k=3), reciprocal_rank_at_k(results, labels, k=3)))
    return tuple(sum(values) / len(scores) for values in zip(*scores)) if scores else (0.0, 0.0)


def evaluate_bm25(eval_data, bm25, documents):
    return _legacy_three(eval_data, lambda query: bm25_search(query, bm25, documents, k=3))


def faiss_evaluate(eval_data, vectorstore):
    return _legacy_three(eval_data, lambda query: faiss_search(query, vectorstore, k=3))


def new_faiss_evaluate(eval_data, vectorstore):
    return faiss_evaluate(eval_data, vectorstore)


def evaluate_rrf(eval_data, bm25, documents, vectorstore):
    return _legacy_three(eval_data, lambda query: rrf_fusion(
        bm25_search(query, bm25, documents, k=10), faiss_search(query, vectorstore, k=10), top_k=5))


def main(eval_path=None, *, snapshot=None, output_dir=Path("data/retrieval_eval"), modes=MODES):
    load_dotenv()
    settings = load_retrieval_settings()
    eval_path = eval_path or Path(__file__).parent / "data" / "eval" / "retrieval_eval_colloquial.json"
    bm25, vectorstore, documents = load_retrieval_resources(
        snapshot=snapshot, with_vectors=any(mode != "bm25" for mode in modes), settings=settings,
    )
    llm = make_chat_model(settings) if settings.query_rewrite_enabled else None
    report = evaluate_matrix(load_eval_data(eval_path), bm25, vectorstore, documents, settings, output_dir,
                             modes=modes, llm=llm)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return int(any(row["status"] in {"failed", "degraded", "invalid_labels"} for row in report["details"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="在正式语料或显式指定的实验快照上进行检索评估")
    parser.add_argument("--eval-data", type=Path, help="本地评估 JSON")
    parser.add_argument("--snapshot", help="CURRENT_PARTIAL 或完整快照 ID。默认使用 CURRENT")
    parser.add_argument("--output-dir", type=Path, default=Path("data/retrieval_eval"))
    parser.add_argument("--mode", action="append", choices=MODES, help="可重复指定。默认对比五种方式")
    args = parser.parse_args()
    raise SystemExit(main(args.eval_data, snapshot=args.snapshot, output_dir=args.output_dir,
                          modes=tuple(dict.fromkeys(args.mode)) if args.mode else MODES))
