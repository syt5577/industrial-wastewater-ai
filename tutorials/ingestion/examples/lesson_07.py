"""按行切分教学限值表，在子块中重复表头及说明。"""


SAMPLE_TABLE = {
    "title": "青禾一号厂来水限值（教学）",
    "source_file": "青禾教学台账.xlsx",
    "sheet": "接收标准",
    "header_row": 1,
    "headers": ("指标", "比较符", "限值", "单位", "适用条件"),
    "rows": [
        ("COD", "≤", "120", "mg/L", "常规接收"),
        ("水样", "—", "留样", "—", "复核前"),
        ("记录", "—", "归档", "—", "复核后"),
    ],
    "note": "仅适用于本教学示例的常规接收批次。",
    "note_row": 5,
}


def render_table_chunk(table: dict, start: int, stop: int) -> dict:
    """渲染按零基、右开区间选中的数据行。"""
    first_row = table["header_row"] + 1 + start
    last_row = table["header_row"] + stop
    lines = [
        table["title"],
        " | ".join(table["headers"]),
        *(" | ".join(row) for row in table["rows"][start:stop]),
    ]
    if note := table.get("note"):
        lines.append(f"注：{note}")
    return {
        "page_content": "\n".join(lines),
        "metadata": {
            "content_type": "table",
            "source_file": table["source_file"],
            "sheet": table["sheet"],
            "header_row": table["header_row"],
            "row_start": first_row,
            "row_end": last_row,
            "note_row": table.get("note_row"),
        },
    }


def chunk_table(table: dict, rows_per_chunk: int = 1) -> list[dict]:
    if rows_per_chunk < 1:
        raise ValueError("rows_per_chunk 必须为正数")
    row_count = len(table["rows"])
    return [
        render_table_chunk(table, start, min(start + rows_per_chunk, row_count))
        for start in range(0, row_count, rows_per_chunk)
    ]


if __name__ == "__main__":
    chunks = chunk_table(SAMPLE_TABLE)
    print(f"子块数：{len(chunks)}")
    print(chunks[0]["page_content"])
    print(f"数据定位：{chunks[0]['metadata']['sheet']} 第 {chunks[0]['metadata']['row_start']} 行")
