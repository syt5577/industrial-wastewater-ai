"""参考答案：把单份记录的判定应用到一批候选文档。"""

from tutorials.ingestion.examples.lesson_01 import (
    QUERY_DATE,
    QUERY_PLANT,
    demo_documents,
    is_effective,
    parse_calendar_date,
)


def select_documents(documents: list[dict], plant: str, at_date: str) -> list[dict]:
    on = parse_calendar_date(at_date)
    selected = []
    for document in documents:
        if document["metadata"]["plant"] == plant and is_effective(document, on):
            selected.append(document)
    return selected


if __name__ == "__main__":
    for result in select_documents(demo_documents(), QUERY_PLANT, QUERY_DATE):
        print(result["metadata"]["doc_id"])
