"""将正文、来源位置和规范化元数据保存到新记录中。"""

from ..examples.lesson_05 import DEMO_BLOCK, DEMO_METADATA, normalize_metadata, normalize_text


def prepare_record(block: dict, metadata: dict) -> dict:
    return {
        **block,
        "text": normalize_text(block["text"]),
        "source": dict(block["source"]),
        "metadata": normalize_metadata(metadata),
    }


if __name__ == "__main__":
    print(prepare_record(DEMO_BLOCK, DEMO_METADATA))
