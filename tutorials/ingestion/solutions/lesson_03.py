"""参考解答：为每个表格字段同时保留值与原始单元格坐标。"""

import json

from tutorials.ingestion.examples.lesson_03 import demo_table_block


def rows_by_header(block: dict) -> list[dict]:
    rows = block["rows"]
    addresses = block["cell_addresses"]
    if len(rows) != len(addresses):
        raise ValueError("值矩阵和地址矩阵的行数必须相同")
    if not rows:
        return []
    headers = rows[0]
    if not headers or any(not isinstance(value, str) or not value.strip() for value in headers):
        raise ValueError("表头必须是非空字符串")
    if len(set(headers)) != len(headers):
        raise ValueError("表头不能重复")
    width = len(headers)
    if any(len(row) != width for row in rows) or any(len(row) != width for row in addresses):
        raise ValueError("每行的值和地址数量必须与表头相同")

    records = []
    for row, coordinates in zip(rows[1:], addresses[1:]):
        if all(value is None for value in row):
            continue
        cells = {}
        for header, value, address in zip(headers, row, coordinates):
            cells[header] = {"value": value, "address": address}
        records.append({"sheet": block["source"]["sheet"], "cells": cells})
    return records


if __name__ == "__main__":
    print(json.dumps(rows_by_header(demo_table_block()), ensure_ascii=False, indent=2))
