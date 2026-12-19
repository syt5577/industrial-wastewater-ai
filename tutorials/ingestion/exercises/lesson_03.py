"""练习：把 XLSX 表格块转换成可追溯的数据行。"""

from copy import deepcopy

from tutorials.ingestion.examples.lesson_03 import demo_table_block


def rows_by_header(block: dict) -> list[dict]:
    """按单层表头映射每个数据字段的原值和 A1 坐标。"""
    # TODO：核对两张矩阵的形状并取第一行作为表头。
    # TODO：从第二行起对齐表头、值和地址，保留 Sheet 与部分空白的行。
    raise NotImplementedError("请完成 rows_by_header")


def check_exercise(implementation) -> None:
    block = demo_table_block()
    before = deepcopy(block)
    assert implementation(block) == [
        {"sheet": "限值", "cells": {
            "指标": {"value": "COD", "address": "A2"},
            "限值": {"value": "≤ 120", "address": "B2"},
            "单位": {"value": "mg/L", "address": "C2"},
        }},
        {"sheet": "限值", "cells": {
            "指标": {"value": "异常次数", "address": "A3"},
            "限值": {"value": 0, "address": "B3"},
            "单位": {"value": None, "address": "C3"},
        }},
    ], "应保留两条记录的字段、坐标、顺序、零和部分空值，跳过全空行"
    assert block == before, "转换应保持原有解析块"
    empty = {**block, "rows": [], "cell_addresses": []}
    assert implementation(empty) == [], "两个空矩阵应产生空列表"

    only_zero = {**block, "rows": [block["rows"][0], [None, 0, None]],
                 "cell_addresses": block["cell_addresses"][:2]}
    zero_record, = implementation(only_zero)
    zero = zero_record["cells"]["限值"]["value"]
    assert type(zero) is int and zero == 0, "只有数值 0 的行也是有效数据"

    for description, changes in [
        ("重复表头", {"rows": [["指标", "指标", "单位"], *block["rows"][1:]]}),
        ("空白表头", {"rows": [["指标", " ", "单位"], *block["rows"][1:]]}),
        ("非字符串表头", {"rows": [["指标", 0, "单位"], *block["rows"][1:]]}),
        ("值矩阵列数不足", {"rows": [*block["rows"][:3], [None, None]]}),
        ("地址矩阵列数不足", {"cell_addresses": [*block["cell_addresses"][:3], ["A4", "B4"]]}),
        ("地址矩阵少一行", {"cell_addresses": block["cell_addresses"][:-1]}),
    ]:
        try:
            implementation({**deepcopy(block), **changes})
        except ValueError:
            continue
        raise AssertionError(f"应当拒绝{description}")


if __name__ == "__main__":
    check_exercise(rows_by_header)
    print("第 03 课练习通过")
