"""演示固定长度切片和单块条款检查。"""

from ..examples.lesson_05 import normalize_text
from ..examples.lesson_06 import DEMO_TEXT, chunk_text


def split_fixed(text: str, size: int) -> list[str]:
    if type(size) is not int or size < 1:
        raise ValueError("size 必须是正整数")
    normalized = normalize_text(text)
    if not normalized.strip():
        return []
    chunks = []
    for start in range(0, len(normalized), size):
        stop = start + size
        chunks.append(normalized[start:stop])
    return chunks


def whole_clause_exists(chunks: list[str], clause: str) -> bool:
    if not clause.strip():
        raise ValueError("待核对条款不能为空")
    return any(clause in chunk for chunk in chunks)


if __name__ == "__main__":
    clause = "COD ≤ 120 mg/L"
    print("fixed", whole_clause_exists(split_fixed(DEMO_TEXT, 16), clause))
    for strategy in ("paragraph", "section"):
        print(strategy, whole_clause_exists(chunk_text(DEMO_TEXT, strategy), clause))
