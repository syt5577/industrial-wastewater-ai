"""受保护的表格行组切分参考解法。"""

from tutorials.ingestion.examples.lesson_07 import SAMPLE_TABLE, render_table_chunk


def chunk_table_preserving_groups(table: dict, rows_per_chunk: int, keep_with_previous: set[int]) -> list[dict]:
    if rows_per_chunk < 1:
        raise ValueError("rows_per_chunk 必须为正数")
    first_body_row = table["header_row"] + 1
    row_count = len(table["rows"])
    if any(not first_body_row < row < first_body_row + row_count for row in keep_with_previous):
        raise ValueError("受保护行之前必须有同一张表的数据行")

    chunks = []
    start = 0
    while start < row_count:
        stop = min(start + rows_per_chunk, row_count)
        while stop < row_count and first_body_row + stop in keep_with_previous:
            stop += 1
        chunks.append(render_table_chunk(table, start, stop))
        start = stop
    return chunks


if __name__ == "__main__":
    chunks = chunk_table_preserving_groups(SAMPLE_TABLE, 1, {3})
    print([(row["metadata"]["row_start"], row["metadata"]["row_end"]) for row in chunks])
