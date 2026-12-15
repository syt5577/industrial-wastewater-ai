"""练习 07：同一业务行组保持在同一子块。"""

from tutorials.ingestion.examples.lesson_07 import SAMPLE_TABLE, render_table_chunk


def chunk_table_preserving_groups(table: dict, rows_per_chunk: int, keep_with_previous: set[int]) -> list[dict]:
    """keep_with_previous 使用从 1 开始的工作表行号。"""
    # 先预估右开的切口位置，若位置受保护则继续向右移动。
    # 确认边界后复用 render_table_chunk(table, start, stop)。
    raise NotImplementedError("请补全受保护行组的切分逻辑")


if __name__ == "__main__":
    chunks = chunk_table_preserving_groups(SAMPLE_TABLE, 1, {3})
    print([(row["metadata"]["row_start"], row["metadata"]["row_end"]) for row in chunks])
