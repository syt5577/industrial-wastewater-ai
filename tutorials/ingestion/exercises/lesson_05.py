"""练习在保留来源的情况下规范单条解析记录。"""

from ..examples.lesson_05 import normalize_metadata, normalize_text


def prepare_record(block: dict, metadata: dict) -> dict:
    # TODO：创建新记录并复制 source。
    # TODO：对正文和元数据分别调用本课示例的函数。
    raise NotImplementedError("完成记录规范化后再运行")


if __name__ == "__main__":
    block = {"kind": "text", "text": "青禾一号厂（合成）\r\n核对 pH 6–9。",
             "source": {"line_start": 1, "line_end": 2}}
    result = prepare_record(block, {"doc_id": "DEMO-QH-001"})
    assert result["text"] == "青禾一号厂（合成）\n核对 pH 6–9。"
    print(result)
