import argparse
from pathlib import Path

from main import load_retrieval_resources
from src.evaluation import hit_at_k, load_eval_data, reciprocal_rank_at_k
from src.fusion import rrf_fusion
from src.retrieval import bm25_search, faiss_search


def evaluate_bm25(eval_data, bm25, documents):
    hits = []
    mrrs = []
    if not eval_data:
        return 0.0,0.0
    for eval_file in eval_data:
        id = eval_file['id']
        query = eval_file["question"]
        relevant_chunk_ids = eval_file['relevant_chunk_ids']
        retrieved_results = bm25_search(query, bm25,documents,k=3)
        retrieved_chunk_ids = [results['document'].metadata['chunk_id']
                               for results in retrieved_results]
        hit3 = hit_at_k(
            retrieved_results,
            relevant_chunk_ids,
            k=3
        )
        mrr3 = reciprocal_rank_at_k(retrieved_results,
                                    relevant_chunk_ids,
                                    k=3)
        print(f'bm25的具体情况\n\n'
              f'问题是{id}: {query}\n'
              f'正确答案是{relevant_chunk_ids}\n'
              f'找到的答案{retrieved_chunk_ids}\n'
              f'hit3是{hit3}\n'
              f'mrr3是{mrr3}\n'
              f'{"*"*20}')
        hits.append(hit3)
        mrrs.append(mrr3)
    sum_hits = sum(hits)/len(hits)
    sum_mrr3 = sum(mrrs)/len(mrrs)
    print(f'bm25总体的hit3是{sum_hits:.2%}'
          f'bm25总体的mrr3是{sum_mrr3:.2%}')
    return sum_hits, sum_mrr3

# def faiss_evaluate(eval_data,vectorstore):
#     hits = []
#     mrrs = []
#     if not eval_data:
#         return 0.0,0.0
#     for eval_file in eval_data:
#         id = eval_file['id']
#         query = eval_file["question"]
#         relevant_chunk_ids = eval_file['relevant_chunk_ids']
#
#         retrieved_results = faiss_search(query, vectorstore, k=3)
#         #new_query = rewrite_query(query, llm)
#         #retrieved_results = faiss_search(retrieved_results, vectorstore, k=3)
#
#         retrieved_chunk_ids = [results['document'].metadata['chunk_id']
#                                for results in retrieved_results]
#         hit3 = hit_at_k(
#                 retrieved_results,
#                 relevant_chunk_ids,
#                 k=3
#             )
#         mrr3 = reciprocal_rank_at_k(retrieved_results,
#                                         relevant_chunk_ids,
#                                         k=3)
#         print(f'tradational faiss的具体情况\n\n'
#               f'问题是{id}: {query}\n'
#                   f'正确答案是{relevant_chunk_ids}\n'
#                   f'找到的答案{retrieved_chunk_ids}\n'
#                   f'hit3是{hit3}\n'
#                   f'mrr3是{mrr3}\n'
#                   f'{"*"*20}')
#         hits.append(hit3)
#         mrrs.append(mrr3)
#     sum_hits = sum(hits)/len(hits)
#     sum_mrr3 = sum(mrrs)/len(mrrs)
#     print(f'faiss总体的hit3是{sum_hits:.2%}'
#               f'faiss总体的mrr3是{sum_mrr3:.2%}')
#     return sum_hits, sum_mrr3



def new_faiss_evaluate(eval_data,vectorstore):
    hits = []
    mrrs = []
    if not eval_data:
        return 0.0,0.0
    for eval_file in eval_data:
        id = eval_file['id']
        query = eval_file["rewritten_query"]
        relevant_chunk_ids = eval_file['relevant_chunk_ids']


        retrieved_results = faiss_search(query, vectorstore, k=3)
        retrieved_chunk_ids = [results['document'].metadata['chunk_id']
                               for results in retrieved_results]
        hit3 = hit_at_k(
                retrieved_results,
                relevant_chunk_ids,
                k=3
            )
        mrr3 = reciprocal_rank_at_k(retrieved_results,
                                        relevant_chunk_ids,
                                        k=3)
        print(f'faiss的具体情况\n\n'
              f'问题是{id}: {query}\n'
                  f'正确答案是{relevant_chunk_ids}\n'
                  f'找到的答案{retrieved_chunk_ids}\n'
                  f'hit3是{hit3}\n'
                  f'mrr3是{mrr3}\n'
                  f'{"*"*20}')
        hits.append(hit3)
        mrrs.append(mrr3)
    sum_hits = sum(hits)/len(hits)
    sum_mrr3 = sum(mrrs)/len(mrrs)
    print(f'faiss总体的hit3是{sum_hits:.2%}'
              f'faiss总体的mrr3是{sum_mrr3:.2%}')
    return sum_hits, sum_mrr3



def evaluate_rrf(eval_data, bm25, documents, vectorstore):
    hits = []
    mrrs = []
    if not eval_data:
        return 0.0,0.0
    for eval_file in eval_data:
        id = eval_file['id']
        query = eval_file["rewritten_query"]
        relevant_chunk_ids = eval_file['relevant_chunk_ids']
        bm25_result = bm25_search(query, bm25,documents,k=10)
        faiss_result = faiss_search(query, vectorstore, k=10)
        rrf_result = rrf_fusion(bm25_result,faiss_result,top_k=5)
        retrieved_chunk_ids = [results['document'].metadata['chunk_id']
                               for results in rrf_result]
        hit3 = hit_at_k(
            rrf_result,
            relevant_chunk_ids,
            k=3
        )
        mrr3 = reciprocal_rank_at_k(rrf_result,
                                    relevant_chunk_ids,
                                    k=3)
        hits.append(hit3)
        mrrs.append(mrr3)
        print(f'rrf的具体情况\n\n'
              f'问题是{id}: {query}\n'
              f'正确答案是{relevant_chunk_ids}\n'
              f'找到的答案{retrieved_chunk_ids}\n'
              f'hit3是{hit3}\n'
              f'mrr3是{mrr3}\n'
              f'{"*" * 20}')

    sum_hits = sum(hits)/len(hits)
    sum_mrr3 = sum(mrrs)/len(mrrs)
    print(f'rrf总体的hit3是{sum_hits:.2%}'
                 f'rrf总体的mrr3是{sum_mrr3:.2%}')
    return sum_hits, sum_mrr3


def main(eval_path: Path | None = None):
    base_dir = Path(__file__).resolve().parent
    eval_path = eval_path or base_dir / "data" / "eval" / "retrieval_eval_colloquial.json"
    colloquial_eval_data = load_eval_data(eval_path)
    bm25, vectorstore, documents = load_retrieval_resources(cache_legacy_index=False)
    available_ids = {doc.metadata["chunk_id"] for doc in documents}
    expected_ids = {chunk_id for item in colloquial_eval_data for chunk_id in item["relevant_chunk_ids"]}
    missing_count = len(expected_ids - available_ids)
    if missing_count:
        print(f"评估集有 {missing_count} 个标注编号未出现在当前语料，请核对评估集与语料版本。")

    #tra_faiss_result = faiss_evaluate(colloquial_eval_data,vectorstore)
    #new_faiss_result = new_faiss_evaluate(colloquial_eval_data,vectorstore,llm)
    rrf_result = evaluate_rrf(
        colloquial_eval_data,
        bm25,
        documents,
        vectorstore
    )
    faiss_result = new_faiss_evaluate(colloquial_eval_data,vectorstore)




    # print('正式问法')
    # bm25_scores = evaluate_bm25(formal_eval_data, bm25, documents)
    # faiss_scores = faiss_evaluate(formal_eval_data, vectorstore)
    # rrf_scores = evaluate_rrf(formal_eval_data, bm25, documents, vectorstore)
    # print("\n===== 检索效果对比 =====")
    # print("BM25:", bm25_scores)
    # print("FAISS:", faiss_scores)
    # print("RRF:", rrf_scores)
    # print('日常问法')
    # bm25_scores = evaluate_bm25(colloquial_eval_data, bm25, documents)
    # faiss_scores = faiss_evaluate(colloquial_eval_data, vectorstore, llm)
    # rrf_scores = evaluate_rrf(colloquial_eval_data, bm25, documents, vectorstore, llm)
    # print("\n===== 检索效果对比 =====")
    # print("BM25:", bm25_scores)
    # print("FAISS:", faiss_scores)
    # print("RRF:", rrf_scores)







if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="评估当前 RAG 语料的检索效果")
    parser.add_argument("--eval-data", type=Path, help="包含 rewritten_query 和 relevant_chunk_ids 的评估 JSON")
    main(parser.parse_args().eval_data)
