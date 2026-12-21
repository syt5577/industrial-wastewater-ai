"""构造虚构的业务文档，并判断单份记录的生效区间。"""

from datetime import date
import json


def parse_calendar_date(value: str) -> date:
    """只接受真实的 YYYY-MM-DD 日历日期。"""
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("日期必须使用 YYYY-MM-DD")
    return day


def make_document(
    text: str, *, doc_id: str, title: str, source_file: str, plant: str | None = None,
    effective_date: str | None = None, expiry_date: str | None = None,
) -> dict:
    if not text.strip():
        raise ValueError("正文不能为空")
    if not all(value.strip() for value in (doc_id, title, source_file)):
        raise ValueError("编号、标题和来源文件不能为空")
    start = None if effective_date is None else parse_calendar_date(effective_date)
    end = None if expiry_date is None else parse_calendar_date(expiry_date)
    if start is not None and end is not None and end < start:
        raise ValueError("到期日不能早于生效日")
    return {
        "page_content": text,
        "metadata": {
            "doc_id": doc_id,
            "document_title": title,
            "plant": plant,
            "source_file": source_file,
            "effective_date": effective_date,
            "expiry_date": expiry_date,
        },
    }


def is_effective(document: dict, on: date) -> bool:
    """判断已由 make_document 构造的单份记录；区间包含首尾。"""
    metadata = document["metadata"]
    start, end = metadata["effective_date"], metadata["expiry_date"]
    if start is None or on < parse_calendar_date(start):
        return False
    return end is None or on <= parse_calendar_date(end)


QUERY_PLANT = "青禾一号厂"
QUERY_DATE = "2026-01-02"


def demo_documents() -> list[dict]:
    """顺序刻意与 doc_id 排序不同，便于验证输出保序。"""
    rows = [
        ("DEMO-002", QUERY_PLANT, "2026-01-01", None),
        ("DEMO-003", "青禾二号厂", "2026-01-01", None),
        ("DEMO-001", QUERY_PLANT, "2026-01-02", "2026-01-02"),
        ("DEMO-004", QUERY_PLANT, "2026-02-01", None),
        ("DEMO-005", QUERY_PLANT, "2025-01-01", "2025-12-31"),
        ("DEMO-006", QUERY_PLANT, None, None),
        ("DEMO-007", None, "2026-01-01", None),
    ]
    return [
        make_document(
            "演示数据，不能用于业务决策。COD ≤ 120 mg/L。",
            doc_id=doc_id, title="模拟进水限值", source_file=f"{doc_id}.txt",
            plant=plant, effective_date=start, expiry_date=end,
        )
        for doc_id, plant, start, end in rows
    ]


if __name__ == "__main__":
    document = demo_documents()[2]
    print(json.dumps(document, ensure_ascii=False, indent=2))
    print(f"查询日处于有效期：{is_effective(document, parse_calendar_date(QUERY_DATE))}")
