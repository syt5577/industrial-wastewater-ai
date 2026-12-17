"""查询教学快照，也可用本地向量练习正式检索函数。"""

import argparse
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .lesson_13 import demo_rows, publish_snapshot, read_snapshot


def rrf_rank(
    rankings: list[list[str]], weights: tuple[float, ...], *, k: int = 60
) -> list[tuple[str, float]]:
    """融合各路排名；同一子块在一路排名中只贡献一次得分。"""
    if k <= 0 or len(rankings) != len(weights):
        raise ValueError("RRF 需要正数 k 和每路列表各一个权重")
    scores = defaultdict(float)
    for ranking, weight in zip(rankings, weights, strict=True):
        if len(ranking) != len(set(ranking)):
            raise ValueError("同一检索路出现重复 chunk_id")
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] += weight / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.casefold()))


def _bigrams(text: str) -> set[str]:
    letters = "".join(character for character in text.casefold() if character.isalnum())
    return {letters[position:position + 2] for position in range(len(letters) - 1)}


def _overlap_rank(
    records: list[dict], query: str, features: Callable[[str], set[str]]
) -> list[str]:
    query_features = features(query)
    scored = [
        (record["metadata"]["chunk_id"], len(query_features & features(record["page_content"])))
        for record in records
    ]
    ordered = sorted(scored, key=lambda item: (-item[1], item[0]))
    return [chunk_id for chunk_id, score in ordered if score > 0]


def search_current(root: Path, query: str, limit: int = 3) -> list[dict]:
    """在一代已校验的教学快照上运行两路词面匹配。"""
    if limit < 1:
        raise ValueError("limit 必须大于零")
    children = read_snapshot(root)["children"]
    by_id = {child["metadata"]["chunk_id"]: child for child in children}
    if len(by_id) != len(children):
        raise ValueError("子块 ID 重复")
    rankings = [_overlap_rank(children, query, features) for features in (_words, _bigrams)]
    ranked = rrf_rank(rankings, (0.5, 1.0))
    return [{"record": by_id[chunk_id], "score": score} for chunk_id, score in ranked[:limit]]


def search_with_formal_functions(root: Path, query: str, limit: int = 3) -> list[dict]:
    """用内存测试向量复用项目的 BM25、FAISS 和 RRF。"""
    from langchain_core.documents import Document
    from langchain_core.embeddings import Embeddings

    from src.fusion import rrf_fusion
    from src.retrieval import bm25_search, build_bm25, build_faiss, faiss_search

    if limit < 1:
        raise ValueError("limit 必须大于零")

    class FixtureEmbeddings(Embeddings):
        def embed_query(self, text: str) -> list[float]:
            folded = text.casefold()
            return [float(term in folded) for term in ("cod", "超限", "采样", "工程师")]

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [self.embed_query(text) for text in texts]

    children = read_snapshot(root)["children"]
    documents = [Document(page_content=row["page_content"], metadata=row["metadata"]) for row in children]
    if not documents:
        return []
    bm25 = build_bm25(documents)
    index = build_faiss(documents, FixtureEmbeddings())
    lexical = bm25_search(query, bm25, documents, k=10)
    dense = faiss_search(query, index, k=5)
    return rrf_fusion(lexical, dense, top_k=limit)


def publish_demo(root: Path) -> None:
    documents, parents, children = demo_rows()
    children.append({
        "page_content": "超限时联系值班工程师。",
        "metadata": {**children[0]["metadata"], "chunk_id": "DEMO-001-ACTION"},
    })
    sample_meta = {**parents[0]["metadata"], "parent_id": "DEMO-001-P-SAMPLE"}
    parents.append({"page_content": "采样时记录时间。", "metadata": sample_meta})
    children.append({
        "page_content": "采样时记录时间。",
        "metadata": {**sample_meta, "chunk_id": "DEMO-001-SAMPLE"},
    })
    publish_snapshot(root, documents, parents, children)


def run_demo(root: Path, query: str, *, formal: bool) -> None:
    if formal:
        results = search_with_formal_functions(root, query)
        for hit in results:
            document = hit["document"]
            print(f"{document.metadata['chunk_id']} {hit['score']:.6f} {document.page_content}")
    else:
        for hit in search_current(root, query):
            record = hit["record"]
            print(f"{record['metadata']['chunk_id']} {hit['score']:.6f} {record['page_content']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="从教学快照检索证据")
    parser.add_argument("--root", type=Path, help="已有教学快照目录，省略时创建临时样例")
    parser.add_argument("--query", default="COD")
    parser.add_argument("--formal-local", action="store_true", help="复用项目检索模块与本地测试向量")
    args = parser.parse_args()
    try:
        if args.root is None:
            with TemporaryDirectory(prefix="ingestion-lesson-14-") as directory:
                root = Path(directory)
                publish_demo(root)
                run_demo(root, args.query, formal=args.formal_local)
        else:
            run_demo(args.root, args.query, formal=args.formal_local)
    except ModuleNotFoundError as error:
        parser.exit(2, f"缺少可选检索依赖 {error.name}，可省略 --formal-local 运行标准库示例。\n")


if __name__ == "__main__":
    main()
