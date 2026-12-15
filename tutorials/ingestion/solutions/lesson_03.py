"""参考解答：为每个表格字段同时保留值与原始单元格坐标。"""

import json


def rows_by_header(block: dict) -> list[dict]:
    rows = block["rows"]
    if not rows:
        return []
    headers = rows[0]
    if not headers or any(not isinstance(value, str) or not value.strip() for value in headers):
        raise ValueError("表头必须是非空字符串")
    if len(set(headers)) != len(headers):
        raise ValueError("表头不能重复")

    records = []
    for row, addresses in zip(rows[1:], block["cell_addresses"][1:], strict=True):
        cells = {header: {"value": value, "address": address}
                 for header, value, address in zip(headers, row, addresses, strict=True)}
        if any(value is not None for value in row):
            records.append({"sheet": block["source"]["sheet"], "cells": cells})
    return records


if __name__ == "__main__":
    block = {
        "rows": [["指标", "限值", "单位"], ["COD", "≤ 120", "mg/L"]],
        "cell_addresses": [["A1", "B1", "C1"], ["A2", "B2", "C2"]],
        "source": {"sheet": "限值", "range": "A1:C2"},
    }
    print(json.dumps(rows_by_header(block), ensure_ascii=False, indent=2))
