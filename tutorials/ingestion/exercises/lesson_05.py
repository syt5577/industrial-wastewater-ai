"""练习在保留来源的情况下规范单条解析记录。"""

from copy import deepcopy

from ..examples.lesson_05 import normalize_metadata, normalize_text


def prepare_record(block: dict, metadata: dict) -> dict:
    # TODO：创建新记录并复制 source。
    # TODO：对正文和元数据分别调用本课示例的函数。
    raise NotImplementedError("完成记录规范化后再运行")


def check_exercise(implementation) -> None:
    block = {
        "kind": "text",
        "text": "青禾一号厂（演练）\r\nCOD ≤ 120 mg/L\r核对 pH 6–9 与回流比 0.10%。",
        "source": {"line_start": 12, "line_end": 14},
    }
    fields = {"doc_id": "DEMO-QH-002", "effective_date": None}
    before_block, before_fields = deepcopy(block), dict(fields)
    result = implementation(block, fields)
    assert result == {
        "kind": "text",
        "text": "青禾一号厂（演练）\nCOD ≤ 120 mg/L\n核对 pH 6–9 与回流比 0.10%。",
        "source": {"line_start": 12, "line_end": 14},
        "metadata": {"doc_id": "DEMO-QH-002", "plant": None, "version": None, "effective_date": None},
    }, "只规范已约定的字段，保留技术表达和原文位置"
    assert block == before_block and fields == before_fields, "应保留调用方输入"
    assert result is not block and result["source"] is not block["source"], "返回新的记录与来源字典"
    assert result["metadata"] is not fields, "返回新的元数据字典"
    assert implementation(result, result["metadata"]) == result, "再次调用应得到相同内容"

    invalid_fields = {"effective_date": "2026-02-30"}
    try:
        implementation(block, invalid_fields)
    except ValueError:
        pass
    else:
        raise AssertionError("应报告不存在的日历日期")
    assert block == before_block and invalid_fields == {"effective_date": "2026-02-30"}, "失败也应保留输入"


if __name__ == "__main__":
    check_exercise(prepare_record)
    print("第 05 课练习通过")
