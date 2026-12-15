"""将正文、来源位置和规范化元数据保存到新记录中。"""

from ..examples.lesson_05 import normalize_metadata, normalize_text


def prepare_record(block: dict, metadata: dict) -> dict:
    return {
        **block,
        "text": normalize_text(block["text"]),
        "source": dict(block["source"]),
        "metadata": normalize_metadata(metadata),
    }


if __name__ == "__main__":
    block = {"kind": "text", "text": "青禾一号厂（合成）\r\n核对 pH 6–9。",
             "source": {"line_start": 1, "line_end": 2}}
    result = prepare_record(block, {"doc_id": "DEMO-QH-001"})
    assert result["text"] == "青禾一号厂（合成）\n核对 pH 6–9。"
    print(result)
