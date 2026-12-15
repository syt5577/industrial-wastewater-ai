"""为教学切片策略补充跨块技术条款检查。"""

from ..examples.lesson_06 import DEMO_TEXT, chunk_text


def whole_clause_exists(chunks: list[str], clause: str) -> bool:
    # TODO：先拒绝空白条款，再逐块检查完整条款是否出现。
    # TODO：加一个例子，证明两个块拼起来才完整时返回 False。
    raise NotImplementedError("完成完整条款检查后再运行")


if __name__ == "__main__":
    clause = "COD ≤ 120 mg/L"
    for strategy in ("fixed", "paragraph", "section"):
        chunks = chunk_text(DEMO_TEXT, strategy, size=16)
        print(strategy, whole_clause_exists(chunks, clause))
