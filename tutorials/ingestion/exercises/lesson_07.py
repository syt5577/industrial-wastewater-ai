"""练习 07：同一业务行组保持在同一子块。"""

from copy import deepcopy

from tutorials.ingestion.examples.lesson_07 import SAMPLE_TABLE, render_table_chunk


def chunk_table_preserving_groups(table: dict, rows_per_chunk: int, keep_with_previous: set[int]) -> list[dict]:
    """keep_with_previous 使用从 1 开始的工作表行号。"""
    # 先预估右开的切口位置，若位置受保护则继续向右移动。
    # 确认边界后复用 render_table_chunk(table, start, stop)。
    raise NotImplementedError("请补全受保护行组的切分逻辑")


def check_exercise(split_table) -> None:
    """验证学员实现，也供参考答案测试复用。"""
    table = deepcopy(SAMPLE_TABLE)
    chunks = split_table(table, 1, {3})
    positions = [(row["metadata"]["row_start"], row["metadata"]["row_end"]) for row in chunks]
    assert positions == [(2, 3), (4, 4)], "第 2、3 行必须同块，第 4 行应单独保留"
    body_lines = [line for chunk in chunks for line in chunk["page_content"].splitlines()[2:-1]]
    assert body_lines == [
        "COD | ≤ | 120 | mg/L | 常规接收",
        "水样 | — | 留样 | — | 复核前",
        "记录 | — | 归档 | — | 复核后",
    ], "每个数据行须完整出现一次并保持原顺序"
    for chunk in chunks:
        assert "指标 | 比较符 | 限值 | 单位 | 适用条件" in chunk["page_content"], "每块须重复表头"
        assert table["note"] in chunk["page_content"], "每块须携带适用注释"
    assert table == SAMPLE_TABLE, "分组不得修改输入表"

    shifted = {**table, "header_row": 5, "note_row": 9}
    linked = split_table(shifted, 1, {7, 8})
    assert len(linked) == 1, "连续受保护行必须合在一起"
    assert (linked[0]["metadata"]["row_start"], linked[0]["metadata"]["row_end"]) == (6, 8)
    assert split_table({**table, "rows": []}, 1, set()) == [], "空表应返回空列表"
    for row_cap, protected in [(0, set()), (1, {2}), (1, {5})]:
        try:
            split_table(table, row_cap, protected)
        except ValueError:
            pass
        else:
            raise AssertionError("应拒绝非正行数、首个数据行和表外行作为保护位置")


if __name__ == "__main__":
    check_exercise(chunk_table_preserving_groups)
    print("第 07 课练习通过")
