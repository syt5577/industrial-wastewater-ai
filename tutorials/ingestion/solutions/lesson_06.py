"""检查技术条款是否完整出现在一个切片中。"""

from ..examples.lesson_06 import DEMO_TEXT, chunk_text


def whole_clause_exists(chunks: list[str], clause: str) -> bool:
    if not clause.strip():
        raise ValueError("待核对条款不能为空")
    return any(clause in chunk for chunk in chunks)


if __name__ == "__main__":
    clause = "COD ≤ 120 mg/L"
    assert not whole_clause_exists(["COD ≤ ", "120 mg/L"], clause)
    for strategy in ("fixed", "paragraph", "section"):
        chunks = chunk_text(DEMO_TEXT, strategy, size=16)
        print(strategy, whole_clause_exists(chunks, clause))
