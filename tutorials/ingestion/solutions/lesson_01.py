"""参考解答：按厂区和日期筛选文档。"""

from datetime import date

from tutorials.ingestion.examples.lesson_01 import make_document


def select_documents(documents: list[dict], plant: str, at_date: str) -> list[dict]:
    query_date = date.fromisoformat(at_date)
    selected = []
    for document in documents:
        metadata = document["metadata"]
        start = metadata.get("effective_date")
        end = metadata.get("expiry_date")
        if metadata.get("plant") != plant or start is None:
            continue
        if date.fromisoformat(start) <= query_date and (end is None or query_date <= date.fromisoformat(end)):
            selected.append(document)
    return selected


if __name__ == "__main__":
    document = make_document("COD ≤ 120 mg/L。虚构演示。", doc_id="DEMO-001", title="模拟进水限值",
                             source_file="acceptance_demo.txt", plant="青禾一号厂")
    document["metadata"]["effective_date"] = "2026-01-01"
    for result in select_documents([document], "青禾一号厂", "2026-01-02"):
        print(result["metadata"]["doc_id"])
